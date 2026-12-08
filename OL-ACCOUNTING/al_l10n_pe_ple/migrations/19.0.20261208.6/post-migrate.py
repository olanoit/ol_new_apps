# -*- coding: utf-8 -*-
"""Estado del activo (tabla 19): el valor por defecto era «1» (en desuso) y
todos los activos salían así en el PLE 7.1. Pasan a «9» (resto de activos);
el desuso o la obsolescencia se vuelven a marcar a mano, con su informe."""
from odoo import SUPERUSER_ID, api


def migrate(cr, version):
    env = api.Environment(cr, SUPERUSER_ID, {'active_test': False})
    env['account.asset'].search([
        '|', ('l10n_pe_asset_status', '=', '1'), ('l10n_pe_asset_status', '=', False),
    ]).write({'l10n_pe_asset_status': '9'})
