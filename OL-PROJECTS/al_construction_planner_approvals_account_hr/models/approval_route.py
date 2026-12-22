# -*- coding: utf-8 -*-
from odoo import api, fields, models


class ConstructionApprovalRoute(models.Model):
    _inherit = 'construction.approval.route'

    document_type = fields.Selection(
        selection_add=[('site_timesheet', 'Tareo de obra')],
        ondelete={'site_timesheet': 'cascade'})

    @api.model
    def _construction_document_changes(self):
        return {**super()._construction_document_changes(), 'site_timesheet': ('all',)}
