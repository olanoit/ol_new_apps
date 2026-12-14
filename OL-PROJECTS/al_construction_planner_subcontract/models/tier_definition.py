# -*- coding: utf-8 -*-
from odoo import api, models


class TierDefinition(models.Model):
    _inherit = 'tier.definition'

    @api.model
    def _get_tier_validation_model_names(self):
        res = super()._get_tier_validation_model_names()
        res.append('construction.contract.settlement')
        # Paquete 14 de CREVAL, CR-121.
        res += ['construction.contract.deduction', 'construction.contract.intervention',
                'construction.guarantee.fund']
        return res
