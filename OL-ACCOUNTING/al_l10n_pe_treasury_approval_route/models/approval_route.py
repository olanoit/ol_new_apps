# -*- coding: utf-8 -*-
from odoo import api, fields, models


class ApprovalRoute(models.Model):
    _inherit = 'construction.approval.route'

    document_type = fields.Selection(
        selection_add=[('treasury_payment_plan', 'Programación de pagos')],
        ondelete={'treasury_payment_plan': 'cascade'})

    @api.onchange('document_type')
    def _onchange_document_type(self):
        super()._onchange_document_type()
        if self.document_type == 'treasury_payment_plan':
            # Solo se mide por su total en soles.
            self.basis = 'amount'


class ApprovalCategory(models.Model):
    _inherit = 'approval.category'

    @api.model
    def _approval_route_sequences(self):
        return {**super()._approval_route_sequences(), 'treasury_payment_plan': 1030}

    @api.model
    def _approval_route_category_vals(self, document_type, company):
        vals = super()._approval_route_category_vals(document_type, company)
        if document_type == 'treasury_payment_plan':
            vals.update({
                'name': self.env._('Aprobación de pagos al banco'),
                'description': self.env._('Programaciones de pagos de Tesorería.'),
            })
        return vals
