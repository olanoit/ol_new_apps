# -*- coding: utf-8 -*-
from odoo import api, fields, models


class ConstructionApprovalRoute(models.Model):
    _inherit = 'construction.approval.route'

    document_type = fields.Selection(
        selection_add=[('valuation_target', 'Meta de valorización'),
                       # Paquete 23 de CREVAL, CR-183.
                       ('change_order', 'Cambio de obra'),
                       ('valuation', 'Valorización al cliente')],
        ondelete={'valuation_target': 'cascade', 'change_order': 'cascade',
                  'valuation': 'cascade'})

    @api.model
    def _construction_document_changes(self):
        return {**super()._construction_document_changes(), 'valuation_target': ('all',),
                'change_order': ('all',), 'valuation': ('all',)}

    @api.onchange('document_type')
    def _onchange_document_type(self):
        super()._onchange_document_type()
        if self.document_type in ('valuation_target', 'change_order', 'valuation'):
            self.basis = 'amount'
