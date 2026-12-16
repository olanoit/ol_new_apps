# -*- coding: utf-8 -*-
"""Paquete 17 de CREVAL, CR-138: las cotizaciones de obra en borrador o
enviadas pasan a totalizar con el importe de cada línea redondeado. Las ventas
confirmadas conservan su total."""
from odoo import SUPERUSER_ID, api


def migrate(cr, version):
    env = api.Environment(cr, SUPERUSER_ID, {})
    orders = env['sale.order'].search([('state', 'in', ('draft', 'sent'))])
    orders = orders.filtered(lambda o: o._construction_is_budget_quote())
    lines = orders.order_line.filtered(lambda l: not l.display_type)
    if lines:
        lines.modified(['price_unit'])
        env.flush_all()
