# -*- coding: utf-8 -*-
"""M136-03: las solicitudes de exceso abiertas de los complementarios se
cancelan: ya no los aprueba la jefatura."""
from odoo import SUPERUSER_ID, api


def migrate(cr, version):
    if not version:
        return
    env = api.Environment(cr, SUPERUSER_ID, {})
    for order in env['mrp.production'].search([
            ('construction_is_complement', '=', True), ('state', 'not in', ('done', 'cancel'))]):
        order._construction_cancel_open_approvals()
        order.construction_exceed_state = 'ok'
