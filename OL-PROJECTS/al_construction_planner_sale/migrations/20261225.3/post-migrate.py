# -*- coding: utf-8 -*-
"""Paquete 27 de CREVAL, CR-207: la amortización de lo ya confirmado queda
fija, y las líneas de los planes replanificados recuperan su cambio."""
import logging

_logger = logging.getLogger(__name__)


def migrate(cr, version):
    cr.execute("""
        UPDATE construction_valuation_line line SET amortization_locked = TRUE
          FROM construction_valuation valuation
         WHERE valuation.id = line.valuation_id
           AND valuation.state IN ('confirmed', 'invoiced')""")
    _logger.info('CR-207: %s líneas con la amortización fija.', cr.rowcount)
    # De versión en versión: la línea nueva toma el cambio de la anterior.
    total = 0
    while True:
        cr.execute("""
            UPDATE construction_resource_plan_line line SET change_id = previous.change_id
              FROM construction_resource_plan_line previous
             WHERE previous.id = line.previous_line_id
               AND line.source = 'replan' AND line.change_id IS NULL
               AND previous.change_id IS NOT NULL""")
        if not cr.rowcount:
            break
        total += cr.rowcount
    _logger.info('CR-207: %s líneas replanificadas con su cambio.', total)
