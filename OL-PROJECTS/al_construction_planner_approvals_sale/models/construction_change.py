# -*- coding: utf-8 -*-
from odoo import models


class ConstructionChangeOrder(models.Model):
    _inherit = 'construction.change.order'

    _construction_approval_document_type = 'change_order'

    def _construction_tier_amount(self):
        self.ensure_one()
        # sudo: quien pide el cambio puede no ver montos.
        return self.sudo().amount_cost
