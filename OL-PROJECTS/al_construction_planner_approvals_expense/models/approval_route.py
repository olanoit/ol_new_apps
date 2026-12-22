# -*- coding: utf-8 -*-
from odoo import api, fields, models


class ConstructionApprovalRoute(models.Model):
    _inherit = 'construction.approval.route'

    document_type = fields.Selection(
        selection_add=[('site_expense', 'Gasto de obra')],
        ondelete={'site_expense': 'cascade'})

    @api.model
    def _construction_document_changes(self):
        return {**super()._construction_document_changes(), 'site_expense': ('all',)}

    @api.onchange('document_type')
    def _onchange_document_type(self):
        super()._onchange_document_type()
        if self.document_type == 'site_expense':
            self.basis = 'amount'


class ResCompany(models.Model):
    _inherit = 'res.company'

    @api.model
    def _construction_fund_documents(self):
        return super()._construction_fund_documents() + ['site_expense']
