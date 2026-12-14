# -*- coding: utf-8 -*-
"""Hoja de planificación de obra que nace de la hoja de presupuesto (paquete 14
de CREVAL, CR-110).

Se copia el contenido de la hoja de presupuesto (todas sus pestañas, también
las que agregó el usuario, con sus fórmulas, valores y formatos) y se le pone lo
propio de la planificación: INICIO del planificador, PLAN con los títulos y las
partidas, y CONTROL. Trabaja sobre los datos de la hoja (el JSON de
o-spreadsheet), así que sirve igual al crearla en el servidor y al terminar de
armarla en el navegador."""
import re

from odoo import api, models

from odoo.addons.al_construction_planner.models.common import budget_code_levels

from .project_project import (
    CALC_STYLE, DATA_STYLE, HEADER_STYLE, PLAN_COLUMNS, TITLE_STYLE, WRAP_STYLE, _col,
    presupuesto_columns, presupuesto_letters,
)
from .sheet_keys import KEYS_SHEET

SITE_QTY_HEADER = 'Metrado de obra'
STYLES = {HEADER_STYLE: {'bold': True, 'fillColor': '#DDE4EE'},
          TITLE_STYLE: {'bold': True, 'fontSize': 12},
          CALC_STYLE: {'bold': True, 'fillColor': '#D9D9D9'},
          DATA_STYLE: {'bold': True, 'fillColor': '#FFF2CC'},
          WRAP_STYLE: {'wrapping': 'wrap'}}


class SheetData:
    """Lectura y reemplazo de pestañas en los datos de una hoja."""

    def __init__(self, data, values=None):
        self.data = data
        # {pestaña: filas} con los valores calculados, para las celdas con
        # fórmula (los datos solo tienen el texto de la fórmula).
        self.values = values or {}

    def sheet(self, name):
        return next((sheet for sheet in self.data['sheets'] if sheet['name'] == name), None)

    def content(self, name, col, row):
        """Contenido de la celda (``col`` desde 0, ``row`` desde 1)."""
        sheet = self.sheet(name)
        cell = (sheet or {}).get('cells', {}).get('%s%s' % (_col(col), row), '')
        if isinstance(cell, dict):  # hojas de versiones anteriores
            cell = cell.get('content', '')
        text = '' if cell in (None, False) else str(cell)
        if not text.startswith('='):
            return text
        rows = self.values.get(name) or []
        value = rows[row - 1][col] if row <= len(rows) and col < len(rows[row - 1]) else ''
        return '' if value in (None, False) else str(value)

    def last_row(self, name):
        sheet = self.sheet(name) or {}
        return max([int(re.sub(r'\D', '', ref)) for ref in sheet.get('cells', {})] or [0])

    def headers(self, name):
        """{encabezado de la fila 1: columna}."""
        sheet = self.sheet(name)
        result = {}
        for col in range((sheet or {}).get('colNumber', 0)):
            text = self.content(name, col, 1).strip()
            if text:
                result.setdefault(text, col)
        return result

    def keys(self, name):
        """{clave: columna} de ``_CLAVES``: ``=COLUMN(PRESUPUESTO!D1)`` sigue
        a la columna aunque el usuario la haya movido."""
        result = {}
        for row in range(2, self.last_row(KEYS_SHEET) + 1):
            sheet = self.sheet(KEYS_SHEET)
            if self.content(KEYS_SHEET, 0, row) != name:
                continue
            cell = sheet['cells'].get('C%s' % row, '')
            cell = cell.get('content', '') if isinstance(cell, dict) else str(cell)
            match = re.search(r'!\$?([A-Z]+)\$?\d+\)', cell)
            if match:
                number = 0
                for letter in match.group(1):
                    number = number * 26 + ord(letter) - 64
                result[self.content(KEYS_SHEET, 1, row)] = number - 1
        return result

    def replace(self, sheet):
        """Pone ``sheet`` (con los estilos de la plantilla y los formatos como
        texto) en el lugar de la pestaña de su nombre, o al final."""
        sheet = dict(sheet)
        for attribute, collection, definition in (
                ('styles', 'styles', STYLES.get), ('formats', 'formats', lambda text: text)):
            known = self.data.setdefault(collection, {})
            ids = {}
            for wanted in set((sheet.get(attribute) or {}).values()):
                value = definition(wanted)
                found = next((key for key, current in known.items() if current == value), None)
                if found is None:
                    found = str(max([int(key) for key in known] or [0]) + 1)
                    known[found] = value
                ids[wanted] = int(found)
            sheet[attribute] = {ref: ids[wanted]
                                for ref, wanted in (sheet.get(attribute) or {}).items()}
        sheets = self.data['sheets']
        for index, current in enumerate(sheets):
            if current['name'] == sheet['name']:
                sheets[index] = dict(sheet, id=current['id'])
                return
        sheets.append(sheet)


class ProjectProject(models.Model):
    _inherit = 'project.project'

    @api.model
    def _construction_plan_source_sheet(self, order):
        """La hoja de presupuesto vigente de la venta de la obra (sudo)."""
        # sudo: quien planifica la obra puede no ver la carpeta de
        # Presupuestos; solo se copia la hoja de la venta de su obra.
        Document_sudo = self.env['documents.document'].sudo()
        if not order:
            return Document_sudo
        return Document_sudo.search([
            ('construction_sale_order_id', '=', order.id),
            ('construction_source_id', '=', False), ('construction_budget_role', '=', 'sale'),
            ('handler', '=', 'spreadsheet')], limit=1)

    def _construction_plan_sheet_data(self, data, project, values=None):
        """Los datos de la hoja de planificación a partir de los de la hoja de
        presupuesto (``values``, los valores calculados de sus pestañas)."""
        book = SheetData(data, values)
        budget = book.sheet('PRESUPUESTO')
        if not budget:
            return data
        keys = book.keys('PRESUPUESTO')
        headers = book.headers('PRESUPUESTO')
        letters = {}
        for key, header, _kind in presupuesto_columns():
            col = keys.get(key, headers.get(header))
            if col is not None:
                letters[key] = _col(col)
        rows = max(budget.get('rowNumber', 0) - 50, book.last_row('PRESUPUESTO'))
        last = rows + 1
        builder = self.with_context(
            construction_presupuesto_letters=dict(presupuesto_letters(), **letters))
        company = project.company_id or self.env.company
        plan_rows = self._construction_plan_rows_from_budget(book, dict(headers, **keys))
        for sheet in (builder._construction_plan_start_sheet(last),
                      builder._construction_plan_sheet(plan_rows, rows, last, company),
                      builder._construction_budget_control_sheet(last, company)):
            book.replace(sheet)
        book.sheet('INICIO').pop('isVisible', None)
        return data

    @api.model
    def _construction_plan_rows_from_budget(self, book, columns):
        """Filas de PLAN: los títulos y las partidas de PRESUPUESTO en su
        orden, con lo que presupuestos ya escribió en PLAN (modalidad final,
        contratista, inicio, fin y frente). Las filas que solo están en PLAN
        (subpartidas) van debajo de su partida."""
        headers = book.headers('PLAN')
        wanted = [headers.get(header) for header in PLAN_COLUMNS] + [None] * 3 + [
            headers.get(SITE_QTY_HEADER)]
        planned = {}
        for row in range(2, book.last_row('PLAN') + 1):
            values = [book.content('PLAN', col, row) if col is not None else ''
                      for col in wanted]
            if values[0].strip():
                planned.setdefault(values[0].strip(), values)
        apu_modes = {}
        apu = dict(book.headers('APU'), **book.keys('APU'))
        if 'code' in apu and 'mode' in apu:
            for row in range(2, book.last_row('APU') + 1):
                apu_modes[book.content('APU', apu['code'], row)] = \
                    book.content('APU', apu['mode'], row)

        def cell(key, row):
            col = columns.get(key)
            return book.content('PRESUPUESTO', col, row).strip() if col is not None else ''

        pick = columns.get('apu_pick', columns.get('APU (escriba el nombre)'))
        result, order = [], []
        for row in range(2, book.last_row('PRESUPUESTO') + 1):
            item = cell('item', row)
            if not item:
                continue
            picked = book.content('PRESUPUESTO', pick, row).strip() if pick is not None else ''
            code = picked.split(' · ')[-1] if picked else cell('apu', row)
            title = not (code or cell('cost_no_apu', row) or cell('qty_real', row))
            values = list(planned.pop(item, [''] * len(wanted)))
            values[0] = item
            values[1] = values[1] or cell('name', row)
            if not title:
                values[2] = values[2] or cell('mode', row) or apu_modes.get(code, '')
            result.append(values)
            order.append(item)
        for item, values in planned.items():
            position = len(result)
            for parent in reversed(budget_code_levels(item)[:-1]):
                inside = [index for index, code in enumerate(order)
                          if code == parent or code.startswith(parent + '.')]
                if inside:
                    position = inside[-1] + 1
                    break
            result.insert(position, values)
            order.insert(position, item)
        return result

    @api.model
    def _construction_plan_start_sheet(self, last):
        """INICIO de la hoja de planificación de obra: su ruta, con el estado
        que calcula la hoja, y lo planificado frente a lo vendido."""
        state = _col(len(PLAN_COLUMNS) + 4)
        title = self._construction_presupuesto_letters()['state']
        states = 'PLAN!$%s$2:$%s$%s' % (state, state, last)
        partidas = 'COUNTIFS(%s,"<>",%s,"<>Título")' % (states, states)
        to_fix = 'COUNTIFS(%s,"<>",%s,"<>OK",%s,"<>Título")' % (states, states, states)
        outside = 'COUNTIF(%s,"Fecha fuera*")' % states
        cells = {
            'A1': 'Hoja de planificación de obra', 'A3': 'Obra', 'B3': '=OBRA!$B$1&""',
            'A4': 'Cliente', 'B4': '=OBRA!$B$2&""',
            'A5': 'Última validación', 'B5': '=IF(ERRORES!$A$1="","Sin validar",ERRORES!$A$1)',
            'A7': 'Ruta', 'A8': 'Paso', 'B8': 'Qué se hace', 'C8': 'Ir', 'D8': 'Estado',
            'E8': 'Qué falta',
        }
        steps = [
            ('1 · Traer la venta', 'Títulos, partidas y APU de lo vendido', 'PRESUPUESTO',
             '%s>0' % partidas, '"Menú Planificación de obra › Traer la venta…"'),
            ('2 · PLAN', 'Modalidad, contratista y fechas de cada partida', 'PLAN',
             'AND(%s>0,%s=0)' % (partidas, to_fix),
             '%s&" partidas por corregir (columna Estado)"' % to_fix),
            ('3 · APU de obra', 'Cuadrilla, rendimiento o cantidades, si cambian', 'APU',
             'TRUE', '""'),
            ('4 · CONTROL', 'Planificado frente a lo vendido', 'CONTROL',
             'COUNTIF(CONTROL!$G$3:$G$%s,"Supera el umbral")=0' % (last + 1),
             'COUNTIF(CONTROL!$G$3:$G$%s,"Supera el umbral")&" partidas superan el umbral"'
             % (last + 1)),
            ('5 · Validar y enviar', '«Validar» y «Enviar al planificador: plan»', 'ERRORES',
             'AND(LEFT(ERRORES!$A$1,7)="Validad",ISNUMBER(SEARCH("· 0 errores",ERRORES!$A$1)))',
             '"Menú Planificación de obra › Validar"'),
        ]
        for index, (name, what, sheet, condition, missing) in enumerate(steps):
            row = 9 + index
            previous = 'COUNTIF($D$9:D%s,"Falta")=0' % (row - 1) if index else 'TRUE'
            cells.update({
                'A%s' % row: name, 'B%s' % row: what, 'C%s' % row: sheet,
                'D%s' % row: '=IFERROR(IF(%s,"Listo","Falta"),"Falta")' % condition,
                'E%s' % row: '=IF(D{r}<>"Falta","",IF({p},"◀ Siguiente · ","")&{m})'.format(
                    r=row, p=previous, m=missing),
            })
        cells.update({
            'A16': 'Indicadores', 'A17': 'Partidas', 'B17': '=%s' % partidas,
            'A18': 'Por corregir', 'B18': '=%s' % to_fix,
            'A19': 'Costo vendido', 'B19': '=SUM(CONTROL!$C$3:$C$%s)' % (last + 1),
            'A20': 'Costo planificado', 'B20': '=SUM(CONTROL!$D$3:$D$%s)' % (last + 1),
            'A21': 'Títulos', 'B21': '=COUNTIF(PRESUPUESTO!$%s$2:$%s$%s,"Título")' % (
                title, title, last),
            'A22': 'Fechas por revisar', 'B22': '=%s' % outside,
        })
        styles = {ref: HEADER_STYLE for ref in (
            'A3', 'A4', 'A5', 'A8', 'B8', 'C8', 'D8', 'E8', 'A17', 'A18', 'A19', 'A20', 'A21',
            'A22')}
        styles.update({'A1': TITLE_STYLE, 'A7': TITLE_STYLE, 'A16': TITLE_STYLE})
        return {
            'id': 'sheet_inicio', 'name': 'INICIO', 'colNumber': 8, 'rowNumber': 40,
            'cells': cells, 'styles': styles,
            'formats': {'B19': '#,##0.00', 'B20': '#,##0.00'},
            'cols': {'0': {'size': 200}, '1': {'size': 320}, '2': {'size': 130},
                     '3': {'size': 80}, '4': {'size': 380}},
            'conditionalFormats': [
                {'id': 'inicio_ready', 'ranges': ['D9:D13'], 'stopIfTrue': False,
                 'rule': {'type': 'CellIsRule', 'operator': 'customFormula',
                          'values': ['=D9="Listo"'], 'style': {'fillColor': '#E3F4EC'}}},
                {'id': 'inicio_missing', 'ranges': ['D9:D13'], 'stopIfTrue': False,
                 'rule': {'type': 'CellIsRule', 'operator': 'customFormula',
                          'values': ['=D9="Falta"'], 'style': {'fillColor': '#F6E1E4'}}},
            ],
        }
