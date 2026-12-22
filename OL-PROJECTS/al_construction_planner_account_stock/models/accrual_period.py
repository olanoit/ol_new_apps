# -*- coding: utf-8 -*-
"""Paso 3 del cierre (consumo de materiales), columna «Consumo» del estado
por obra y pendientes del Inicio (paquete 9, CR-76)."""
from odoo import api, models
from odoo.tools.misc import format_date


class ConstructionAccrualPeriod(models.Model):
    _inherit = 'construction.accrual.period'

    def _accrual_consumptions(self):
        self.ensure_one()
        return self.env['construction.accrual.consumption'].search([('period_id', '=', self.id)])

    def _accrual_on_start(self):
        super()._accrual_on_start()
        Consumption = self.env['construction.accrual.consumption']
        todo = self.env.ref('mail.mail_activity_data_todo', raise_if_not_found=False)
        for project in self._accrual_sites():
            report = Consumption._accrual_get_or_create(self, project)
            # Actividad al coordinador por los reportes por aprobar.
            coordinator = project.construction_coordination_id
            if todo and coordinator and report.state in ('draft', 'to_approve'):
                report.sudo().activity_schedule(
                    activity_type_id=todo.id, user_id=coordinator.id,
                    date_deadline=self.cutoff_date,
                    summary=self.env._('Consumo del mes por aprobar'))

    def _accrual_step_consumption(self):
        self.ensure_one()
        self._accrual_check()
        Consumption = self.env['construction.accrual.consumption']
        if self.state != 'closed':
            for project in self._accrual_sites():
                Consumption._accrual_get_or_create(self, project)
        return {'type': 'ir.actions.act_window', 'name': self.env._('Consumos de obra · %s',
                                                                   self.name),
                'res_model': Consumption._name, 'view_mode': 'list,form',
                'views': [(False, 'list'), (False, 'form')],
                'domain': [('period_id', '=', self.id)], 'context': {'create': False}}

    def _accrual_warehouse_closed(self):
        """¿Ya se hizo el «Cierre mensual de almacén» a la fecha de corte?"""
        self.ensure_one()
        lock = self.company_id.l10n_pe_stock_lock_date \
            if 'l10n_pe_stock_lock_date' in self.company_id._fields else False
        return bool(lock and lock >= self.cutoff_date)

    def _accrual_status_values(self, project, progress_by_project):
        values = super()._accrual_status_values(project, progress_by_project)
        report = self.env['construction.accrual.consumption'].sudo().search(
            [('period_id', '=', self.id), ('project_id', '=', project.id)], limit=1)
        if not report:
            return values
        if report.state == 'approved':
            values.update(consumption_state='approved', consumption_label=self.env._('Aprobado'))
        else:
            values.update(consumption_state='calculated', consumption_label=self.env._(
                'Calculado al %s', format_date(self.env, self.cutoff_date, date_format='dd/MM')))
        return values


class ConstructionAccrualPeriodStep(models.Model):
    _inherit = 'construction.accrual.period.step'

    def _accrual_available_codes(self):
        return super()._accrual_available_codes() | {'consumption'}

    def _accrual_step_values(self, period):
        if self.code != 'consumption':
            return super()._accrual_step_values(period)
        reports = period._accrual_consumptions()
        if not reports:
            return {'state': 'pending'}
        approved = reports.filtered(lambda r: r.state == 'approved')
        return {'state': 'done' if len(approved) == len(reports) else 'running',
                'approved': len(approved), 'calculated': len(reports - approved)}


class ConstructionAccrualHome(models.AbstractModel):
    _inherit = 'construction.accrual.home'

    @api.model
    def _accrual_todo_domains(self, period, sites, flags):
        result = super()._accrual_todo_domains(period, sites, flags)
        if flags.get('approve_consumption') or flags.get('admin'):
            result['consumption_review'] = (
                self.env._('Reportes de consumo por aprobar'), 'construction.accrual.consumption',
                [('project_id', 'in', sites.ids), ('state', '=', 'to_approve'),
                 ('reviewer_ids', 'in', self.env.user.ids)])
        if flags.get('approve_change') or flags.get('admin'):
            result['change_review'] = (
                self.env._('Cambios de material por aprobar'), 'construction.change.order',
                [('project_id', 'in', sites.ids), ('state', '=', 'draft'),
                 ('construction_consumption_id', '!=', False)])
        return result

    @api.model
    def _accrual_period_data(self, period):
        data = super()._accrual_period_data(period)
        if data.get('next_step') and data['next_step']['sequence'] == 3 \
                and period._accrual_warehouse_closed():
            data['next_step']['missing'] = self.env._(
                'El cierre mensual de almacén ya está hecho al %s',
                format_date(self.env, period.cutoff_date))
        return data


class ConstructionAccrualSiteStatus(models.Model):
    _inherit = 'construction.accrual.site.status'

    def _accrual_status_action(self, kind):
        """Paquete 10, CR-95, d: la celda «Consumo» abre el consumo de la
        obra en el periodo."""
        if kind != 'consumption':
            return super()._accrual_status_action(kind)
        report = self.env['construction.accrual.consumption'].search(
            [('period_id', '=', self.period_id.id), ('project_id', '=', self.project_id.id)],
            limit=1)
        if not report:
            return False
        return {'type': 'ir.actions.act_window', 'res_model': report._name, 'res_id': report.id,
                'view_mode': 'form', 'views': [(False, 'form')], 'target': 'current'}
