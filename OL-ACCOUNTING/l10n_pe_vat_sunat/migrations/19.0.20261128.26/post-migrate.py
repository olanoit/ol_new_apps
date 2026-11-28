# -*- coding: utf-8 -*-
"""El padrón reducido pasa a ser una tabla sin registro (UNLOGGED): se
regenera desde SUNAT, así que no va al WAL ni a los respaldos."""
from odoo.tools import SQL


def migrate(cr, version):
    cr.execute(SQL("SELECT to_regclass('l10n_pe_ruc_register') IS NOT NULL"))
    if cr.fetchone()[0]:
        cr.execute(SQL("ALTER TABLE l10n_pe_ruc_register SET UNLOGGED"))
