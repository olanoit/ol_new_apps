# -*- coding: utf-8 -*-
from odoo import models


class ConstructionResourcePlan(models.Model):
    _name = 'construction.resource.plan'
    _inherit = ['construction.resource.plan', 'construction.approval.mixin']

    _construction_approval_document_type = 'plan'

    def _compute_need_validation(self):
        # Con Aprobaciones no se piden revisiones por niveles.
        approvals = self._construction_uses_approvals()
        super(ConstructionResourcePlan, self - approvals)._compute_need_validation()
        approvals.need_validation = False

    def action_request_approval(self):
        self.filtered(lambda p: p.state == 'draft')._construction_set_approval_engine()
        return super().action_request_approval()

    def _write_approved(self):
        if self._construction_is_approval_granted():
            return super()._write_approved()
        submitted = self._construction_uses_approvals()._construction_submit_approval()
        return super(ConstructionResourcePlan, self - submitted)._write_approved()

    def _construction_approval_info(self):
        """El plan se aprueba completo: el monto es su total y el porcentaje,
        lo que sube frente a la versión vigente que reemplaza."""
        self.ensure_one()
        previous = self._get_previous_open_version()
        percent = 0.0
        if previous.amount_total:
            percent = (self.amount_total - previous.amount_total) / previous.amount_total * 100
        return {
            'values': {'all': {'percent': percent, 'amount': self.amount_total}},
            'lines': [],
            'amount': self.amount_total,
            # La subida frente a la versión anterior elige los tramos, pero no
            # es un exceso: la solicitud muestra 0 % (decisión del 21-oct-2026).
            'percent': 0.0,
            'reason': self.replan_reason or '',
        }

    def action_draft(self):
        self.filtered(lambda p: p.state == 'to_approve')._construction_cancel_open_approvals()
        return super().action_draft()

    def action_cancel(self):
        self.filtered(lambda p: p.state == 'to_approve')._construction_cancel_open_approvals()
        return super().action_cancel()

    def _construction_content_steps(self):
        """Paquete 24 de CREVAL, CR-185: los tramos de su solicitud."""
        # sudo: quien ve el plan quizá no lee la solicitud.
        request_sudo = self.sudo().construction_approval_ids[:1]
        if not request_sudo or not self._construction_uses_approvals():
            return super()._construction_content_steps()
        active = request_sudo._construction_active_step()
        step_map = request_sudo._construction_step_map()
        result = []
        for index, (step, data) in enumerate(
                zip(sorted(step_map), request_sudo._construction_step_results()), start=1):
            approvers = step_map[step]['approvers']
            refused = approvers.filtered(lambda a: a.status == 'refused')[:1]
            if data['user']:
                state, label, user = 'approved', self.env._('Aprobado'), data['user']
            elif refused:
                state, label, user = 'rejected', self.env._('Rechazado'), refused.user_id
            elif step == active and request_sudo.request_status == 'pending':
                state, label, user = 'pending', self.env._('Por revisar'), approvers.user_id
            else:
                state, label, user = 'waiting', self.env._('En espera'), approvers.user_id
            result.append({'name': '%s, %s' % (index, data['route'].name or ''),
                           'user': ', '.join(user.mapped('name')), 'state': state, 'label': label})
        return result
