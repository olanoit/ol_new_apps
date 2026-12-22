# -*- coding: utf-8 -*-
from odoo import models


class ApprovalRequest(models.Model):
    _inherit = 'approval.request'

    def action_approve(self, approver=None):
        """Si las existencias cambiaron desde la solicitud, el ajuste no se
        aprueba: vuelve a conteo y se avisa a quien iba a aprobar."""
        returned = self.browse()
        for request in self.filtered(
                lambda r: r.construction_res_model == 'stock.inventory.approval'
                and r.request_status == 'pending'
                and (r._construction_active_approvers(self.env.user)
                     or r._construction_active_backups(self.env.user))):
            # sudo: quien aprueba puede no leer el inventario; le toca este tramo.
            origin_sudo = request.sudo()._construction_origin()
            if origin_sudo and origin_sudo._outdated_lines():
                origin_sudo._return_outdated()
                returned |= request
        rest = self - returned
        res = super(ApprovalRequest, rest).action_approve(approver=approver) if rest else None
        if not returned:
            return res
        return {
            'type': 'ir.actions.client',
            'tag': 'display_notification',
            'params': {
                'title': self.env._('El ajuste volvió a conteo'),
                'message': self.env._(
                    'Las existencias cambiaron desde la solicitud: %s no se aplicó.',
                    ', '.join(returned.sudo().mapped('construction_origin_name'))),
                'type': 'warning',
                'sticky': True,
                'next': {'type': 'ir.actions.client', 'tag': 'soft_reload'},
            },
        }
