# -*- coding: utf-8 -*-
from odoo import api, fields, models


class ResConfigSettings(models.TransientModel):
    _inherit = 'res.config.settings'

    purchase_route_approval = fields.Boolean(
        string='Aprobación por rutas', compute='_compute_purchase_route_approval')

    @api.depends('construction_approval_engine')
    def _compute_purchase_route_approval(self):
        for settings in self:
            settings.purchase_route_approval = settings.construction_approval_engine == 'approvals'
