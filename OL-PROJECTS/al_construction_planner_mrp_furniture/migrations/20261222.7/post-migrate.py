# -*- coding: utf-8 -*-
"""Paquete 1.34: tipos de pieza, packing, piezas pendientes y etapas.

Los requerimientos que ya se contaron siguen por mueble; los muebles con
piezas incompletas o dañadas y los complementarios abiertos quedan con su
pieza pendiente; el de solo corte ya recibido espera la conformidad. No se
corrigen aquí los muebles que ya están en la obra: hay una acción."""
import logging

from odoo import SUPERUSER_ID, api

_logger = logging.getLogger(__name__)
COUNTED = ('received', 'dispatched', 'incomplete', 'damaged', 'arrived', 'assembling',
           'assembled', 'stock', 'site')


def migrate(cr, version):
    if not version:
        return
    env = api.Environment(cr, SUPERUSER_ID, {})
    companies = env['res.company'].search([])
    env['construction.piece.type']._create_initial(companies)
    left = env['construction.piece.type']._assign_loaded(companies)
    env['construction.request.stage']._sync(companies)

    Request = env['construction.manufacturing.request']
    requests = Request.search([('is_global', '=', True)])
    counted = requests.filtered(
        lambda r: any(unit.state in COUNTED for unit in r.unit_ids))
    counted.packing_mode = 'unit'
    Pending = env['construction.pending.piece']
    opened = requests.filtered(lambda r: r.state != 'cancel')
    for unit in opened.unit_ids.filtered(lambda u: u.state in ('incomplete', 'damaged')):
        Pending.create({
            'request_id': unit.request_id.id, 'unit_id': unit.id, 'origin': 'arrival',
            'kind': 'damaged' if unit.state == 'damaged' else 'missing',
            'note': unit.incident_note, 'attachment_id': unit.incident_attachment_id.id,
            'out_picking_id': unit.out_picking_id.id,
            'description': 'piezas dañadas' if unit.state == 'damaged' else 'piezas incompletas'})
    for request in opened:
        for order in request.complement_ids.filtered(lambda o: o.state not in ('done', 'cancel')):
            request._pending_link(order, Pending)
    for unit in opened.unit_ids.filtered(
            lambda u: u.state == 'arrived' and not u.needs_assembly):
        unit._pieces_complete()
    env['construction.request.stage']._recompute_open(companies)
    _logger.info('Paquete 1.34: %s requerimientos por mueble, %s textos de pieza sin tipo',
                 len(counted), len(left))
