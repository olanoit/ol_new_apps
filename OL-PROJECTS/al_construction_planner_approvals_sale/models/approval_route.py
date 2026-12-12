# -*- coding: utf-8 -*-
from odoo import api, fields, models


class ConstructionApprovalRoute(models.Model):
    _inherit = 'construction.approval.route'

    document_type = fields.Selection(
        selection_add=[('valuation_target', 'Meta de valorización')],
        ondelete={'valuation_target': 'cascade'})

    @api.model
    def _construction_document_changes(self):
        return {**super()._construction_document_changes(), 'valuation_target': ('all',)}

    @api.onchange('document_type')
    def _onchange_document_type(self):
        super()._onchange_document_type()
        if self.document_type == 'valuation_target':
            self.basis = 'amount'
