# -*- coding: utf-8 -*-
"""«Bruto» y «Neto» de los lotes: la migración 20.0.40 rellenó con SQL los
totales de las boletas PE cerradas, pero los lotes guardaron 0."""

from odoo import SUPERUSER_ID, api


def migrate(cr, version):
    env = api.Environment(cr, SUPERUSER_ID, {})
    runs = env['hr.payslip.run'].with_context(active_test=False).search([
        ('slip_ids.struct_id.country_id.code', '=', 'PE'),
    ])
    for start in range(0, len(runs), 500):
        runs[start:start + 500]._l10n_pe_recompute_wage_sums()
