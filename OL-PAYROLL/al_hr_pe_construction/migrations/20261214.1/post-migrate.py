# -*- coding: utf-8 -*-
"""Las reglas del régimen se marcan para el «Costo total» del lote, que salía
en cero: recalcula ese dato en las boletas ya calculadas."""

from odoo import SUPERUSER_ID, api


def migrate(cr, version):
    env = api.Environment(cr, SUPERUSER_ID, {})
    structure = env.ref('al_hr_pe_construction.construction_structure')
    slips = env['hr.payslip'].with_context(active_test=False).search([
        ('struct_id', '=', structure.id)])
    for start in range(0, len(slips), 1000):
        slips[start:start + 1000]._l10n_pe_store_wage_totals()
