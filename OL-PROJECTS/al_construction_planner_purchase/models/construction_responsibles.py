# -*- coding: utf-8 -*-
"""Responsables de la obra en el abastecimiento (paquete 23, CR-182): el
requerimiento de obra, el de compra, la orden y el traslado los muestran, y
sin residente la obra no compra."""
from odoo import api, models


class ConstructionMaterialRequest(models.Model):
    _name = 'construction.material.request'
    _inherit = ['construction.material.request', 'construction.responsibles.mixin']


class PurchaseRequest(models.Model):
    _name = 'purchase.request'
    _inherit = ['purchase.request', 'construction.site.document.mixin']

    @api.model
    def _construction_site_depends(self):
        return super()._construction_site_depends() + ['construction_project_id']

    def _construction_document_sites(self):
        return super()._construction_document_sites() | self.construction_project_id


class PurchaseOrder(models.Model):
    _name = 'purchase.order'
    _inherit = ['purchase.order', 'construction.site.document.mixin']

    @api.model
    def _construction_site_depends(self):
        return super()._construction_site_depends() + [
            'order_line.purchase_request_lines.request_id.construction_project_id']

    def _construction_document_sites(self):
        return super()._construction_document_sites() \
            | self.order_line.purchase_request_lines.request_id.construction_project_id

    def button_confirm(self):
        # CR-182, punto 12: sin residente, la obra no emite órdenes.
        for order in self.filtered(lambda o: o.state in ('draft', 'sent')):
            # sudo: quien compra puede no ver la obra.
            order.sudo()._construction_document_sites()._construction_check_resident()
        return super().button_confirm()


class StockPicking(models.Model):
    _name = 'stock.picking'
    _inherit = ['stock.picking', 'construction.site.document.mixin']

    @api.model
    def _construction_site_depends(self):
        return super()._construction_site_depends() + [
            'project_id', 'construction_request_id.project_id']

    def _construction_document_sites(self):
        return super()._construction_document_sites() \
            | self.construction_request_id.project_id | self.project_id
