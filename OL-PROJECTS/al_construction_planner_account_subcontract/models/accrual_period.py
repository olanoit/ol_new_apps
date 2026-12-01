# -*- coding: utf-8 -*-
"""Paso 4 del cierre (contratas) y columna «Contratas» del estado por obra
(paquete 9, CR-78)."""
from odoo import api, models
from odoo.tools.misc import format_date


class ConstructionAccrualPeriod(models.Model):
    _inherit = 'construction.accrual.period'

    def _accrual_contracts(self, create=True):
        self.ensure_one()
        Contract = self.env['construction.accrual.contract']
        record = Contract.search([('period_id', '=', self.id)], limit=1)
        if not record and create:
            # sudo: el documento del periodo lo crea el sistema.
            record = Contract.sudo().create({'period_id': self.id}).sudo(False)
        return record

    def _accrual_on_start(self):
        super()._accrual_on_start()
        self._accrual_contracts()._accrual_compute()

    def _accrual_step_contracts(self):
        self.ensure_one()
        self._accrual_check()
        record = self._accrual_contracts()
        if record.state == 'draft' and not record.line_ids and self.state != 'closed':
            record._accrual_compute()
        return {'type': 'ir.actions.act_window', 'res_model': record._name, 'res_id': record.id,
                'view_mode': 'form', 'views': [(False, 'form')], 'target': 'current'}

    def _accrual_status_values(self, project, progress_by_project):
        values = super()._accrual_status_values(project, progress_by_project)
        record = self._accrual_contracts(create=False)
        lines = record.line_ids.filtered(lambda l: l.project_id == project)
        if not lines:
            return values
        last = max(lines.mapped('last_valuation_cutoff'), default=False)
        if any(lines.mapped('amount_after')):
            label = self.env._('Calculado por el sistema · valorizado al %s',
                               format_date(self.env, last, date_format='dd/MM')) if last \
                else self.env._('Calculado por el sistema · sin valorización aprobada')
            values.update(contracts_state='calculated', contracts_label=label)
        else:
            values.update(contracts_state='approved', contracts_label=self.env._('Aprobado'))
        return values


class ConstructionAccrualPeriodStep(models.Model):
    _inherit = 'construction.accrual.period.step'

    def _accrual_available_codes(self):
        return super()._accrual_available_codes() | {'contracts'}

    def _accrual_step_values(self, period):
        if self.code != 'contracts':
            return super()._accrual_step_values(period)
        record = period._accrual_contracts(create=False)
        if not record or not record.line_ids:
            return {'state': 'pending'}
        orders = record.line_ids.order_id
        calculated = record.line_ids.filtered('amount_after').order_id
        return {'state': 'done' if record.state == 'posted' else 'running',
                'approved': len(orders - calculated), 'calculated': len(calculated)}


class ConstructionAccrualHome(models.AbstractModel):
    _inherit = 'construction.accrual.home'

    @api.model
    def _accrual_todo_domains(self, period, sites, flags):
        result = super()._accrual_todo_domains(period, sites, flags)
        if flags.get('approve_closing') or flags.get('admin'):
            result['contracts_review'] = (
                self.env._('Devengo de contratas por revisar'), 'construction.accrual.contract',
                [('period_id', '=', period.id), ('state', '=', 'draft'),
                 ('line_ids', '!=', False)])
        return result


class ConstructionAccrualSiteStatus(models.Model):
    _inherit = 'construction.accrual.site.status'

    def _accrual_status_action(self, kind):
        """Paquete 10, CR-95, d: la celda «Contratas» abre el devengo de
        contratas de la obra en el periodo."""
        if kind != 'contracts':
            return super()._accrual_status_action(kind)
        record = self.period_id._accrual_contracts(create=False)
        if not record:
            return False
        return {
            'type': 'ir.actions.act_window',
            'name': self.env._('Devengo de contratas · %s', self.project_id.display_name),
            'res_model': 'construction.accrual.contract.line', 'view_mode': 'list',
            'views': [(False, 'list')],
            'domain': [('accrual_id', '=', record.id), ('project_id', '=', self.project_id.id)],
            'context': {'create': False},
        }
