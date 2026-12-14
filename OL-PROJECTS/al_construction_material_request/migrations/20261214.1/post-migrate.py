# -*- coding: utf-8 -*-
"""Paquete 14 de CREVAL.

- CR-123: en los requerimientos de compra que nacieron de un requerimiento de
  obra, «Solicitado por» guardaba a quien lo procesó: pasa a «Comprador», y
  «Solicitado por» queda con quien pidió en la obra.
- CR-114: recalcula «Por ordenar» de las solicitudes abiertas con lo que
  compró cada orden.
"""
from odoo import SUPERUSER_ID, api


def migrate(cr, version):
    cr.execute("""
        UPDATE purchase_request pr
           SET construction_buyer_id = pr.requested_by,
               requested_by = COALESCE(mr.requested_by, pr.requested_by)
          FROM construction_material_request mr
         WHERE mr.id = pr.construction_request_id
           AND pr.construction_buyer_id IS NULL
    """)
    cr.execute("""
        UPDATE purchase_request_line line
           SET requested_by = pr.requested_by
          FROM purchase_request pr
         WHERE pr.id = line.request_id
           AND line.requested_by IS DISTINCT FROM pr.requested_by
    """)
    env = api.Environment(cr, SUPERUSER_ID, {})
    lines = env['purchase.request.line'].search([
        ('request_state', 'in', ('draft', 'to_approve', 'approved', 'in_progress'))])
    env.add_to_compute(lines._fields['al_qty_to_order'], lines)
    lines._recompute_recordset(['al_qty_to_order'])
    env.flush_all()
