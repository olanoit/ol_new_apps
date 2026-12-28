# -*- coding: utf-8 -*-
"""Pestaña «CRONOGRAMA DE PROJECT» de la hoja de presupuesto (paquete 20,
CR-163). Los cambios de la hoja viven en revisiones que solo aplica el
navegador: la cotización guarda el cronograma y la hoja, al abrirse, pone o
actualiza la pestaña si la suya no es la de la última carga."""
import calendar as months
from datetime import timedelta

from odoo import api, fields, models
from odoo.tools import SQL

from odoo.addons.al_construction_planner.models.construction_partida import normalize_name

from .budget_sheet import (
    DONE, LEVEL3, MISSING, MONEY, PARTIDA_PICK_LIST, UNCONFIRMED, WARN, YELLOW, text_of,
)
from .excel_sheet import ORIGIN_SHEET
from .project_project import DATE_FORMAT, PRODUCT_LIST_ROWS, SHEET_LAYOUT, TITLE_STYLE
from .project_rows import (
    ACTIVITY, APART, CONTROL, KINDS, OUT, PARTIDA, PROJECT, TITLE, project_rows,
)
from .sheet_keys import KEYS_SHEET, col_letter, keys_by_sheet
from .sheet_tab import Tab, in_range
from .sheet_work import keyed_rows

PROJECT_SHEET = 'CRONOGRAMA DE PROJECT'
PROJECT_SHEET_ID = 'sheet_cronograma_project'
#: Marca de _CLAVES con el instante de la carga que muestra la pestaña.
PROJECT_MARK = 'load:stamp'
#: Filas libres para «Repartir en otra partida».
SPARE_ROWS = 40
COLUMNS = [
    ('number', 'N°', 'calc', 44), ('what', 'Qué es', 'data', 112), ('name', 'Tarea', 'calc', 300),
    ('partida', 'Partida', 'data', 260), ('uom', 'Und', 'calc', 60),
    ('qty', 'Metrado', 'data', 76), ('confirmed', 'Confirmada', 'data', 84),
    ('item', 'Ítem', 'calc', 76), ('state', 'Estado', 'calc', 210), ('days', 'Días', 'calc', 50),
    ('start', 'Comienzo', 'calc', 92), ('end', 'Fin', 'calc', 92),
    ('preds', 'Predecesoras', 'calc', 140),
    # Auxiliares ocultas. En la fila 1: cuántas faltan revisar, cuántas faltan
    # pasar y cuándo se pasó (las lee INICIO).
    ('proposed', 'Propuesto', 'hidden', 0), ('key', 'Clave', 'hidden', 0),
    ('passed', 'Como pasó', 'hidden', 0), ('name_key', 'Clave por nombre', 'hidden', 0),
    ('parent', 'Título de Project', 'hidden', 0), ('up', 'Qué es el de arriba', 'hidden', 0),
    ('catalog', 'Partida del catálogo', 'hidden', 0), ('group', 'Grupo', 'hidden', 0),
]
NO_PARTIDA, UNCONFIRMED_ROW, NEW_PARTIDA = 'Elija la partida', 'Por confirmar', 'Nueva'
CHANGED, DELETED = 'Cambió: páselo otra vez', 'Se borró de PRESUPUESTO'
FORMULAS = {
    'what': '=IF([number]="","",IF(AND([proposed]<>"%s",OR([up]="%s",[up]="%s",[up]="%s")),"%s",'
            '[proposed]&""))' % (CONTROL, PARTIDA, APART, ACTIVITY, ACTIVITY),
    'group': '=IF(AND([what]="%s",[partida]<>""),[parent]&"|"&[partida]&"|"&[uom],"")' % PARTIDA,
    # El mismo texto que ``project_rows.signature``.
    'state': '=IF([number]="","",IF(AND([what]<>"%s",[what]<>"%s"),IF([passed]="","","%s"),'
             'IF([partida]="","%s",IF([confirmed]<>TRUE,"%s",IF([passed]<>"",IF([item]="","%s",'
             'IF([passed]<>[what]&"|"&[partida]&"|"&[uom]&"|"&[start]&"|"&[end],"%s",'
             '"En PRESUPUESTO")),IF([catalog]="","%s: se homologa al pasar","Listo"&'
             'IF([group]="","",IF(COUNTIF([$group],[group])<2,""," · junto con la "&SUBSTITUTE('
             'TEXTJOIN(", la ",TRUE,FILTER([$number],([$group]=[group])*([$number]<>[number])=1)),'
             '", la "," y la ",MAX(1,COUNTIF([$group],[group])-2))))))))))' % (
                 PARTIDA, APART, CHANGED, NO_PARTIDA, UNCONFIRMED_ROW, DELETED, CHANGED,
                 NEW_PARTIDA),
}
#: Una persona escribe la pestaña; las que abren a la vez la reciben de ella.
CLAIM_TIME = timedelta(minutes=1)


class SaleOrder(models.Model):
    _inherit = 'sale.order'

    def _construction_schedule_can_load(self):
        """La hoja de otro tipo que la de presupuesto no recibe cronograma."""
        kind = getattr(self.sudo(), '_construction_quote_sheet_kind', None)
        # sudo: el tipo de hoja sale del perfil, que quien cotiza no lee.
        return super()._construction_schedule_can_load() and \
            (not kind or kind() in (False, '', 'budget'))

    def _construction_schedule_stamp(self):
        self.ensure_one()
        day = self.construction_schedule_date
        return months.timegm(day.timetuple()) if self.construction_schedule_data and day else 0

    def _construction_schedule_calendar(self):
        """El calendario propio de la cotización, como lo escribe OBRA."""
        self.ensure_one()
        result = {}
        for label, name in (('Plazo contractual (días calendario)', 'construction_contract_days'),
                            ('Días laborables de la obra', 'construction_work_week'),
                            ('Feriados', 'construction_holiday_mode')):
            value, field = self[name], self._fields[name]
            if value:
                result[label] = str(dict(field.selection)[value]
                                    if field.type == 'selection' else value)
        return result

    def _construction_schedule_resolver(self):
        """``resolve(fila)`` para ``project_rows``: la partida de una fila de
        Project y si es segura. Segura: la elegida en la plantilla, la que ya
        se confirmó en otro cronograma o la que se llama así, ella o un alias.
        Por palabras clave solo se propone."""
        self.ensure_one()
        Partida = self.env['construction.partida']
        company, partner = self.company_id, self.partner_id
        if not Partida._construction_homologation_applies(company):
            return lambda row: (None, False)
        known = self.env['construction.partida.equivalence']._construction_known(company)
        index = Partida._construction_keyword_index(company, partner)

        def resolve(row):
            record = Partida.browse(row.get('partida_id') or []).exists()
            sure = bool(record) and record.state == 'approved'
            if not sure:
                record = known.get(normalize_name(row['name']))
                sure = bool(record)
            if not sure:
                record, _match = Partida._construction_match(
                    row['name'], None, partner, company, similar=False)
                sure = record.state == 'approved'
            if not sure:
                record = Partida._construction_suggest(
                    row['name'], None, company, limit=1, index=index)
            return (record._construction_sheet_label(), sure) if record else (None, False)
        return resolve

    def _construction_schedule_sheet(self, previous=(), budget=None):
        """La pestaña, con el formato de datos de la hoja de cálculo.

        :param previous: sus filas de antes (``keyed_rows``): lo elegido se
            conserva.
        :param budget: ``{'letter': columna del ítem de PRESUPUESTO, 'rows':
            {ítem: fila}}``, para que «Ítem» siga a la partida.
        :return: ``(pestaña, filas de _CLAVES)``
        """
        self.ensure_one()
        data = self.construction_schedule_data
        rows = project_rows(data, self._construction_schedule_resolver(), previous)
        tab = Tab(PROJECT_SHEET, PROJECT_SHEET_ID, COLUMNS, 2, len(rows) + SPARE_ROWS)
        links = sum(len(row['links']) for row in data['rows'])
        cell = lambda key, row: '%s%s' % (tab.letters[key], row)  # noqa: E731
        tab.cells.update({
            'A1': self.env._('Cronograma de Project'),
            cell('partida', 1): self.env._(
                '%(file)s · cargado el %(day)s · %(rows)s filas · %(links)s vínculos',
                file=self.construction_schedule_filename, day=self._construction_schedule_day(),
                rows=len(data['rows']), links=links)})
        tab.styles['A1'] = TITLE_STYLE
        places, effective = {}, {}
        for number, row in enumerate(rows, start=tab.first):
            place = places.setdefault(row['number'], number)
            above = effective.get(row['parent'], '')
            default = ACTIVITY if row['proposed'] != CONTROL and above in (
                PARTIDA, APART, ACTIVITY) else row['proposed']
            effective[row['number']] = text_of(row['what']) or default
            # Lo que coincide con lo propuesto sigue a su fila de arriba.
            if text_of(row['what']) not in ('', default):
                tab.put('what', number, row['what'])
            if row['parent'] in places:
                tab.put('up', number, '=%s' % cell('what', places[row['parent']]))
            # Un nombre que empieza como fórmula se escribe como texto.
            name = row['name'].lstrip('=+-@ ') if row['name'][:1] in '=+-@' else row['name']
            for key, value in (('name', name), ('confirmed', 'TRUE' if row['confirmed'] else '')):
                tab.put(key, number, value)
            for key in ('number', 'partida', 'uom', 'qty', 'preds', 'proposed', 'key', 'name_key',
                        'parent', 'catalog', 'passed', 'start', 'end'):
                tab.put(key, number, text_of(row[key]))
            tab.cells[cell('days', number)] = str(row['days'])
            at = (budget or {}).get('rows', {}).get(text_of(row['item']))
            if at:
                tab.put('item', number, self.env['project.project']._construction_item_formula(
                    budget['letter'], at))
            if row['level'] > 1 and place == number:
                tab.formats[cell('name', number)] = '"%s"@' % ('   ' * (row['level'] - 1))
        for key, formula in FORMULAS.items():
            tab.fill(key, formula)
        count = lambda *texts: '+'.join(  # noqa: E731
            'COUNTIF(%s,"%s*")' % (tab.rng('state'), text) for text in texts)
        done = next((text_of(row['done']) for row in previous if text_of(row.get('done'))), '')
        tab.cells.update({
            cell('proposed', 1): '=' + count(NO_PARTIDA, UNCONFIRMED_ROW),
            cell('key', 1): '=' + count('Listo', NEW_PARTIDA, CHANGED, DELETED),
            cell('passed', 1): done})
        tab.format(DATE_FORMAT, 'start', 'end')
        tab.format('@', 'preds', 'item', 'name_key', 'key')
        tab.format(MONEY, 'qty')
        shown = [key for key, _header, kind, _width in COLUMNS if not kind.startswith('hidden')]
        charged = 'OR([what]="%s",[what]="%s")' % (PARTIDA, APART)
        lists = self.env['project.project']._construction_partida_range()
        data = tab.data(
            panes={'xSplit': 3, 'ySplit': 2},
            conditionalFormats=[
                tab.rule('title', shown, 'OR([what]="%s",[what]="%s")' % (TITLE, PROJECT), LEVEL3),
                tab.rule('free', shown, 'OR([what]="%s",[what]="%s")' % (CONTROL, OUT),
                         {'textColor': '#8A8A8A'}),
                tab.rule('guess', ['partida', 'uom'], 'AND(%s,[confirmed]<>TRUE)' % charged,
                         dict(YELLOW, **UNCONFIRMED)),
                tab.rule('data', ['what', 'partida', 'qty', 'confirmed'], charged, YELLOW),
                tab.rule('missing', ['state'], 'OR([state]="%s",LEFT([state],2)="Se")' % NO_PARTIDA,
                         MISSING),
                tab.rule('warn', ['state'], 'OR(LEFT([state],3)="Por",LEFT([state],5)="Nueva",'
                         'LEFT([state],6)="Cambió")', WARN),
                tab.rule('ok', ['state'], 'OR(LEFT([state],5)="Listo",LEFT([state],2)="En")', DONE),
            ],
            dataValidationRules=[
                in_range('PROJECT_what', tab.zone('what'), list(KINDS), True),
                *([in_range('PROJECT_partida', tab.zone('partida'), lists)] if lists else []),
                {'id': 'PROJECT_confirmed', 'isBlocking': False, 'ranges': tab.zone('confirmed'),
                 'criterion': {'type': 'isBoolean', 'values': []}}])
        marks = self.env['project.project']._construction_layout_marks({'J': tab})
        marks.append((PROJECT_SHEET, PROJECT_MARK, str(self._construction_schedule_stamp())))
        return data, marks


class ProjectProject(models.Model):
    _inherit = 'project.project'

    @api.model
    def _construction_item_formula(self, letter, row):
        """El ítem de la partida en PRESUPUESTO; vacío si se borró su fila."""
        return '=IFERROR(PRESUPUESTO!$%s$%s&"","")' % (letter, row)

    @api.model
    def _construction_partida_range(self):
        """Gancho: el rango de LISTAS con las partidas para elegir."""
        return self.env.context.get('construction_partida_range') or ''

    @api.model
    def _construction_live_partida_range(self, rows):
        """El mismo rango en una hoja abierta, por el encabezado de LISTAS."""
        header = PARTIDA_PICK_LIST[-1][1]
        headers = list((rows or [[]])[0])
        if header not in headers:
            return ''
        letter = col_letter(headers.index(header))
        return 'LISTAS!$%s$2:$%s$%s' % (letter, letter, PRODUCT_LIST_ROWS)

    @api.model
    def _construction_project_previous(self, sheets):
        """Las filas de la pestaña de una hoja, con sus fechas como fecha."""
        rows = [dict(row, start=self._construction_sheet_day(row.get('start')),
                     end=self._construction_sheet_day(row.get('end')))
                for row in keyed_rows(sheets, PROJECT_SHEET) if text_of(row.get('number'))]
        column = next((index for index, key in (
            keys_by_sheet(sheets).get(PROJECT_SHEET) or {}).items() if key == 'passed'), None)
        first = (sheets.get(PROJECT_SHEET) or [[]])[0]
        if rows and column is not None and column < len(first):
            rows[0]['done'] = first[column]
        return rows

    @api.model
    def _construction_drop_project_sheet(self, data):
        """La hoja de planificación no lleva la pestaña: el cronograma ya está
        en la obra."""
        data['sheets'] = [sheet for sheet in data['sheets'] if sheet['name'] != PROJECT_SHEET]
        for sheet in data['sheets']:
            if sheet['name'] != KEYS_SHEET:
                continue
            cells = sheet.get('cells', {})
            for ref in [ref for ref, value in cells.items()
                        if ref.startswith('A') and value == PROJECT_SHEET]:
                for letter in 'ABCD':
                    cells.pop(letter + ref[1:], None)
        return data

    def _construction_plan_from_sale(self, data, sheets):
        return super()._construction_plan_from_sale(
            self._construction_drop_project_sheet(data), sheets)

    def _construction_plan_sheet_data(self, data, project, values=None):
        return super()._construction_plan_sheet_data(
            self._construction_drop_project_sheet(data), project, values)


class DocumentsDocument(models.Model):
    _inherit = 'documents.document'

    # Quién está escribiendo la pestaña y de qué carga.
    construction_schedule_claim = fields.Integer(readonly=True, copy=False)
    construction_schedule_claim_date = fields.Datetime(readonly=True, copy=False)

    def _construction_schedule_order(self):
        self.ensure_one()
        if self.construction_budget_role != 'sale' or self.construction_source_id:
            return self.env['sale.order']
        return self.construction_sale_order_id

    def _get_spreadsheet_metadata(self, access_token=None):
        data = super()._get_spreadsheet_metadata(access_token)
        # sudo: solo se lee cuándo se cargó el cronograma de la cotización.
        order_sudo = self.sudo()._construction_schedule_order()
        # Una hoja con la plantilla anterior se actualiza antes de recibirlo.
        current = (self.sudo().construction_sheet_layout or 0) >= SHEET_LAYOUT
        data['construction_schedule_stamp'] = \
            order_sudo._construction_schedule_stamp() if order_sudo and current else 0
        return data

    def construction_schedule_take(self, stamp, sheets=None):
        """La hoja pide la pestaña de la carga ``stamp`` para escribirla.

        :param sheets: ``{pestaña: filas}`` de hoy (la pestaña, PRESUPUESTO y
            _CLAVES): lo ya elegido se conserva.
        :return: ``{'sheet', 'marks', 'styles', 'obra'}``, o ``False`` si otra persona
            la está escribiendo (la recibe de ella).
        """
        self.ensure_one()
        self.check_access('write')
        # sudo: el presupuestador puede no leer todos los datos de la venta; la
        # hoja que puede escribir es la de su presupuesto.
        document_sudo = self.sudo()
        order_sudo = document_sudo._construction_schedule_order()
        if not order_sudo or order_sudo._construction_schedule_stamp() != stamp:
            return False
        self.env.cr.execute(SQL(
            'SELECT id FROM documents_document WHERE id = %s FOR UPDATE', self.id))
        document_sudo.invalidate_recordset(
            ['construction_schedule_claim', 'construction_schedule_claim_date'])
        now = fields.Datetime.now()
        claimed = document_sudo.construction_schedule_claim_date
        if document_sudo.construction_schedule_claim == stamp and claimed and \
                now - claimed < CLAIM_TIME:
            return False
        document_sudo.write({'construction_schedule_claim': stamp,
                             'construction_schedule_claim_date': now})
        Project, sheets = self.env['project.project'], sheets or {}
        item = next((index for index, key in (
            keys_by_sheet(sheets).get('PRESUPUESTO') or {}).items() if key == 'item'), 1)
        lists = Project._construction_live_partida_range(sheets.get('LISTAS'))
        sheet, marks = order_sudo.with_context(
            construction_partida_range=lists)._construction_schedule_sheet(
            Project._construction_project_previous(sheets), {
                'letter': col_letter(item), 'rows': {
                    text_of(row['item']): row['_row']
                    for row in keyed_rows(sheets, 'PRESUPUESTO') if text_of(row.get('item'))}})
        return {
            'sheet': sheet, 'marks': [list(mark) for mark in marks],
            'styles': self.env['project.project']._construction_sheet_styles(),
            'obra': {order_sudo._fields[name].string: fields.Date.to_string(order_sudo[name])
                     for name in ('construction_date_start', 'construction_date_end')
                     if order_sudo[name]},
            'calendar': order_sudo._construction_schedule_calendar(),
        }


class ConstructionScheduleFile(models.AbstractModel):
    _inherit = 'construction.schedule.file'

    @api.model
    def _other_book_message(self, names):
        """El Excel descargado de la hoja (CR-190) tampoco es de Project."""
        if ORIGIN_SHEET in names:
            return self.env._(
                'Este es el Excel descargado de la hoja de trabajo: se carga en la hoja, con '
                '«Planificación de obra › Cargar Excel a la hoja…».')
        return super()._other_book_message(names)


class ConstructionProjectScheduleWizard(models.TransientModel):
    _inherit = 'construction.project.schedule.wizard'

    def _construction_load_groups(self):
        """En la cotización, los grupos de «Hoja de presupuesto»."""
        groups = super()._construction_load_groups()
        if self.sale_order_id:
            groups += ',al_construction_planner_spreadsheet.group_construction_budgeter'
        return groups


class ConstructionSiteCalendarWizard(models.TransientModel):
    _inherit = 'construction.site.calendar.wizard'

    def _construction_calendar_groups(self):
        groups = super()._construction_calendar_groups()
        if self.sale_order_id:
            groups += ',al_construction_planner_spreadsheet.group_construction_budgeter'
        return groups
