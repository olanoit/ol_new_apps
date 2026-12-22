# -*- coding: utf-8 -*-
"""El requerimiento de compra masiva de una obra en la tabla de rutas (paquete
23 de CREVAL, CR-183). Con el motor anterior lo aprueba su «Aprobador»."""
from odoo import models
from odoo.exceptions import UserError


class PurchaseRequest(models.Model):
    _name = 'purchase.request'
    _inherit = ['purchase.request', 'construction.approval.roles.mixin']

    _construction_approval_document_type = 'purchase_request'
    _construction_approval_buttons = True

    def _construction_project(self):
        self.ensure_one()
        return self.construction_site_id or self.construction_plan_id.project_id

    def _construction_by_routes(self):
        """La compra masiva de un plan. La que nace de un requerimiento de
        obra ya trae su aprobación."""
        return self._construction_routes_apply().filtered('construction_plan_id')

    def _al_notify_approver(self):
        # La actividad la recibe el aprobador de la ruta.
        return super(PurchaseRequest, self.filtered(
            lambda r: not r.construction_approval_id))._al_notify_approver()

    def button_to_approve(self):
        drafts = self.filtered(lambda r: r.state == 'draft' and r.construction_plan_id)
        drafts._construction_set_approval_engine()
        for request in drafts._construction_uses_approvals():
            request._construction_project()._construction_check_manager()
        # El estado va primero: quien pide y cumple su tramo libera el documento.
        res = super().button_to_approve()
        drafts._construction_uses_approvals()._construction_submit_approval()
        return res

    def _al_check_state_change(self, state):
        waiting = self.filtered(
            lambda r: r.state == 'to_approve' and r.state != state and r.construction_approval_id)
        if waiting and state in ('approved', 'rejected') \
                and not self._construction_is_approval_granted():
            raise UserError(self.env._(
                '%s se aprueba con su solicitud de aprobación.',
                ', '.join(waiting.mapped('name'))))
        return super()._al_check_state_change(state)

    def button_draft(self):
        waiting = self.filtered(lambda r: r.state == 'to_approve')
        res = super().button_draft()
        waiting._construction_cancel_open_approvals()
        return res

    def _construction_approval_info(self):
        self.ensure_one()
        amount = self.currency_id._convert(
            self.estimated_cost, self.company_id.currency_id, self.company_id,
            self.date_start) if self.currency_id else self.estimated_cost
        return {
            'values': {'all': {'percent': 0.0, 'amount': amount}},
            'amount': amount,
            'percent': 0.0,
            'reason': self.description or '',
            'lines': [{
                'product_id': line.product_id.id,
                'description': line.name,
                'quantity': line.product_qty,
                'product_uom_id': line.product_uom_id.id,
            } for line in self.line_ids if not line.cancelled],
        }

    def _construction_approval_release(self):
        # sudo: el aprobador de la ruta no aprueba compras por su grupo.
        self.sudo().button_approved()

    def _construction_approval_back(self):
        self.sudo().button_rejected()
