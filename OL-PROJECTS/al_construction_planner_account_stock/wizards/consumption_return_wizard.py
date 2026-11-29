# -*- coding: utf-8 -*-
from odoo import fields, models


class ConstructionConsumptionReturnWizard(models.TransientModel):
    _name = 'construction.consumption.return.wizard'
    _description = 'Devolver reportes de consumo'

    consumption_ids = fields.Many2many('construction.accrual.consumption',
                                       'construction_consumption_return_rel', 'wizard_id',
                                       'consumption_id', string='Reportes')
    reason = fields.Text(string='Motivo')

    def action_confirm(self):
        self.ensure_one()
        self.consumption_ids.action_return(self.reason)
        return {'type': 'ir.actions.act_window_close'}
