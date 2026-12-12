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
    # Hoja de control 2.1: la mano de obra de producción que la planilla
    # paga y las órdenes no registran se reparte entre ellas por horas.
    l10n_pe_mrp_labor_spread_prefixes = fields.Char(
        string='Cuentas de la mano de obra a repartir',
        help='Prefijos de las cuentas de la mano de obra de producción, separados por comas '
             '(por ejemplo 921). Al cerrar el mes, su saldo que no entró a las órdenes se '
             'reparte entre ellas por sus horas registradas, como ajuste de mano de obra. '
             'Las cuentas de gasto de los centros de trabajo deben estar entre estos prefijos: '
             'así su saldo ya descuenta lo que las órdenes absorbieron. Vacío: no se reparte.')
