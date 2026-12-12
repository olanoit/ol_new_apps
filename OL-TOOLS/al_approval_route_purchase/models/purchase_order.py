# -*- coding: utf-8 -*-
"""La orden de compra en la tabla de rutas (paquete 1.32, M132-03).

Se apoya en el flujo nativo: ``_approval_allowed`` decide si la orden se
confirma o queda «Por aprobar»; con el motor «Aprobaciones» lo decide la tabla
de rutas, y la solicitud aprobada llama a ``button_approve`` con la marca del
servidor. Con el otro motor no interviene."""
from odoo import models
from odoo.exceptions import UserError


class PurchaseOrder(models.Model):
    _name = 'purchase.order'
    _inherit = ['purchase.order', 'approval.route.mixin']

    _construction_approval_document_type = 'purchase_order'
    _construction_approval_pending_state = 'to approve'

    def _approval_route_managed(self):
        """La orden se aprueba con la tabla de rutas. La que ya espera termina
        con el motor con que se envió."""
        self.ensure_one()
        # Las órdenes de servicio de una contrata se controlan al asignarla y
        # al valorizar, como en el control de presupuesto.
        if 'construction_is_service_order' in self._fields and self.construction_is_service_order:
            return False
        if self.state == 'to approve':
            return self.construction_approval_engine == 'approvals'
        return self.company_id.construction_approval_engine == 'approvals'

    def _approval_route_ladder(self):
        self.ensure_one()
        # sudo: quien compra no administra la tabla de rutas, solo la consulta.
        return self.env['construction.approval.route'].sudo()._construction_ladder(
            self.company_id, self._construction_approval_document_type,
            self._construction_approval_values())

    def _approval_allowed(self):
        self.ensure_one()
        if not self._approval_route_managed():
            return super()._approval_allowed()
        if self._construction_is_approval_granted():
            return True
        # En espera, solo la libera su solicitud.
        return self.state != 'to approve' and not self._approval_route_ladder()

    def button_confirm(self):
        drafts = self.filtered(lambda o: o.state in ('draft', 'sent'))
        res = super().button_confirm()
        waiting = drafts.filtered(
            lambda o: o.state == 'to approve'
            and o.company_id.construction_approval_engine == 'approvals')
        waiting._construction_set_approval_engine()
        for order in waiting.filtered(lambda o: o._approval_route_managed()):
            order._construction_submit_approval()
        return res

    def button_cancel(self):
        res = super().button_cancel()
        self._construction_cancel_open_approvals()
        return res

    def button_draft(self):
        res = super().button_draft()
        self._construction_cancel_open_approvals()
        return res

    def write(self, vals):
        # El estado es de solo lectura en la vista: escrito a mano confirmaría
        # la orden sin su ruta.
        if vals.get('state') == 'purchase' and not self.env.su:
            blocked = self.filtered(
                lambda o: o.state != 'purchase' and not o._approval_allowed()
                and o._approval_route_managed())
            if blocked:
                raise UserError(self.env._(
                    '%s necesita la aprobación de su ruta para confirmarse.',
                    ', '.join(blocked.mapped('name'))))
        return super().write(vals)

    # ------------------------------------------------------------------
    # Ruta
    # ------------------------------------------------------------------
    def _construction_approval_values(self):
        self.ensure_one()
        return {'all': {'percent': 0.0, 'amount': self.amount_total_cc}}

    def _construction_approval_info(self):
        self.ensure_one()
        lines = self.order_line.filtered(lambda l: not l.display_type)
        return {
            'values': self._construction_approval_values(),
            'amount': self.amount_total_cc,
            'reason': '',
            'lines': [{
                'product_id': line.product_id.id,
                'description': line.name,
                'quantity': line.product_qty,
                'product_uom_id': line.product_uom_id.id,
                'route_subtotal': line.price_subtotal / (self.currency_rate or 1.0),
            } for line in lines],
            'extra_vals': {'partner_id': self.partner_id.id},
        }

    def _construction_approval_granted(self, request):
        self.ensure_one()
        # La orden «Por aprobar» se puede editar: lo aprobado es el monto que
        # se envió.
        if self._construction_awaiting_approval() and self.company_currency_id.compare_amounts(
                self.amount_total_cc, request.construction_amount) > 0:
            raise UserError(self.env._(
                'El monto de %(order)s subió de %(sent)s a %(now)s después de enviarse. '
                'Rechácela para que se envíe de nuevo.', order=self.name,
                sent=self.company_currency_id.format(request.construction_amount),
                now=self.company_currency_id.format(self.amount_total_cc)))
        return super()._construction_approval_granted(request)

    def _construction_approval_release(self):
        self.button_approve()
