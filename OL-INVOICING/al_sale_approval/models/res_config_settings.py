# -*- coding: utf-8 -*-
from odoo import fields, models


class ResConfigSettings(models.TransientModel):
    _inherit = 'res.config.settings'

    sale_approval_hide_confirm = fields.Boolean(
        related='company_id.sale_approval_hide_confirm', readonly=False)
