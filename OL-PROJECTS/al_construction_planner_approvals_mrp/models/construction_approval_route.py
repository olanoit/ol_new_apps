# -*- coding: utf-8 -*-
from odoo import api, fields, models


class ConstructionApprovalRoute(models.Model):
    _inherit = 'construction.approval.route'

    document_type = fields.Selection(
        selection_add=[('production', 'Orden de fabricación')],
        ondelete={'production': 'cascade'})

    @api.model
    def _construction_document_changes(self):
        return {**super()._construction_document_changes(),
                'production': ('all', 'material', 'quantity')}
