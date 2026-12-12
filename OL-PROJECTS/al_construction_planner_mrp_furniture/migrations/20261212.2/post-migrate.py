# -*- coding: utf-8 -*-
"""Paquete 1.29, M129-01: las transferencias que ya existen de un requerimiento
de fabricación pasan a tener el requerimiento en «Documento origen», en todos
los estados. Se saltan las que ya tienen guía de remisión electrónica. Cada
una deja en su historial el origen anterior."""
import logging

from odoo import SUPERUSER_ID, api

_logger = logging.getLogger(__name__)


def migrate(cr, version):
    if not version:
        return
    env = api.Environment(cr, SUPERUSER_ID, {})
    Picking = env['stock.picking'].with_context(active_test=False)
    pickings = Picking.search([
        ('move_ids.reference_ids.construction_mrp_request_ids', '!=', False)])
    if 'l10n_pe_edi_status' in Picking._fields:
        pickings = pickings.filtered(lambda p: not p.l10n_pe_edi_status)
    changed = pickings._construction_set_request_origin(note=True)
    _logger.info('Paquete 1.29, M129-01: origen corregido en %s transferencias', len(changed))
