# -*- coding: utf-8 -*-
from odoo import api, fields, models


class ConstructionApprovalRoute(models.Model):
    _inherit = 'construction.approval.route'

    document_type = fields.Selection(
        selection_add=[('contract_settlement', 'Valorización de contrata')],
        ondelete={'contract_settlement': 'cascade'})
    change_type = fields.Selection(
        selection_add=[('repeat', 'Pago repetido o % manual')],
        ondelete={'repeat': 'cascade'})

    @api.model
    def _approval_change_types(self):
        # Tiene su propio tipo de aprobación: no entra en los documentos de
        # «Aprobación de obra».
        return {**super()._approval_change_types(), 'contract_settlement': ('all', 'repeat')}

    @api.onchange('document_type')
    def _onchange_document_type(self):
        super()._onchange_document_type()
        if self.document_type == 'contract_settlement':
            self.basis = 'amount'


class ApprovalCategory(models.Model):
    _inherit = 'approval.category'

    @api.model
    def _approval_route_sequences(self):
        return {**super()._approval_route_sequences(), 'contract_settlement': 1020}

    @api.model
    def _approval_route_category_vals(self, document_type, company):
        vals = super()._approval_route_category_vals(document_type, company)
        if document_type == 'contract_settlement':
            vals.update({
                'name': self.env._('Aprobación de contrata'),
                'approval_type': 'construction',
                'description': self.env._('Valorizaciones de contrata de las obras.'),
                'has_partner': 'optional',
            })
        return vals
