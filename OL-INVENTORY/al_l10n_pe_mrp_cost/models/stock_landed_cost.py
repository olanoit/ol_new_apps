# -*- coding: utf-8 -*-
from odoo import models


class StockValuationAdjustmentLines(models.Model):
    _inherit = 'stock.valuation.adjustment.lines'

    def _create_accounting_entries(self, remaining_qty):
        # Odoo lleva al inventario la parte que sigue en el almacén el día en
        # que se valida el costo en destino. El cierre de costos se valida
        # después del mes: él mismo contabiliza la parte que seguía en el
        # almacén al cierre del mes (_l10n_pe_post_stock_part).
        if self.env.context.get('l10n_pe_mrp_cost_no_entries'):
            return []
        return super()._create_accounting_entries(remaining_qty)
