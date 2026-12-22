# -*- coding: utf-8 -*-
from odoo import fields, models


class ResConfigSettings(models.TransientModel):
    _inherit = 'res.config.settings'

    construction_internal_approval_category_id = fields.Many2one(
        related='company_id.construction_internal_approval_category_id', readonly=False)

    def action_construction_back_to_tiers(self):
        self.ensure_one()
        return self.env['construction.approvals.switch.wizard']._construction_go_back(
            self.company_id)
