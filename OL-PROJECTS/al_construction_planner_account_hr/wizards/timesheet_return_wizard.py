# -*- coding: utf-8 -*-
from odoo import fields, models


class ConstructionTimesheetReturnWizard(models.TransientModel):
    _name = 'construction.timesheet.return.wizard'
    _description = 'Devolver tareos de obra'

    timesheet_ids = fields.Many2many('construction.site.timesheet', 'construction_timesheet_return_rel',
                                     'wizard_id', 'timesheet_id', string='Tareos')
    reason = fields.Text(string='Motivo')

    def action_confirm(self):
        self.ensure_one()
        self.timesheet_ids.action_return(self.reason)
        return {'type': 'ir.actions.act_window_close'}
