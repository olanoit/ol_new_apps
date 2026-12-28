# -*- coding: utf-8 -*-
"""Fechas y contratistas entre presupuesto, hoja y plan (paquete 24 de CREVAL,
CR-189): las fechas de presupuestos llegan a CRONOGRAMA por confirmar; una hoja
que se crea con un plan toma de él lo que ya se decidió; «Traer la venta…»
muestra en qué se diferencian; y las tarjetas de la obra (CR-184 y CR-185) abren
la hoja en la celda que falta."""
from odoo import api, fields, models

from odoo.addons.al_construction_planner.models.common import norm
from odoo.addons.al_construction_planner.models.construction_site_calendar import WORK_WEEKS
from odoo.addons.al_project_gantt_base.tools.schedule_engine import WorkDays

from .budget_sheet import (
    CRONOGRAMA, FROM_BUDGET, FROM_PLANNER, FROM_SCHEDULE, OUT_OF_SALE, _sheet_date, text_of,
)
from .project_project import LISTS
from .sheet_work import same_value

DATE_KEYS = ('fixed', 'days', 'pred')
# Lo que se compara entre la hoja y el plan, en el orden de las columnas.
PLAN_KEYS = ('name', 'mode', 'partner', 'fixed', 'days', 'pred', 'site_qty')
# Columna de CRONOGRAMA de cada dato de la regla de «completo».
FIELD_KEYS = {'uom': 'uom', 'qty': 'site_qty', 'start': 'fixed', 'end': 'days',
              'confirmed': 'confirmed', 'cost': 'unit_cost', 'mode': 'mode', 'partner': 'partner'}
# Pestañas cuyos cambios cambian el plan.
DATA_SHEETS = ('sheet_cronograma', 'sheet_armar', 'sheet_insumos', 'sheet_contratas',
               'sheet_presupuesto', 'sheet_obra')


class ProjectProject(models.Model):
    _inherit = 'project.project'

    # ------------------------------------------------------------------
    # De presupuestos a CRONOGRAMA
    # ------------------------------------------------------------------
    @api.model
    def _construction_sheet_work_days(self, values):
        """Los días hábiles que dice OBRA; lo que OBRA no dice, el calendario
        de la obra."""
        site = values.get('site') or self.env.company
        given = {text_of(row[0]): text_of(row[1]) for row in values.get('OBRA') or []
                 if len(row) > 1}
        weeks = {norm(label): value for value, label in
                 self._fields['construction_work_week'].selection}
        week = weeks.get(norm(given.get('Días laborables de la obra') or ''))
        weekdays = set(WORK_WEEKS[week]) if week else site._construction_site_weekdays()
        company = site if site._name == 'res.company' else site.company_id or self.env.company
        works = norm(given.get('Feriados') or '') == norm('Se trabaja')
        days_off = {_sheet_date(row[0]) for row in values.get('DAYS_OFF') or []}
        if not values.get('OBRA') and site._name != 'res.company':
            days_off |= set(site._construction_days_off())
        return WorkDays(lambda day: day.weekday() in weekdays and day not in days_off
                        and (works or not company._construction_is_holiday(day)))

    @api.model
    def _construction_budget_dates(self, partida, calendar):
        """Inicio y días de una partida de PRESUPUESTO, por confirmar. Un fin no
        laborable queda en el último día hábil anterior."""
        start, end = (_sheet_date(partida.get(key)) for key in ('start', 'end'))
        if not start:
            return {}
        start = calendar.on_or_after(start)
        days = calendar.count(start, end) if end and end >= start else 0
        return {'fixed': fields.Date.to_string(start), 'days': str(days) if days else '',
                'confirmed': False, 'date_source': FROM_BUDGET}

    # ------------------------------------------------------------------
    # Del plan a CRONOGRAMA
    # ------------------------------------------------------------------
    def _construction_sheet_items(self, order):
        """{partida o subpartida: su ítem} de lo que la hoja muestra de la obra."""
        Task = self.env['project.task']
        lines = order.order_line.filtered(lambda l: not l.display_type)
        items = {}
        for line, task in Task._construction_partida_by_line(self, lines).items():
            if line.construction_budget_item:
                items[task] = line.construction_budget_item
        rest = Task.search([('project_id', '=', self.id), ('construction_item', '!=', False)])
        for task in rest.sorted(lambda t: (t.construction_item.count('.'), t.construction_item)):
            if task not in items and (task.construction_out_of_sale or task.parent_id in items):
                items[task] = task.construction_item
        return items

    def _construction_schedule_dates(self, order):
        """{ítem: {inicio fijo, días}} de las partidas que ya tienen fechas en el
        Cronograma de una obra con un solo cronograma (paquete 30, CR-222)."""
        if not self.construction_single_schedule or not order:
            return {}
        items = self._construction_sheet_items(order)
        parents = {task.parent_id for task in items}
        company = self.company_id or self.env.company
        names = self.env['construction.space.stage']._task_date_fields()
        calendar, result = self._construction_work_days(), {}
        for task, item in items.items():
            start, end = (company._construction_site_date(task[name]) if name and task[name]
                          else False for name in names)
            if start and task not in parents:
                result[item] = {'fixed': fields.Date.to_string(start),
                                'days': str(max(calendar.count(start, end or start), 1))}
        return result

    def _construction_schedule_from_plan(self, order):
        """{ítem: fila de CRONOGRAMA} con lo que el plan ya tiene: modalidad,
        contratista, fechas de presupuestos o de quien planifica, metrado,
        predecesora, subpartidas y partidas fuera de la venta."""
        plan = self.env['construction.resource.plan'].search([
            ('project_id', '=', self.id), ('state', '=', 'draft')],
            order='id desc', limit=1) or self._construction_current_plan()
        if not plan:
            return {}
        items = self._construction_sheet_items(order)
        dated = self._construction_schedule_dates(order)
        by_item = {item: task for task, item in items.items()}
        parents = {task.parent_id for task in items}
        contractors = {}
        for line in plan.line_ids:
            if line.resource_type == 'contract' and line.partner_id:
                contractors.setdefault(line.task_id, line.partner_id)
        modes = dict(zip(('own', 'labor_contract', 'full_contract'), LISTS['Modalidad']))
        company = self.company_id or self.env.company
        start_field, end_field = self.env['construction.space.stage']._task_date_fields()
        calendar, result = self._construction_work_days(), {}
        for item, task in by_item.items():
            sold = not task.construction_out_of_sale and task.construction_item == item \
                and task.sale_line_id.construction_budget_item == item
            name = task.name or ''
            row = {'mode': modes.get(task.construction_execution_mode, ''),
                   'qty': task.construction_qty or 0.0, 'sold': sold}
            line = task.sale_line_id
            if not sold or not same_value(
                    row['qty'], line.construction_qty_real or line.product_uom_qty):
                row['site_qty'] = row['qty'] or ''
            if not sold:
                row['name'] = name[len(item):].strip() if name.startswith(item) else name
            result[item] = row
            if task.construction_out_of_sale:
                recipe = task.construction_execution_template_id or next(
                    (child.construction_execution_template_id for child in items
                     if child.parent_id == task), task.construction_execution_template_id)
                lines = plan.line_ids.filtered(lambda l, t=task: l.task_id == t)
                row.update(
                    origin=OUT_OF_SALE, apu=recipe.code or '',
                    uom=task._construction_content_uom().name or '',
                    unit_cost=task.construction_unit_cost or (
                        sum(lines.mapped('amount_planned')) / row['qty'] if row['qty'] else ''))
            if task in parents:
                # Lo demás lo dicen sus subpartidas.
                continue
            if contractors.get(task):
                row['partner'] = contractors[task].construction_sheet_name
            pred = next((code for code, other in by_item.items()
                         if other in task.depend_on_ids), '')
            if item in dated:
                row.update(dated[item], pred='', date_source=FROM_SCHEDULE,
                           confirmed=task.construction_dates_confirmed)
                continue
            source = task.construction_date_source
            start, end = (company._construction_site_date(task[name]) if name and task[name]
                          else False for name in (start_field, end_field))
            if source in ('budget', 'planner') and start:
                row.update({
                    'pred': pred, 'fixed': '' if pred else fields.Date.to_string(start),
                    'days': str(max(calendar.count(start, end or start), 1)),
                    'confirmed': task.construction_dates_confirmed,
                    'date_source': FROM_BUDGET if source == 'budget' else FROM_PLANNER})
        return result

    def _construction_plan_differences(self, order, schedule):
        """Lo que el plan dice distinto de la hoja: filas para la vista previa
        de «Traer la venta…», siempre sin marcar."""
        headers = {key: header for key, header, _kind, _width in CRONOGRAMA}
        result = []
        dated = self._construction_schedule_dates(order)
        for item, planned in sorted(self._construction_schedule_from_plan(order).items()):
            row = schedule.get(item)
            if not row:
                record = {key: text_of(planned.get(key)) for key in PLAN_KEYS + (
                    'date_source', *(('uom', 'apu') if planned.get('apu') else ('uom', 'unit_cost')))
                          if text_of(planned.get(key))}
                record['item'] = item
                if planned.get('confirmed'):
                    record['confirmed'] = 'TRUE'
                result.append({
                    'id': 'plan|%s' % item, 'code': item, 'kind': 'new', 'marked': False,
                    'record': record, 'rows': [record], 'differs': [], 'row': None, 'info': [],
                    'label': self.env._('%(item)s %(name)s: está en el plan y no en la hoja',
                                        item=item, name=planned.get('name') or '')})
                continue
            # Las del Cronograma ya se pusieron al día al abrir la hoja.
            wanted = {key: planned.get(key) for key in PLAN_KEYS
                      if key != 'name' and not (item in dated and key in DATE_KEYS)}
            if text_of(row.get('site_qty')) and not text_of(wanted.get('site_qty')):
                wanted['site_qty'] = planned['qty']
            differs = [key for key, value in wanted.items()
                       if text_of(value) and not same_value(value, row.get(key))]
            record = {key: text_of(wanted[key]) for key in differs}
            if any(key in DATE_KEYS for key in differs):
                record['date_source'] = planned['date_source']
                record['confirmed'] = 'TRUE' if planned.get('confirmed') else 'FALSE'
                if 'pred' in differs:
                    record['fixed'] = ''
            if differs:
                result.append({
                    'id': 'plan|%s' % item, 'code': item, 'kind': 'change', 'marked': False,
                    'record': record, 'rows': [record], 'differs': differs, 'info': [],
                    'row': row['_row'] - 1, 'label': self.env._(
                        '%(item)s en el plan: %(changes)s', item=item, changes='; '.join(
                            '%s %s → %s' % (headers[key],
                                            text_of(row.get(key)) or self.env._('(vacío)'),
                                            record[key]) for key in differs))})
        return result

    # ------------------------------------------------------------------
    # Tarjetas de la obra (CR-184 y CR-185)
    # ------------------------------------------------------------------
    def _construction_plan_document(self):
        """La hoja de planificación vigente de la obra."""
        self.ensure_one()
        return self.env['documents.document'].search([
            ('construction_project_id', '=', self.id), ('construction_budget_role', '=', 'plan'),
            ('construction_source_id', '=', False), ('handler', '=', 'spreadsheet')], limit=1)

    def _construction_content_sheet_changed(self):
        changed = super()._construction_content_sheet_changed()
        document = self._construction_plan_document()
        return changed or bool(document and document._construction_changed_since_send())

    def action_construction_content_open(self, task_id, part, field=False):
        action = super().action_construction_content_open(task_id, part, field)
        if not self._construction_by_content():
            return action
        task = self.env['project.task'].browse(task_id).exists()
        action = self.action_construction_open_plan_sheet()
        # sudo: solo se toma el ítem de la venta de la partida.
        item = task.construction_item or task.sudo().sale_line_id.construction_budget_item
        action['params'] = dict(action.get('params') or {}, construction_cell={
            'item': item or '', 'key': FIELD_KEYS.get(field, 'name'),
            'apu': part in ('materials', 'labor') and field in ('materials', 'labor')})
        return action

    def _construction_confirm_dates(self, tasks):
        super()._construction_confirm_dates(tasks)
        document = self._construction_plan_document()
        items = [task.construction_item or task.sale_line_id.construction_budget_item
                 for task in tasks]
        if document and any(items):
            # sudo: solo se anota qué casillas marcar cuando la hoja se abra.
            document.sudo().construction_confirm_items = ','.join(sorted(
                set(filter(None, items + (document.construction_confirm_items or '').split(',')))))

    def _construction_ordered_items(self):
        """Ítems de las partidas cuya contrata ya tiene orden o avance."""
        self.ensure_one()
        lines = self._construction_current_plan().line_ids.filtered(lambda line: line.resource_type == 'contract' and any(
            one.qty_requested or one.qty_executed for one in line | line.previous_line_id))
        return sorted({task.construction_item or task.sale_line_id.construction_budget_item
                       for task in lines.task_id} - {False})


class DocumentsDocument(models.Model):
    _inherit = 'documents.document'

    construction_confirm_items = fields.Text(
        string='Fechas confirmadas fuera de la hoja', readonly=True, copy=False,
        help='Ítems cuya casilla «Confirmada» se marca al abrir la hoja.')

    def _get_spreadsheet_metadata(self, access_token=None):
        data = super()._get_spreadsheet_metadata(access_token)
        # sudo: solo se lee qué casillas marcar.
        items = self.sudo().construction_confirm_items or ''
        data['construction_confirm_items'] = [item for item in items.split(',') if item]
        if self.construction_budget_role == 'plan':
            # sudo: solo el ítem y las fechas de las partidas de la obra de la hoja.
            site_sudo = self.sudo().construction_project_id
            data['construction_schedule_dates'] = site_sudo._construction_schedule_dates(
                site_sudo.construction_sale_order_id)
            if site_sudo.construction_single_schedule:
                data['construction_site_dates'] = {
                    label: fields.Date.to_string(day) for label, day in (
                        ('Inicio de la obra', site_sudo.date_start),
                        ('Fin de la obra', site_sudo.date)) if day}
        return data

    def construction_confirmed_in_sheet(self):
        """La hoja ya marcó las casillas pendientes."""
        self.ensure_one()
        self.check_access('write')
        self.construction_confirm_items = False
        return True
