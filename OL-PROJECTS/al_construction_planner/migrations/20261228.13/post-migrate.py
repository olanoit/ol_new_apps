# -*- coding: utf-8 -*-
"""Paquete 30 de CREVAL, correcciones, punto 6: la unidad de las partidas fuera de
la venta y subpartidas que ya entraron desde Project. Las cargas no la guardaban y
«Alcance» decía «Falta unidad»."""
from odoo import SUPERUSER_ID, api
from odoo.tools import SQL


def migrate(cr, version):
    if not version:
        return
    env = api.Environment(cr, SUPERUSER_ID, {'active_test': False})
    made = set()
    for load in env['construction.project.load'].search([('state', '=', 'applied')]):
        made.update((load.undo or {}).get('created') or [])
    tasks = env['project.task'].browse(sorted(made)).exists().filtered(
        lambda task: task.construction_item and not task.construction_uom_id)
    # De arriba abajo: una subpartida toma la de la partida de la que cuelga. En
    # SQL: es un dato que faltaba, sin avisos ni recálculos.
    units = {}
    for task in tasks.sorted(lambda task: (len(task.construction_item), task.id)):
        parent = task.parent_id
        uom = task.construction_partida_id.uom_id.id or units.get(parent.id) \
            or parent._construction_content_uom().id or parent.construction_partida_id.uom_id.id
        if uom:
            units[task.id] = uom
            cr.execute(SQL(
                'UPDATE project_task SET construction_uom_id = %s WHERE id = %s', uom, task.id))
    tasks.invalidate_recordset(['construction_uom_id'])
