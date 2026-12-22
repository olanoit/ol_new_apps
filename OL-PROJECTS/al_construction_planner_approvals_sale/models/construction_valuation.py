# -*- coding: utf-8 -*-
"""La valorización al cliente pide su aprobación antes de enviarse (paquete 23
de CREVAL, CR-183, punto 13). Sin ruta, se envía como siempre."""
from odoo import api, fields, models
from odoo.exceptions import UserError

SENDABLE = ('draft', 'observed')


class ConstructionValuation(models.Model):
    _name = 'construction.valuation'
    _inherit = ['construction.valuation', 'construction.approval.mixin']

    _construction_approval_document_type = 'valuation'
    _construction_approval_buttons = True

    # Lo aprobado es el monto que se vio: si cambia, se aprueba otra vez.
    construction_send_approved = fields.Boolean(
        string='Aprobada para enviar', readonly=True, copy=False, tracking=True)
    construction_send_waiting = fields.Boolean(
        string='Espera aprobación para enviarse', compute='_compute_construction_send_waiting')
    construction_send_can_request = fields.Boolean(compute='_compute_construction_send_waiting')

    def _construction_route_amount(self):
        self.ensure_one()
        return self.currency_id._convert(
            self.amount_net, self.company_id.currency_id, self.company_id,
            fields.Date.context_today(self))

    def _construction_needs_send_approval(self):
        self.ensure_one()
        if self.state not in SENDABLE:
            return False
        if self.construction_approval_id:
            return True
        if self.company_id.construction_approval_engine != 'approvals':
            return False
        if self.construction_send_approved:
            # sudo: quien envía puede no leer la solicitud.
            last_sudo = self.sudo().construction_approval_ids[:1]
            return self.company_id.currency_id.compare_amounts(
                last_sudo.construction_amount, self._construction_route_amount()) != 0
        # sudo: quien envía no administra las rutas.
        return bool(self.env['construction.approval.route'].sudo()._construction_ladder(
            self.company_id, 'valuation', self._construction_approval_info()['values'], self))

    @api.depends('state', 'amount_net', 'construction_send_approved')
    @api.depends_context('uid')
    def _compute_construction_send_waiting(self):
        for valuation in self:
            waiting = valuation._construction_needs_send_approval()
            valuation.construction_send_waiting = waiting
            valuation.construction_send_can_request = \
                waiting and not valuation.construction_approval_id

    def action_construction_request_approval(self):
        for valuation in self:
            valuation.check_access('write')
            if not valuation.construction_send_can_request:
                raise UserError(self.env._(
                    '%s no tiene una aprobación por solicitar.', valuation.display_name))
            valuation._construction_project()._construction_check_manager()
        self._construction_set_approval_engine()
        self._construction_submit_approval()
        return True

    def action_send(self):
        for valuation in self.filtered('construction_send_waiting'):
            if valuation.construction_approval_id:
                raise UserError(self.env._(
                    'La valorización %(name)s espera su aprobación: %(todo)s',
                    name=valuation.display_name,
                    todo=valuation.construction_approval_todo or ''))
            raise UserError(self.env._(
                'La valorización %s se aprueba antes de enviarla: use «Solicitar aprobación».',
                valuation.display_name))
        return super().action_send()

    def _action_observe(self, reason):
        res = super()._action_observe(reason)
        # Lo corregido después de una observación se aprueba otra vez.
        # sudo: la marca la lleva el sistema.
        self.sudo().construction_send_approved = False
        return res

    def _construction_approval_info(self):
        self.ensure_one()
        amount = self._construction_route_amount()
        return {'values': {'all': {'percent': 0.0, 'amount': amount}}, 'amount': amount,
                'percent': 0.0, 'reason': '', 'lines': []}

    def _construction_awaiting_approval(self):
        self.ensure_one()
        return self.state in SENDABLE

    def _construction_approval_granted(self, request):
        self.ensure_one()
        if self.state in SENDABLE and self.company_id.currency_id.compare_amounts(
                self._construction_route_amount(), request.construction_amount) != 0:
            raise UserError(self.env._(
                'El monto de %s cambió después de pedir la aprobación. Rechácela para que se '
                'envíe de nuevo.', self.display_name))
        return super()._construction_approval_granted(request)

    def _construction_approval_release(self):
        # sudo: la marca la lleva el sistema.
        self.sudo().construction_send_approved = True

    def _construction_approval_back(self):
        self.sudo().construction_send_approved = False
