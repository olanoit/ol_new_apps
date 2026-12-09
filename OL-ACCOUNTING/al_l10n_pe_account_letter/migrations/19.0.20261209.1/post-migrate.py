# -*- coding: utf-8 -*-
"""Las compañías que cargaron el plan peruano después de instalar el módulo
quedaron sin las cuentas de letras de la compañía: se llenan las vacías."""
from odoo import SUPERUSER_ID, api


def migrate(cr, version):
    env = api.Environment(cr, SUPERUSER_ID, {})
    env['res.company'].search([])._l10n_pe_letter_adopt_named_setup()
