# -*- coding: utf-8 -*-
"""Documento que pide sus revisiones por niveles al enviarse (tareo, consumo) y
con Aprobaciones sigue su ruta (paquete 23 de CREVAL, CR-183)."""
from odoo import api, fields, models
from odoo.fields import Domain


class ConstructionApprovalFlowMixin(models.AbstractModel):
    """Documento que hoy pide sus revisiones por niveles al enviarse y termina
    en ``_write_approved``. Va antes del documento en ``_inherit``: sus métodos
    llaman a los del documento con ``super()``."""
    _name = 'construction.approval.flow.mixin'
    _inherit = ['construction.approval.mixin']
    _description = 'Documento por niveles que también usa rutas'

    _construction_approval_buttons = True

    def _compute_need_validation(self):
        # Con Aprobaciones no se piden revisiones por niveles.
        approvals = self._construction_uses_approvals()
        super(ConstructionApprovalFlowMixin, self - approvals)._compute_need_validation()
        approvals.need_validation = False

    def _write_approved(self):
        if self._construction_is_approval_granted():
            return super()._write_approved()
        submitted = self._construction_uses_approvals()._construction_submit_approval()
        rest = self - submitted
        return super(ConstructionApprovalFlowMixin, rest)._write_approved() if rest else None

    @api.model
    def _search_can_review(self, operator, value):
        """«Por revisar» suma lo que espera a la persona en Aprobaciones."""
        domain = super()._search_can_review(operator, value)
        # sudo: solo los documentos en que le toca a esta persona.
        requests_sudo = self.env['approval.request'].sudo().search([
            ('construction_res_model', '=', self._name), ('request_status', '=', 'pending'),
            ('construction_my_turn', '=', True)])
        # La búsqueda de OCA devuelve siempre los que le tocan.
        return Domain(domain) | Domain('id', 'in', requests_sudo.mapped('construction_res_id'))

    def _construction_check_turn(self):
        """El documento con ruta que espera a la persona."""
        self.ensure_one()
        return self.state == self._construction_approval_pending_state \
            and self.construction_approval_can_review

    def action_approve(self):
        """«Aprobar» resuelve la solicitud de los que van por ruta."""
        approvals = self._construction_uses_approvals().filtered(
            lambda r: r.state == r._construction_approval_pending_state)
        for record in approvals:
            record.action_construction_approve()
        rest = self - approvals
        return super(ConstructionApprovalFlowMixin, rest).action_approve() if rest else True

    def _construction_refuse_with(self, reason):
        """Devolver con motivo es rechazar la solicitud."""
        for record in self:
            self.env['construction.approval.refuse.wizard'].create({
                'approval_ids': [fields.Command.set(record.construction_approval_id.ids)],
                'reason': reason}).action_refuse()
