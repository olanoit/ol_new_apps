# -*- coding: utf-8 -*-
"""M136-03: la «Planta de urgencias» ya cortaba piezas; los complementarios que
esperaban a la jefatura siguen sin esa aprobación."""
from odoo import SUPERUSER_ID, api

EXCESS = 'al_construction_planner_mrp_furniture.mail_activity_request_excess'


def migrate(cr, version):
    if not version:
        return
    env = api.Environment(cr, SUPERUSER_ID, {})
    env['res.company'].search([]).construction_urgent_picking_type_id.write(
        {'construction_cuts_pieces': True})
    waiting = env['mrp.production'].search([
        ('construction_is_complement', '=', True), ('construction_exceed_state', '=', 'exceeded'),
        ('state', 'not in', ('done', 'cancel'))])
    waiting.construction_exceed_state = 'ok'
    for request in waiting.construction_mrp_request_id:
        if not request.global_cut_id._construction_global_excess_pending():
            request.activity_unlink([EXCESS])
