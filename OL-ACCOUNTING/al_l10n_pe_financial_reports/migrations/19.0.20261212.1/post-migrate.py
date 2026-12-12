# -*- coding: utf-8 -*-
"""Cuentas por función de la hoja de trabajo: 69, 70, 72 a 78, 88 y 94 a 97
(decisión del 12/12/2026). Solo donde sigue el valor anterior por defecto;
un valor puesto a mano se respeta."""
from odoo import SUPERUSER_ID, api

from odoo.addons.al_l10n_pe_financial_reports.models.res_company import (
    L10N_PE_WS_FUNCTION_PREFIXES, L10N_PE_WS_FUNCTION_PREFIXES_OLD)


def migrate(cr, version):
    env = api.Environment(cr, SUPERUSER_ID, {})
    companies = env['res.company'].with_context(active_test=False).search([
        ('l10n_pe_ws_function_prefixes', '=', L10N_PE_WS_FUNCTION_PREFIXES_OLD)])
    companies.write({'l10n_pe_ws_function_prefixes': L10N_PE_WS_FUNCTION_PREFIXES})
