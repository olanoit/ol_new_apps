# -*- coding: utf-8 -*-
"""Carga del libro de APU y presupuesto a la hoja de trabajo (paquete 32 de
CREVAL, CR-234): Excel → vista previa → hoja. La cotización y el plan no cambian
hasta que la persona use «Pasar a la cotización» o «Enviar al planificador»."""
import base64
import binascii
import zipfile
from io import BytesIO

from odoo import api, fields, models
from odoo.exceptions import UserError

from odoo.addons.al_construction_planner.models.common import norm
from odoo.addons.al_construction_planner.models.construction_schedule_file import (
    COLUMNS as PROJECT_COLUMNS, OPTIONAL_COLUMNS,
)
from odoo.addons.al_construction_planner_sale.wizards.budget_book_wizard import (
    COLUMN_LABELS, YES_TEXTS,
)

from .book_rows import (
    CHANGE, NEW, REJECTED, SAME, SCHEDULE_COLUMNS, BookMerge, is_zero, kind_label, merge_schedule,
)
from .budget_sheet import _sheet_date, text_of
from .excel_sheet import MAX_UNPACKED, ORIGIN_SHEET
from .project_project import SHEET_LAYOUT

#: Las hojas que hacen de un Excel el libro completo.
BOOK_SHEETS = {'INSUMOS', 'APU', 'APU_DETALLE', 'PRESUPUESTO'}
READ_SHEETS = BOOK_SHEETS | {'OBRA', 'CRONOGRAMA', 'LISTAS'}
#: Lo que se ve de cada carga, en este orden.
TABS = {
    'sale': ('OBRA', 'CRONOGRAMA DE PROJECT', 'PRESUPUESTO · partidas', 'ARMAR APU · fichas',
             'INSUMOS · precios'),
    'plan': ('OBRA', 'CRONOGRAMA', 'PRESUPUESTO · partidas', 'ARMAR APU · fichas',
             'INSUMOS · precios'),
}
MAX_ERRORS = 100
#: El libro trae hojas de apoyo y puede venir sin comprimir; la descarga de la
#: hoja sigue con el tope de ``excel_sheet``.
MAX_BOOK_BYTES = 60 * 1024 * 1024


class ProjectProject(models.Model):
    _inherit = 'project.project'

    # ------------------------------------------------------------------
    # Leer el libro
    # ------------------------------------------------------------------
    @api.model
    def _construction_is_book(self, filename, data):
        """¿El archivo es el libro completo? Se reconoce por sus hojas; el que se
        descargó de la hoja de trabajo lleva la suya oculta."""
        try:
            raw = base64.b64decode(data or '', validate=True)
            with zipfile.ZipFile(BytesIO(raw)) as archive:
                if sum(part.file_size for part in archive.infolist()) > MAX_UNPACKED:
                    return False
            import openpyxl
            names = openpyxl.load_workbook(BytesIO(raw), read_only=True).sheetnames
        except Exception:  # noqa: BLE001 - un archivo dañado lo explica quien lo lee después
            return False
        return ORIGIN_SHEET not in names and BOOK_SHEETS <= {
            norm(name).upper().replace(' ', '_') for name in names}

    @api.model
    def _construction_book_file(self, filename, data):
        """El contenido del libro, con su propio tope de tamaño."""
        _ = self.env._
        if not (filename or '').lower().endswith('.xlsx'):
            raise UserError(_('Elija un archivo .xlsx.'))
        try:
            raw = base64.b64decode(data or '', validate=True)
        except (binascii.Error, ValueError):
            raise UserError(_('El archivo no se pudo leer.')) from None
        if len(raw) > MAX_BOOK_BYTES:
            raise UserError(_('El archivo pesa más de 60 MB.'))
        if not self._construction_is_book(filename, data):
            raise UserError(_(
                'El archivo no es el libro de APU y presupuesto: le falta alguna de sus hojas '
                '(%s).', ', '.join(sorted(BOOK_SHEETS))))
        return raw

    @api.model
    def _construction_book_read(self, raw, order, project):
        """El libro como filas de la hoja de trabajo.

        :return: ``(libro, errores)``; cada error es ``[hoja, fila, motivo]``.
            Una unidad sin equivalencia no lo es: se homologa al validar o al
            pasar la hoja, como las que se escriben en ella."""
        # Sin destino: solo se lee, y nada se guarda.
        wizard = self.env['construction.budget.book.wizard'].with_context(
            construction_validate_only=True).new({
                'sale_order_id': order.id, 'project_id': project.id, 'target': 'budget'})
        sheets = wizard._load_book(raw, READ_SHEETS)
        parsed, issues, _warnings = wizard._parse(sheets=sheets)
        errors = [[sheet, row or '', ('%s: ' % COLUMN_LABELS[column] if column in COLUMN_LABELS
                                      else '') + message]
                  for sheet, row, column, message in issues if column != 'uom']
        schedule, wrong = self._construction_book_schedule(sheets.get('CRONOGRAMA') or [])
        errors += wrong
        if errors:
            return {}, errors
        aliases = {norm(text): target for text, target, _row in parsed['aliases']}

        def uom(text):
            text = text_of(text)
            found = wizard._uom(aliases.get(norm(text), text)) or wizard._uom(text)
            return found.name if found else text

        def rows(name, *numbers):
            result = []
            for row in wizard._sheet_rows(sheets[name], name, []):
                values = {key: value if key in numbers else text_of(value)
                          for key, value in row.items() if key != '_row'}
                if 'uom' in values:
                    values['uom'] = uom(values['uom'])
                result.append(values)
            return result
        obra, days_off = wizard._split_days_off(sheets.get('OBRA') or [])
        insumos = [dict(row, kind=kind_label(row['kind']), date=(
            _sheet_date(row.get('date')) or '') and str(_sheet_date(row['date'])))
            for row in rows('INSUMOS', 'date') if row['code']]
        for row in insumos:
            for key in ('price', 'currency', 'source', 'worker_category'):
                row.setdefault(key, '')
        # El APU sin código recibe el que le da el lector del libro.
        codes = {apu['row']: code for code, apu in parsed['apus'].items()}
        apus = {}
        for row in wizard._sheet_rows(sheets['APU'], 'APU', []):
            code = codes.get(row['_row'])
            if code:
                apus[code] = {key: text_of(value) for key, value in row.items() if key != '_row'}
                apus[code].update(code=code, uom=uom(row.get('uom')), lines=[])
        for row in rows('APU_DETALLE'):
            if row['apu'] in apus and row['code']:
                line = {key: row.get(key, '') for key in (
                    'code', 'crew', 'equip_crew', 'pct', 'qty', 'price', 'stage')}
                if not is_zero(line['equip_crew']):
                    # La cuadrilla con rendimiento de equipos manda sobre la cantidad.
                    line.update(crew='', qty='')
                supply = norm(row.get('client_supply', '')) in YES_TEXTS
                apus[row['apu']]['lines'].append(dict(
                    line, client_supply=self.env._('Sí') if supply else ''))
        return {
            'obra': [(text_of(row[0]), row[1]) for row in obra if len(row) > 1 and text_of(row[0])],
            'days_off': [(_sheet_date(line[0]), text_of(line[1]) if len(line) > 1 else '')
                         for _number, line in days_off or [] if _sheet_date(line[0])],
            'partidas': [row for row in rows('PRESUPUESTO') if row.get('item') or row['name']],
            'apus': list(apus.values()), 'insumos': insumos, 'schedule': schedule['rows'],
            'schedule_data': schedule,
            'same_uom': lambda one, other: norm(uom(one)) == norm(uom(other)),
        }, []

    @api.model
    def _construction_book_schedule(self, lines):
        """La hoja CRONOGRAMA: la tabla de Project pegada desde una fila de más
        abajo y, a su derecha, qué partida es cada actividad."""
        File = self.env['construction.schedule.file']
        empty = File._empty_result()
        names = dict(PROJECT_COLUMNS, **OPTIONAL_COLUMNS)
        for start, line in enumerate(lines[:12]):
            header = [norm(text_of(cell)) for cell in line]
            places = {key: next((header.index(norm(name)) for name in labels
                                 if norm(name) in header), None)
                      for key, labels in names.items()}
            missing = [labels[0] for key, labels in PROJECT_COLUMNS.items()
                       if places[key] is None]
            if not missing:
                break
            if places['name'] is not None and places['start'] is not None:
                return empty, [['CRONOGRAMA', start + 1, self.env._(
                    'Faltan columnas de Project: %s.', ', '.join(missing))]]
        else:
            return empty, []
        own = {key: next((index for index, name in enumerate(header)
                          if name.startswith(norm(label))), None)
               for key, label in SCHEDULE_COLUMNS.items()}
        table, chosen, at = [], {}, {}
        for number, line in enumerate(lines[start + 1:], start=start + 2):
            def cell(index, line=line):
                return line[index] if index is not None and index < len(line) else None
            row = {key: File._clean(cell(index)) for key, index in places.items()
                   if index is not None}
            identifier = File._number(row['number'])
            if identifier is None:
                continue
            table.append(row)
            at.setdefault(identifier, number)
            chosen[identifier] = {key: text_of(cell(index)) for key, index in own.items()}
        if not table:
            return empty, []
        data = File._read_lines(table)
        for row in data['rows']:
            extra = chosen[row['number']]
            row['book'] = dict(extra, partida=extra['other'] or extra['partida'],
                               confirmed=norm(extra['confirmed']) in YES_TEXTS)
        return data, [['CRONOGRAMA', at.get(error['row'], ''), error['message']]
                      for error in data['errors']]

    # ------------------------------------------------------------------
    # El libro sobre la hoja
    # ------------------------------------------------------------------
    @api.model
    def _construction_book_merge(self, book, order, project, role, sheets, layout, fresh=False):
        """``(filas de la hoja con el libro encima, el recorrido con sus
        cuentas)``."""
        values, current = self._construction_sheet_today(order, project, role, sheets, layout)
        catalog = set(current['CATALOG']['codes']) | {
            text_of(row['code']) for row in current['CATALOG']['APU']}
        calendar = self._construction_sheet_work_days(dict(
            values, site=project if role == 'plan' and project else order))
        rows = [dict(row, **row['book']) for row in book['schedule']]
        merge = BookMerge(
            self.env, role, values, dict(book, schedule=rows), catalog, calendar, fresh).run()
        self._construction_catalog_merge(values, current)
        return values, merge

    @api.model
    def _construction_book_preview(self, book, order, project, role, sheets, layout, fresh=False):
        """Lo que se ve antes de cargar: una fila por pestaña."""
        _values, merge = self._construction_book_merge(
            book, order, project, role, sheets, layout, fresh)
        _ = self.env._
        notes = []
        filled = not fresh and any(
            merge.counts.get(tab, {}).get(kind) for tab in TABS[role] for kind in (CHANGE, SAME))
        if filled:
            notes.append(_('La hoja ya tiene datos. Las filas con el mismo ítem o código toman el '
                           'valor del libro. Las que no están en el libro se conservan.'))
        rejected = dict(merge.rejected)
        obra = ', '.join(rejected.pop('OBRA', []))
        if obra and role == 'sale':
            notes.append(
                _('No se aplica: %s de OBRA, porque salen de la cotización.', obra)
                if ',' in obra else
                _('No se aplica: %s de OBRA, porque sale de la cotización.', obra))
        elif obra or rejected.get('PRESUPUESTO · partidas'):
            items = ', '.join(rejected.pop('PRESUPUESTO · partidas', []))
            notes.append(_(
                'No se aplica: %s. Son datos de la venta y en la hoja de la obra no cambian.',
                '; '.join(filter(None, [obra and _('%s de OBRA', obra), items and _(
                    'las partidas %s de PRESUPUESTO', items)]))))
        if rejected.get('CRONOGRAMA'):
            notes.append(_(
                'No se aplican las fechas de %s: salen del cronograma de la obra o de sus '
                'subpartidas.', ', '.join(rejected['CRONOGRAMA'])))
        return {
            'tabs': [dict({'name': tab}, **merge.counts.get(
                tab, dict.fromkeys((NEW, CHANGE, SAME, REJECTED), 0))) for tab in TABS[role]],
            'notes': notes + merge.notes}

    @api.model
    def _construction_book_data(self, book, order, project, role, data, sheets, layout,
                                fresh=False):
        """El contenido de la hoja, rehecha con el libro."""
        values, _merge = self._construction_book_merge(
            book, order, project, role, sheets, layout, fresh)
        return self._construction_sheet_merge(
            data or {}, self._construction_budget_sheet_data(order, project, role, values))


class SaleOrder(models.Model):
    _inherit = 'sale.order'

    def _construction_book_locked(self):
        """La cotización confirmada no se carga."""
        if self._construction_offer_locked():
            raise UserError(self.env._(
                'La cotización ya está confirmada: los cambios de precio o metrado van por cambio '
                'de obra.'))

    def _construction_book_sudo(self):
        """(proyecto, cotización) con que se lee y se arma la hoja."""
        self.ensure_one()
        self.check_access('read')
        user = self.env.user
        if not self.env.su and not (
                user.has_group('al_construction_planner_spreadsheet.group_construction_budgeter')
                or user.has_group('al_construction_planner.group_planner_plan_planner')):
            raise UserError(self.env._(
                'Carga el libro quien presupuesta o quien planifica la obra.'))
        # sudo: como «Hoja de presupuesto», quien presupuesta no administra las
        # recetas, las etapas ni las cuentas que se leen para armar la hoja.
        order_sudo = self.sudo()
        return order_sudo.env['project.project'], order_sudo

    def action_construction_import_book(self):
        """El botón de la cotización lleva el libro a la hoja de presupuesto."""
        kind = getattr(self.sudo(), '_construction_quote_sheet_kind', None)
        # sudo: el tipo de hoja sale del perfil, que quien cotiza no lee.
        if kind and kind() not in (False, '', 'budget'):
            return super().action_construction_import_book()
        self._construction_book_locked()
        self._construction_book_sudo()
        return {
            'type': 'ir.actions.client', 'tag': 'construction_book_load', 'target': 'new',
            'name': self.env._('Cargar Excel a la hoja'),
            'params': {'order_id': self.id, 'sheet': self.env._('%s · Presupuesto', self.name),
                       'has_sheet': bool(self._construction_budget_document())}}

    def construction_book_preview(self, filename, data):
        """La vista previa cuando la cotización aún no tiene hoja."""
        self._construction_book_locked()
        Project_sudo, order_sudo = self._construction_book_sudo()
        raw = Project_sudo._construction_book_file(filename, data)
        book, errors = Project_sudo._construction_book_read(
            raw, order_sudo, order_sudo.project_id)
        info = {'file': filename, 'sheet': self.env._('%s · Presupuesto', self.name)}
        if errors:
            return {'book': True, 'info': info, 'tabs': [], 'notes': [],
                    'errors': errors[:MAX_ERRORS], 'error_count': len(errors)}
        return dict(Project_sudo._construction_book_preview(
            book, order_sudo, order_sudo.project_id, 'sale', {}, SHEET_LAYOUT, fresh=True),
            book=True, info=info, errors=[], error_count=0)

    def construction_book_load(self, filename, data):
        """Crea la hoja de presupuesto con el libro y la abre."""
        self._construction_book_locked()
        Project_sudo, order_sudo = self._construction_book_sudo()
        if self._construction_budget_document():
            raise UserError(self.env._(
                'La cotización ya tiene su hoja de presupuesto: ábrala y cargue ahí el libro.'))
        raw = Project_sudo._construction_book_file(filename, data)
        project_sudo = order_sudo.project_id
        book, errors = Project_sudo._construction_book_read(raw, order_sudo, project_sudo)
        if errors:
            raise UserError(self.env._('El libro tiene errores: corríjalos y vuelva a cargarlo.'))
        self._construction_book_store_schedule(book, filename)
        document = self._construction_create_budget_document(
            Project_sudo._construction_book_data(
                book, order_sudo, project_sudo, 'sale', {}, {}, SHEET_LAYOUT, fresh=True))
        # sudo: marca del sistema. Lo cargado aún no está en la cotización.
        document.sudo().construction_unsent_date = fields.Datetime.now()
        order_sudo.message_post(
            body=self.env._('Libro «%(file)s» cargado a la hoja «%(sheet)s».', file=filename,
                            sheet=document.name), author_id=self.env.user.partner_id.id)
        return document.action_open_spreadsheet()

    def _construction_book_store_schedule(self, book, filename):
        """La cotización guarda el cronograma, del que sale la pestaña; si es el
        mismo de antes, no se vuelve a cargar."""
        data = {key: value for key, value in book['schedule_data'].items()}
        if not data['rows']:
            return
        data['rows'] = [{key: value for key, value in row.items() if key != 'book'}
                        for row in data['rows']]
        old = self.sudo().construction_schedule_data
        data = merge_schedule(old, data)
        if not old or old.get('rows') != data['rows']:
            self._construction_store_schedule(data, filename)


class DocumentsDocument(models.Model):
    _inherit = 'documents.document'

    def _construction_book_open(self, filename, data):
        """(proyecto, cotización, obra, papel, libro, errores)."""
        self.check_access('write')
        role = self._construction_excel_role()
        order = self._construction_order()
        if role == 'sale':
            order._construction_book_locked()
        project = self.construction_project_id or order.project_id
        Project, order_env = self.env['project.project'], order
        if self._construction_budgeter_only() and not self.env.su:
            # sudo: la biblioteca de recetas, que el presupuestador no administra;
            # el permiso sobre la hoja y la cotización ya se comprobó.
            Project, order_env = order._construction_book_sudo()
        project = project.with_env(Project.env)
        raw = Project._construction_book_file(filename, data)
        book, errors = Project._construction_book_read(raw, order_env, project)
        return Project, order_env, project, role, book, errors

    def construction_excel_preview(self, filename, data, sheets):
        """El libro completo se reconoce por sus hojas; el archivo descargado de
        la hoja se compara como siempre."""
        if not self.env['project.project']._construction_is_book(filename, data):
            return super().construction_excel_preview(filename, data, sheets)
        Project, order, project, role, book, errors = self._construction_book_open(filename, data)
        info = {'file': filename, 'sheet': '%s · %s' % (
            self._construction_excel_label() if role == 'plan' else order.name,
            self.env._('Planificación de obra') if role == 'plan' else self.env._('Presupuesto'))}
        if errors:
            return {'book': True, 'info': info, 'tabs': [], 'notes': [],
                    'errors': errors[:MAX_ERRORS], 'error_count': len(errors)}
        return dict(Project._construction_book_preview(
            book, order, project, role, sheets, self.construction_sheet_layout),
            book=True, info=info, errors=[], error_count=0)

    def construction_book_load(self, filename, data, sheets, content=None):
        """Guarda una versión, rehace la hoja con el libro y la abre.

        :param sheets: los valores calculados de la hoja en este momento.
        :param content: ``model.exportData()``, de donde salen las pestañas que
            agregó la persona.
        """
        Project, order, project, role, book, errors = self._construction_book_open(filename, data)
        if errors:
            raise UserError(self.env._('El libro tiene errores: corríjalos y vuelva a cargarlo.'))
        self._construction_copy_version(self.env._('Antes de cargar el libro de Excel'))
        if role == 'sale':
            self._construction_order()._construction_book_store_schedule(book, filename)
        self._construction_restart_sheet(Project._construction_book_data(
            book, order, project, role, content, sheets, self.construction_sheet_layout),
            construction_sheet_layout=SHEET_LAYOUT, construction_unsent_date=fields.Datetime.now())
        # sudo: quien carga puede no escribir en la cotización ni en la obra;
        # solo se deja el aviso en su historial.
        target_sudo = (order if role == 'sale' or not project else project).sudo()
        target_sudo.message_post(
            body=self.env._(
                'Libro «%(file)s» cargado a la hoja «%(sheet)s» (versión anterior guardada).',
                file=filename, sheet=self.name), author_id=self.env.user.partner_id.id)
        return self.action_open_spreadsheet()
