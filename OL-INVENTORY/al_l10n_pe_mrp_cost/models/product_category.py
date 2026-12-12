# -*- coding: utf-8 -*-
from odoo import fields, models


class ProductCategory(models.Model):
    _inherit = 'product.category'

    # Hoja de control 1.4: los terminados abonan la 711 y los semielaborados
    # la 713. No se usa la cuenta nativa de costo de producción de la
    # categoría: Odoo ya la usa en los asientos de las órdenes.
    l10n_pe_mrp_close_account_id = fields.Many2one(
        'account.account', string='Contrapartida del cierre de costos',
        company_dependent=True, check_company=True,
        help='Cuenta que se abona al cargar a las órdenes de esta categoría el ajuste de mano '
             'de obra y los gastos indirectos del cierre de costos (PCGE: 711 para productos '
             'terminados, 713 para semielaborados). Vacía: la contrapartida de la bolsa o la '
             'del ajuste de mano de obra en los ajustes de Fabricación.')
