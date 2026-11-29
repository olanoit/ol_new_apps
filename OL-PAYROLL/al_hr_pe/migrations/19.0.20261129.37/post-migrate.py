# -*- coding: utf-8 -*-
"""La nota de bienvenida del tablero de Nómina, en las compañías peruanas, pasa
a ser la de la localización (en español). Las notas que alguien editó no se
tocan."""
from odoo import SUPERUSER_ID, api


def migrate(cr, version):
    env = api.Environment(cr, SUPERUSER_ID, {})
    env['res.company'].search([])._l10n_pe_replace_default_dashboard_note()
