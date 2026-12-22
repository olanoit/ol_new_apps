# -*- coding: utf-8 -*-
"""El reporte de consumo en la tabla de rutas (paquete 23 de CREVAL, CR-183)."""
from odoo import models


class ConstructionAccrualConsumption(models.Model):
    _name = 'construction.accrual.consumption'
    # El flujo va primero: llama a los métodos del consumo con super().
    _inherit = ['construction.approval.flow.mixin', 'construction.accrual.consumption']

    _construction_approval_document_type = 'consumption'

    def _compute_approval_label(self):
        super()._compute_approval_label()
        for record in self._construction_uses_approvals().filtered(
                lambda r: r.state == 'to_approve' and r.construction_approval_todo):
            record.approval_label = record.approval_turn = record.construction_approval_todo

    def action_send(self):
        # sudo: el residente puede ser un usuario del portal; el papel lo
        # comprueba la acción.
        self.sudo().filtered(lambda r: r.state == 'draft')._construction_set_approval_engine()
        return super().action_send()

    def action_return(self, reason):
        mine = self.filtered(lambda r: r._construction_check_turn())
        mine._construction_refuse_with(reason)
        rest = self - mine
        return super(ConstructionAccrualConsumption, rest).action_return(reason) if rest else True

    def _accrual_do_return(self, reason):
        res = super()._accrual_do_return(reason)
        self._construction_cancel_open_approvals()
        return res

    def _accrual_can_return_approved(self):
        """Con rutas, devuelve un consumo aprobado quien dio su último visto
        bueno o el gerente de la obra."""
        self.ensure_one()
        if super()._accrual_can_return_approved():
            return True
        # sudo: se lee quién aprobó.
        last_sudo = self.sudo().construction_approval_ids[:1].approver_ids.filtered(
            lambda a: a.status == 'approved').sorted('construction_step')[-1:]
        return self._construction_uses_approvals() == self and self.env.user in (
            last_sudo.user_id | self.sudo().construction_operations_manager_id)

    def _construction_approval_info(self):
        self.ensure_one()
        return {'values': {'all': {'percent': 0.0, 'amount': 0.0}}, 'amount': 0.0,
                'percent': 0.0, 'lines': [], 'reason': ''}

    def _construction_approval_refused(self, request):
        self.ensure_one()
        if self._construction_awaiting_approval():
            # sudo: lo devuelve el sistema con el motivo del aprobador.
            self.sudo()._accrual_do_return(
                request.construction_refuse_reason or self.env._('Solicitud cancelada'))
