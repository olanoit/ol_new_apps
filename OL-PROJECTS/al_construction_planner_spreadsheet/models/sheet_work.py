# -*- coding: utf-8 -*-
"""Trabajo con las hojas de la plantilla 6 (paquete 14 de CREVAL, CR-112 y
CR-113): leer lo escrito, pasarlo al libro de carga, rehacer una hoja con la
plantilla vigente, armar la de planificación desde la de presupuesto y
comparar la hoja con Odoo. Lee los valores calculados que manda el navegador
(``{pestaña: filas}``) y ubica cada columna por ``_CLAVES``."""
import re

from odoo import api, models

from odoo.addons.al_construction_planner.models.common import budget_code_levels, norm

from .apu_card import ARMAR
from .budget_sheet import (
    CONTRATAS_PLAN, CRONOGRAMA, FULL, GREY, HIDDEN, HOLIDAY_HEADER, OUT_OF_SALE,
    PARTIDA_PICK_LIST, PLAN_ORDER, PRESUPUESTO,
    RESOURCE_LIST,
    SERVICE_HEADER, SHEET_LAYOUT, YELLOW, _sheet_date, text_of,
)
from .plan_sheet import SheetData
from .project_project import (
    CALC_STYLE, FOOTER_LABELS, FOOTER_NOTE, LEVELS_LAYOUT, OBRA_FORMULAS, ROW_KEYS,
)
from .sheet_keys import (
    KEYS_SHEET, apply_keys, col_letter, header_rows, key_marks, keys_by_sheet, keys_sheet,
)
from .sheet_tab import Tab

ARMAR_SHEET = 'ARMAR APU'
OBRA_DATES = ('fecha', 'inicio de la obra', 'fin de la obra')
# Pestañas de las plantillas anteriores que la vigente ya no tiene.
RETIRED = ('INSTRUCCIONES', 'PLAN', 'LEEME', 'CONTROL')
BOOK_PLAN = ('Ítem', 'Partida', 'Modalidad final', 'Contratista', 'Inicio', 'Fin',
             'Metrado de obra', 'Predecesora')
# Paquete 24: lo que además lleva una hoja con la columna «Confirmada».
BOOK_PLAN_DATA = ('Confirmada', 'Origen de las fechas', 'Und', 'Costo unitario', 'Código del APU',
                  'Fuera de la venta')


def same_value(one, other):
    """¿Dicen lo mismo dos celdas? (número con 6 decimales, fecha o texto)."""
    def clean(value):
        text = text_of(value)
        if re.fullmatch(r'\d{4}-\d\d-\d\d.*|\d\d/\d\d/\d{4}', text):
            return str((_sheet_date(text) - _sheet_date('1899-12-30')).days)
        try:
            return str(round(float(text), 6) + 0.0)
        except ValueError:
            return norm(text)
    return clean(one) == clean(other)


def keyed_rows(sheets, name):
    """Filas de una pestaña con claves: ``[{clave: valor, '_row': fila}]``."""
    columns = keys_by_sheet(sheets).get(name) or {}
    start = header_rows(sheets).get(name, 0) + 1
    result = []
    for number, row in enumerate((sheets.get(name) or [])[start:], start=start + 1):
        values = {key: row[index] if index < len(row) else '' for index, key in columns.items()}
        if any(text_of(value) for value in values.values()):
            result.append(dict(values, _row=number))
    return result


class ProjectProject(models.Model):
    _inherit = 'project.project'

    # ------------------------------------------------------------------
    # Leer
    # ------------------------------------------------------------------
    @api.model
    def _construction_sheet_read(self, sheets, layout):
        """Las filas de una hoja, como las pide el generador."""
        if (layout or 0) < LEVELS_LAYOUT:
            return self._construction_sheet_read_old(sheets)
        marks = key_marks(sheets)
        values = {'OBRA': self._construction_sheet_obra(sheets),
                  'DAYS_OFF': self._construction_sheet_days_off(sheets)}
        values['INSUMOS'] = [dict(row, date=self._construction_sheet_day(row.get('date')))
                             for row in keyed_rows(sheets, 'INSUMOS') if text_of(row.get('code'))]
        first = marks.get(('APU', 'first:block'), 0)
        values['APU'] = [dict(row, block=row['_row'] >= first)
                         for row in keyed_rows(sheets, 'APU') if text_of(row.get('code'))]
        line_first = marks.get(('APU_DETALLE', 'first:block'), 0)
        values['APU_DETALLE'] = [dict(row, block=row['_row'] >= line_first)
                                 for row in keyed_rows(sheets, 'APU_DETALLE')
                                 if text_of(row.get('apu')) and text_of(row.get('code'))]
        # Paquete 32, CR-233: el del catálogo con el código de una ficha va aparte.
        cards = {text_of(row['code']) for row in values['APU'] if row['block']}
        hidden = lambda row, key: not row['block'] and text_of(row[key]) in cards  # noqa: E731
        values['CATALOG'] = {
            'codes': [text_of(row['code']) for row in values['APU'] if not row['block']
                      and text_of(row['code']) not in cards]
            if 'base' in (keys_by_sheet(sheets).get('APU') or {}).values() else [],
            'APU': [row for row in values['APU'] if hidden(row, 'code')],
            'APU_DETALLE': [row for row in values['APU_DETALLE'] if hidden(row, 'apu')]}
        for name, key in (('APU', 'code'), ('APU_DETALLE', 'apu')):
            values[name] = [row for row in values[name] if not hidden(row, key)]
        values['PRESUPUESTO'] = []
        for row in keyed_rows(sheets, 'PRESUPUESTO'):
            if not text_of(row.get('item')) and not text_of(row.get('name')):
                continue
            values['PRESUPUESTO'].append(dict(
                row, start=self._construction_sheet_day(row.get('start')),
                end=self._construction_sheet_day(row.get('end'))))
        values['PROJECT'] = self._construction_project_previous(sheets)
        values['CRONOGRAMA'] = {
            text_of(row['item']): dict(row, fixed=self._construction_sheet_day(row.get('fixed')),
                                       start='', end='')
            for row in keyed_rows(sheets, 'CRONOGRAMA') if text_of(row.get('item'))}
        return values

    @api.model
    def _construction_sheet_day(self, value):
        day = _sheet_date(value)
        return day.isoformat() if day else ''

    @api.model
    def _construction_sheet_obra(self, sheets):
        """OBRA: campo y valor, con las fechas como fecha."""
        result = []
        rows, _days_off = self.env['construction.budget.book.wizard']._split_days_off(
            sheets.get('OBRA'))
        for row in rows:
            if len(row) > 1 and text_of(row[0]) and text_of(row[0]) not in OBRA_FORMULAS:
                value = row[1]
                if norm(row[0]).rstrip(':') in OBRA_DATES:
                    value = self._construction_sheet_day(value) or value
                result.append([row[0], value])
        return result

    @api.model
    def _construction_sheet_days_off(self, sheets):
        """Los otros días no laborables escritos en OBRA: [[fecha, motivo]]."""
        _rows, days_off = self.env['construction.budget.book.wizard']._split_days_off(
            sheets.get('OBRA'))
        result = []
        for _number, row in days_off or []:
            day = self._construction_sheet_day(row[0])
            if day:
                result.append([day, text_of(row[1]) if len(row) > 1 else ''])
        return result

    @api.model
    def _construction_sheet_read_old(self, sheets):
        """Una hoja anterior a la plantilla 6: además de sus datos, lo que se
        hizo a mano en CONTRATAS (la contrata de cada partida) y el marco de
        los títulos de PLAN."""
        sheets = apply_keys(sheets)
        values = self._construction_budget_rows_from_sheets(sheets)
        values['OBRA'] = self._construction_sheet_obra(sheets)
        contracts = self.env['construction.budget.book.wizard']._parse_contracts(
            sheets.get('CONTRATAS'), []) or {}
        values['CONTRATAS'] = {item: '%s · %s' % (row['name'], row['code'])
                               for item, row in contracts.items()}
        values['CONTRACT_COSTS'] = {item: row['cost'] for item, row in contracts.items()}
        titles = {text_of(row.get('item')) for row in values['PRESUPUESTO']
                  if not (text_of(row.get('apu')) or text_of(row.get('uom')))}
        values['FRAMES'] = {}
        for row in values['PLAN']:
            row[4:6] = [self._construction_sheet_day(value) for value in row[4:6]]
            if text_of(row[0]) in titles and (row[4] or row[5]):
                values['FRAMES'][text_of(row[0])] = (row[4], row[5])
        return values

    # ------------------------------------------------------------------
    # Al libro de carga
    # ------------------------------------------------------------------
    @api.model
    def _construction_sheet_to_book(self, sheets):
        """Las pestañas que lee el envío desde una hoja de la plantilla 6. La
        biblioteca que ninguna partida usa va en blanco, así no nacen recetas
        ni productos que la cotización no pide y cada fila conserva su número;
        CRONOGRAMA pasa como la pestaña PLAN del libro."""
        book = apply_keys(sheets)
        if not keys_by_sheet(sheets):
            # Sin _CLAVES (la borraron): por los encabezados, como el libro.
            return book
        columns = keys_by_sheet(sheets)

        def column(name, key):
            return next((index for index, text in (columns.get(name) or {}).items()
                         if text == key), None)

        def values(name, key, rows=None):
            index = column(name, key)
            return [text_of(row[index]) if index is not None and index < len(row) else ''
                    for row in (book.get(name) or [] if rows is None else rows)]

        def keep(name, key, wanted):
            kept = values(name, key)
            start = header_rows(sheets).get(name, 0) + 1
            book[name] = [row if position < start or kept[position] in wanted else []
                          for position, row in enumerate(book.get(name) or [])]
        start = header_rows(sheets).get('PRESUPUESTO', 1) + 1
        # También los APU de las partidas fuera de la venta (paquete 24, CR-188).
        apus = (set(values('PRESUPUESTO', 'apu')[start:])
                | {text_of(row.get('apu')) for row in keyed_rows(sheets, 'CRONOGRAMA')}) - {''}
        # Una ficha de ARMAR APU toma el nombre y la unidad de PRESUPUESTO; el de
        # una partida fuera de la venta, de su fila de CRONOGRAMA.
        code, name, uom = (column('APU', key) for key in ('code', 'name', 'uom'))
        outside = {text_of(row.get('apu')): row for row in keyed_rows(sheets, 'CRONOGRAMA')
                   if text_of(row.get('origin')) == OUT_OF_SALE and text_of(row.get('apu'))}
        for line in book.get('APU') or [] if outside else []:
            row = outside.get(text_of(line[code])) if len(line) > code else None
            if row:
                line[uom] = text_of(line[uom]) or text_of(row.get('uom'))
                if text_of(line[name]).startswith(text_of(row['item']) + ' · '):
                    line[name] = text_of(row.get('name'))
        # Con el mismo código manda la ficha, no el del catálogo (CR-233).
        marks = key_marks(sheets)
        first = marks.get(('APU', 'first:block'), 0)
        cards = set(values('APU', 'code')[first - 1:]) - {''} if first else set()
        for name, key in (('APU', 'code'), ('APU_DETALLE', 'apu')):
            codes, limit = values(name, key), marks.get((name, 'first:block'), 0) - 1
            start = header_rows(sheets).get(name, 0) + 1
            book[name] = [[] if start <= position < limit and codes[position] in cards else row
                          for position, row in enumerate(book.get(name) or [])]
        keep('APU', 'code', apus)
        keep('APU_DETALLE', 'apu', apus)
        keep('INSUMOS', 'code', set(values('APU_DETALLE', 'code')) - {''})
        if sheets.get('CRONOGRAMA'):
            rows = {row['_row']: row for row in keyed_rows(sheets, 'CRONOGRAMA')}
            marked = 'confirmed' in (columns.get('CRONOGRAMA') or {}).values()
            plan = [list(BOOK_PLAN + (BOOK_PLAN_DATA if marked else ()))]
            # Debajo de la tabla van la leyenda y la fila plantilla: no son filas
            # que alguien haya insertado sin código.
            template = key_marks(sheets).get(('CRONOGRAMA', 'template:row'))
            last = template - 10 if template else float('inf')
            for number in range(2, max(rows or [1]) + 1):
                row = rows.get(number)
                if not row or not text_of(row.get('item')):
                    # Con descripción y sin código, el envío lo dice (CR-186).
                    plan.append(['', text_of(row.get('name'))] if row and marked and number <= last else [])
                    continue
                title = text_of(row.get('title')) == '1'
                # De un título baja el marco que puso presupuestos; las fechas
                # que la hoja calcula con sus partidas las acumula la obra.
                dates = [row.get(key) for key in (
                    ('frame_start', 'frame_end') if title else ('start', 'end'))]
                plan.append([text_of(row['item']), text_of(row.get('name')),
                             '' if title else text_of(row.get('mode')),
                             text_of(row.get('partner')),
                             *[value if isinstance(value, (int, float)) and value > 0 else
                               self._construction_sheet_day(value) for value in dates],
                             '' if title else row.get('site_qty', ''), text_of(row.get('pred'))])
                if marked and not title:
                    outside = text_of(row.get('origin')) == OUT_OF_SALE
                    plan[-1] += [
                        'Sí' if self._construction_dates_confirmed(row) else '',
                        text_of(row.get('date_source')), text_of(row.get('uom')),
                        row.get('unit_cost', '') if outside else '',
                        text_of(row.get('apu')) if outside else '', 'Sí' if outside else '']
            book.pop('CRONOGRAMA')
            book['PLAN'] = plan
        return book

    @api.model
    def _construction_sheet_place(self, sheets, name, row):
        """Dónde corregir un error: la pestaña y la fila que ve la persona."""
        if name == 'PLAN':
            return 'CRONOGRAMA', row
        first = key_marks(sheets).get((name, 'first:block'))
        if first and row and row >= first:
            return ARMAR_SHEET, row - first + 3
        return name, row

    @api.model
    def _construction_sheet_loose_blocks(self, sheets):
        """Fichas de ARMAR APU que no son de ninguna partida."""
        marks = key_marks(sheets)
        used = {text_of(row.get('apu')) for name in ('PRESUPUESTO', 'CRONOGRAMA')
                for row in keyed_rows(sheets, name)}
        return [(text_of(row.get('name')), row['_row'] - marks[('APU', 'first:block')] + 3)
                for row in keyed_rows(sheets, 'APU')
                if row['_row'] >= marks.get(('APU', 'first:block'), 10 ** 9)
                and text_of(row.get('code')) and text_of(row['code']) not in used]

    @api.model
    def _construction_by_cards(self, sheets):
        """¿ARMAR APU va por fichas (plantilla 10, paquete 32)?"""
        return 'row' in (keys_by_sheet(sheets).get(ARMAR_SHEET) or {}).values()

    # ------------------------------------------------------------------
    # Rehacer con la plantilla vigente
    # ------------------------------------------------------------------
    @api.model
    def _construction_sheet_merge(self, old, new):
        """Las pestañas de ``new`` en el lugar de las de la plantilla anterior
        de ``old``; las que agregó la persona se quedan como estaban."""
        names = {sheet['name'] for sheet in new['sheets']} | set(RETIRED)
        extra = [sheet for sheet in old.get('sheets') or [] if sheet['name'] not in names]
        if not extra:
            return new
        result = dict(old, sheets=[], lists=dict(old.get('lists') or {}, **new['lists']))
        for collection, attribute in (('styles', 'styles'), ('formats', 'formats')):
            known = result[collection] = dict(old.get(collection) or {})
            ids = {}
            for key, value in new[collection].items():
                found = next((other for other, current in known.items() if current == value), None)
                if found is None:
                    found = str(max([int(other) for other in known] or [0]) + 1)
                    known[found] = value
                ids[str(key)] = int(found)
            for sheet in new['sheets']:
                sheet[attribute] = {ref: ids[str(value)]
                                    for ref, value in (sheet.get(attribute) or {}).items()}
        taken = {sheet['id'] for sheet in new['sheets']}
        for sheet in extra:
            if sheet['id'] in taken:
                sheet['id'] = '%s_extra' % sheet['id']
        visible = [sheet for sheet in new['sheets'] if sheet.get('isVisible', True)]
        hidden = [sheet for sheet in new['sheets'] if not sheet.get('isVisible', True)]
        result['sheets'] = visible + extra + hidden
        return result

    @api.model
    def _construction_catalog_merge(self, values, current):
        """El catálogo de hoy como APU base de las fichas de una hoja que se
        rehace (paquete 32, CR-233)."""
        known = {text_of(row.get('code')) for row in values['APU']}
        today = current.get('CATALOG') or {}
        rows = {name: [dict(zip(ROW_KEYS[name], row)) for row in current[name]] + list(
            today.get(name) or []) for name in ('APU', 'APU_DETALLE')}
        codes = set(today.get('codes') or ()) | {
            text_of(row['code']) for row in today.get('APU') or []}
        blocks = {text_of(row.get('code')) for row in values['APU'] if row.get('block')} | {
            text_of(row.get('apu')) or text_of(row.get('apu_pick')).split(' · ')[-1]
            for row in values['PRESUPUESTO']}
        # Lo que la hoja ya tiene de su biblioteca y ninguna partida usa se
        # queda en su sitio; el que comparte código con una ficha va aparte.
        shadowed = codes & known & blocks
        values['CATALOG'] = {
            'codes': [code for code in codes if code not in known],
            'APU': [row for row in rows['APU'] if text_of(row['code']) in shadowed],
            'APU_DETALLE': [row for row in rows['APU_DETALLE']
                            if text_of(row['apu']) in shadowed]}

    @api.model
    def _construction_sheet_upgrade(self, order, project, role, data, sheets, layout):
        """Datos de una hoja anterior rehecha con la plantilla vigente."""
        values, current = self._construction_sheet_today(order, project, role, sheets, layout)
        self._construction_catalog_merge(values, current)
        return self._construction_sheet_merge(
            data or {}, self._construction_budget_sheet_data(order, project, role, values))

    @api.model
    def _construction_sheet_today(self, order, project, role, sheets, layout):
        """Lo que dice la hoja, con la biblioteca de hoy, y lo que hay en Odoo:
        ``(filas de la hoja, filas de Odoo)``. Sin hoja (``sheets`` vacío), la
        primera es la que nacería de la cotización."""
        values = self._construction_sheet_read(sheets, layout)
        current = self.with_context(construction_with_library=True)._construction_budget_rows(
            order, project, sold=role == 'sale')
        if not sheets:
            for name in ('OBRA', 'DAYS_OFF', 'PRESUPUESTO', 'FRAMES', 'CONTRATAS'):
                values[name] = current.get(name) or values.get(name) or []
        if role == 'plan' and (layout or 0) >= LEVELS_LAYOUT:
            # Paquete 22, CR-167: una hoja a la que le faltan pestañas las toma
            # de la venta; las fechas y contratistas, del plan si lo hay.
            for name in ('OBRA', 'PRESUPUESTO'):
                values[name] = values[name] or current[name]
            if not sheets.get('CRONOGRAMA') and project:
                values['CRONOGRAMA'] = project._construction_schedule_from_plan(order)
        # La biblioteca de hoy, además de lo que la hoja ya tenía.
        for name, key in (('INSUMOS', 'code'), ('APU', 'code')):
            known = {text_of(row.get(key)) for row in values[name]}
            added = [dict(zip(ROW_KEYS[name], row)) for row in current[name]]
            added = [row for row in added if text_of(row.get(key)) not in known]
            values[name] += added
            if name == 'APU':
                codes = {text_of(row[key]) for row in added}
                values['APU_DETALLE'] += [
                    row for row in (dict(zip(ROW_KEYS['APU_DETALLE'], line))
                                    for line in current['APU_DETALLE'])
                    if text_of(row.get('apu')) in codes]
        return values, current

    # ------------------------------------------------------------------
    # La hoja de planificación, desde la de presupuesto
    # ------------------------------------------------------------------
    @api.model
    def _construction_sold_costs(self, order):
        """{ítem: costo unitario} con que se vendió cada partida con APU
        (paquete 32, CR-233): en la hoja de la obra la ficha puede cambiar."""
        return {line.construction_budget_item: text_of(line.construction_cost_apu)
                for line in order.order_line
                if line.construction_budget_item and line.construction_cost_apu
                and line.construction_execution_template_id}

    @api.model
    def _construction_sheet_copied_tabs(self, data):
        """Las pestañas de una copia de la hoja de presupuesto, con las
        columnas donde están hoy (la persona pudo moverlas)."""
        from . import budget_sheet as template
        book, tabs = SheetData(data), {}
        marks = {}
        keys = book.sheet(KEYS_SHEET)['cells']
        for row in range(2, book.last_row(KEYS_SHEET) + 1):
            name, key, cell = (str(keys.get('%s%s' % (letter, row), '')) for letter in 'ABC')
            match = re.search(r'!\$?([A-Z]+)\$?(\d+)\)', cell)
            if match:
                marks[(name, key.split(':')[-1] if key.startswith('x:') else key)] = match.groups()
        for prefix, name, columns in (
                ('P', 'PRESUPUESTO', PRESUPUESTO), ('A', ARMAR_SHEET, ARMAR),
                ('N', 'INSUMOS', template.INSUMOS), ('U', 'APU', template.APU),
                ('D', 'APU_DETALLE', template.APU_DETALLE),
                ('I', 'INSUMOS DEL PROYECTO', template.INSUMOS_OBRA)):
            sheet = book.sheet(name)
            tab = tabs[prefix] = Tab(name, sheet['id'], columns, int(
                next(marks[(name, column[0])][1] for column in columns
                     if (name, column[0]) in marks)), 10)
            tab.letters = {column[0]: marks[(name, column[0])][0] for column in columns
                           if (name, column[0]) in marks}
            row = marks.get((name, 'template:row')) or marks.get((name, 'template:bar'))
            tab.last = int(row[1]) - 10 if row else sheet['rowNumber'] - 50
            tab.copied = True
        return book, tabs

    @api.model
    def _construction_sheet_list_ranges(self, book):
        """Los rangos de LISTAS que usan CRONOGRAMA y CONTRATAS."""
        headers = book.headers('LISTAS')
        rows = book.sheet('LISTAS')['rowNumber']
        cells, letter = book.sheet('LISTAS')['cells'], col_letter(headers[HOLIDAY_HEADER])
        days = sum(1 for row in range(2, rows + 1) if text_of(cells.get('%s%s' % (letter, row))))

        def rng(header):
            letter = col_letter(headers[header])
            return 'LISTAS!$%s$2:$%s$%s' % (letter, letter, rows)
        ranges = {'partidas': rng(PARTIDA_PICK_LIST[-1][1])} \
            if PARTIDA_PICK_LIST[-1][1] in headers else {}
        # Paquete 30, CR-226: el nombre y el estado de cada partida.
        columns = dict(PARTIDA_PICK_LIST)
        for name, key in (('partida_names', 'client_description'), ('partida_states', 'state')):
            if ranges and columns[key] in headers:
                ranges[name] = rng(columns[key])
        return {**ranges, 'resources': rng(RESOURCE_LIST[0][1]), 'services': rng(SERVICE_HEADER),
                'holidays': self._construction_holiday_range(letter, days),
                'mask': 'LEFT(LISTAS!$%s$2,7)' % col_letter(
                    headers['Semana (1: no se trabaja)'])}

    def _construction_plan_from_sale(self, data, sheets):
        """Paquete 14, CR-110 y CR-113: la hoja de planificación de la obra es
        la copia de la de presupuesto (con las pestañas, columnas y fórmulas
        de la persona) más CRONOGRAMA, CONTROL, su CONTRATAS y su INICIO."""
        from . import budget_sheet as template
        values = self._construction_sheet_values(
            self._construction_sheet_read(sheets, SHEET_LAYOUT))
        values['site'] = self
        values['schedule'] = self._construction_schedule_from_plan(
            self.construction_sale_order_id)
        company = self.company_id or self.env.company
        book, tabs = self._construction_sheet_copied_tabs(data)
        if 'sold_unit' in tabs['P'].letters:
            costs = self._construction_sold_costs(self.construction_sale_order_id)
            for row in keyed_rows(sheets, 'PRESUPUESTO'):
                cost = costs.get(text_of(row.get('item')))
                if cost:
                    book.sheet('PRESUPUESTO')['cells'][
                        '%s%s' % (tabs['P'].letters['sold_unit'], row['_row'])] = cost
        # Una hoja de venta anterior a la plantilla 8 trae el nivel mal contado
        # (paquete 22, CR-168).
        sold, letter = book.sheet('PRESUPUESTO')['cells'], tabs['P'].letters['level']
        for ref in list(sold):
            match = re.fullmatch(letter + r'(\d+)', ref)
            if match and int(match[1]) >= tabs['P'].first:
                sold[ref] = tabs['P'].formula(template.LEVEL, int(match[1]))
        lists = self._construction_sheet_list_ranges(book)
        given = {text_of(row[0]): row[1] for row in values['OBRA']}
        start, end = (_sheet_date(given.get(label))
                      for label in ('Inicio de la obra', 'Fin de la obra'))
        builder = self.with_company(company)
        tabs['K'] = builder._construction_schedule_tab(
            start, end, tabs['P'].last - tabs['P'].first + 1,
            len(values['partidas']) + len(values['schedule']))
        tabs['C'] = Tab('CONTRATAS', 'sheet_contratas', CONTRATAS_PLAN, 1,
                        tabs['P'].last - tabs['P'].first + 1)
        builder._construction_outside_quantities(tabs, book.sheet(ARMAR_SHEET)['cells'],
                                                 book.sheet('APU')['cells'])
        for sheet in (builder._construction_schedule_sheet(tabs, values, lists),
                      builder._construction_schedule_control_sheet(tabs, company),
                      builder._construction_contracts_sheet(tabs, values, lists, 'plan'),
                      builder._construction_schedule_start_sheet(tabs)):
            self._construction_sheet_replace(book, sheet)
        # La hoja copiada trae la validación de la venta, y PRESUPUESTO es
        # aquí solo de consulta: lo que era amarillo va en gris.
        self._construction_sheet_replace(book, self._construction_errors_sheet())
        # Las listas de Odoo de hoy: la de contratistas distingue homónimos.
        references, lists_data = self._construction_references_sheet(self, company)
        self._construction_sheet_replace(book, references)
        data.setdefault('lists', {})['3'] = lists_data['3']
        for rule in book.sheet(ARMAR_SHEET).get('dataValidationRules') or []:
            if rule['id'] == 'ARMAR_title':
                # Una ficha también para lo que está fuera de la venta (CR-188).
                rule['criterion']['values'] = [tabs['K'].ref('picks')]
        for rule in book.sheet('PRESUPUESTO').get('conditionalFormats') or []:
            style = rule.get('rule', {}).get('style') or {}
            if style.get('fillColor') == YELLOW['fillColor']:
                style['fillColor'] = GREY['fillColor']
        # CR-170: los porcentajes del pie, de consulta y con su nota.
        obra = book.sheet('OBRA')
        grey = self._construction_style_ids(book, {CALC_STYLE})[CALC_STYLE]
        for ref, cell in list(obra['cells'].items()):
            if re.fullmatch(r'A\d+', ref) and cell in FOOTER_LABELS:
                obra['cells']['C' + ref[1:]] = FOOTER_NOTE
                obra.setdefault('styles', {})['B' + ref[1:]] = grey
        # Las claves de las pestañas nuevas, además de las copiadas.
        added = {prefix: tabs[prefix] for prefix in ('K', 'C', 'T')}
        rows = keys_sheet({}, marks=self._construction_layout_marks(added))['cells']
        target = book.sheet(KEYS_SHEET)
        target['cells'] = {
            ref: cell for ref, cell in target['cells'].items()
            if str(target['cells'].get('A%s' % re.sub(r'\D', '', ref), '')) != 'CONTRATAS'}
        last = book.last_row(KEYS_SHEET)
        for ref, cell in rows.items():
            letter, number = re.match(r'([A-Z]+)(\d+)', ref).groups()
            if number != '1':
                target['cells']['%s%s' % (letter, int(number) + last - 1)] = cell
        target['rowNumber'] = max(target.get('rowNumber', 0), book.last_row(KEYS_SHEET) + 10)
        order = {name: index for index, name in enumerate(PLAN_ORDER)}
        data['sheets'].sort(key=lambda sheet: order.get(sheet['name'], len(order)))
        for sheet in data['sheets']:
            if sheet['name'] in HIDDEN + ('PIE DE PRESUPUESTO',):
                sheet['isVisible'] = False
            else:
                sheet.pop('isVisible', None) if sheet['name'] in order else None
        return data

    @api.model
    def _construction_sheet_replace(self, book, sheet):
        """Pone la pestaña con los estilos de la plantilla, que aquí llegan por
        su número."""
        ids = self._construction_style_ids(book, set((sheet.get('styles') or {}).values()))
        own = {ref: ids[wanted] for ref, wanted in (sheet.get('styles') or {}).items()}
        book.replace(dict(sheet, styles={}))
        book.sheet(sheet['name'])['styles'] = own

    @api.model
    def _construction_style_ids(self, book, wanted_styles):
        """``{estilo de la plantilla: su número en la hoja}``."""
        styles = {int(key): value for key, value in self._construction_sheet_styles().items()}
        known = book.data.setdefault('styles', {})
        ids = {}
        for wanted in wanted_styles:
            found = next((key for key, value in known.items() if value == styles[wanted]), None)
            if found is None:
                found = str(max([int(key) for key in known] or [0]) + 1)
                known[found] = styles[wanted]
            ids[wanted] = int(found)
        return ids

    # ------------------------------------------------------------------
    # Comparar con Odoo
    # ------------------------------------------------------------------
    @api.model
    def _construction_sheet_compare(self, order, project, role, sheets, trace):
        """«Traer de Odoo» y «Traer la venta»: qué trae Odoo frente a la hoja.

        :param trace: ``{'pestaña|clave': {dato: valor}}``, lo que se trajo la
            vez anterior: lo que la persona cambió desde entonces queda sin
            marcar.
        :return: ``[{'name', 'last', 'table', 'items': [{'id', 'label',
            'kind', 'marked', 'rows', 'clear', 'record', 'info', 'differs'}]}]``.
            ``rows`` son las filas que se escriben (``{clave: valor}``);
            ``row``, dónde (``None``: después de la última).
        """
        sheet = self._construction_sheet_read(sheets, SHEET_LAYOUT)
        odoo = self._construction_sheet_values(self.with_context(
            construction_with_library=True)._construction_budget_rows(
                order, project, sold=role == 'sale'))
        mine = self._construction_sheet_values(sheet)
        plan = role == 'plan'
        tabs = []
        headers = {name: {key: header for key, header, _kind, _width in columns}
                   for name, columns in (('PRESUPUESTO', PRESUPUESTO), ('CRONOGRAMA', CRONOGRAMA))}

        def compare(name, records, current, match, known=(), always=False, extra=False,
                    table=None, info=None):
            items = []
            for key, record in records.items():
                before = current.get(key)
                item = {'id': key, 'label': key, 'record': record, 'differs': [], 'row': None,
                        'info': (info or {}).get(key, [])}
                if before is None:
                    item.update(kind='new', marked=True, rows=[record])
                else:
                    differs = [field for field, value in record.items()
                               if text_of(value) and not same_value(value, before.get(field))]
                    old = trace.get('%s|%s' % (name, key))
                    edited = any(text_of(before.get(field)) and (
                        not old or not same_value(old.get(field), before.get(field)))
                        for field in differs)
                    item.update(kind='change' if differs else 'same', differs=differs,
                                row=before['_row'] - 1,
                                marked=bool(differs) and (always or not edited),
                                rows=[{field: record[field] for field in differs}])
                    if differs:
                        item['label'] = '%s: %s' % (key, '; '.join(
                            '%s → %s' % (text_of(before.get(field)) or self.env._('(vacío)'),
                                         text_of(record[field])) for field in differs))
                items.append(item)
            if extra:
                items += [{'id': key, 'label': key, 'kind': 'extra', 'marked': always,
                           'record': {match: key}, 'info': [], 'differs': [], 'rows': [],
                           'row': row['_row'] - 1}
                          for key, row in current.items() if key not in records
                          and key not in known]
            tabs.append({'name': name, 'items': items, 'table': table or False,
                         'labels': headers.get(name, {}),
                         'last': max([row['_row'] for row in current.values()] or [2])})

        labels = {text_of(row[0]): {'label': row[0], 'value': row[1], '_row': number}
                  for number, row in enumerate(sheet['OBRA'], start=1)}
        compare('OBRA', {text_of(row[0]): {'label': row[0], 'value': row[1]}
                         for row in odoo['OBRA'] if text_of(row[1])}, labels, 'label', always=plan)
        data_keys = [key for key, _header, kind, _width in PRESUPUESTO if kind == 'data'
                     and key not in ('apu_pick', 'unit_cost', 'save_alias')]
        partidas, info = {}, {}
        costs = self._construction_sold_costs(order) if plan else {}
        for row in odoo['partidas']:
            item = text_of(row.get('item'))
            if not item:
                continue
            start, end = odoo['frames'].get(item) or ('', '')
            record = dict({key: text_of(row.get(key)) for key in data_keys},
                          start=text_of(start), end=text_of(end))
            if row.get('apu') and plan and item in costs:
                record['sold_unit'] = costs[item]
            if row.get('apu'):
                if not row.get('own_block'):
                    record['apu_pick'] = row['apu']
            elif text_of(row.get('uom')):
                record['unit_cost'] = text_of(row.get('cost_no_apu'))
            partidas[item] = {key: value for key, value in record.items()
                              if text_of(value) or key == 'item'}
            info[item] = [' '.join(filter(None, [text_of(row.get('qty_real')),
                                                 text_of(row.get('uom'))])), text_of(row.get('apu'))]
        current = {}
        for row in mine['partidas']:
            if text_of(row.get('item')):
                current.setdefault(text_of(row['item']), dict(
                    row, apu_pick=row.get('apu', ''), unit_cost=row.get('cost_no_apu', '')))
        compare('PRESUPUESTO', partidas, current, 'item', always=plan, extra=plan, info=info,
                table=[self.env._('Ítem'), self.env._('Partida'), self.env._('Metrado'),
                       self.env._('APU')])
        if plan:
            schedule = {item: dict(row) for item, row in sheet['CRONOGRAMA'].items()}
            sold = {item: {'item': item, 'name': text_of(row.get('name'))}
                    for item, row in partidas.items()}
            compare('CRONOGRAMA', sold, schedule, 'item', always=True, extra=True,
                    known={item for item, row in schedule.items()
                           if text_of(row.get('origin')) != 'Venta'})
            for item in tabs[-1]['items']:
                if item['kind'] == 'new' and text_of(partidas[item['id']].get('mode')):
                    item['rows'] = [dict(item['record'], mode=partidas[item['id']]['mode'])]
            # Paquete 24, CR-189: en qué se diferencia el plan, sin marcar.
            tabs[-1]['items'] += project._construction_plan_differences(order, schedule)
        tabs += self._construction_sheet_compare_apus(odoo, mine, sheets, trace, partidas)
        return tabs

    @api.model
    def _construction_sheet_compare_apus(self, odoo, mine, sheets, trace, partidas):
        """Los APU de las partidas, uno por código: un APU distinto reemplaza
        su ficha entera."""
        marks = key_marks(sheets)
        first = marks.get(('APU', 'first:block'), 0)
        places = {text_of(row['code']): row['_row'] - first + 3
                  for row in keyed_rows(sheets, 'APU')
                  if text_of(row.get('code')) and row['_row'] >= first}
        blue = sorted(places.values())
        cards = self._construction_by_cards(sheets)
        library = {entry['code']: entry for entry in odoo['library']}

        def signature(entry, insumos):
            """El APU en un texto comparable: lo que cambia su costo."""
            keys = [('crew', 'cuadrilla'), ('qty', 'cantidad'), ('pct', '%')]
            if cards:
                keys.insert(1, ('equip_crew', 'cuadrilla de equipos'))
            lines = [' · '.join([
                text_of((insumos.get(text_of(line.get('code'))) or {}).get('name'))
                or text_of(line.get('code')),
                *['%s %s' % (label, round(float(text_of(line.get(key))), 6))
                  for key, label in keys
                  if text_of(line.get(key)) not in ('', '0', '0.0')]]) for line in entry['lines']]
            result = []
            for key, crew, label in (('productivity', 'crew', 'rend.'), (
                    'equipment_productivity', 'equip_crew', 'rend. de equipos')):
                output = text_of(entry.get(key))
                # Un rendimiento que ninguna cuadrilla usa no llega a la receta.
                if output and (cards or key == 'productivity') and any(
                        text_of(line.get(crew)) for line in entry['lines']):
                    result.append('%s %s' % (label, round(float(output), 4)))
            return '; '.join(result + sorted(lines))

        def rows_of(entry):
            title = ' · '.join(filter(None, [entry['item'], entry['partida']])) or entry['name']
            result = [{
                'title': title, 'code': entry['code'],
                'apu_name': entry['name'] if text_of(entry.get('name')) != entry['partida'] else '',
                'crew': text_of(entry.get('productivity')), 'qty': text_of(entry.get('hours')),
                'stage': text_of(entry.get('stage'))}]
            for line in entry['lines']:
                code = text_of(line.get('code'))
                insumo = odoo['insumos'].get(code) or {}
                row = {key: text_of(line.get(key))
                       for key in ('crew', 'qty', 'pct', 'stage', 'client_supply')}
                row['pick'] = self._construction_insumo_label(code, insumo, line.get('pick'))
                price = text_of(line.get('price'))
                if price and not same_value(price, insumo.get('price')):
                    row['price'] = price
                result.append(row)
            return result
        items = []
        own = {entry['code']: entry for entry in mine['blocks']}
        for entry in odoo['blocks']:
            code, text = entry['code'], signature(entry, odoo['insumos'])
            item = {'id': code, 'label': '%s · %s' % (code, entry['name']), 'info': [],
                    'record': {'apu': code, 'text': text}, 'differs': [], 'row': None,
                    'rows': rows_of(entry)}
            if cards:
                item['card'] = self._construction_card(entry, odoo['insumos'], library)
            before = own.get(code)
            if not before:
                item.update(kind='new', marked=True)
            else:
                mine_text = signature(before, mine['insumos'])
                old = trace.get('%s|%s' % (ARMAR_SHEET, code))
                item.update(kind='same' if mine_text == text else 'change',
                            marked=mine_text != text and bool(old) and old.get('text') == mine_text)
                if mine_text != text:
                    item['label'] += ': «%s» → «%s»' % (mine_text, text)
                    item['differs'] = ['text']
                if code in places and cards:
                    item['row'] = places[code] - 1
                elif code in places:
                    start = places[code]
                    following = next((row for row in blue if row > start), None)
                    item['clear'] = [start - 1, (following - 2) if following
                                     else start + len(before['lines']) - 1]
            items.append(item)
        bottom = marks.get((ARMAR_SHEET, 'template:blue'), 10 ** 9)
        written = [row['_row'] for row in keyed_rows(sheets, ARMAR_SHEET)
                   if row['_row'] < bottom and (text_of(row.get('pick')) or
                                                text_of(row.get('title')))]
        insumos = []
        needed = {text_of(line.get('code')) for entry in odoo['blocks']
                  for line in entry['lines']}
        for code, insumo in odoo['insumos'].items():
            before = mine['insumos'].get(code)
            if not before:
                # La hoja lo necesita para el APU que llega.
                if code in needed:
                    record = {key: text_of(insumo.get(key)) for key in (
                        'kind', 'name', 'uom', 'currency', 'date', 'source', 'worker_category')}
                    record.update(code=code, current=text_of(insumo.get('price')))
                    insumos.append({
                        'id': code, 'kind': 'new', 'marked': True, 'differs': [], 'info': [],
                        'label': text_of(insumo.get('name')) or code, 'record': record,
                        'row': None, 'rows': [record]})
                continue
            price = insumo.get('price')
            if not text_of(price) or same_value(price, before.get('current')):
                continue
            insumos.append({
                'id': code, 'kind': 'change', 'marked': True, 'differs': ['current'], 'info': [],
                'label': '%s: %s → %s' % (text_of(insumo.get('name')) or code,
                                          text_of(before.get('current')), text_of(price)),
                'record': {'code': code, 'current': text_of(price)}, 'row': before['_row'] - 1,
                'rows': [{'current': text_of(price)}]})
        return [{'name': 'INSUMOS', 'items': insumos, 'table': False,
                 'last': max([row['_row'] for row in mine['insumos'].values()] or [1])},
                {'name': ARMAR_SHEET, 'items': items, 'table': False,
                 'last': max(written or [1]) + 1}]
