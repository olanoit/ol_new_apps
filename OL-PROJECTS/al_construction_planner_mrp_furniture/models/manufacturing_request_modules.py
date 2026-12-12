# -*- coding: utf-8 -*-
"""Módulos del mueble al cerrar su armado desde la pantalla del almacén
(paquete 1.26, M126-10): cada módulo sale con el lote de su departamento y
solo los de los muebles recibidos pasan a «Producido»."""
from collections import defaultdict

from odoo import Command, models


class ConstructionManufacturingRequest(models.Model):
    _inherit = 'construction.manufacturing.request'

    def _before_assembly_close(self, order, units, partial):
        super()._before_assembly_close(order, units, partial)
        modules = order.construction_module_task_ids
        own = modules.filtered(lambda m: m.construction_space_task_id in units.task_id)
        if partial:
            order.construction_module_task_ids = [Command.set(own.ids)]
        for move in order.move_byproduct_ids.filtered(
                lambda m: m.state not in ('done', 'cancel') and m.has_tracking != 'none'):
            quantities = defaultdict(float)
            total = move.quantity
            for unit in units:
                quantities[unit.task_id.construction_apartment_task_id] += total / len(units)
            move.move_line_ids.unlink()
            self.env['stock.move.line'].create([{
                'move_id': move.id, 'company_id': move.company_id.id,
                'product_id': move.product_id.id, 'product_uom_id': move.product_uom.id,
                'lot_id': self._construction_plan_or_site()._module_lot(
                    move.product_id, apartment).id,
                'quantity': qty, 'location_id': move.location_id.id,
                'location_dest_id': move.location_dest_id.id,
            } for apartment, qty in quantities.items() if qty])
            move.picked = True
        return modules - own

    def _after_assembly_split(self, rest, data):
        super()._after_assembly_split(rest, data)
        if data:
            rest.construction_module_task_ids = [Command.set(data.ids)]
