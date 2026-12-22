# -*- coding: utf-8 -*-
"""Paquete 1.33, M133-08: «A pedir» de los tableros empieza en planchas
enteras. Los requerimientos sin pedir y sin cantidades corregidas pasan del
plan con decimales a su plancha entera; lo que alguien ya escribió no se toca."""
import logging

from odoo import SUPERUSER_ID, api

_logger = logging.getLogger(__name__)


def migrate(cr, version):
    if not version:
        return
    env = api.Environment(cr, SUPERUSER_ID, {})
    lines = env['construction.manufacturing.request.material'].search([
        ('request_id.is_global', '=', True), ('request_id.state', '!=', 'cancel'),
        ('request_id.cut_requested_date', '=', False), ('stage', '=', 'cut'),
        ('request_id.real_source', '=', False), ('request_id.breakdown_date', '=', False),
        ('task_id', '=', False)])
    changed = 0
    for line in lines:
        product = line.product_id
        if line.qty != line.qty_plan or not product._construction_is_whole(
                line.request_id.company_id, 'production'):
            continue
        whole = product._construction_whole_qty(line.qty, line.request_id.company_id)
        if whole != line.qty:
            line.qty = whole
            changed += 1
    _logger.info('Paquete 1.33, M133-08: %s tableros por pedir en planchas enteras', changed)
