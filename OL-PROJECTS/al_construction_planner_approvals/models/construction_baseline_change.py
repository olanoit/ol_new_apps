# -*- coding: utf-8 -*-
"""Paquete 23 de CREVAL, CR-180: el cambio de línea base también se aprueba en
Aprobaciones (documento «Cambio de línea base»)."""
from odoo import api, fields, models


class ConstructionApprovalRoute(models.Model):
    _inherit = 'construction.approval.route'

    document_type = fields.Selection(
        selection_add=[('baseline_change', 'Cambio de línea base')],
        ondelete={'baseline_change': 'cascade'})

    @api.model
    def _construction_document_changes(self):
        return {**super()._construction_document_changes(), 'baseline_change': ('all',)}


class ConstructionBaselineChange(models.Model):
    _name = 'construction.baseline.change'
    _inherit = ['construction.baseline.change', 'construction.approval.mixin']

    _construction_approval_document_type = 'baseline_change'
    _construction_approval_buttons = True

    def _compute_need_validation(self):
        # Con Aprobaciones no se piden revisiones por niveles.
        approvals = self._construction_uses_approvals()
        super(ConstructionBaselineChange, self - approvals)._compute_need_validation()
        approvals.need_validation = False

    def _construction_request(self):
        self._construction_set_approval_engine()
        return super()._construction_request()

    def _write_approved(self):
        if self._construction_is_approval_granted():
            return super()._write_approved()
        submitted = self._construction_uses_approvals()._construction_submit_approval()
        return super(ConstructionBaselineChange, self - submitted)._write_approved()

    def _construction_approval_info(self):
        """Se aprueba el cambio completo; no hay exceso que medir."""
        self.ensure_one()
        return {
            'values': {'all': {'percent': 0.0, 'amount': 0.0}},
            'lines': [], 'amount': 0.0, 'percent': 0.0,
            'reason': self.env._(
                '«%(old)s» → «%(new)s». Fin programado: %(before)s → %(after)s (%(days)s). '
                '%(reason)s', old=self.baseline_from_name or '—', new=self.baseline_to_name,
                before=self.finish_from.strftime('%d/%m/%Y') if self.finish_from else '—',
                after=self.finish_to.strftime('%d/%m/%Y') if self.finish_to else '—',
                days=self.env['project.project']._construction_deviation_text(
                    self.deviation_days), reason=self.reason),
        }

    def _construction_approval_refused(self, request):
        """Rechazado: sigue la referencia de hoy; el documento se cierra."""
        self.ensure_one()
        if self.state != 'to_approve':
            return
        if request.request_status == 'refused':
            self._write_refused(request.construction_refuse_reason)
        else:
            # sudo: lo escribe el sistema con la solicitud cancelada.
            self.sudo().with_context(skip_validation_check=True).write({'state': 'cancel'})

    def _construction_cancel_reviews(self):
        self._construction_uses_approvals()._construction_cancel_open_approvals()
        return super()._construction_cancel_reviews()

    @api.depends('construction_approval_status', 'construction_approval_step_label')
    def _compute_steps_html(self):
        return super()._compute_steps_html()

    def _construction_steps(self):
        self.ensure_one()
        request = self.construction_approval_ids.sorted('id')[-1:]
        if not request:
            return super()._construction_steps()
        roles = dict(self.env['construction.approval.route.approver']._selection_document_role())
        steps, open_state = [], 'refused' if request.request_status == 'refused' else 'pending'
        for result in request._construction_step_results():
            names = [roles[approver.document_role] for approver in result['route'].approver_ids
                     if approver.document_role]
            state = 'approved' if result['user'] else open_state
            if not result['user']:
                # Los siguientes esperan al que está abierto (o al rechazado).
                open_state = 'waiting'
            steps.append((', '.join(names) or result['route'].name, state))
        return steps
