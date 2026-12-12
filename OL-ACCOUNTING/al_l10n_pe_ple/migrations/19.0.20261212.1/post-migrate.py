# -*- coding: utf-8 -*-
"""Tabla 17 del PLE: las compañías peruanas sin tipo de plan de cuentas pasan
a 1 (Plan Contable General Empresarial); vacío, el 5.3 sale con «00»."""
from odoo import SUPERUSER_ID, api


def migrate(cr, version):
    env = api.Environment(cr, SUPERUSER_ID, {})
    companies = env['res.company'].with_context(active_test=False).search([
        ('account_fiscal_country_id.code', '=', 'PE'),
        ('l10n_pe_chart_of_accounts', '=', False)])
    companies.write({'l10n_pe_chart_of_accounts': '1'})
