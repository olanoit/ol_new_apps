# -*- coding: utf-8 -*-
from odoo import fields, models


class ResConfigSettings(models.TransientModel):
    _inherit = 'res.config.settings'

    construction_price_alert_pct = fields.Float(
        related='company_id.construction_price_alert_pct', readonly=False)
    construction_price_review_pct = fields.Float(
        related='company_id.construction_price_review_pct', readonly=False)
    construction_direct_purchase_in_warehouse = fields.Boolean(
        related='company_id.construction_direct_purchase_in_warehouse', readonly=False)
    construction_purchase_approver_id = fields.Many2one(
        related='company_id.construction_purchase_approver_id', readonly=False)
