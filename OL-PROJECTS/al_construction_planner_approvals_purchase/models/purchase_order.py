# -*- coding: utf-8 -*-
"""La orden de contrata y la orden de un requerimiento aprobado en la tabla de
rutas (paquete 23 de CREVAL, CR-183)."""
from odoo import models

APPROVED_STATES = ('approved', 'in_progress', 'done')


class PurchaseOrder(models.Model):
    _name = 'purchase.order'
    # El de responsables va primero: amplía el mixin de rutas que la orden ya
    # tiene (al_approval_route_purchase).
    _inherit = ['construction.approval.roles.mixin', 'purchase.order']

    @classmethod
    def _approval_route_document_types(cls):
        return ('purchase_order', 'contract_order')

    def _construction_document_type(self):
        self.ensure_one()
        return 'contract_order' if self.construction_is_service_order \
            else super()._construction_document_type()

    def _construction_project(self):
        self.ensure_one()
        return self.construction_project_id or self.construction_site_id

    def _approval_route_managed(self):
        self.ensure_one()
        if not self.construction_is_service_order:
            return super()._approval_route_managed()
        if self.state == 'to approve':
            return self.construction_approval_engine == 'approvals'
        # Sin ruta de contratas, la orden sigue como antes de este módulo.
        return self.company_id.construction_approval_engine == 'approvals' \
            and bool(self._approval_route_ladder())

    def _approval_route_ladder(self):
        self.ensure_one()
        if self._construction_request_already_approved():
            return self.env['construction.approval.route']
        return super()._approval_route_ladder()

    def _construction_request_already_approved(self):
        """Todas sus líneas nacen de requerimientos aprobados."""
        self.ensure_one()
        if self.construction_is_service_order \
                or not self.company_id.construction_request_covers_order:
            return False
        # sudo: quien compra puede no leer el requerimiento de otra área.
        lines_sudo = self.sudo().order_line.filtered(lambda l: not l.display_type)
        return bool(lines_sudo) and all(
            line.purchase_request_lines and all(
                request.state in APPROVED_STATES
                for request in line.purchase_request_lines.request_id)
            for line in lines_sudo)
