# -*- coding: utf-8 -*-
"""Paso 2 del cierre (costo de personal) y columna «Tareo» del estado por
obra (paquete 9, CR-75 y CR-86), por los ganchos del periodo."""
from odoo import api, models
from odoo.tools.misc import format_date

from .site_timesheet import APPROVED_STATES


class ConstructionAccrualPeriod(models.Model):
    _inherit = 'construction.accrual.period'

    def _accrual_labor(self, create=True):
        self.ensure_one()
        Labor = self.env['construction.accrual.labor']
        labor = Labor.search([('period_id', '=', self.id)], limit=1)
        if not labor and create:
            # sudo: el documento del periodo lo crea el sistema.
            labor = Labor.sudo().create({'period_id': self.id}).sudo(False)
        return labor

    def _accrual_on_start(self):
        super()._accrual_on_start()
        # Los tareos del periodo de planilla que contiene el corte, para que
        # la obra los revise; y el costo de personal calculado.
        Timesheet = self.env['construction.site.timesheet']
        for project in self._accrual_sites():
            Timesheet._accrual_get_or_create(project, self.cutoff_date)
        self._accrual_labor()._accrual_compute()

    def _accrual_step_labor(self):
        self.ensure_one()
        self._accrual_check()
        labor = self._accrual_labor()
        if labor.state == 'draft' and not labor.line_ids and self.state != 'closed':
            labor._accrual_compute()
        return {'type': 'ir.actions.act_window', 'res_model': labor._name, 'res_id': labor.id,
                'view_mode': 'form', 'views': [(False, 'form')], 'target': 'current'}

    def _accrual_status_values(self, project, progress_by_project):
        values = super()._accrual_status_values(project, progress_by_project)
        values.update(self._accrual_tareo_status(project))
        return values

    def _accrual_tareo_status(self, project):
        """Celda «Tareo»: verde si lo aprobado llega al corte; ámbar con la
        fecha del último tareo aprobado; gris sin tareos."""
        self.ensure_one()
        # sudo: lectura de los tareos de la obra para el estado del cierre.
        Timesheet_sudo = self.env['construction.site.timesheet'].sudo()
        last = Timesheet_sudo.search([('project_id', '=', project.id),
                                      ('state', 'in', APPROVED_STATES),
                                      ('date_from', '<=', self.cutoff_date)],
                                     order='date_to desc', limit=1)
        if last and last.date_to >= self.cutoff_date:
            return {'tareo_state': 'approved', 'tareo_label': self.env._('Aprobado')}
        if last:
            return {'tareo_state': 'calculated', 'tareo_label': self.env._(
                'Aprobado al %s',
                format_date(self.env, last.date_to, date_format='dd/MM'))}
        if Timesheet_sudo.search_count([('project_id', '=', project.id),
                                        ('date_from', '<=', self.cutoff_date),
                                        ('date_to', '>=', self.date_from)]):
            return {'tareo_state': 'calculated',
                    'tareo_label': self.env._('Calculado al %s', format_date(self.env, self.cutoff_date, date_format='dd/MM'))}
        return {}


class ConstructionAccrualPeriodStep(models.Model):
    _inherit = 'construction.accrual.period.step'

    def _accrual_available_codes(self):
        return super()._accrual_available_codes() | {'labor'}

    def _accrual_step_values(self, period):
        if self.code != 'labor':
            return super()._accrual_step_values(period)
        labor = period._accrual_labor(create=False)
        if not labor or not labor.line_ids:
            return {'state': 'pending'}
        projects = labor.line_ids.project_id
        calculated = labor.line_ids.filtered('hours_calculated').project_id
        return {'state': 'done' if labor.state == 'posted' else 'running',
                'approved': len(projects - calculated), 'calculated': len(calculated)}


class ConstructionAccrualHome(models.AbstractModel):
    _inherit = 'construction.accrual.home'

    @api.model
    def _accrual_todo_domains(self, period, sites, flags):
        result = super()._accrual_todo_domains(period, sites, flags)
        if flags.get('approve_tareo') or flags.get('admin'):
            result['timesheet_review'] = (
                self.env._('Tareos por aprobar'), 'construction.site.timesheet',
                [('project_id', 'in', sites.ids), ('state', '=', 'to_approve'),
                 ('reviewer_ids', 'in', self.env.user.ids)])
            if self.env.user.has_group('hr.group_hr_user'):
                result['timesheet_apply'] = (
                    self.env._('Tareos por aplicar'), 'construction.site.timesheet',
                    [('project_id', 'in', sites.ids), ('state', '=', 'approved')])
        return result


class ConstructionAccrualSiteStatus(models.Model):
    _inherit = 'construction.accrual.site.status'

    def _accrual_status_action(self, kind):
        """Paquete 10, CR-95, d: la celda «Tareo» abre los tareos de la obra
        que tocan el periodo."""
        if kind != 'tareo':
            return super()._accrual_status_action(kind)
        period = self.period_id
        return {
            'type': 'ir.actions.act_window',
            'name': self.env._('Tareo de obra · %s', self.project_id.display_name),
            'res_model': 'construction.site.timesheet', 'view_mode': 'list,form',
            'views': [(False, 'list'), (False, 'form')],
            'domain': [('project_id', '=', self.project_id.id),
                       ('date_from', '<=', period.cutoff_date),
                       ('date_to', '>=', period.date_from)],
            'context': {'create': False},
        }
