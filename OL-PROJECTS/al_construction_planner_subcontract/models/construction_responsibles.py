# -*- coding: utf-8 -*-
"""Responsables de la obra en la orden de contrata (paquete 23, CR-182)."""
from odoo import api, models


class PurchaseOrder(models.Model):
    _name = 'purchase.order'
    _inherit = ['purchase.order', 'construction.site.document.mixin']

    @api.model
    def _construction_site_depends(self):
        return super()._construction_site_depends() + ['construction_project_id']

    def _construction_document_sites(self):
        return super()._construction_document_sites() | self.construction_project_id

    def button_confirm(self):
        # CR-182, punto 12: sin residente, la obra no emite órdenes de contrata.
        self.filtered(lambda o: o.state in ('draft', 'sent')) \
            .construction_project_id._construction_check_resident()
        return super().button_confirm()
