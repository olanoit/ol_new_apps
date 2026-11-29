# -*- coding: utf-8 -*-
"""La nota del tablero de Nómina se vuelve a armar: la versión anterior no
contaba los módulos de la suite que estaban «por actualizar» y dejaba fuera
beneficios sociales, pagos y documentos."""
from odoo import SUPERUSER_ID, api


def migrate(cr, version):
    env = api.Environment(cr, SUPERUSER_ID, {})
    env['res.company'].search([])._l10n_pe_replace_default_dashboard_note()
