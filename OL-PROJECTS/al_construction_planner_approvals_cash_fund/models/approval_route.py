# -*- coding: utf-8 -*-
from odoo import api, fields, models


class ConstructionApprovalRoute(models.Model):
    _inherit = 'construction.approval.route'

    document_type = fields.Selection(
        selection_add=[('cash_fund', 'Caja chica o entrega a rendir')],
        ondelete={'cash_fund': 'cascade'})

    @api.model
    def _construction_document_changes(self):
        return {**super()._construction_document_changes(), 'cash_fund': ('all',)}

    @api.onchange('document_type')
    def _onchange_document_type(self):
        super()._onchange_document_type()
        if self.document_type == 'cash_fund':
            self.basis = 'amount'
