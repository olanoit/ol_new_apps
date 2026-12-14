# -*- coding: utf-8 -*-
from odoo import api, models


class TierDefinition(models.Model):
    _inherit = 'tier.definition'

    @api.model
    def _get_tier_validation_model_names(self):
        res = super()._get_tier_validation_model_names()
        res.append('construction.valuation.target')
        # Paquete 14 de CREVAL, CR-121.
        res.append('construction.change.order')
        return res
