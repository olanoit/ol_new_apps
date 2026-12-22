# -*- coding: utf-8 -*-
"""Paquete 1.30, M130-02: la solicitud para operar la obra con lo cargado
también se aprueba en Aprobaciones (documento «Operación de la obra»)."""
from odoo import api, models


class ConstructionOperationRequest(models.Model):
    _name = 'construction.operation.request'
    _inherit = ['construction.operation.request', 'construction.approval.mixin']

    _construction_approval_document_type = 'operation'

    def _compute_need_validation(self):
        # Con Aprobaciones no se piden revisiones por niveles.
        approvals = self._construction_uses_approvals()
        super(ConstructionOperationRequest, self - approvals)._compute_need_validation()
        approvals.need_validation = False

    def action_request_approval(self):
        self.filtered(lambda r: r.state == 'draft')._construction_set_approval_engine()
        return super().action_request_approval()

    def _write_approved(self):
        if self._construction_is_approval_granted():
            return super()._write_approved()
        submitted = self._construction_uses_approvals()._construction_submit_approval()
        return super(ConstructionOperationRequest, self - submitted)._write_approved()

    def _construction_approval_info(self):
        """Se aprueba la solicitud completa; no hay exceso que medir."""
        self.ensure_one()
        return {
            'values': {'all': {'percent': 0.0, 'amount': 0.0}},
            'lines': [],
            'amount': 0.0,
            'percent': 0.0,
            'reason': self.env._('Operar sin %(parts)s: %(reason)s',
                                 parts=self.waived_parts_label, reason=self.reason),
        }

    def _construction_approval_refused(self, request):
        """Rechazada: la obra sigue igual y el motivo queda en su historial
        (la solicitud no vuelve a borrador: se cierra)."""
        self.ensure_one()
        if self.state != 'to_approve':
            return
        if request.request_status == 'refused':
            self.with_context(skip_validation_check=True)._write_refused(
                request.construction_refuse_reason)
        else:
            self.with_context(skip_validation_check=True).write({'state': 'cancel'})

    def action_cancel(self):
        self.filtered(lambda r: r.state == 'to_approve')._construction_cancel_open_approvals()
        return super().action_cancel()

    @api.model
    def _construction_approvers_label(self):
        """Con Aprobaciones, los aprobadores de la tabla de rutas."""
        company = self.env.company
        if company.construction_approval_engine != 'approvals':
            return super()._construction_approvers_label()
        # sudo: la tabla de rutas la administra la jefatura; aquí solo se leen
        # los nombres de los aprobadores.
        routes_sudo = self.env['construction.approval.route'].sudo().search([
            ('company_id', '=', company.id), ('document_type', '=', 'operation')])
        names = []
        for approver in routes_sudo.approver_ids:
            names.append(approver.user_id.name or approver.group_id.name or approver.display_name)
        return ', '.join(dict.fromkeys(filter(None, names)))

    @api.model
    def _construction_route_action(self):
        if self.env.company.construction_approval_engine != 'approvals':
            return super()._construction_route_action()
        action = self.env['ir.actions.act_window']._for_xml_id(
            'al_construction_planner_approvals.action_construction_approval_route')
        action['context'] = {'default_document_type': 'operation',
                             'search_default_document_type': 'operation'}
        return action
