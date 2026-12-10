# -*- coding: utf-8 -*-
"""Paquete 13 de CREVAL, CR-104: el «% del pie» de las líneas del pie creadas
antes del paquete sale de su nombre («Gastos generales 6.0 %»)."""
from odoo import SUPERUSER_ID, api


def migrate(cr, version):
    env = api.Environment(cr, SUPERUSER_ID, {})
    lines = env['sale.order.line'].search([
        ('display_type', '=', False),
        ('construction_line_role', 'not in', (False, 'partida')),
        ('construction_footer_pct', '=', 0)])
    for line in lines:
        pct = line._construction_footer_pct_value()
        if pct:
            line.construction_footer_pct = pct
