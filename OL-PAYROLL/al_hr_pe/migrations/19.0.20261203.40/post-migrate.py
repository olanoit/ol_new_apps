# -*- coding: utf-8 -*-
"""Básico, bruto, neto y costo del empleador de los recibos peruanos ya
calculados: estaban en cero porque el nativo busca otros códigos de regla."""
from odoo import SUPERUSER_ID, api


def migrate(cr, version):
    env = api.Environment(cr, SUPERUSER_ID, {'active_test': False, 'tracking_disable': True})
    companies = env['res.company'].search([])
    env['hr.payslip'].with_context(allowed_company_ids=companies.ids).search([
        ('struct_id.country_id.code', '=', 'PE'),
    ])._l10n_pe_set_wages()
