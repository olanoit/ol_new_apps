# -*- coding: utf-8 -*-
"""Cambio de obra, deductivo, intervención y fondo de garantía en la tabla de
rutas (paquete 23 de CREVAL, CR-183). El efecto de aprobar es el mismo que con
la validación por niveles: ``_construction_tier_approved``."""
from odoo import models
from odoo.exceptions import UserError


class ConstructionTierDocumentMixin(models.AbstractModel):
    _name = 'construction.tier.document.mixin'
    _inherit = ['construction.tier.document.mixin', 'construction.approval.mixin']

    _construction_approval_buttons = True

    def _construction_by_routes(self):
        """Los que se aprueban con su ruta: lo que ya se envió termina con el
        motor con que se envió."""
        def by_routes(record):
            if not record._construction_approval_document_type:
                return False
            if record.construction_approval_id:
                return True
            if record.review_ids and record.validation_status != 'rejected':
                return False
            return record.company_id.construction_approval_engine == 'approvals' or (
                record.construction_approval_engine == 'approvals'
                and record.construction_approval_status == 'approved')
        return self.filtered(by_routes)

    def _compute_need_validation(self):
        routed = self._construction_by_routes()
        super(ConstructionTierDocumentMixin, self - routed)._compute_need_validation()
        routed.need_validation = False

    def _construction_tier_waiting(self):
        routed = self._construction_by_routes()
        waiting = super(ConstructionTierDocumentMixin, self - routed)._construction_tier_waiting()
        for record in routed:
            if record[record._state_field] not in record._state_from \
                    or record.construction_approval_status == 'approved':
                continue
            if record.construction_approval_id or record._construction_route_ladder():
                waiting |= record
        return waiting

    def _construction_route_ladder(self):
        self.ensure_one()
        # sudo: quien registra el documento no administra las rutas.
        return self.env['construction.approval.route'].sudo()._construction_ladder(
            self.company_id, self._construction_document_type(),
            self._construction_approval_info()['values'], self)

    def _compute_construction_can_request(self):
        super()._compute_construction_can_request()
        for record in self._construction_by_routes():
            record.construction_can_request = bool(
                record.construction_tier_waiting and not record.construction_approval_id
                and record._construction_tier_requestable())

    def _construction_check_tier(self):
        if not self.env.su:
            for record in self._construction_by_routes()._construction_tier_waiting():
                if record.construction_approval_id:
                    raise UserError(self.env._(
                        '%(name)s espera su aprobación: %(todo)s', name=record.display_name,
                        todo=record.construction_approval_todo or ''))
        return super()._construction_check_tier()

    def action_construction_request_approval(self):
        routed = self._construction_by_routes()
        if 'project_id' in self._fields:
            routed.project_id._construction_check_manager()
        for record in routed:
            record.check_access('write')
            if not record.construction_can_request:
                raise UserError(self.env._(
                    '%s no tiene una aprobación por solicitar.', record.display_name))
            if record.review_ids:
                # Rechazado con el motor anterior: empieza de nuevo por la ruta.
                record.restart_validation()
        routed._construction_start_approval()
        rest = self - routed
        return super(ConstructionTierDocumentMixin, rest).action_construction_request_approval() \
            if rest else True

    def _construction_start_approval(self):
        routed = self._construction_by_routes()
        routed._construction_set_approval_engine()
        routed._construction_submit_approval()
        rest = self - routed
        if rest:
            super(ConstructionTierDocumentMixin, rest)._construction_start_approval()

    def write(self, vals):
        # Mientras se aprueba, lo que se aprueba no cambia.
        if not self.env.su and not self._construction_is_approval_granted():
            waiting = self.filtered(
                lambda r: r.construction_approval_id
                and not r._check_allow_write_under_validation(vals)
                and r._get_fields_to_write_validation(
                    vals, r._get_under_validation_exceptions)[1])
            if waiting:
                raise UserError(self.env._(
                    '%s está en aprobación: para cambiarlo, primero se rechaza o se cancela su '
                    'solicitud.', ', '.join(waiting.mapped('display_name'))))
        return super().write(vals)

    # ------------------------------------------------------------------
    # Ruta
    # ------------------------------------------------------------------
    def _construction_tier_amount(self):
        """Gancho: el monto con que se miden los tramos."""
        self.ensure_one()
        return 0.0

    def _construction_approval_info(self):
        self.ensure_one()
        amount = self._construction_tier_amount()
        return {'values': {'all': {'percent': 0.0, 'amount': amount}}, 'amount': amount,
                'percent': 0.0, 'lines': [], 'reason': self._construction_tier_reason() or ''}

    def _construction_tier_reason(self):
        self.ensure_one()
        return self['reason'] if 'reason' in self._fields else ''

    def _construction_awaiting_approval(self):
        self.ensure_one()
        return self[self._state_field] in self._state_from

    def _construction_approval_release(self):
        # sudo: lo hace el sistema; quien da la última aprobación no tiene por
        # qué poder editar el plan, la orden ni la contabilidad.
        self.sudo()._construction_tier_approved()

    def _construction_approval_back(self):
        # sudo: como el anterior. El documento no cambia de estado: se puede
        # corregir y pedir otra vez.
        self.sudo()._construction_tier_rejected()
