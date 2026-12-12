# -*- coding: utf-8 -*-
from odoo import fields, models

# Cuentas que van a «Resultados por función» en la hoja de trabajo: costo de
# ventas (69), ingresos (70, 72 a 78), impuesto a la renta (88) y los gastos
# por función (94 a 97). La 71 (variación de la producción) y la 92 (costo de
# producción) no van: su efecto ya está en la 69. Los gastos de la clase 6 sin
# destino se destinan a la 9.
L10N_PE_WS_FUNCTION_PREFIXES = '69,70,72,73,74,75,76,77,78,88,94,95,96,97'
L10N_PE_WS_FUNCTION_PREFIXES_OLD = '69,70,71,72,73,74,75,76,77,78,88,9'


class ResCompany(models.Model):
    _inherit = 'res.company'

    l10n_pe_ws_function_prefixes = fields.Char(
        string='Cuentas por función (hoja de trabajo)',
        default=L10N_PE_WS_FUNCTION_PREFIXES,
        help='Prefijos de las cuentas de resultados que van a la columna '
             '«Resultados por función» de la hoja de trabajo, separados por '
             'comas. Añada las cuentas de la clase 6 sin destino (por ejemplo '
             '66 o 67) para que el resultado por función cuadre con el de '
             'naturaleza.')

    def _get_company_root_delegated_field_names(self):
        # Depende del plan de cuentas, que es del RUC.
        return super()._get_company_root_delegated_field_names() + [
            'l10n_pe_ws_function_prefixes',
        ]
