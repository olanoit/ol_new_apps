# -*- coding: utf-8 -*-
"""Costo del corte por mueble (paquete 1.26, M126-13, punto 4)."""
from collections import defaultdict

from odoo import fields, models

from .request_unit import COST_RULES


class ConstructionManufacturingRequest(models.Model):
    _inherit = 'construction.manufacturing.request'

    cut_rule = fields.Selection(
        COST_RULES, string='Regla del costo del corte', readonly=True,
        help='Se fija al pedir para corte.')
    cut_by_piece = fields.Boolean(string='Costeo por medida al pedir', readonly=True)

    def _construction_protected_fields(self):
        return super()._construction_protected_fields() | {'cut_rule', 'cut_by_piece'}

    def _piece_switch(self):
        """«Costeo por medida» del tipo de operación de corte, si está el
        módulo que lo da."""
        picking_type = self._cut_picking_type().sudo()
        return bool('piece_costing_default' in picking_type._fields
                    and picking_type.piece_costing_default)

    def _piece_mode(self):
        self.ensure_one()
        if self.cut_requested_date or self.global_cut_id:
            return self.cut_by_piece
        return bool(self.piece_ids) and self._piece_switch()

    def _current_rule(self):
        if self.cut_rule:
            return self.cut_rule
        if self.piece_ids:
            return 'piece' if self._piece_switch() else 'area'
        return 'plan' if self._stage_has_plan('cut') else 'equal'

    def _create_cut_order(self, date):
        self.cut_rule = self._current_rule()
        self.cut_by_piece = self.cut_rule == 'piece'
        return super()._create_cut_order(date)

    def action_cancel_cut(self):
        by_piece = self.cut_by_piece
        res = super().action_cancel_cut()
        request = self.sudo()
        request.write({'cut_rule': False, 'cut_by_piece': False})
        for order in request._assembly_orders() if by_piece else ():
            # Vuelve el paquete de piezas de su lista.
            pieces = order.move_raw_ids.filtered(
                lambda m: m.construction_supply_stage == 'pieces' and not m.bom_line_id)
            pieces.filtered(lambda m: m.state != 'draft')._action_cancel()
            package = order.move_raw_ids.filtered('bom_line_id.construction_intermediate')
            package.write({'state': 'draft' if order.state == 'draft' else 'waiting',
                           'construction_supply_stage': 'pieces',
                           'construction_supply_hold': True})
            pieces.filtered(lambda m: m.state in ('draft', 'cancel')).unlink()
        return res

    def _cut_cost_by_space(self, total, by_product=None):
        """({ambiente: costo}, diferencia). ``by_product``: {material: costo
        consumido}; lo que no es de una pieza se reparte por área."""
        currency = self.company_id.currency_id
        if self._current_rule() == 'area':
            shares = self._area_shares(total, by_product or {})
        else:
            weights, by_plan = self._cut_cost_weights()
            base = sum(weights.values())
            if by_plan and base:
                return weights, currency.round(total - base)
            count = len(weights) or 1
            shares = {space: total * (weight / base if base else 1.0 / count)
                      for space, weight in weights.items()}
        costs = {space: currency.round(cost) for space, cost in shares.items()}
        if costs:
            # El redondeo va al mueble de mayor participación.
            biggest = max(costs, key=lambda s: costs[s])
            costs[biggest] += currency.round(total - sum(costs.values()))
        return costs, 0.0

    def _area_shares(self, total, by_product):
        """Cada tablero por el área cortada de él, cada canto por sus metros y
        el resto por el área total. Paquete 1.27, M127-04: la parte de las
        piezas sin mueble se reparte en proporción al plan de ese material."""
        areas, edges = defaultdict(lambda: defaultdict(float)), defaultdict(
            lambda: defaultdict(float))
        total_area = defaultdict(float)
        for piece in self.piece_ids:
            areas[piece.product_id][piece.task_id] += piece.area_m2
            total_area[piece.task_id] += piece.area_m2
            for product, meters in piece._edge_meters().items():
                edges[product][piece.task_id] += meters
        shares = dict.fromkeys(self.space_task_ids, 0.0)
        no_unit = self.env['project.task']
        rest = total
        for product, cost in by_product.items():
            base = edges.get(product) or areas.get(product)
            if not base or not sum(base.values()):
                continue
            measure_total = sum(base.values())
            for space, measure in base.items():
                part = cost * measure / measure_total
                if space == no_unit:
                    for target, weight in self._plan_share(product).items():
                        shares[target] = shares.get(target, 0.0) + part * weight
                else:
                    shares[space] += part
            rest -= cost
        total_area.pop(no_unit, None)
        base = sum(total_area.values())
        for space in shares:
            shares[space] += rest * (total_area[space] / base if base else 1.0 / len(shares))
        return shares

    def _plan_share(self, product):
        """{mueble: peso} con que se reparte un material de piezas sin mueble:
        lo que el plan asignaba a cada mueble; si el plan no lo trae, partes
        iguales entre los muebles de corte."""
        plan = {space: by_product.get(product, 0.0)
                for space, by_product in self._plan_qty('cut').items()}
        base = sum(plan.values())
        if base:
            return {space: qty / base for space, qty in plan.items() if qty}
        spaces = self.unit_ids.task_id or self.space_task_ids
        return {space: 1.0 / len(spaces) for space in spaces} if spaces else {}

    def _has_unassigned_pieces(self):
        return bool(self.sudo().piece_ids.filtered(lambda p: not p.task_id))

    def _store_cut_costs(self, order, consumed_moves, outputs):
        """Guarda el costo de cada mueble y devuelve {salida: costo}."""
        self.ensure_one()
        fixed = order.move_finished_ids.filtered(
            lambda m: m.construction_fixed_cost and m.state not in ('done', 'cancel'))
        by_product = defaultdict(float)
        for move in consumed_moves:
            product = move.product_id
            if product.construction_is_remnant:
                product = product.construction_remnant_source_tmpl_id.product_variant_id
            # Odoo 20: el consumo vale en negativo; el costo es su valor absoluto.
            by_product[product] += abs(move.value)
        # El retazo se descuenta de su tablero.
        for move in fixed:
            by_product[move.product_id.construction_remnant_source_tmpl_id.product_variant_id] \
                -= move.construction_fixed_cost
        main_qty = sum(outputs.filtered(
            lambda m: m.product_id == order.product_id).mapped('quantity'))
        total = sum(by_product.values()) + order.extra_cost * main_qty + sum(
            wo._cal_cost() for wo in order.workorder_ids)
        costs, difference = self._cut_cost_by_space(total, by_product)
        self.cut_cost_difference = difference
        base = sum(costs.values())
        for unit in self.unit_ids:
            cost = costs.get(unit.task_id, 0.0)
            unit.write({
                'cost': cost, 'cost_rule': self._current_rule(),
                'cost_share': cost / base * 100 if base else 0.0,
                'area_m2': self._unit_area(unit), 'edge_m': self._unit_edge(unit)})
        result = defaultdict(float)
        spaces_by_product = self._output_spaces()
        for product in outputs.product_id:
            spaces = spaces_by_product[product]
            for space in spaces:
                result[product] += costs.get(space, 0.0)
        return dict(result)

    def _store_piece_costs(self, outputs):
        unit_cost = {move.product_id: move.price_unit for move in outputs}
        total = 0.0
        for unit in self.unit_ids:
            unit.cost = sum(unit_cost.get(product, 0.0) * qty
                            for product, qty in self._unit_piece_products(unit).items())
            total += unit.cost
        for unit in self.unit_ids:
            unit.write({
                'cost_rule': 'piece', 'cost_share': unit.cost / total * 100 if total else 0.0,
                'area_m2': self._unit_area(unit), 'edge_m': self._unit_edge(unit)})

    def _unit_area(self, unit):
        return sum(self.piece_ids.filtered(lambda p: p.task_id == unit.task_id).mapped('area_m2'))

    def _unit_edge(self, unit):
        return sum(self.piece_ids.filtered(lambda p: p.task_id == unit.task_id).mapped('edge_m'))

    def _area_by_board(self):
        result = defaultdict(float)
        for piece in self.piece_ids:
            result[piece.product_id] += piece.area_m2
        return result

    def _unit_piece_products(self, unit):
        result = defaultdict(float)
        for piece in self.piece_ids.filtered(lambda p: p.task_id == unit.task_id):
            if piece.piece_product_id:
                result[piece.piece_product_id] += piece.qty
        return result

    # Con «Costeo por medida», las salidas son los productos-pieza y el armado
    # los consume en lugar del paquete.
    def _cut_outputs(self):
        if not self.cut_by_piece:
            return super()._cut_outputs()
        outputs = {}
        for piece in self.piece_ids.filtered('piece_product_id'):
            data = outputs.setdefault(
                piece.piece_product_id, [0.0, self.env['project.task']])
            data[0] += piece.qty
            data[1] |= piece.task_id
        return outputs

    def _output_spaces(self):
        if not self.cut_by_piece:
            return super()._output_spaces()
        result = defaultdict(lambda: self.env['project.task'])
        for piece in self.piece_ids.filtered('piece_product_id'):
            result[piece.piece_product_id] |= piece.task_id
        return result

    def _confirm_assembly(self, orders, date):
        if self.cut_by_piece:
            for order in orders:
                self._use_piece_components(order)
        return super()._confirm_assembly(orders, date)

    def _use_piece_components(self, order):
        pieces = self.piece_ids.filtered(
            lambda p: p.task_id in order.construction_space_task_ids and p.piece_product_id)
        package = self._piece_moves(order).filtered('bom_line_id')
        if not pieces or not package:
            return
        quantities = defaultdict(float)
        for piece in pieces:
            quantities[piece.piece_product_id] += piece.qty
        confirmed = order.state != 'draft'
        package._action_cancel()
        moves = self.env['stock.move'].create([
            dict(order._get_move_raw_values(product, qty, product.uom_id),
                 construction_supply_stage='pieces', construction_supply_hold=True,
                 reference_ids=[fields.Command.set(
                     (order.reference_ids | self.reference_id).ids)])
            for product, qty in quantities.items()])
        if confirmed:
            moves._adjust_procure_method()
            moves._action_confirm(merge=False)
