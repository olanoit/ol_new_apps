# -*- coding: utf-8 -*-
"""Paquete 24 de CREVAL, CR-190: la hoja de trabajo se descarga para llenarla en
Excel y se vuelve a cargar. El archivo lleva en una hoja oculta de qué hoja salió
y qué decía; al cargarlo se compara lo escrito en el archivo, lo que se descargó
y lo que la hoja tiene hoy. Nada se escribe hasta que la persona confirma, y la
hoja sigue siendo el único camino al plan."""
import base64
import binascii
import json
import re
import zipfile
from io import BytesIO

from odoo import api, fields, models
from odoo.exceptions import UserError

from odoo.addons.al_construction_planner.models.common import (
    budget_code_levels, budget_item_texts, norm,
)

from .budget_sheet import (
    CRONOGRAMA, FROM_PLANNER, FROM_SCHEDULE, FULL, GREY, LABOR, LEVEL1, LEVEL2, LEVEL3, OUT_OF_SALE, OUTSIDE, OWN,
    PRESUPUESTO, YELLOW, _sheet_date, text_of,
)
from .excel_cells import (
    CellError, is_blank, item_key, next_item, parent_item, read_date, read_flag, read_item,
    read_number,
)
from .project_project import EXCEL_LAYOUT
from .sheet_keys import keys_by_sheet
from .sheet_work import keyed_rows

ORIGIN_SHEET, LISTS_SHEET = '_ODOO', '_LISTAS'
MAX_ROWS, MAX_BYTES, MAX_UNPACKED = 600, 5 * 1024 * 1024, 100 * 1024 * 1024
LAST_LEVEL = 6
SPARE_ROWS = 60
FLAGS, ITEMS = {'confirmed'}, {'item', 'pred'}
DATES = {'fixed', 'start', 'end'}
NUMBERS = {'level', 'days', 'sold_qty', 'site_qty', 'unit_cost', 'qty_real', 'price_unit', 'partial',
           'qty_slack_pct', 'qty_slack', 'cost_slack_pct', 'cost_slack', 'margin_pct', 'margin'}
# Lo que la partida deja de llevar cuando se divide (CR-186).
DATES_OF_ROW = ('fixed', 'days', 'pred')
MOVED = ('partner', 'fixed', 'days', 'pred', 'confirmed', 'date_source')
OFFER_KEYS = ('level', 'item', 'name', 'uom', 'qty_real', 'mode', 'apu_pick', 'unit_cost',
              'price_unit', 'partial', 'start', 'end', 'state', 'qty_slack_pct', 'qty_slack',
              'cost_slack_pct', 'cost_slack', 'margin_pct', 'margin', 'client_description')
# El orden de las columnas del Excel no cambia con el de la pestaña (CR-221).
PLAN_KEYS = ('item', 'level', 'name', 'mode', 'partner', 'fixed', 'days', 'pred', 'start', 'end',
             'confirmed', 'state', 'origin', 'uom', 'sold_qty', 'site_qty', 'unit_cost')
ROLES = {
    'plan': ('CRONOGRAMA', [next(column for column in CRONOGRAMA if column[0] == key)
                            for key in PLAN_KEYS]),
    'sale': ('PRESUPUESTO', [next(column for column in PRESUPUESTO if column[0] == key)
                             for key in OFFER_KEYS]),
}


def all_keys(sheets):
    """Las claves con las que el envío no lee («x:estado»), también legibles:
    aquí hacen falta para saber qué es título y qué APU tiene la fila."""
    return dict(sheets, _CLAVES=[
        [row[0], row[1][2:], *row[2:]] if len(row) > 2 and str(row[1]).startswith('x:') else row
        for row in sheets.get('_CLAVES') or []])


def show(key, value):
    """El dato como se lee en la vista previa."""
    if value in ('', None, False):
        return 'vacío'
    if key in FLAGS:
        return 'Sí'
    if key in DATES:
        return _sheet_date(value).strftime('%d/%m/%Y')
    if key == 'days':
        return '%d' % float(value)
    return '{:,.2f}'.format(float(value)) if key in NUMBERS else str(value)


def content(key, value):
    """El dato como se escribe en la celda de la hoja."""
    if value in ('', None, False):
        return ''
    if key in FLAGS:
        return 'TRUE'
    return '%.10g' % value if isinstance(value, float) else str(value)


def same(key, one, other):
    if key in NUMBERS and one not in ('', None) and other not in ('', None):
        return abs(one - other) < 0.000001
    if key in ITEMS and one and other:
        return item_key(one) == item_key(other)
    return norm(str(one or '')) == norm(str(other or ''))


class DocumentsDocument(models.Model):
    _inherit = 'documents.document'

    # ------------------------------------------------------------------
    # Lo común a la descarga y a la carga
    # ------------------------------------------------------------------
    def _construction_excel_role(self):
        self.ensure_one()
        role = self.construction_budget_role
        if role not in ROLES or (self.construction_sheet_layout or 0) < EXCEL_LAYOUT:
            raise UserError(self.env._('Actualice antes la hoja a la plantilla vigente.'))
        return role

    def _construction_excel_label(self):
        """La obra o la cotización de la hoja, para el archivo y los avisos."""
        order = self._construction_order()
        return ' · '.join(filter(None, [order.name, (
            self.construction_project_id or order.project_id).name]))

    def _construction_excel_rows(self, sheets, role):
        """Las filas de hoy con código: ``[{clave: valor, '_row': fila}]``, los
        valores ya como los compara la carga."""
        name, columns = ROLES[role]
        keys = [column[0] for column in columns]
        rows = []
        for row in keyed_rows(all_keys(sheets), name):
            item = text_of(row.get('item'))
            if not item:
                continue
            clean = {'_row': row['_row'], 'mother': text_of(row.get('mother')),
                     'kids': text_of(row.get('kids')) == '1', 'apu': text_of(row.get('apu')),
                     'date_source': text_of(row.get('date_source')),
                     'title': text_of(row.get('title')) == '1' if role == 'plan'
                     else text_of(row.get('state')) == 'Título'}
            for key in keys:
                clean[key] = self._construction_excel_value(key, row.get(key))
            clean['item'] = item
            rows.append(clean)
        return rows

    def _construction_excel_value(self, key, value):
        """Un valor calculado de la hoja: número, fecha ISO, 'TRUE' o texto."""
        text = text_of(value)
        try:
            if key in FLAGS:
                return 'TRUE' if norm(text) in ('true', 'verdadero') else ''
            if key in DATES:
                day = _sheet_date(value) if text not in ('', '0') else None
                return day.isoformat() if day else ''
            if key in NUMBERS:
                return round(float(text), 6) if text else ''
        except (ValueError, OverflowError):
            return ''
        return text

    def _construction_excel_editable(self, role, row):
        """Las claves que se escriben en una fila que ya está en la hoja."""
        if role == 'sale':
            if row['title']:
                return {'name'}
            locked = {'level', 'item', 'price_unit', 'partial', 'state'} | (
                {'unit_cost'} if row['apu'] else set())
            return set(OFFER_KEYS) - locked
        if row['title']:
            return set()
        keys = {'mode', 'site_qty'}
        if not row['kids']:
            keys |= {'partner', 'fixed', 'days', 'pred', 'confirmed'}
        if row['date_source'] == FROM_SCHEDULE:
            keys -= set(DATES_OF_ROW)
        if row['origin'] != 'Venta':
            keys.add('name')
        if row['origin'] == OUT_OF_SALE and not row['mother']:
            keys |= {'uom', 'unit_cost'}
        return keys

    def _construction_excel_reason(self, role, row, key):
        """Por qué no se escribe ``key`` en la fila."""
        _ = self.env._
        if role == 'sale':
            if row['title']:
                return _('Es un título: solo se cambia su nombre.')
            return _('Sale de su APU.') if key == 'unit_cost' else _('La calcula la hoja.')
        if key == 'sold_qty':
            return _('Viene de la venta. Use «Metrado de obra».')
        if key in ('start', 'end'):
            return _('La calcula la hoja. Use «Inicio fijo» y «Días».')
        if key in ('name', 'uom', 'unit_cost') and row['origin'] == 'Venta':
            return _('Viene de la venta.')
        if row['title']:
            return _('Es un título: lo dicen sus partidas.')
        if key in ('uom', 'unit_cost') and row['mother']:
            return _('Sale de su partida.')
        if row['kids'] and key in ('partner', 'fixed', 'days', 'pred', 'confirmed'):
            return _('Lo dicen sus subpartidas.')
        if key in DATES_OF_ROW:
            return _('Las fechas de esta partida se cambian en Planificación › Cronograma.')
        return _('La calcula la hoja.')

    def _construction_excel_lists(self, role, sheets):
        """{clave: [valores]} de las listas del archivo."""
        order = self._construction_order()
        project = self.construction_project_id or order.project_id
        company = project.company_id or order.company_id or self.env.company
        Project = self.env['project.project']
        lists = {'mode': [OWN, LABOR, FULL], 'uom': Project._construction_uom_names()}
        if role == 'sale':
            lists['apu_pick'] = [text_of(row.get('pick')) for row in keyed_rows(sheets, 'APU')
                                 if text_of(row.get('code'))]
        else:
            partners = self.env['res.partner'].search([
                ('supplier_rank', '>', 0), ('company_id', 'in', (company.id, False))],
                order='name, id')
            lists['partner'] = partners.mapped('construction_sheet_name')
            lists['confirmed'] = ['Sí']
        if self.env['construction.partida']._construction_catalog_active():
            Catalog = Project
            if self._construction_budgeter_only() and not self.env.su:
                # sudo: el presupuestador elige del catálogo, que lee en su hoja,
                # sin administrarlo (como «Traer de Odoo»).
                Catalog = Project.sudo()
            lists['catalog'] = Catalog._construction_partida_pick_rows(
                Catalog._construction_partida_rows(
                    company, order.partner_id or project.partner_id))
        return lists

    # ------------------------------------------------------------------
    # Descargar
    # ------------------------------------------------------------------
    def construction_excel_download(self, sheets):
        """«Descargar para trabajar en Excel».

        :param sheets: ``{pestaña: filas}`` con los valores calculados.
        :return: ``{'name': archivo, 'data': base64}``
        """
        self.check_access('read')
        role = self._construction_excel_role()
        rows = self._construction_excel_rows(sheets, role)
        # sudo: solo se guarda hasta qué cambio de la hoja llega la descarga.
        last_sudo = self.env['spreadsheet.revision'].sudo().with_context(active_test=False).search(
            [('res_model', '=', self._name), ('res_id', '=', self.id)], order='id desc', limit=1)
        origin = {'document': self.id, 'role': role, 'label': self._construction_excel_label(),
                  'date': fields.Datetime.to_string(fields.Datetime.now()),
                  'user': self.env.user.name, 'revision': last_sudo.id or 0}
        data = self._construction_excel_file(
            role, rows, self._construction_excel_lists(role, sheets), origin)
        order = self._construction_order()
        name = re.sub(r'[^\w.-]+', '-', order.name or 'hoja')
        return {'name': '%s_%s.xlsx' % (
            name, 'Planificacion' if role == 'plan' else 'Presupuesto'),
            'data': base64.b64encode(data).decode()}

    def _construction_excel_file(self, role, rows, lists, origin):
        import xlsxwriter
        name, columns = ROLES[role]
        output = BytesIO()
        book = xlsxwriter.Workbook(output, {'in_memory': True, 'strings_to_formulas': False,
                                            'strings_to_urls': False})
        sheet = book.add_worksheet(name)
        listed = book.add_worksheet(LISTS_SHEET)
        hidden = book.add_worksheet(ORIGIN_SHEET)
        formats = {}

        def style(key, **values):
            if key in DATES:
                values['num_format'] = 'dd/mm/yyyy'
            elif key in ITEMS:
                values['num_format'] = '@'
            elif key in NUMBERS and key not in ('days', 'level'):
                values['num_format'] = '#,##0.00'
            mark = tuple(sorted(values.items()))
            if mark not in formats:
                formats[mark] = book.add_format(dict(values, border=1, border_color='#D9D9D9'))
            return formats[mark]

        def paint(colors):
            return {**({'bg_color': colors['fillColor']} if 'fillColor' in colors else {}),
                    **({'font_color': colors['textColor']} if 'textColor' in colors else {}),
                    **({'bold': True} if colors.get('bold') else {})}

        def write(row, col, key, value, cell):
            if value in ('', None):
                sheet.write_blank(row, col, None, cell)
            elif key in FLAGS:
                sheet.write_string(row, col, 'Sí', cell)
            elif key in DATES:
                sheet.write_datetime(row, col, fields.Date.to_date(value), cell)
            elif isinstance(value, (int, float)):
                sheet.write_number(row, col, value, cell)
            else:
                sheet.write_string(row, col, str(value), cell)

        keys = [column[0] for column in columns]
        for col, (_key, header, _kind, width) in enumerate(columns):
            sheet.set_column(col, col, max(width, 70) / 7)
            sheet.write_string(0, col, header, book.add_format({
                'bold': True, 'bg_color': '#D9D9D9', 'border': 1, 'text_wrap': True}))
        # Una fila para agregar lo que quien la llena no sabe codificar.
        new_keys = {'item', 'level', 'name', 'mode', 'partner', 'fixed', 'days', 'pred',
                    'confirmed', 'site_qty', 'uom', 'unit_cost'} if role == 'plan' else \
            set(OFFER_KEYS) - {'price_unit', 'partial', 'state'}
        line = 1

        def blank():
            nonlocal line
            for col, key in enumerate(keys):
                write(line, col, key, '', style(
                    key, locked=key not in new_keys,
                    **paint(YELLOW if key in new_keys else GREY)))
            line += 1
        for index, row in enumerate(rows):
            level = len(budget_code_levels(row['item']))
            editable = self._construction_excel_editable(role, row)
            title = paint({1: LEVEL1, 2: LEVEL2}.get(level, LEVEL3)) if row['title'] else None
            for col, key in enumerate(keys):
                if title:
                    look = dict(title, locked=key not in editable)
                elif key in editable:
                    look = dict(paint(YELLOW), locked=False)
                elif role == 'plan' and row['origin'] == OUT_OF_SALE and key == 'origin':
                    look = dict(paint(OUTSIDE), locked=True)
                else:
                    look = dict(paint(GREY), locked=True)
                if key == 'name' and level > 1:
                    look['indent'] = level - 1
                write(line, col, key, row[key], style(key, **look))
            line += 1
            after = rows[index + 1] if index + 1 < len(rows) else None
            if after and after['title'] and not row['title']:
                blank()
        for _index in range(SPARE_ROWS):
            blank()
        # Las listas, en su hoja: un nombre largo no cabe en la regla.
        choices = dict(lists)
        catalog = choices.pop('catalog', None)
        if catalog:
            choices['name'] = [row[-1] for row in catalog]
        for col, (key, values) in enumerate(choices.items()):
            if not values or key not in keys:
                continue
            for row, value in enumerate(values):
                listed.write_string(row, col, value)
            letter = xlsxwriter.utility.xl_col_to_name(col)
            at = keys.index(key)
            sheet.data_validation(1, at, line - 1, at, {
                'validate': 'list', 'source': '=%s!$%s$1:$%s$%s' % (
                    LISTS_SHEET, letter, letter, len(values)),
                'show_error': key in ('mode', 'confirmed'),
                'error_title': 'Fuera de la lista', 'error_message': 'Elija un valor de la lista.'})
        for number, (key, value) in enumerate(origin.items()):
            hidden.write_string(number, 0, key)
            hidden.write_string(number, 1, str(value))
        for number, row in enumerate(rows, start=len(origin) + 1):
            hidden.write_string(number, 0, row['item'])
            hidden.write_string(number, 1, json.dumps(
                {key: row[key] for key in keys if row[key] != ''}, ensure_ascii=False))
        listed.hide()
        hidden.hide()
        sheet.freeze_panes(1, keys.index('name') + 1)
        sheet.protect('', {'insert_rows': True, 'delete_rows': False, 'format_columns': True,
                           'format_rows': True, 'select_locked_cells': True})
        book.close()
        return output.getvalue()

    # ------------------------------------------------------------------
    # Leer el archivo
    # ------------------------------------------------------------------
    def _construction_excel_open(self, filename, data):
        """(origen, {ítem: valores descargados}, filas, encabezados)."""
        import openpyxl
        _ = self.env._
        if not (filename or '').lower().endswith('.xlsx'):
            raise UserError(_('Elija un archivo .xlsx: el que descargó de la hoja.'))
        try:
            raw = base64.b64decode(data or '', validate=True)
        except (binascii.Error, ValueError):
            raise UserError(_('El archivo no se pudo leer.')) from None
        if len(raw) > MAX_BYTES:
            raise UserError(_('El archivo pesa más de 5 MB.'))
        try:
            with zipfile.ZipFile(BytesIO(raw)) as archive:
                parts = archive.infolist()
            if any(part.filename.lower().endswith('vbaproject.bin') for part in parts):
                raise UserError(_('El archivo tiene macros: guárdelo como .xlsx sin macros.'))
            if sum(part.file_size for part in parts) > MAX_UNPACKED:
                raise UserError(_('El archivo es demasiado grande.'))
            book = openpyxl.load_workbook(BytesIO(raw), data_only=True)
        except UserError:
            raise
        except Exception:  # noqa: BLE001 - openpyxl falla de muchas formas con un archivo dañado
            raise UserError(_('El archivo no se pudo leer: guárdelo otra vez en Excel.')) from None
        role = self.construction_budget_role
        label = self._construction_excel_label()
        if ORIGIN_SHEET not in book.sheetnames:
            raise UserError(_(
                'Este archivo no salió de esta hoja: use «Descargar para trabajar en Excel» y '
                'llene ese archivo.'))
        origin, base = {}, {}
        for row in book[ORIGIN_SHEET].iter_rows(max_col=2, values_only=True):
            key, value = (text_of(cell) for cell in (*row, None, None)[:2])
            if key[:1].isdigit():
                try:
                    base[key] = json.loads(value)
                except ValueError:
                    raise UserError(_('El archivo perdió los datos de su descarga: descárguelo '
                                      'otra vez.')) from None
            elif key:
                origin[key] = value
        kinds = {'plan': _('planificación de obra'), 'sale': _('presupuesto')}
        if origin.get('document') != str(self.id) or origin.get('role') != role:
            raise UserError(_(
                'El archivo es de %(other)s (hoja de %(kind)s) y esta hoja es de %(label)s (hoja '
                'de %(mine)s). No se cargó nada.', other=origin.get('label') or '-',
                kind=kinds.get(origin.get('role'), '-'), label=label, mine=kinds[role]))
        name = ROLES[role][0]
        if name not in book.sheetnames:
            raise UserError(_('El archivo no tiene la pestaña %s.', name))
        headers = {norm(header): key for key, header, _kind, _width in ROLES[role][1]}
        columns, rows, number = {}, [], 0
        for number, cells in enumerate(book[name].iter_rows(values_only=True), start=1):
            if not columns:
                found = {}
                for index, value in enumerate(cells):
                    key = headers.get(norm(text_of(value)))
                    if key and key not in found.values():
                        found[index] = key
                if {'item', 'name'} <= set(found.values()):
                    columns = found
                elif number >= 10:
                    break
                continue
            values = {key: cells[index] for index, key in columns.items()
                      if index < len(cells) and not is_blank(cells[index])}
            if values:
                rows.append(dict(values, _row=number))
                if len(rows) > MAX_ROWS:
                    raise UserError(_('El archivo tiene más de %s filas.', MAX_ROWS))
        if not columns:
            raise UserError(_('La pestaña %s no tiene los encabezados «Ítem» y de descripción.',
                              name))
        # Una fórmula que nadie calculó llega vacía.
        formulas = {}
        plain = openpyxl.load_workbook(BytesIO(raw))[name]
        for row in rows:
            for index, key in columns.items():
                cell = plain.cell(row['_row'], index + 1).value
                if key not in row and isinstance(cell, str) and cell.startswith('='):
                    formulas[(row['_row'], key)] = cell
        return origin, base, rows, set(columns.values()), formulas

    # ------------------------------------------------------------------
    # Vista previa
    # ------------------------------------------------------------------
    def construction_excel_preview(self, filename, data, sheets):
        """Qué cambiaría el archivo en la hoja de hoy. No escribe nada.

        :param sheets: ``{pestaña: filas}`` con los valores calculados.
        :return: ``{'info': [...], 'counts': {...}, 'notes': [...], 'lines':
            [{'id', 'item', 'assigned', 'name', 'what', 'note', 'result', 'kind',
            'marked', 'row', 'record', 'mother'}]}``. ``kind`` es ``new``,
            ``outside``, ``change``, ``conflict`` o ``rejected``.
        """
        self.check_access('write')
        role = self._construction_excel_role()
        order = self._construction_order()
        if role == 'sale' and order._construction_offer_locked():
            raise UserError(self.env._(
                'La cotización ya está confirmada: los cambios de precio o metrado van por cambio '
                'de obra.'))
        origin, base, rows, columns, formulas = self._construction_excel_open(filename, data)
        reader = ExcelComparison(self, role, sheets, origin, base, columns, formulas)
        reader.run(rows)
        when = fields.Datetime.context_timestamp(
            self, fields.Datetime.to_datetime(origin.get('date')) or fields.Datetime.now())
        kind = self.env._('Planificación de obra') if role == 'plan' else self.env._('Presupuesto')
        return {
            'info': {'file': filename, 'sheet': '%s · %s' % (kind, ROLES[role][0]),
                     'date': when.strftime('%d/%m/%Y %H:%M'), 'changes': reader.changes_text()},
            'counts': reader.counts(), 'notes': reader.notes, 'lines': reader.lines}

    def _construction_excel_author(self, since, sheet_name, sheets, key, value):
        """Quién escribió ``value`` en la columna ``key`` desde la descarga."""
        col = next((index for index, text in (
            keys_by_sheet(all_keys(sheets)).get(sheet_name) or {}).items() if text == key), None)
        # sudo: del historial de la hoja, que la persona ya edita, solo se lee
        # quién hizo el cambio.
        revisions_sudo = self.env['spreadsheet.revision'].sudo().with_context(
            active_test=False).search([
                ('res_model', '=', self._name), ('res_id', '=', self.id), ('id', '>', since)],
                order='id desc')
        touched = ''
        for revision in revisions_sudo:
            for command in json.loads(revision.commands or '{}').get('commands') or []:
                if command.get('type') != 'UPDATE_CELL' or command.get('col') != col:
                    continue
                touched = touched or revision.author_id.name
                if same(key, self._construction_excel_value(key, command.get('content')), value):
                    return revision.author_id.name
        return touched or revisions_sudo[:1].author_id.name or ''


class ExcelComparison:
    """El archivo, lo que se descargó y la hoja de hoy, fila por fila."""

    def __init__(self, document, role, sheets, origin, base, columns, formulas):
        self.document, self.env, self.role, self.sheets = document, document.env, role, sheets
        self.name, self.specs = ROLES[role]
        self.headers = {key: header for key, header, _kind, _width in self.specs}
        self.keys = [key for key, _header, _kind, _width in self.specs if key in columns]
        self.origin, self.formulas = origin, formulas
        self.current = document._construction_excel_rows(sheets, role)
        self.by_key = {item_key(row['item']): row for row in self.current}
        self.base = {item_key(item): values for item, values in base.items()}
        self.lists = document._construction_excel_lists(role, sheets)
        self.catalog = {norm(row[-1]): row for row in self.lists.get('catalog') or []}
        self.apus = {text_of(row.get('code')) for row in keyed_rows(sheets, 'APU')}
        order = document._construction_order()
        self.company = (document.construction_project_id or order.project_id).company_id \
            or order.company_id or self.env.company
        self.wizard = self.env['construction.budget.book.wizard'].new(
            {'sale_order_id': order.id})
        self.lines, self.notes, self.touched, self.new = [], [], set(), {}
        self.partners = {}

    # Lectura de celdas -------------------------------------------------
    def read(self, key, value):
        """El valor de la celda del archivo, como los de la hoja."""
        if is_blank(value):
            return ''
        if key in FLAGS:
            return 'TRUE' if read_flag(value) else ''
        if key in DATES:
            return read_date(value).isoformat()
        if key == 'item' or key == 'pred':
            return self.read_code(value)
        if key in NUMBERS:
            number = read_number(value)
            if key in ('days', 'level') and (number != int(number) or number < 1):
                raise CellError(self.env._('Escriba un número entero mayor que 0.'))
            if key in ('site_qty', 'qty_real', 'unit_cost') and number < 0:
                raise CellError(self.env._('No puede ser negativo.'))
            return number
        return ' '.join(str(value).replace('\xa0', ' ').split())

    def read_code(self, value):
        """El ítem, escrito como los de la hoja (paquete 22, CR-168): si ella
        escribe «2.10» y no «02.10», el nuevo tampoco lleva el cero; y el 1.1 que
        Excel guarda como número es el 1.1 de la hoja, si no hay 1.10."""
        item = read_item(value)
        if item_key(item) in self.by_key or not self.current or any(
                row['item'].startswith('0') for row in self.current):
            return item
        if isinstance(value, (int, float)):
            short = budget_item_texts([(value, '')])[0][0]
            return short if item_key(short) in self.by_key else item.lstrip('0') or item
        return ''.join(str(value).replace('\xa0', ' ').split()).strip('.')

    def check(self, key, value):
        """El valor de una lista, como está en la lista."""
        if not value:
            return value
        if key in ('mode', 'apu_pick'):
            found = next((option for option in self.lists[key] if norm(option) == norm(value)), None)
            if not found and key == 'apu_pick':
                found = next((option for option in self.lists[key]
                              if norm(option.rpartition(' · ')[2]) == norm(value)), None)
            if not found:
                raise CellError(self.env._('No está en la lista.'))
            return found
        if key == 'uom':
            found = next((name for name in self.lists['uom'] if norm(name) == norm(value)), None) \
                or self.wizard._uom(value).name
            if not found:
                raise CellError(self.env._('No es una unidad de Odoo.'))
            return found
        if key == 'partner':
            if value not in self.partners:
                self.partners[value] = self.env['res.partner']._construction_from_sheet(
                    value, self.company)
            found = self.partners[value]
            if len(found) != 1:
                raise CellError(
                    self.env._('Hay varios proveedores con ese nombre: elíjalo con su RUC.')
                    if found else self.env._('No está entre los proveedores.'))
            return found.construction_sheet_name
        if key == 'pred':
            found = self.by_key.get(item_key(value)) or self.new.get(item_key(value))
            if not found:
                raise CellError(self.env._('Ninguna fila tiene ese ítem.'))
            return found['item']
        return value

    # Líneas ------------------------------------------------------------
    def add(self, kind, item, name, what, result, **values):
        self.lines.append(dict({
            'id': '%s|%s|%s' % (len(self.lines), kind, item), 'kind': kind, 'item': item,
            'name': name, 'what': what, 'result': result, 'note': '', 'assigned': False,
            'marked': kind not in ('rejected', 'conflict'), 'row': None, 'record': {},
            'mother': None}, **values))

    def reject(self, item, name, what, note):
        self.add('rejected', item, name, what, self.env._('No se aplica'), note=note)

    def run(self, rows):
        seen, fresh = {}, []
        # Primero los códigos escritos: el que se asigna no repite ninguno.
        for row in rows:
            row['_name'] = self.read('name', row.get('name'))
            row['_item'] = ''
            if 'item' not in row:
                continue
            try:
                row['_item'] = self.read('item', row['item'])
            except CellError as error:
                row['_wrong'] = True
                self.reject(text_of(row['item']), row['_name'], self.env._('Ítem'), str(error))
                continue
            key = item_key(row['_item'])
            if key in seen:
                row['_wrong'] = True
                self.reject(row['_item'], row['_name'], self.env._('Fila %s', row['_row']),
                            self.env._('El ítem está repetido en el archivo.'))
                continue
            seen[key] = row
            if key in self.by_key:
                row['_item'] = self.by_key[key]['item']
        rows = [row for row in rows if not row.get('_wrong')]
        taken = [row['item'] for row in self.current] + [
            row['_item'] for row in rows if row['_item']]
        stack = []
        for row in rows:
            if not row['_item']:
                item = self.assign(row, stack, taken)
                if not item:
                    continue
                row['_item'], row['_assigned'] = item, item_key(item) not in self.by_key
                taken.append(item)
                seen[item_key(item)] = row
            stack.append(row['_item'])
            if item_key(row['_item']) not in self.by_key:
                fresh.append(row)
        self.place(fresh)
        for row in rows:
            key = item_key(row['_item']) if row['_item'] else None
            if key in self.new:
                self.compare_new(row, self.new[key])
            elif key in self.by_key:
                self.compare_row(row, self.by_key[key])
        kept = [row['item'] for row in self.current
                if not row['title'] and item_key(row['item']) not in seen]
        if kept:
            self.notes.append(self.env._(
                '%(count)s filas de la hoja no están en el archivo y se conservan: %(items)s.',
                count=len(kept), items=', '.join(kept[:8]) + ('…' if len(kept) > 8 else '')))
        order = {'new': 0, 'outside': 1, 'change': 2, 'conflict': 3, 'rejected': 4}
        self.lines.sort(key=lambda line: order[line['kind']])

    def assign(self, row, stack, taken):
        """Código de una fila sin ítem: el siguiente bajo la fila anterior de
        nivel menor."""
        name = row['_name']
        if not name:
            if set(row) - {'_row', '_name', '_item', 'level'}:
                self.reject('', '', self.env._('Fila %s', row['_row']),
                            self.env._('Escriba el ítem, o la descripción y el nivel.'))
            return None
        try:
            level = self.read('level', row.get('level'))
        except CellError as error:
            self.reject('', name, self.env._('Nivel'), str(error))
            return None
        if not level:
            self.reject('', name, self.env._('Fila %s', row['_row']),
                        self.env._('Falta el nivel de la fila.'))
            return None
        parent = next((item for item in reversed(stack)
                       if len(budget_code_levels(item)) < level), '')
        if len(budget_code_levels(parent)) != level - 1:
            self.reject('', name, self.env._('Nivel %d', level),
                        self.env._('Arriba no hay una fila de nivel %d.', level - 1))
            return None
        # El mismo archivo otra vez: la fila que ya se cargó, no otra.
        loaded = next((other['item'] for other in self.current
                       if parent_item(other['item']) == parent and norm(other['name']) == norm(name)
                       and item_key(other['item']) not in self.base), None)
        return loaded or next_item(taken, parent)

    def place(self, fresh):
        """Las filas nuevas que tienen de dónde colgar."""
        for row in sorted(fresh, key=lambda entry: len(budget_code_levels(entry['_item']))):
            item, name = row['_item'], row['_name']
            level = len(budget_code_levels(item))
            above = parent_item(item)
            parent = self.by_key.get(item_key(above)) or self.new.get(item_key(above)) \
                if above else None
            wrong = None
            if item_key(item) in self.base:
                if self.base[item_key(item)].get('origin') == 'Venta':
                    wrong = self.env._('Ya no está en la venta.')
            if not name:
                wrong = self.env._('Falta la descripción.')
            elif above and not parent:
                wrong = self.env._('No cuelga de ninguna fila de la hoja.')
            elif self.role == 'plan':
                if not above:
                    wrong = self.env._('Los títulos vienen de la venta.')
                elif level > LAST_LEVEL:
                    wrong = self.env._('Una subpartida cuelga hasta el nivel %s.', LAST_LEVEL)
                elif parent['title'] and (level < 3 or any(
                        other['title'] and parent_item(other['item']) == parent['item']
                        for other in self.current)):
                    wrong = self.env._('Elija una sub-especialidad.')
            elif parent and not parent['title']:
                wrong = self.env._('Cuelga de una partida: el presupuesto no lleva subpartidas.')
            elif not parent and level > 1:
                wrong = self.env._('No cuelga de ninguna fila de la hoja.')
            if wrong:
                self.reject(item, name, self.env._('Fila nueva'), wrong)
                continue
            title = self.role == 'sale' and not {'uom', 'qty_real', 'apu_pick', 'unit_cost'} & set(row)
            if self.role == 'sale' and not title and not parent:
                self.reject(item, name, self.env._('Fila nueva'),
                            self.env._('Una partida cuelga de un título.'))
                continue
            # La fila de la hoja de la que cuelga, aunque sea por otras nuevas.
            root = parent
            while root and item_key(root['item']) not in self.by_key:
                root = root['parent']
            self.new[item_key(item)] = {
                'item': item, 'name': name, 'title': title, 'parent': parent, 'root': root}

    # Comparación ---------------------------------------------------------
    def values_of(self, row, allowed, item, name, refused):
        """{clave: valor} de lo escrito en la fila; lo que no se entiende o no
        se permite se dice aparte."""
        values = {}
        for key in self.keys:
            if key in ('item', 'level'):
                continue
            if (row['_row'], key) in self.formulas:
                if key in allowed:
                    self.reject(item, name, self.headers[key],
                                self.env._('La fórmula no tiene resultado: abra el archivo en Excel '
                                           'y guárdelo.'))
                    values[key] = None
                continue
            try:
                value = self.read(key, row.get(key))
            except CellError as error:
                if key in allowed:
                    self.reject(item, name, '%s: %s' % (self.headers[key], text_of(row.get(key))),
                                str(error))
                values[key] = None
                continue
            if key not in allowed:
                refused(key, value)
                continue
            values[key] = value
        return values

    def compare_row(self, row, current):
        item, name = current['item'], current['name']
        base = self.base.get(item_key(item))
        allowed = self.document._construction_excel_editable(self.role, current)

        def refused(key, value):
            before = (base or current).get(key, '')
            if key in ('state', 'origin') or value == '' or same(key, value, before) or \
                    same(key, value, current[key]):
                return
            self.touched.add(item)
            self.reject(item, name, '%s: %s → %s' % (
                self.headers[key], show(key, before), show(key, value)),
                self.document._construction_excel_reason(self.role, current, key))
        lines = len(self.lines)
        values = self.values_of(row, allowed, item, name, refused)
        record, texts, both = {}, [], []
        for key, value in values.items():
            now = current[key]
            before = base.get(key, '') if base else None
            if value is None or same(key, value, now) or (
                    base and same(key, value, before)) or (not base and value == ''):
                continue
            try:
                value = self.check(key, value)
            except CellError as error:
                self.reject(item, name, '%s: %s → %s' % (
                    self.headers[key], show(key, now), show(key, value)), str(error))
                continue
            if same(key, value, now):
                continue
            record[key] = value
            texts.append('%s: %s → %s' % (self.headers[key], show(key, now), show(key, value)))
            if not base or not same(key, now, before):
                who = self.document._construction_excel_author(
                    int(self.origin.get('revision') or 0), self.name, self.sheets, key, now)
                both.append(self.env._(
                    '%(field)s también cambió en Odoo a %(value)s%(who)s.',
                    field=self.headers[key], value=show(key, now), who=' (%s)' % who if who else ''))
        if len(self.lines) > lines:
            self.touched.add(item)
        if not record:
            return
        self.touched.add(item)
        self.add('conflict' if both else 'change', item, name, ' · '.join(texts),
                 self.env._('Cambió en los dos') if both else self.env._('Cambia'),
                 note=' '.join(both), row=current['_row'] - 1,
                 record=self.record(record, current))

    def record(self, values, current=None):
        """Lo que se escribe en la hoja, con las fechas confirmadas."""
        record = {key: content(key, value) for key, value in values.items()}
        dates = ('fixed', 'days', 'pred')
        if self.role == 'plan' and any(key in record for key in dates):
            left = [record.get(key, (current or {}).get(key, '')) for key in dates]
            record['confirmed'] = 'TRUE' if any(value not in ('', None) for value in left) else ''
            record['date_source'] = FROM_PLANNER if record['confirmed'] else ''
        elif self.role == 'plan' and current is None:
            record.pop('confirmed', None)
        return record

    def compare_new(self, row, entry):
        item, name, parent, root = (entry[key] for key in ('item', 'name', 'parent', 'root'))
        plan = self.role == 'plan'
        outside = plan and parent['title']
        if plan:
            allowed = {'name', 'mode', 'partner', 'fixed', 'days', 'pred', 'confirmed', 'site_qty'}
            allowed |= {'uom', 'unit_cost'} if outside else set()
        else:
            allowed = {'name'} if entry['title'] else set(OFFER_KEYS) - {
                'level', 'item', 'price_unit', 'partial', 'state'}

        def refused(key, value):
            if key == 'sold_qty' and value != '':
                self.reject(item, name, '%s: %s' % (self.headers[key], show(key, value)),
                            self.env._('No está en la venta. Use «Metrado de obra».'))
        values = {}
        for key, value in self.values_of(row, allowed, item, name, refused).items():
            try:
                values[key] = self.check(key, value) if value else value
            except CellError as error:
                self.reject(item, name, '%s: %s' % (self.headers[key], show(key, value)), str(error))
        values = {key: value for key, value in values.items() if value not in ('', None)}
        children = any(other['parent'] is entry for other in self.new.values())
        old = parent if plan and not outside and item_key(parent['item']) in self.by_key else None
        above = root if plan and not outside and root and not root['title'] else None
        mother = None
        if plan and not outside:
            # Como «Insertar dentro»: lo que la partida llevaba pasa a sus tramos.
            for key in ('mode',) if children else ('mode', 'partner'):
                if above and above.get(key) and key not in values:
                    values[key] = above[key]
            if old and not old['kids']:
                mother = old['_row'] - 1
        if plan and not children and above and not above['kids'] and not above.get('_given'):
            above['_given'] = True
            if not {'fixed', 'days', 'pred'} & set(values):
                moved = {key: above[key] for key in ('fixed', 'days', 'pred', 'confirmed')
                         if above[key] not in ('', None)}
                values.update(moved)
        kept = above and values.get('confirmed') != 'TRUE' and not {
            'fixed', 'days', 'pred'} & {key for key in row if key in values}
        record = self.record(values)
        if kept and record.get('confirmed'):
            # Las fechas eran de la partida, sin confirmar: siguen así.
            record.pop('confirmed')
            record['date_source'] = FROM_PLANNER if above['date_source'] == FROM_SCHEDULE \
                else above['date_source']
        if outside or not plan:
            self.from_catalog(name, values, record)
        uom = values.get('uom') or (root or {}).get('uom') or ''
        qty = values.get('site_qty' if plan else 'qty_real')
        texts = [' '.join(filter(None, [show('site_qty', qty), uom]))] if qty not in (None, '') else []
        if outside and values.get('mode'):
            texts.append(values['mode'])
        if values.get('days'):
            texts.append(self.env._('%s días', show('days', values['days'])))
        if values.get('pred'):
            texts.append(self.env._('después de %s', values['pred']))
        elif values.get('fixed'):
            texts.append(self.env._('inicio %s', show('fixed', values['fixed'])))
        elif outside:
            texts.append(self.env._('sin fechas'))
        if values.get('partner'):
            texts.append(values['partner'])
        if not plan and values.get('unit_cost'):
            texts.append(self.env._('costo unitario %s', show('unit_cost', values['unit_cost'])))
        result = OUT_OF_SALE if outside else self.env._('Subpartida nueva') if plan else \
            self.env._('Título nuevo') if entry['title'] else self.env._('Partida nueva')
        record.update(item=item, name=values.get('name') or name)
        if item_key(item) in self.base:
            # Estaba al descargar y ya no está: alguien la quitó.
            self.add('conflict', item, name, ' · '.join(texts), result, record=record,
                     mother=mother, new=True,
                     note=self.env._('Se eliminó de la hoja después de la descarga.'))
            return
        self.add('outside' if outside else 'new', item, name, ' · '.join(texts), result,
                 record=record, mother=mother, assigned=bool(row.get('_assigned')), new=True)

    def from_catalog(self, name, values, record):
        """Una partida del catálogo trae su unidad y su APU, como al elegirla."""
        found = self.catalog.get(norm(name))
        if not found:
            return
        _label, _specialty, _group, uom, text, _state, apu, _pick = found
        code = apu.rpartition(' · ')[2]
        values.setdefault('uom', uom)
        record.setdefault('uom', uom)
        values['name'] = record['name'] = text
        if code in self.apus and 'unit_cost' not in record:
            if self.role == 'plan':
                record.setdefault('apu', code)
            else:
                record.setdefault('apu_pick', apu)

    # Resumen -------------------------------------------------------------
    def counts(self):
        partidas = [row['item'] for row in self.current if not row['title'] and not row['mother']]
        kinds = [line['kind'] for line in self.lines]
        return {
            'new': kinds.count('new') + kinds.count('outside'),
            'change': kinds.count('change') + kinds.count('conflict'),
            'rejected': kinds.count('rejected'),
            'same': len([item for item in partidas if item not in self.touched])}

    def changes_text(self):
        """Cuántas filas cambiaron en la hoja desde la descarga."""
        changed = 0
        for row in self.current:
            before = self.base.get(item_key(row['item']))
            editable = self.document._construction_excel_editable(self.role, row)
            changed += before is None or any(
                not same(key, row[key], before.get(key, '')) for key in editable)
        now = {item_key(row['item']) for row in self.current}
        changed += len([key for key in self.base if key not in now])
        if not changed:
            return self.env._('Ninguno desde la descarga')
        return self.env._('%s filas desde la descarga', changed)


class ConstructionScheduleFile(models.AbstractModel):
    _inherit = 'construction.schedule.file'

    @api.model
    def _other_book_message(self, names):
        """El Excel que se descargó de la hoja no es un cronograma."""
        if ORIGIN_SHEET in names:
            return self.env._(
                'Este es el Excel descargado de la hoja: se carga en la hoja, en «Planificación '
                'de obra › Cargar Excel a la hoja…».')
        return super()._other_book_message(names)
