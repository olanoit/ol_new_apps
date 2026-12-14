# -*- coding: utf-8 -*-
"""El «Costo total» del lote suma los ingresos además de los aportes del
empleador: marca la regla TINGR (noupdate) y recalcula ese dato en las
boletas cerradas, que el nativo no vuelve a calcular."""

from odoo import SUPERUSER_ID, api


def migrate(cr, version):
    env = api.Environment(cr, SUPERUSER_ID, {})
    env['hr.salary.rule']._l10n_pe_sync_formulas()
    slips = env['hr.payslip'].with_context(active_test=False).search([
        ('struct_id.country_id.code', '=', 'PE')])
    for start in range(0, len(slips), 1000):
        slips[start:start + 1000]._l10n_pe_store_wage_totals()
