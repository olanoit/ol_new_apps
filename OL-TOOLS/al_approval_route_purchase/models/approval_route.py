# -*- coding: utf-8 -*-
from odoo import api, fields, models


class ApprovalRoute(models.Model):
    _inherit = 'construction.approval.route'

    document_type = fields.Selection(
        selection_add=[('purchase_order', 'Orden de compra')],
        ondelete={'purchase_order': 'cascade'})

    @api.onchange('document_type')
    def _onchange_document_type(self):
        super()._onchange_document_type()
        if self.document_type == 'purchase_order':
            # La orden solo se mide por su monto.
            self.basis = 'amount'


class ApprovalCategory(models.Model):
    _inherit = 'approval.category'

    @api.model
    def _approval_route_sequences(self):
        return {**super()._approval_route_sequences(), 'purchase_order': 1010}

    @api.model
    def _approval_route_category_vals(self, document_type, company):
        vals = super()._approval_route_category_vals(document_type, company)
        if document_type == 'purchase_order':
            vals.update({
                'name': self.env._('Aprobación de compra'),
                'description': self.env._('Órdenes de compra con ruta de aprobación.'),
                'has_partner': 'optional',
                'has_quantity': 'optional',
            })
        return vals
