# -*- coding: utf-8 -*-
"""Paquete 1.31, M131-03: reparto de los accesorios entre las órdenes de
armado.

Sin material del plan, lo cargado en un nivel va en partes iguales a los
muebles por armar de ese nivel. Con material del plan, la corrección del total
sigue la proporción de la receta de cada orden. Lo que se cuenta por unidades
se reparte entero: el resto, de a uno a los primeros muebles del árbol."""
from collections import Counter, defaultdict

from odoo import models
from odoo.exceptions import UserError
from odoo.tools.misc import formatLang

from odoo.addons.al_construction_planner.models.common import can_see_amounts

EPSILON = 1e-6
#: Más cantidades distintas que estas se resumen con la menor y la mayor.
SHOWN_GROUPS = 3
#: Unidades de lo que se mide: peso, longitud, área, volumen y tiempo.
MEASURED_UNITS = ('product_uom_kgm', 'product_uom_meter', 'uom_square_meter',
                  'product_uom_litre', 'product_uom_cubic_meter', 'product_uom_hour')


class ConstructionManufacturingRequest(models.Model):
    _inherit = 'construction.manufacturing.request'

    # ------------------------------------------------------------------
    # Cálculo
    # ------------------------------------------------------------------
    def _split_step(self, product):
        """La menor parte que recibe un mueble, en la unidad del producto: una
        unidad si se cuenta por unidades; si no, la precisión de cantidades.

        Paquete 1.33, M133-06: lo que no se mide (juego, par, rollo) también
        se cuenta, aunque su unidad no diga cuántas unidades trae."""
        unit = self.env.ref('uom.product_uom_unit')
        if product.uom_id._has_common_reference(unit):
            return unit._compute_quantity(1.0, product.uom_id, round=False)
        measured = [self.env.ref('uom.%s' % name, raise_if_not_found=False)
                    for name in MEASURED_UNITS]
        if not any(uom and product.uom_id._has_common_reference(uom) for uom in measured):
            return 1.0
        return 10 ** -self.env['decimal.precision'].precision_get('Product Unit')

    def _split_qty(self, product, qty, weights):
        """Reparte ``qty`` según ``weights``; la suma es siempre ``qty``."""
        total = sum(weights)
        if not total or qty <= 0:
            return [0.0] * len(weights)
        step = self._split_step(product)
        parts = [int(qty * weight / total / step + EPSILON) for weight in weights]
        left = qty - sum(parts) * step
        own = [index for index, weight in enumerate(weights) if weight > 0]
        for index in own[:int(left / step + EPSILON)]:
            parts[index] += 1
            left -= step
        result = [round(part * step, 6) for part in parts]
        if abs(left) > EPSILON:
            # Lo que no llega a una parte entera («2.5» unidades) no se pierde.
            result[own[0]] = round(result[own[0]] + left, 6)
        return result

    def _assembly_space_order(self):
        """Los muebles por armar, en el orden del árbol de la pantalla."""
        self.ensure_one()
        assembly = self._assembly_spaces()
        position = {node['task_id']: index for index, node in enumerate(self._tree_data())
                    if node['space']}
        return assembly.sorted(lambda space: position.get(space.id, len(position)))

    def _level_assembly_spaces(self, task, ordered):
        """Los muebles por armar dentro de un nivel; sin nivel, todos."""
        if not task:
            return ordered
        path = task.construction_path or ''
        return ordered.filtered(
            lambda s: s == task or (path and (s.construction_path or '').startswith(path)))

    def _assembly_accessory_moves(self, orders):
        moves = orders.move_raw_ids.filtered(lambda m: m.state != 'cancel')
        return moves - self.env['stock.move'].union(*(self._piece_moves(o) for o in orders))

    def _assembly_current(self, orders):
        """{producto: {orden: cantidad}} de los accesorios que ya traen."""
        current = defaultdict(lambda: defaultdict(float))
        for move in self._assembly_accessory_moves(orders):
            current[move.product_id][move.raw_material_production_id] += \
                move.product_uom._compute_quantity(
                    move.product_uom_qty, move.product_id.uom_id, round=False)
        return current

    def _split_order_spaces(self, product, order, qty, ordered):
        """[(orden, mueble, cantidad)]: lo de una orden entre sus muebles."""
        spaces = ordered.filtered(lambda s: s in order.construction_space_task_ids)
        return list(zip([order] * len(spaces), spaces,
                        self._split_qty(product, qty, [1] * len(spaces))))

    def _assembly_line_split(self, line, orders, ordered, current):
        """[(orden, mueble, cantidad)] de una línea del bloque antes de
        pedirla."""
        product = line.product_id
        own = current.get(product, {})
        total = sum(own.values())
        if not line.task_id and total and self._stage_has_plan('assembly'):
            # Con receta: la corrección sigue las proporciones del plan.
            by_tree = sorted((order for order in orders if own.get(order)), key=lambda o: min(
                (ordered.ids.index(s.id) for s in o.construction_space_task_ids
                 if s.id in ordered.ids), default=len(ordered)))
            quantities = [own[order] for order in by_tree]
            if not product.uom_id.is_zero(line.qty - total):
                quantities = self._split_qty(product, line.qty, quantities)
            result = []
            for order, qty in zip(by_tree, quantities):
                result += self._split_order_spaces(product, order, qty, ordered)
            return result
        spaces = self._level_assembly_spaces(line.task_id, ordered) or ordered
        result = []
        for space, qty in zip(spaces, self._split_qty(product, line.qty, [1] * len(spaces))):
            own_orders = orders.filtered(lambda o, s=space: s in o.construction_space_task_ids)
            result += zip(own_orders, [space] * len(own_orders),
                          self._split_qty(product, qty, [1] * len(own_orders)))
        return result

    def _assembly_split(self, orders=None):
        """{producto: [(orden, mueble, cantidad)]} del material para armado:
        lo que se va a pedir o, ya pedido, lo que lleva cada orden."""
        self.ensure_one()
        request = self.sudo()
        orders = orders if orders is not None else request._assembly_orders()
        ordered = request._assembly_space_order()
        current = request._assembly_current(orders)
        result = defaultdict(list)
        if request._stage_requested('assembly'):
            for product, own in current.items():
                for order, qty in own.items():
                    result[product] += request._split_order_spaces(product, order, qty, ordered)
            return result
        for line in request._stage_lines('assembly'):
            result[line.product_id] += request._assembly_line_split(
                line, orders, ordered, current)
        return result

    # ------------------------------------------------------------------
    # Al pedir
    # ------------------------------------------------------------------
    def _apply_assembly_block(self, orders):
        """Lo cargado en el bloque llega a cada orden según el reparto."""
        split = self._assembly_split(orders)
        moves = self._assembly_accessory_moves(orders)
        for product in set(split) | set(moves.product_id):
            wanted = defaultdict(float)
            for order, _space, qty in split.get(product, []):
                wanted[order] += qty
            for order in orders:
                self._set_order_accessory(order, product, wanted.get(order, 0.0), moves.filtered(
                    lambda m, o=order, p=product: m.raw_material_production_id == o
                    and m.product_id == p))
        for order in orders.filtered(lambda p: p.state != 'draft'):
            order.move_raw_ids.filtered(lambda m: m.state == 'draft')._action_confirm(merge=False)

    def _set_order_accessory(self, order, product, wanted, moves):
        uom = product.uom_id
        quantities = {move: move.product_uom._compute_quantity(
            move.product_uom_qty, uom, round=False) for move in moves}
        delta = wanted - sum(quantities.values())
        if uom.is_zero(delta):
            return
        if not moves:
            self.env['stock.move'].create(dict(
                order._get_move_raw_values(product, delta, uom),
                construction_supply_stage='assembly', construction_supply_hold=True))
            return
        for move in moves.sorted(lambda m: -quantities[m]):
            new = max(quantities[move] + delta, 0.0)
            delta -= new - quantities[move]
            move.product_uom_qty = uom._compute_quantity(new, move.product_uom, round=False)
            if uom.is_zero(delta):
                break

    # ------------------------------------------------------------------
    # Pantalla
    # ------------------------------------------------------------------
    def _qty_text(self, qty):
        """Sin decimales si es entera."""
        return formatLang(self.env, qty, digits=0 if abs(qty - round(qty)) < 0.005 else 2)

    def _split_groups_text(self, quantities):
        """«3 en 12 y 2 en 2»."""
        groups = sorted(Counter(round(qty, 2) for qty in quantities).items(), reverse=True)
        if len(groups) == 1:
            return self.env._('%s en cada uno', self._qty_text(groups[0][0]))
        if len(groups) > SHOWN_GROUPS:
            return self.env._('entre %(low)s y %(high)s en cada uno',
                              low=self._qty_text(groups[-1][0]), high=self._qty_text(groups[0][0]))
        texts = [self.env._('%(qty)s en %(count)s', qty=self._qty_text(qty), count=count)
                 for qty, count in groups]
        return self.env._('%(first)s y %(last)s', first=', '.join(texts[:-1]), last=texts[-1])

    def _split_text(self, line, rows):
        """La línea del reparto; vacía si lo cargado es de un solo mueble."""
        by_space = defaultdict(float)
        for _order, space, qty in rows:
            by_space[space] += qty
        if not by_space or (line.task_id and line.task_id in by_space):
            return ''
        count = len(by_space)
        if count == 1:
            return self.env._('Va completo a %s', next(iter(by_space)).name)
        if self._stage_requested('assembly'):
            text = self.env._('Repartido entre %(count)s %(noun)s por armar: %(groups)s')
        elif self._stage_has_plan('assembly') and not line.task_id \
                and self._assembly_in_recipe(line.product_id):
            text = self.env._('Se reparte según la receta entre %(count)s %(noun)s por armar: '
                              '%(groups)s')
        else:
            text = self.env._('Se reparte entre los %(count)s %(noun)s por armar: %(groups)s')
        return text % {'count': count, 'noun': self._noun(count),
                       'groups': self._split_groups_text(by_space.values())}

    def _assembly_in_recipe(self, product):
        return any(by_product.get(product) for by_product in self._plan_qty('assembly').values())

    def get_assembly_split(self):
        """M131-03, punto 6: cómo se reparte cada línea del bloque y su tabla
        por orden; el costo, solo a quien ve montos."""
        self._check_screen()
        see_amounts = can_see_amounts(self.env)
        request = self.sudo()
        orders = request._assembly_orders()
        ordered = request._assembly_space_order()
        current = request._assembly_current(orders)
        lines = request._stage_lines('assembly')
        splits = {line: request._assembly_line_split(line, orders, ordered, current)
                  for line in lines}
        if request._stage_requested('assembly'):
            request._split_as_requested(splits, ordered, orders)
        prices = request._plan_prices('assembly') if see_amounts else {}
        result = {}
        for line, rows in splits.items():
            product = line.product_id
            text = request._split_text(line, rows)
            if not text:
                continue
            price = prices.get(product, product.with_company(
                request.company_id).standard_price) if see_amounts else 0.0
            data = {
                'text': text, 'unit': request._unit_label(
                    product, self.env['construction.material.family'].sudo()._by_product(
                        product)[product].kind, 2),
                'total': request._qty_text(sum(qty for _o, _s, qty in rows)),
                'rows': [dict({
                    'key': index, 'order': order.name, 'space': ' · '.join(filter(None, [
                        space.name, space.construction_apartment_task_id.name,
                        space.construction_typology_id.name])),
                    'qty': request._qty_text(qty),
                }, **({'amount': qty * price} if see_amounts else {}))
                    for index, (order, space, qty) in enumerate(rows)]}
            if see_amounts:
                data['amount'] = sum(qty * price for _o, _s, qty in rows)
            result[line.id] = data
        return {'lines': result, 'see_amounts': see_amounts,
                'currency': request.currency_id.symbol}

    def _split_as_requested(self, splits, ordered, orders):
        """Ya pedido, manda lo que lleva cada orden: los requerimientos
        anteriores al reparto no se recalculan."""
        done = self._assembly_split(orders)
        for product in {line.product_id for line in splits}:
            own = [line for line in splits if line.product_id == product]
            wanted, real = defaultdict(float), defaultdict(float)
            for order, _space, qty in (row for line in own for row in splits[line]):
                wanted[order] += qty
            for order, _space, qty in done.get(product, []):
                real[order] += qty
            if all(product.uom_id.is_zero(wanted[order] - real[order]) for order in orders):
                continue
            for line in own:
                level = self._level_assembly_spaces(line.task_id, ordered) or ordered
                splits[line] = [row for row in done.get(product, []) if row[1] in level]

    def action_material_add(self, stage, product_id, qty, task_id=False):
        if stage == 'assembly' and task_id:
            task = self.env['project.task'].browse(task_id)
            request = self.sudo()
            if not request._level_assembly_spaces(task.sudo(), request._assembly_spaces()):
                raise UserError(self.env._(
                    '%s no tiene muebles por armar: el accesorio se carga donde se arma.',
                    task.sudo().name))
        return super().action_material_add(stage, product_id, qty, task_id)
