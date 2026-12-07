# -*- coding: utf-8 -*-
from odoo import fields, models


class ResConfigSettings(models.TransientModel):
    _inherit = 'res.config.settings'

    sale_approval_category_id = fields.Many2one(
        related='company_id.sale_approval_category_id', readonly=False)
    sale_approval_hide_confirm = fields.Boolean(
        related='company_id.sale_approval_hide_confirm', readonly=False)
