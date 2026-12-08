# -*- coding: utf-8 -*-
from odoo import fields, models


class ResCompany(models.Model):
    _inherit = 'res.company'

    l10n_pe_mrp_labor_account_id = fields.Many2one(
        'account.account', string='Contrapartida del ajuste de mano de obra',
        check_company=True,
        help='Cuenta que se abona al cargar a las órdenes la diferencia entre el '
             'costo hora real del mes y el usado (PCGE: 71 Variación de la '
             'producción almacenada).')
    l10n_pe_mrp_sold_account_id = fields.Many2one(
        'account.account', string='Cuenta del ajuste de lo ya vendido o consumido',
        check_company=True,
        help='Cuenta que se carga con la parte del cierre que corresponde a lo '
             'que ya salió del almacén (PCGE: 69 Costo de ventas). Vacía: la '
             'cuenta de costo de la categoría del producto.')
