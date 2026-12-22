# -*- coding: utf-8 -*-
"""El tareo de obra en la tabla de rutas (paquete 23 de CREVAL, CR-183)."""
from odoo import models


class ConstructionSiteTimesheet(models.Model):
    _name = 'construction.site.timesheet'
    # El flujo va primero: llama a los métodos del tareo con super().
    _inherit = ['construction.approval.flow.mixin', 'construction.site.timesheet']

    _construction_approval_document_type = 'site_timesheet'

    def _compute_approval_label(self):
        super()._compute_approval_label()
        for record in self._construction_uses_approvals().filtered(
                lambda r: r.state == 'to_approve' and r.construction_approval_todo):
            record.approval_label = record.approval_turn = record.construction_approval_todo

    def action_resident_approve(self):
        # sudo: el residente puede ser un usuario del portal; el papel lo
        # comprueba la acción.
        self.sudo().filtered(lambda r: r.state == 'sent')._construction_set_approval_engine()
        return super().action_resident_approve()

    def action_return(self, reason):
        mine = self.filtered(lambda r: r._construction_check_turn())
        mine._construction_refuse_with(reason)
        rest = self - mine
        return super(ConstructionSiteTimesheet, rest).action_return(reason) if rest else True

    def _accrual_return(self, from_states, to_state, reason):
        res = super()._accrual_return(from_states, to_state, reason)
        self._construction_cancel_open_approvals()
        return res

    def _construction_approval_info(self):
        self.ensure_one()
        return {'values': {'all': {'percent': 0.0, 'amount': 0.0}}, 'amount': 0.0,
                'percent': 0.0, 'lines': [], 'reason': self.period_label or ''}

    def _construction_approval_refused(self, request):
        self.ensure_one()
        if self._construction_awaiting_approval():
            # sudo: lo devuelve el sistema con el motivo del aprobador.
            self.sudo()._accrual_return(
                ('to_approve',), 'sent',
                request.construction_refuse_reason or self.env._('Solicitud cancelada'))
