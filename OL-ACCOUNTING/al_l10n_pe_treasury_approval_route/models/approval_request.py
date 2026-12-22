# -*- coding: utf-8 -*-
from odoo import models
from odoo.exceptions import UserError


class ApprovalRequest(models.Model):
    _inherit = 'approval.request'

    def action_approve(self, approver=None):
        """Quien prepara la programación no la aprueba en ningún tramo, aunque
        la haya enviado otra persona."""
        if not self.env.su:
            for request in self.filtered(
                    lambda r: r.construction_res_model == 'l10n_pe.treasury.payment.plan'):
                # sudo: quien aprueba puede no leer la programación.
                plan_sudo = request.sudo()._construction_origin()
                if plan_sudo and plan_sudo.user_id == self.env.user:
                    raise UserError(self.env._(
                        'Quien prepara la programación no puede aprobarla.'))
        return super().action_approve(approver=approver)
