# -*- coding: utf-8 -*-
"""La meta de valorización en la tabla de rutas (paquete 1.32, M132-06)."""
from odoo import models
from odoo.exceptions import UserError

from odoo.addons.al_approval_route.models.approval_route_mixin import APPROVAL_GRANTED


class ConstructionValuationTarget(models.Model):
    _name = 'construction.valuation.target'
    _inherit = ['construction.valuation.target', 'construction.approval.mixin']

    _construction_approval_document_type = 'valuation_target'
    _construction_approval_pending_state = 'proposed'

    def _compute_need_validation(self):
        # Con Aprobaciones no se piden revisiones por niveles.
        approvals = self._construction_uses_approvals()
        super(ConstructionValuationTarget, self - approvals)._compute_need_validation()
        approvals.need_validation = False

    def write(self, vals):
        # Los dos son de solo lectura en la vista: escritos a mano, la meta
        # quedaría aprobada sin su ruta o con otro monto que el enviado.
        if not self.env.su and not self._construction_is_approval_granted():
            approvals = self._construction_routes_apply()
            if (vals.get('state') == 'approved' or 'amount_approved' in vals) \
                    and approvals:
                raise UserError(self.env._('La meta se aprueba con su solicitud de aprobación.'))
            if 'amount_proposed' in vals and approvals.filtered(
                    lambda t: t.state == 'proposed' and t.construction_approval_id):
                raise UserError(self.env._(
                    'La meta está en aprobación: para cambiar el monto, primero se rechaza.'))
        return super().write(vals)

    def action_propose(self):
        self.filtered(lambda t: t.state != 'proposed')._construction_set_approval_engine()
        return super().action_propose()

    def _construction_approve(self):
        if self._construction_is_approval_granted():
            return super()._construction_approve()
        approvals = self._construction_uses_approvals()
        submitted = approvals._construction_submit_approval()
        # Sin tramo que aplique, la meta se aprueba al proponerse.
        super(ConstructionValuationTarget, (approvals - submitted).with_context(
            construction_approval_granted=APPROVAL_GRANTED))._construction_approve()
        return super(ConstructionValuationTarget, self - approvals)._construction_approve()

    def _construction_approval_release(self):
        self._construction_approve()

    def action_approve(self):
        """Con Aprobaciones, «Aprobar» resuelve la solicitud."""
        approvals = self._construction_uses_approvals().filtered(lambda t: t.state == 'proposed')
        for target in approvals:
            target.action_construction_approve()
        return super(ConstructionValuationTarget, self - approvals).action_approve() \
            if self - approvals else True

    def _construction_approval_info(self):
        self.ensure_one()
        return {
            'values': {'all': {'percent': 0.0, 'amount': self.amount_proposed}},
            'amount': self.amount_proposed,
            'percent': 0.0,
            'reason': '',
            'lines': [],
        }
