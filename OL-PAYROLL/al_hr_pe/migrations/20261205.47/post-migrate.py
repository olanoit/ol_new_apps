# -*- coding: utf-8 -*-
"""Las cuentas CTS que quedaron en un contacto anterior pasan al contacto de
trabajo actual del trabajador."""
from odoo import SUPERUSER_ID, api


def migrate(cr, version):
    env = api.Environment(cr, SUPERUSER_ID, {})
    env['hr.employee'].with_context(active_test=False).search(
        [('cts_bank_account_id', '!=', False)])._l10n_pe_sync_cts_account_partner()
