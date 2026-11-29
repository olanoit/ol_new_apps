# -*- coding: utf-8 -*-
"""Paso 7 del cierre (cierre de ingresos por obra) y control para cerrar el
periodo (paquete 9, CR-77 y CR-85, punto 6)."""
from odoo import models


class ConstructionAccrualPeriod(models.Model):
    _inherit = 'construction.accrual.period'

    def _accrual_incomes(self):
        self.ensure_one()
        return self.env['construction.accrual.income'].search([('period_id', '=', self.id)])

    def _accrual_step_income(self):
        """Lista de cierres de ingresos del periodo, una fila por obra."""
        self.ensure_one()
        self._accrual_check()
        Income = self.env['construction.accrual.income']
        if self.state != 'closed':
            for project in self._accrual_sites():
                Income._accrual_get_or_create(self, project)
        return {'type': 'ir.actions.act_window',
                'name': self.env._('Cierre de ingresos por obra · %s', self.name),
                'res_model': Income._name, 'view_mode': 'list,form',
                'views': [(False, 'list'), (False, 'form')],
                'domain': [('period_id', '=', self.id)], 'context': {'create': False}}

    def _accrual_close_blockers(self):
        """Cada obra tiene su cierre de ingresos contabilizado o excluido con
        motivo (CR-85, punto 6)."""
        blockers = super()._accrual_close_blockers()
        done = self._accrual_incomes().filtered(
            lambda r: r.state in ('posted', 'excluded')).project_id
        for project in self._accrual_sites():
            if project not in done:
                blockers.append((project, self.env._(
                    'sin cierre de ingresos contabilizado ni excluido')))
        return blockers

    def _accrual_status_values(self, project, progress_by_project):
        values = super()._accrual_status_values(project, progress_by_project)
        income = self._accrual_incomes().filtered(lambda r: r.project_id == project)[:1]
        if income.state in ('posted', 'excluded'):
            values['income_state'] = income.state
        return values


class ConstructionAccrualPeriodStep(models.Model):
    _inherit = 'construction.accrual.period.step'

    def _accrual_available_codes(self):
        return super()._accrual_available_codes() | {'income'}

    def _accrual_step_values(self, period):
        if self.code != 'income':
            return super()._accrual_step_values(period)
        incomes = period._accrual_incomes()
        if not incomes:
            return {'state': 'pending'}
        done = incomes.filtered(lambda r: r.state in ('posted', 'excluded'))
        return {'state': 'done' if len(done) == len(incomes) else 'running',
                'approved': len(done), 'calculated': len(incomes - done)}
