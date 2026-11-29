# -*- coding: utf-8 -*-
"""Motivo de «Reabrir» y de «Cambiar la fecha de corte» del periodo de
cierre del devengado (paquete 9, CR-85). El motivo queda en el historial."""
from odoo import fields, models
from odoo.exceptions import UserError


class ConstructionAccrualReasonWizard(models.TransientModel):
    _name = 'construction.accrual.reason.wizard'
    _description = 'Motivo de un cambio en el periodo de cierre'

    period_id = fields.Many2one('construction.accrual.period', required=True,
                                ondelete='cascade')
    kind = fields.Selection([('reopen', 'Reabrir'), ('cutoff', 'Fecha de corte'),
                             ('exclude', 'Excluir del cierre de ingresos')], required=True)
    income_ids = fields.Many2many('construction.accrual.income',
                                  'construction_accrual_income_exclude_rel', 'wizard_id',
                                  'income_id', string='Obras')
    cutoff_date = fields.Date(string='Nueva fecha de corte')
    reason = fields.Text(string='Motivo')

    def action_confirm(self):
        self.ensure_one()
        if not (self.reason or '').strip():
            raise UserError(self.env._('Escriba el motivo.'))
        if self.kind == 'reopen':
            self.period_id._accrual_reopen(self.reason)
        elif self.kind == 'exclude':
            self.income_ids.action_exclude(self.reason)
        else:
            self.period_id._accrual_set_cutoff(self.cutoff_date, self.reason)
        return {'type': 'ir.actions.act_window_close'}
