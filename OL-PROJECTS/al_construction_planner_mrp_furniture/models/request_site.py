# -*- coding: utf-8 -*-
"""Despacho a obra cerrado por la recepción (paquete 1.34, M134-05). Los dos
orígenes (la planta de corte y la de armado) usan el tipo de despacho a obra
de su almacén: con tránsito, el mueble va «En camino a obra» al salir y queda
«En obra» cuando la obra recibe, venga de la pantalla o de Inventario."""
from collections import defaultdict

from odoo import Command, fields, models
from odoo.exceptions import UserError
from odoo.fields import Domain

SITE_SHORTAGE = 'al_construction_planner_mrp_furniture.mail_activity_site_shortage'
ON_SITE = ('on_site', 'installed', 'delivered')


class ConstructionManufacturingRequestUnit(models.Model):
    _inherit = 'construction.manufacturing.request.unit'

    site_picking_id = fields.Many2one('stock.picking', string='Despacho a obra', index=True)
    site_user_id = fields.Many2one('res.users', string='Despachado por')

    def _module_tasks(self):
        """Módulos del mueble (sudo: la planta no lee las tareas de la obra)."""
        return self.env['project.task'].sudo().search([
            ('construction_space_task_id', 'in', self.task_id.ids),
            ('construction_level', '=', 'module')])

    def _site_modules(self):
        """Los módulos que salen con el mueble."""
        return self._module_tasks().filtered(lambda m: m.construction_unit_state not in ON_SITE)

    def _site_chain(self):
        """La salida del mueble y las recepciones que encadena."""
        moves, current = self.env['stock.move'], self.site_picking_id.move_ids
        while current:
            moves |= current
            current = current.move_dest_ids - moves
        return moves

    def _site_products(self):
        """{(producto, lote): cantidad} de lo que sale a la obra: el mueble y
        sus módulos con el lote del departamento, lo que tenga."""
        self.ensure_one()
        order, result = self.production_id, defaultdict(float)
        request = self.request_id
        if not self.needs_assembly:
            return {(product, self.env['stock.lot']): qty
                    for product, qty in request._unit_products(self).items()}
        lot = self.env['stock.lot']
        result[order.product_id, lot] = 1.0
        for module in self._site_modules():
            typology = self.task_id.construction_typology_id
            template = typology.module_line_ids.filtered(
                lambda t, m=module: t.code == m.construction_module_code)[:1]
            product = template.product_id
            # Solo los módulos que entraron al terminar la orden.
            if product and product in order.move_finished_ids.filtered(
                    lambda m: m.state == 'done').product_id:
                own = request._construction_plan_or_site()._module_lot(
                    product, self.task_id.construction_apartment_task_id) \
                    if product.tracking != 'none' else lot
                result[product, own] += 1.0
        return result

    def _site_pending(self):
        """Lo del mueble que salió y la obra todavía no recibe."""
        self.ensure_one()
        products = {product for product, _lot in self._site_products()} | {
            self.production_id.product_id}
        products |= set(self.production_id.move_byproduct_ids.product_id)
        return self._site_chain().filtered(
            lambda m: m.state not in ('done', 'cancel') and (
                m.construction_site_unit_id == self
                or not m.construction_site_unit_id and m.product_id in products))

    def _construction_units_received(self):
        """La obra recibió: «En obra». Lo que no llegó queda en la entrega
        pendiente, el mueble sigue en camino y se avisa a quien despachó."""
        arrived = self.filtered(lambda u: not u._site_pending())
        arrived.state = 'site'
        for request, own in self.grouped('request_id').items():
            good, late = own & arrived, own - arrived
            if good:
                request._add_event(self.env._('En obra'), ', '.join(good.mapped('name')))
            for user, units in late.grouped('site_user_id').items():
                names = ', '.join(units.mapped('name'))
                request._add_event(self.env._('Falta recibir en obra'), names)
                request._schedule('site_shortage', user or request.user_id, note=self.env._(
                    'La obra no recibió: %s. Sigue en la entrega pendiente.', names))
            if 'to_site' not in request.unit_ids.mapped('state'):
                # Llegó todo lo despachado: el aviso de lo que faltaba termina.
                # sudo: la obra que recibe no gestiona las actividades de la planta.
                request.sudo().activity_feedback([SITE_SHORTAGE])



class StockMove(models.Model):
    _inherit = 'stock.move'

    # copy=True: la recepción encadenada y la entrega pendiente lo conservan.
    construction_site_unit_id = fields.Many2one(
        'construction.manufacturing.request.unit', string='Mueble despachado', readonly=True,
        copy=True, index='btree_not_null')

    def _prepare_merge_moves_distinct_fields(self):
        return super()._prepare_merge_moves_distinct_fields() + ['construction_site_unit_id']

    def _key_assign_picking(self):
        return super()._key_assign_picking() + (
            self.construction_site_unit_id.sudo().task_id.construction_apartment_task_id,)

    def _search_picking_for_assignation_domain(self):
        """Una recepción en obra por departamento, como el despacho."""
        domain = super()._search_picking_for_assignation_domain()
        if self.construction_site_unit_id:
            # sudo: Inventario no lee las tareas de la obra.
            space_sudo = self.construction_site_unit_id.sudo().task_id
            domain = Domain(domain) & Domain(
                'construction_apartment_task_id', '=', space_sudo.construction_apartment_task_id.id)
        return domain

    def _assign_picking(self):
        """La recepción en obra lleva la obra, el departamento y los paquetes
        de la salida del requerimiento de fabricación."""
        res = super()._assign_picking()
        for picking in self.filtered('construction_site_unit_id').picking_id:
            origin = picking.move_ids.move_orig_ids.picking_id.filtered(
                'construction_package_ids')[:1] \
                or picking.move_ids.move_orig_ids.picking_id[:1]
            if origin and not picking.construction_apartment_task_id:
                picking.write(dict(origin._construction_chain_header_vals(), **{
                    'construction_package_ids': [
                        Command.set(origin.construction_package_ids.ids)]}))
        return res


class StockPicking(models.Model):
    _inherit = 'stock.picking'

    construction_package_ids = fields.Many2many(
        'stock.package', 'stock_picking_construction_package_rel', 'picking_id', 'package_id',
        string='Paquetes', readonly=True, copy=False,
        help='Bultos rotulados que van en el despacho a obra.')

    def _action_done(self):
        res = super()._action_done()
        done = self.filtered(lambda p: p.state == 'done')
        # Solo lo de obra: ventas y punto de venta comparten la base.
        site = done.filtered(lambda p: p.construction_project_id and (
            p.construction_site_dispatch or p.move_ids.construction_site_unit_id))
        if site:
            # sudo: Inventario no edita los muebles del requerimiento.
            site.sudo()._construction_units_out()
        origins = done.move_ids.move_orig_ids.picking_id
        if origins:
            units_sudo = self.env['construction.manufacturing.request.unit'].sudo().search([
                ('state', '=', 'to_site'), ('site_picking_id', 'in', origins.ids)])
            units_sudo._construction_units_received()
        return res

    def _construction_units_out(self):
        """La salida: «En camino a obra» si va al tránsito; «En obra» si va
        directo."""
        for picking in self:
            units = picking.move_ids.filtered(
                lambda m: m.state == 'done').construction_site_unit_id \
                or picking._construction_native_units()
            units = units.filtered(lambda u: u.state not in ('to_site', 'site'))
            if not units:
                continue
            transit = any(m.location_dest_id.usage == 'transit' for m in picking.move_ids)
            units.write({'site_picking_id': picking.id, 'site_user_id': self.env.user.id,
                         'state': 'to_site' if transit else 'site'})
            for request, own in units.grouped('request_id').items():
                request._add_event(
                    self.env._('En camino a obra') if transit else self.env._('En obra'),
                    '%s · %s' % (picking.name, ', '.join(own.mapped('name'))))

    def _construction_native_units(self):
        """Muebles de un despacho hecho a mano en Inventario: los que tienen
        todos sus módulos en él o, sin módulos, los de su producto."""
        self.ensure_one()
        Unit = self.env['construction.manufacturing.request.unit']
        if not self.construction_apartment_task_id:
            return Unit
        candidates = Unit.search([
            ('project_id', '=', self.construction_project_id.id),
            ('state', 'in', ('assembled', 'packed', 'stock', 'received')),
            ('task_id.construction_apartment_task_id', '=',
             self.construction_apartment_task_id.id)])
        left = defaultdict(float)
        for move in self.move_ids.filtered(lambda m: m.state == 'done'):
            left[move.product_id] += move.product_uom._compute_quantity(
                move.quantity, move.product_id.uom_id)
        found = Unit
        for unit in candidates:
            modules = unit._module_tasks()
            shipped = modules.filtered(lambda m: m.construction_shipment_picking_id == self)
            product = unit.production_id.product_id
            if modules and shipped and all(
                    m.construction_unit_state in ON_SITE for m in modules):
                found |= unit
            elif not shipped and left.get(product, 0.0) >= 1:
                left[product] -= 1
                found |= unit
        return found


class ConstructionManufacturingRequest(models.Model):
    _inherit = 'construction.manufacturing.request'

    def _check_site_dispatch_role(self):
        """Producción de la planta de armado despacha los muebles, también los
        de solo corte que pasaron por ella."""
        self._check_pack_role()

    def _site_picking_type(self, warehouse):
        """El tipo de despacho a obra del almacén, el de la compañía o, sin
        ninguno, la salida general."""
        return warehouse.construction_dispatch_type_id \
            or self.company_id.construction_dispatch_type_id or warehouse.out_type_id

    def _site_dispatch(self, units, warehouse, transport=None, packages=True):
        """Un despacho por departamento, con su obra, su dirección y sus
        paquetes. Se llama con sudo, después de comprobar el rol."""
        site = self._site_location()
        picking_type = self._site_picking_type(warehouse)
        transit = picking_type.default_location_dest_id
        if transit.usage != 'transit' or site._child_of(transit):
            transit = self.env['stock.location']
        partner = self.project_id._construction_delivery_partner() or self.project_id.partner_id
        pickings = self.env['stock.picking']
        for apartment, own in units.grouped(
                lambda u: u.task_id.construction_apartment_task_id).items():
            source = self._site_source(own[:1])
            packs = own.finished_package_ids if packages else self.packing_group_ids.pack_ids \
                .filtered(lambda p, a=own: p.content_ids.unit_id & a).package_id
            picking = self.env['stock.picking'].create({
                'picking_type_id': picking_type.id, 'location_id': source.id,
                'location_dest_id': (transit or site).id, 'origin': self.name,
                'partner_id': partner.id, 'project_id': self.project_id.id,
                'construction_project_id': self.project_id.id,
                'construction_apartment_task_id': apartment.id,
                'construction_package_ids': [Command.set(packs.ids)]})
            pairs = []
            for unit in own:
                for (product, lot), qty in unit._site_products().items():
                    move = self._new_piece_move(
                        unit, product, qty, picking_type, self._site_source(unit, product),
                        transit or site, picking, construction_site_unit_id=unit.id,
                        construction_supply_stage=False, construction_lot_id=lot.id,
                        **({'location_final_id': site.id} if transit else {}))
                    pairs.append((move, qty))
            picking.action_assign()
            self._validate_moves(pairs)
            pickings |= picking
        self._post_transport(pickings, transport)
        return pickings

    def _site_source(self, unit, product=None):
        """De dónde sale: donde lo dejó su orden."""
        order = unit.production_id
        if not unit.needs_assembly:
            if unit.in_move_id.state == 'done':
                return unit.in_move_id.location_dest_id
            return self.global_cut_id.location_dest_id
        done = order.move_finished_ids.filtered(lambda m: m.state == 'done' and (
            not product or m.product_id == product))[:1]
        return done.location_dest_id or order.location_dest_id

    def _dispatch_to_site(self, units):
        """Solo corte, directo de la planta de corte a la obra."""
        warehouse = self._cut_picking_type().warehouse_id
        return self._site_dispatch(units, warehouse, packages=False)

    # ------------------------------------------------------------------
    # «Despachar a obra (N)»
    # ------------------------------------------------------------------
    def _site_dispatch_rows(self):
        rows = []
        for apartment, own in self.sudo().unit_ids.filtered(
                lambda u: u.state == 'stock').grouped(
                    lambda u: u.task_id.construction_apartment_task_id).items():
            rows.append({
                'id': apartment.id or False, 'unit_ids': own.ids,
                'name': apartment.name or self.env._('Sin departamento'),
                'units': len(own), 'packages': sum(own.mapped('package_count')) or len(own)})
        return sorted(rows, key=lambda row: row['name'])

    def action_dispatch_site(self, unit_ids, transport=None):
        self._check_site_dispatch_role()
        self._check_global()
        self.lock_for_update()
        units = self._units(unit_ids or [])
        if not units:
            raise UserError(self.env._('Marca al menos un departamento.'))
        if units.filtered(lambda u: u.state != 'stock'):
            raise UserError(self.env._('Solo se despachan muebles listos para despacho.'))
        pickings = self.sudo()._site_dispatch(
            units, self._finished_warehouse().sudo(), transport)
        self._log_event(self.env._('Despacho a obra'), ', '.join(pickings.mapped('name')))
        self.sudo().activity_feedback(
            ['al_construction_planner_mrp_furniture.mail_activity_program_dispatch'])
        return pickings.ids

    # ------------------------------------------------------------------
    # Datos existentes (M134-05, punto 7)
    # ------------------------------------------------------------------
    def action_fix_site_units(self):
        """Pone «En obra» el mueble cuyos módulos ya figuran en la obra en el
        planificador, salvo el que sigue en una entrega por recibir."""
        self._check_plant_manager()
        # sudo: el jefe de planta no lee las tareas de todas las obras.
        requests_sudo = self.sudo() or self.sudo().search([('is_global', '=', True)])
        fixed = self.env['construction.manufacturing.request.unit'].sudo()
        for unit in requests_sudo.unit_ids.filtered(lambda u: u.state != 'site'):
            modules = unit._module_tasks()
            if not modules or any(m.construction_unit_state not in ON_SITE for m in modules):
                continue
            if unit.state == 'to_site' and unit._site_pending():
                continue
            fixed |= unit
        fixed.state = 'site'
        for request, own in fixed.grouped('request_id').items():
            request._add_event(self.env._('Muebles ya en obra'), ', '.join(own.mapped('name')))
        return {
            'type': 'ir.actions.client', 'tag': 'display_notification',
            'params': {'type': 'success' if fixed else 'info', 'message': self.env._(
                '%s muebles pasaron a «En obra».', len(fixed)) if fixed else self.env._(
                    'Ningún mueble por corregir.'),
                'next': {'type': 'ir.actions.client', 'tag': 'soft_reload'}}}
