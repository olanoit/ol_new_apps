# -*- coding: utf-8 -*-
"""Paquete 1.27, M127-01, punto 7: los requerimientos ya pedidos para corte
quedan «Aprobado»; los demás de orden global, «En análisis»."""
from odoo.tools import SQL


def migrate(cr, version):
    if not version:
        return
    cr.execute(SQL("""
        UPDATE construction_manufacturing_request
           SET analysis_state = CASE WHEN cut_requested_date IS NOT NULL THEN 'approved'
                                     ELSE 'analysis' END
         WHERE is_global AND analysis_state IS NULL
    """))
    cr.execute(SQL("""
        UPDATE construction_manufacturing_request_material m
           SET qty_approved = m.qty
          FROM construction_manufacturing_request r
         WHERE m.request_id = r.id AND r.cut_requested_date IS NOT NULL AND m.stage = 'cut'
    """))
