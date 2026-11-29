# -*- coding: utf-8 -*-
from odoo import fields, models
from odoo.exceptions import UserError

from ..models.hr_tareaje import UNAPPROVED_CONFIRMED


class ConstructionTareajeApplyWizard(models.TransientModel):
    _name = 'construction.tareaje.apply.wizard'
    _description = 'Aplicar el tareaje con tareos de obra sin aprobar'

    tareaje_ids = fields.Many2many('hr.tareaje.manager', 'construction_tareaje_apply_rel',
                                   'wizard_id', 'tareaje_id', string='Tareajes')
    timesheet_names = fields.Text(string='Tareos de obra sin aprobar', readonly=True)
    reason = fields.Text(string='Motivo')

    def action_confirm(self):
        self.ensure_one()
        if not (self.reason or '').strip():
            raise UserError(self.env._('Escriba el motivo para aplicar el tareaje igual.'))
        for tareaje in self.tareaje_ids:
            tareaje.message_post(body=self.env._(
                'Aplicado con tareos de obra sin aprobar. Motivo: %s', self.reason))
        self.tareaje_ids.with_context(
            construction_unapproved_confirmed=UNAPPROVED_CONFIRMED).action_close()
        return {'type': 'ir.actions.act_window_close'}
