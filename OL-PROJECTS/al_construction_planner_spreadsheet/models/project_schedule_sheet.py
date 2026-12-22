# -*- coding: utf-8 -*-
"""Pestaña «CRONOGRAMA DE PROJECT» de la hoja de presupuesto (paquete 20,
CR-163). Los cambios de la hoja viven en revisiones que solo aplica el
navegador: la cotización guarda el cronograma y la hoja, al abrirse, pone o
actualiza la pestaña si la suya no es la de la última carga."""
import calendar as months
from datetime import timedelta

from odoo import api, fields, models
from odoo.tools import SQL

from .project_project import DATE_FORMAT, HEADER_STYLE, TITLE_STYLE
from .sheet_keys import KEYS_SHEET

PROJECT_SHEET = 'CRONOGRAMA DE PROJECT'
PROJECT_SHEET_ID = 'sheet_cronograma_project'
#: Marca de _CLAVES con el instante de la carga que muestra la pestaña.
PROJECT_MARK = 'load:stamp'
BOLD_STYLE = 7
COLUMNS = ('N°', 'Tipo', 'Tarea', 'Días', 'Comienzo', 'Fin', 'Predecesoras')
WIDTHS = (50, 90, 420, 60, 100, 100, 160)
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

    def _construction_schedule_sheet(self):
        """La pestaña, con el formato de datos de la hoja de cálculo."""
        self.ensure_one()
        data = self.construction_schedule_data
        links = sum(len(row['links']) for row in data['rows'])
        cells = {'A1': self.env._(
            'Cronograma de Project · %(file)s · cargado el %(day)s · %(rows)s filas · '
            '%(links)s vínculos', file=self.construction_schedule_filename,
            day=self._construction_schedule_day(), rows=len(data['rows']), links=links)}
        styles, formats = {'A1': TITLE_STYLE}, {}
        for index, header in enumerate(COLUMNS):
            cells['%s2' % 'ABCDEFG'[index]] = header
            styles['%s2' % 'ABCDEFG'[index]] = HEADER_STYLE
        for number, row in enumerate(data['rows'], start=3):
            kind = self.env._('Título') if row['summary'] else \
                self.env._('Actividad') if row['days'] else self.env._('Hito')
            # Un nombre que empieza como fórmula se escribe como texto.
            name = row['name'].lstrip('=+-@ ') if row['name'][:1] in '=+-@' else row['name']
            values = (row['number'], kind, name, row['days'], row['start'], row['end'],
                      row['preds'])
            for letter, value in zip('ABCDEFG', values):
                if value not in (None, False, ''):
                    cells['%s%s' % (letter, number)] = str(value)
            if row['summary']:
                styles['A%s:G%s' % (number, number)] = BOLD_STYLE
            if row['level'] > 1:
                formats['C%s' % number] = '"%s"@' % ('   ' * (row['level'] - 1))
        last = len(data['rows']) + 2
        formats['E3:F%s' % last] = DATE_FORMAT
        formats['G3:G%s' % last] = '@'
        return {'id': PROJECT_SHEET_ID, 'name': PROJECT_SHEET, 'colNumber': len(COLUMNS),
                'rowNumber': last + 10, 'cells': cells, 'styles': styles, 'formats': formats,
                'cols': {str(index): {'size': size} for index, size in enumerate(WIDTHS)},
                'panes': {'xSplit': 0, 'ySplit': 2}}


class ProjectProject(models.Model):
    _inherit = 'project.project'

    @api.model
    def _construction_sheet_styles(self):
        return dict(super()._construction_sheet_styles(), **{str(BOLD_STYLE): {'bold': True}})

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
                        if ref.startswith('B') and value == PROJECT_MARK]:
                for letter in 'ABC':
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
        data['construction_schedule_stamp'] = \
            order_sudo._construction_schedule_stamp() if order_sudo else 0
        return data

    def construction_schedule_take(self, stamp):
        """La hoja pide la pestaña de la carga ``stamp`` para escribirla.

        :return: ``{'sheet', 'styles', 'obra'}``, o ``False`` si otra persona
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
        return {
            'sheet': order_sudo._construction_schedule_sheet(),
            'styles': self.env['project.project']._construction_sheet_styles(),
            'obra': {order_sudo._fields[name].string: fields.Date.to_string(order_sudo[name])
                     for name in ('construction_date_start', 'construction_date_end')
                     if order_sudo[name]},
        }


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
