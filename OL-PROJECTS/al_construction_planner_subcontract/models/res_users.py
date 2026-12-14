# -*- coding: utf-8 -*-
from odoo import models


class ResUsers(models.Model):
    _inherit = 'res.users'

    def construction_purchase_sites_domain(self, order=''):
        """«Ve solo sus obras» en la orden de compra: la obra de la contrata o,
        con project_purchase instalado, el proyecto de la orden."""
        prefix = order + '.' if order else ''
        others = [prefix + 'project_id'] \
            if 'project_id' in self.env['purchase.order']._fields else []
        return self.construction_sites_domain(prefix + 'construction_project_id', others=others)
