# -*- coding: utf-8 -*-
"""Del corte al almacén (paquete 1.26, M126-06 a M126-10 y M126-14)."""
from collections import defaultdict

from odoo import Command, fields, models
from odoo.exceptions import AccessError, UserError

from odoo.addons.al_construction_planner.models.common import EXCEED_CHECKED

from .global_order_config import PLANT_MANAGER_GROUP
from .request_global import PROJECT_HEAD
from .request_global_production import REQUEST_CONFIRM

ASSEMBLY_GROUP = 'al_construction_planner_mrp_furniture.group_assembly_supervisor'
READY_STATES = ('arrived', 'assembling', 'assembled')
#: El mueble ya se armó, o no necesitaba.
ASSEMBLED_STATES = ('assembled', 'packed', 'stock', 'to_site', 'site')
COMPLEMENT_REASONS = [
    ('damaged', 'Pieza dañada o mal cortada'),
    ('breakdown', 'Despiece nuevo'),
    ('customer', 'Cambio del cliente'),
    ('other', 'Otro'),
]


class MrpProduction(models.Model):
    _inherit = 'mrp.production'

    construction_is_complement = fields.Boolean(
        string='Corte complementario', readonly=True, copy=False)
    construction_complement_reason = fields.Selection(
        COMPLEMENT_REASONS, string='Motivo del complementario', readonly=True, copy=False)
    construction_complement_unit_ids = fields.Many2many(
        'construction.manufacturing.request.unit', 'mrp_production_request_unit_rel',
        'production_id', 'unit_id', string='Muebles del complementario', readonly=True, copy=False)
    construction_cut_started = fields.Datetime(string='Corte iniciado', readonly=True, copy=False)

    def _construction_control_fields(self):
        return super()._construction_control_fields() | {
            'construction_is_complement', 'construction_complement_unit_ids'}

    def _get_backorder_mo_vals(self):
        values = super()._get_backorder_mo_vals()
        # El resto de una orden de armado sigue en su requerimiento.
        if self.construction_mrp_request_id.is_global:
            values.update({
                'construction_mrp_request_id': self.construction_mrp_request_id.id,
                'construction_plan_id': self.construction_plan_id.id,
                'construction_space_task_ids': [Command.set(self.construction_space_task_ids.ids)],
                'construction_typology_id': self.construction_typology_id.id,
                'construction_group_task_id': self.construction_group_task_id.id,
            })
        return values

    def _construction_fixed_prices(self, consumed_moves):
        """Complementario: {producto: costo} de sus salidas. El paquete de un
        mueble por armar toma su parte; el mueble de solo corte entra y sale a
        su costo, y lo consumido queda en el costo de su mueble."""
        self.ensure_one()
        request_sudo = self.construction_mrp_request_id.sudo()
        total = sum(consumed_moves.mapped('value')) + sum(
            wo._cal_cost() for wo in self.workorder_ids)
        units = self.construction_complement_unit_ids.sudo()
        areas = {unit: request_sudo._unit_area(unit) for unit in units}
        base = sum(areas.values())
        prices = defaultdict(float)
        for unit in units:
            share = total * (areas[unit] / base if base else 1.0 / len(units))
            unit.cost_complement += share
            product = request_sudo._unit_base_product(unit)
            prices[product] += share if unit.needs_assembly else product.standard_price
        return prices


class MrpWorkorder(models.Model):
    _inherit = 'mrp.workorder'

    def _construction_start_timer(self):
        """Inicia el tiempo. Enterprise solo lo lleva por empleado: sin uno
        ligado al usuario, el tramo queda a su nombre."""
        self.ensure_one()
        if self.time_ids.filtered(lambda t: not t.date_end):
            return
        if 'employee_ids' in self._fields and not self.env.user.employee_id:
            self.button_start(bypass=True)
        else:
            self.button_start()
        if not self.time_ids.filtered(lambda t: not t.date_end):
            self.env['mrp.workcenter.productivity'].create(
                self._prepare_timeline_vals(self.duration, fields.Datetime.now()))


class ConstructionManufacturingRequest(models.Model):
    _inherit = 'construction.manufacturing.request'

    unit_ids = fields.One2many(
        'construction.manufacturing.request.unit', 'request_id', string='Muebles', readonly=True)
    event_ids = fields.One2many(
        'construction.manufacturing.request.event', 'request_id', string='Línea de tiempo',
        readonly=True)
    complement_ids = fields.One2many(
        'mrp.production', 'construction_mrp_request_id', string='Complementarios',
        domain=[('construction_is_complement', '=', True)])

    def _construction_protected_fields(self):
        return super()._construction_protected_fields() | {'unit_ids', 'event_ids'}

    def _first_level_orders(self):
        return super()._first_level_orders().filtered(
            lambda p: not p.construction_is_complement)

    # ------------------------------------------------------------------
    # Roles y eventos
    # ------------------------------------------------------------------
    def _head_keeps_warehouse(self, stage):
        """Gancho: el encargado hace de almacenero (paquete 1.31, M131-01)."""
        return False

    def _check_warehouse_role(self, stage='cut'):
        """El almacén. El jefe de planta mira: no recibe ni despacha, salvo
        que también administre Inventario. ``stage``: la parte cuya planta
        recibe o despacha."""
        user = self.env.user
        self._check_stage_operator(stage, strict=False)
        if not self.env.su and (not user.has_group('stock.group_stock_user') or (
                user.has_group(PLANT_MANAGER_GROUP) or user.has_group(ASSEMBLY_GROUP))
                and not user.has_group('stock.group_stock_manager')
                and not self._head_keeps_warehouse(stage)):
            raise AccessError(self.env._('Esta pantalla la opera el almacén.'))
        self.check_access('read')

    def _check_assembly_role(self):
        if not self.env.su and not (self.env.user.has_group(PLANT_MANAGER_GROUP)
                                    or self.env.user.has_group(ASSEMBLY_GROUP)):
            raise AccessError(self.env._(
                'El armado lo registra el jefe de planta o el supervisor de armado.'))
        self.check_access('read')

    def _can(self, check, *args):
        try:
            getattr(self, check)(*args)
        except AccessError:
            return False
        return True

    def _add_event(self, name, detail='', role='', rows=None):
        """``rows``: los materiales del momento, para «ver detalle» (M128-08)."""
        self.env['construction.manufacturing.request.event'].sudo().create({
            'request_id': self.id, 'name': name, 'detail': detail,
            'role': role or self._event_role(self.env.user), 'user_id': self.env.user.id,
            'rows': rows or False})

    def _event_role(self, user):
        """Paquete 1.28, M128-08: el puesto de quien hizo el evento: el de su
        ficha de empleado o, sin él, el rol en el requerimiento."""
        employee_sudo = user.sudo().employee_id
        job = employee_sudo.job_title or employee_sudo.job_id.name
        if job:
            return job
        for group, label in ((PLANT_MANAGER_GROUP, self.env._('Jefe de planta de producción')),
                             (PROJECT_HEAD, self.env._('Jefatura de proyectos')),
                             (ASSEMBLY_GROUP, self.env._('Supervisor de armado')),
                             ('stock.group_stock_user', self.env._('Almacén'))):
            if user.has_group(group):
                return label
        return user.name

    def _log_event(self, text, detail='', role=''):
        super()._log_event('%s %s' % (text, detail) if detail else text)
        self._add_event(text, detail, role)

    # ------------------------------------------------------------------
    # Muebles
    # ------------------------------------------------------------------
    def action_request_cut(self, date=None):
        res = super().action_request_cut(date)
        self.sudo()._create_units()
        return res

    def _create_units(self):
        self.ensure_one()
        orders = self._assembly_orders()
        order_of = {space: order for order in orders
                    for space in order.construction_space_task_ids}
        for order in self.production_ids.filtered('construction_absorbed_by_id'):
            for space in order.construction_space_task_ids:
                order_of.setdefault(space, order)
        assembly = orders.construction_space_task_ids
        self.env['construction.manufacturing.request.unit'].create([{
            'request_id': self.id, 'task_id': space.id,
            'production_id': order_of.get(space, self.env['mrp.production']).id,
            'needs_assembly': space in assembly,
            'destination': 'assembly' if space in assembly else False,
        } for space in self.space_task_ids - self.unit_ids.task_id])

    def action_cancel_cut(self):
        if self.sudo().complement_ids.filtered(lambda p: p.state not in ('cancel',)):
            raise UserError(self.env._('Hay un pedido complementario: cancélalo antes.'))
        res = super().action_cancel_cut()
        self.sudo().unit_ids.unlink()
        return res

    def _units(self, unit_ids):
        return self.unit_ids.filtered(lambda u: u.id in unit_ids).sudo()

    def _unit_base_product(self, unit):
        """Lo que entrega el corte del mueble: su paquete o el mueble."""
        order = unit.production_id
        if unit.needs_assembly:
            line = order.bom_id.bom_line_ids.filtered('construction_intermediate')[:1]
            return line.product_id or self._piece_moves(order).filtered(
                lambda m: not m.construction_request_unit_id)[:1].product_id
        return order.product_id

    def _unit_products(self, unit):
        """{producto: cantidad} de las piezas del mueble."""
        order = unit.production_id
        if self._piece_mode():
            return self._unit_piece_products(unit)
        spaces = len(order.construction_space_task_ids) or 1
        if not unit.needs_assembly:
            return {order.product_id: order.product_qty / spaces}
        result = defaultdict(float)
        for move in self._piece_moves(order).filtered(
                lambda m: not m.construction_request_unit_id):
            result[move.product_id] += move.product_uom._compute_quantity(
                move.product_uom_qty, move.product_id.uom_id) / spaces
        return result

    # ------------------------------------------------------------------
    # Traslados de las piezas
    # ------------------------------------------------------------------
    def _levels(self, raw_moves):
        """Traslados que traen unas piezas, del más cercano a la producción al
        más lejano. No sigue al traslado ni a la compra del faltante (paquete
        1.33): reponen las existencias de donde salen."""
        levels, current = [], raw_moves.move_orig_ids
        while current:
            current = current.filtered(
                lambda m: not m.production_id and m.state != 'cancel'
                and not m.construction_shortage_stage and not m.purchase_line_id)
            if not current:
                break
            levels.append(current)
            current = current.move_orig_ids
        return levels

    def _unit_moves(self, unit, kind):
        """[(movimiento, cantidad)] por hacer en el despacho («out»), la
        recepción («in») o la entrega a producción («prod»). Incluye lo
        complementario del mueble ya cortado."""
        order = unit.production_id
        base = self._piece_moves(order).filtered(lambda m: not m.construction_request_unit_id)
        extra = order.move_raw_ids.filtered(
            lambda m: m.construction_request_unit_id == unit and m.state != 'cancel'
            and m.construction_source_production_id.state == 'done'
            # La reposición de una pieza pendiente viaja aparte (M134-07).
            and m.construction_source_production_id not in self._pending_orders())
        groups = [(extra, None)]
        done_flag = {'out': unit.base_dispatched, 'in': False,
                     'prod': unit.base_consumed}[kind]
        if not done_flag:
            groups.append((base, dict(self._unit_products(unit))))
        result = []
        for raws, wanted in groups:
            levels = self._levels(raws)
            if len(levels) < 2 and kind != 'prod':
                continue
            chosen = {'prod': levels[:1], 'in': levels[1:-1], 'out': levels[-1:]}[kind]
            for level in chosen:
                left = dict(wanted) if wanted is not None else None
                for move in level.filtered(lambda m: m.state not in ('done', 'cancel')):
                    qty = move.product_uom._compute_quantity(
                        move.product_uom_qty, move.product_id.uom_id)
                    if left is not None:
                        qty = min(qty, left.get(move.product_id, 0.0))
                        left[move.product_id] = left.get(move.product_id, 0.0) - qty
                    if move.product_id.uom_id.compare(qty, 0) > 0:
                        result.append((move, qty))
        return result

    def _validate_moves(self, pairs):
        """Valida las transferencias con esas cantidades; lo demás queda en
        una transferencia pendiente."""
        wanted = defaultdict(float)
        for move, qty in pairs:
            wanted[move] += move.product_id.uom_id._compute_quantity(qty, move.product_uom)
        pickings = self.env['stock.picking'].union(*(move.picking_id for move in wanted))
        for picking in pickings:
            for move in picking.move_ids.filtered(lambda m: m.state not in ('done', 'cancel')):
                qty = wanted.get(move, 0.0)
                move.quantity = qty
                move.picked = bool(qty)
            result = picking.with_context(
                skip_backorder=True, skip_sms=True).button_validate()
            if picking.state != 'done':
                raise UserError(self.env._(
                    'Odoo necesita un dato más en la transferencia %(name)s: ciérrela en su '
                    'vista nativa. %(detail)s', name=picking.name,
                    detail=isinstance(result, dict) and result.get('name') or ''))
        return pickings

    # ------------------------------------------------------------------
    # M126-06 · Cortar y terminar corte
    # ------------------------------------------------------------------
    def _cut_order(self, production_id=False):
        """La orden global o un complementario del requerimiento."""
        self.ensure_one()
        orders = (self.global_cut_id | self.complement_ids).sudo()
        order = orders.filtered(lambda p: p.id == production_id) if production_id \
            else self.sudo().global_cut_id
        if not order:
            raise UserError(self.env._('El requerimiento no tiene orden de corte.'))
        return order

    def _check_cut_role(self, production_id=False):
        self._check_stage_manager('cut')
        self._check_global()
        order = self._cut_order(production_id)
        if order.state in ('draft', 'done', 'cancel'):
            raise UserError(self.env._('El corte ya se cerró.'))
        return order

    def action_cut_start(self, production_id=False):
        order = self._check_cut_role(production_id)
        first = not order.construction_cut_started
        for workorder in order.workorder_ids.filtered(lambda w: w.state not in ('done', 'cancel')):
            workorder._construction_start_timer()
        if first:
            order.construction_cut_started = fields.Datetime.now()
            self._log_event(self.env._('Corte iniciado'))
            self.sudo().activity_feedback(
                ['al_construction_planner_mrp_furniture.mail_activity_start_cut'])
        return True

    def action_cut_pause(self, production_id=False):
        order = self._check_cut_role(production_id)
        order.workorder_ids.end_all()
        return True

    def _check_cut_finish(self, order):
        if order._construction_global_excess_pending():
            names = ', '.join(p.construction_plant_name or p.name
                              for p, *_rest in order._construction_get_excess()) or order.name
            raise UserError(self.env._(
                'El exceso de %s espera la aprobación de la jefatura. Cuando la apruebe, podrás '
                'terminar.', names))

    def action_cut_finish(self, remnants=None, production_id=False):
        """``remnants``: [{'product_id', 'length_mm', 'width_mm', 'qty'}]."""
        order = self._check_cut_role(production_id)
        self._check_cut_finish(order)
        order.workorder_ids.end_all()
        self._declare_remnants(order, remnants or [])
        order.qty_producing = order.product_qty
        order._set_qty_producing()
        result = order.with_context(
            skip_consumption=True, skip_backorder=True, skip_redirection=True).button_mark_done()
        if order.state != 'done':
            raise UserError(self.env._(
                'Odoo necesita un dato más para cerrar el corte: ciérrelo en su vista nativa. %s',
                isinstance(result, dict) and result.get('name') or ''))
        if order.construction_is_complement:
            self._after_complement(order)
        return True

    def _declare_remnants(self, order, remnants):
        boards = order._construction_cut_boards()
        by_board = defaultdict(list)
        for data in remnants:
            by_board[data.get('product_id')].append({
                'length_mm': int(data.get('length_mm') or 0),
                'width_mm': int(data.get('width_mm') or 0), 'qty': int(data.get('qty') or 1)})
        unknown = set(by_board) - set(boards.ids)
        if unknown:
            raise UserError(self.env._('El retazo debe ser de un tablero de este corte.'))
        if not by_board and not order.company_id.construction_cut_closing_required:
            return
        Wizard_sudo = self.env['construction.cut.closing.wizard'].sudo().with_context(
            default_production_id=order.id)
        wizard = Wizard_sudo.create(Wizard_sudo.default_get(list(Wizard_sudo._fields)))
        if not wizard.line_ids:
            return
        areas = self._area_by_board()
        for line in wizard.line_ids:
            if areas.get(line.product_id) and not order.construction_is_complement:
                line.pieces_area_m2 = areas[line.product_id]
            line.remnant_ids = [Command.create(vals) for vals in by_board.get(
                line.product_id.id, [])]
        # Solo los tableros con sobrante, salvo que la compañía exija todos.
        if not order.company_id.construction_cut_closing_required:
            wizard.line_ids.filtered(lambda l: not l.remnant_ids).unlink()
        wizard.action_confirm()

    def _after_cut(self, order):
        """La orden global quedó hecha, desde la pantalla o en su vista."""
        units = self.unit_ids.filtered(lambda u: u.state == 'waiting')
        units.state = 'cut'
        remnants = order.move_finished_ids.filtered('construction_fixed_cost')
        self._log_event(
            self.env._('Corte terminado'),
            (self.env._('1 retazo devuelto') if sum(remnants.mapped('quantity')) == 1
             else self.env._('%s retazos devueltos', int(sum(remnants.mapped('quantity')))))
            if remnants else '', self.env._('jefe de planta'))
        warehouse = order.picking_type_id.warehouse_id
        users = warehouse.construction_pieces_keeper_id or warehouse.construction_keeper_id \
            or self._plant_managers()
        self.activity_feedback(['al_construction_planner_mrp_furniture.mail_activity_start_cut'])
        self._schedule('receive_cut_pieces', users)

    # ------------------------------------------------------------------
    # M126-07 · Recibir y despachar piezas
    # ------------------------------------------------------------------
    def action_receive_piece(self, unit_id, packages):
        self._check_warehouse_role()
        self._check_global()
        unit = self._units([unit_id])
        packages = int(packages or 0)
        if not unit or unit.state not in ('cut', 'received'):
            raise UserError(self.env._('Ese mueble no está por recibir.'))
        if not 1 <= packages <= 999:
            raise UserError(self.env._('Escribe cuántos bultos tiene el mueble.'))
        if self._packing_by() != 'unit':
            raise UserError(self.env._('Este requerimiento se cuenta en «Packing de piezas».'))
        if not self.packing_mode:
            # sudo: con qué se empezó a contar es un dato del requerimiento.
            self.sudo().packing_mode = 'unit'
        unit.write({'state': 'received', 'package_count': packages})
        if not self.unit_ids.filtered(lambda u: u.state in ('waiting', 'cut')):
            self.sudo().activity_feedback(
                ['al_construction_planner_mrp_furniture.mail_activity_receive_cut_pieces'])
            self._log_event(self.env._('Piezas recibidas'),
                            role=self.env._('Almacén de productos intermedios'))
        return True

    def _default_destination(self, unit):
        """El último destino de ese tipo de mueble en la obra."""
        types = unit.task_id._construction_space_types()
        kind = types.get(unit.task_id.id, (False,))[0]
        previous = self.env['construction.manufacturing.request.unit'].sudo().search([
            ('project_id', '=', self.project_id.id), ('destination', '!=', False),
            ('needs_assembly', '=', False)], order='id desc', limit=50)
        kinds = previous.task_id._construction_space_types()
        for other in previous:
            if other.task_id.construction_typology_id == unit.task_id.construction_typology_id \
                    or kind and kinds.get(other.task_id.id, (None,))[0] == kind:
                return other.destination
        return 'assembly'

    def action_dispatch_pieces(self, lines, transport=None):
        """``lines``: [{'unit_id', 'destination'}]."""
        self._check_warehouse_role()
        self._check_global()
        self.lock_for_update()
        request = self.sudo()
        destinations = {data.get('unit_id'): data.get('destination') for data in lines or []}
        units = self._units(list(destinations))
        if not units:
            raise UserError(self.env._('Marca al menos un mueble para despachar.'))
        if any(unit.state != 'received' for unit in units):
            raise UserError(self.env._('Solo se despachan muebles ya recibidos.'))
        for unit in units:
            destination = destinations[unit.id]
            if destination not in ('assembly', 'site'):
                raise UserError(self.env._('Elige el destino de %s.', unit.name))
            if unit.needs_assembly and destination == 'site':
                raise UserError(self.env._('%s se arma: no puede ir a obra.', unit.name))
            unit.destination = destination
        return self._dispatch_units(units, transport).ids

    def _post_transport(self, pickings, transport=None):
        transport = transport or {}
        text = ' · '.join(filter(None, [
            transport.get('vehicle'), transport.get('driver'), transport.get('route')]))
        if text:
            for picking in pickings:
                picking.message_post(body=self.env._('Transporte: %s', text))

    def _dispatch_units(self, units, transport=None, detail=''):
        """Saca de la planta de corte los paquetes de esos muebles."""
        # Se planifica todo antes de mover nada.
        request = self.sudo()
        to_assembly = units.filtered(lambda u: u.destination == 'assembly')
        to_site = units - to_assembly
        pickings = self.env['stock.picking'].sudo()
        if to_assembly:
            out = request._dispatch_to_assembly(to_assembly)
            to_assembly.write({'out_picking_id': out[:1].id, 'state': 'dispatched',
                               'base_dispatched': True, 'counted_count': 0})
            pickings |= out
        if to_site:
            pickings |= request._dispatch_to_site(to_site)
            to_site.base_dispatched = True
        self._post_transport(pickings, transport)
        if to_assembly:
            self._schedule('receive_pieces', self._arrival_keepers())
        if to_site:
            self._schedule('pieces_to_site', request.user_id, note=', '.join(to_site.mapped('name')))
        self._log_event(self.env._('Piezas despachadas'), detail or self.env._(
            '%(assembly)s a armado, %(site)s a obra', assembly=len(to_assembly),
            site=len(to_site)), self.env._('almacén de productos intermedios'))
        return pickings

    def _new_piece_move(self, unit, product, qty, picking_type, source, dest, picking=None, **vals):
        move = self.env['stock.move'].create(dict({
            'product_id': product.id, 'product_uom': product.uom_id.id, 'product_uom_qty': qty,
            'location_id': source.id, 'location_dest_id': dest.id,
            'picking_type_id': picking_type.id, 'company_id': self.company_id.id,
            'picking_id': picking.id if picking else False,
            'warehouse_id': picking_type.warehouse_id.id, 'origin': self.name,
            'construction_supply_stage': 'pieces',
            'reference_ids': [Command.set(self.reference_id.ids)],
        }, **vals))
        move._action_confirm(merge=False)
        return move

    def _dispatch_to_assembly(self, units):
        pairs = []
        for unit in units.filtered('needs_assembly'):
            pairs += self._unit_moves(unit, 'out')
        ref = pairs[0][0] if pairs else self.env['stock.move']
        inbound = ref.move_dest_ids.filtered(lambda m: m.state not in ('done', 'cancel'))[:1]
        cut_type = self._cut_picking_type()
        assembly_wh = self._assembly_orders()[:1].picking_type_id.warehouse_id \
            or cut_type.warehouse_id
        source = self.global_cut_id.location_dest_id
        transit = ref.location_dest_id or self.company_id.internal_transit_location_id
        solo = units - units.filtered('needs_assembly')
        for unit in solo.filtered(lambda u: not u.base_dispatched):
            for product, qty in self._unit_products(unit).items():
                out = self._new_piece_move(
                    unit, product, qty, ref.picking_type_id or cut_type.warehouse_id.out_type_id,
                    source, transit, ref.picking_id)
                receipt = self._new_piece_move(
                    unit, product, qty, inbound.picking_type_id or assembly_wh.in_type_id, transit,
                    inbound.location_dest_id or assembly_wh.lot_stock_id, inbound.picking_id,
                    move_orig_ids=[Command.link(out.id)])
                unit.in_move_id = receipt
                pairs.append((out, qty))
        return self._validate_moves(pairs)

    def _site_location(self):
        plan = self._construction_plan_or_site()
        if hasattr(plan, '_construction_site_location'):
            return plan._construction_site_location()
        partner = self.project_id.partner_id or self.company_id.partner_id
        return partner.with_company(self.company_id).property_stock_customer

    # ------------------------------------------------------------------
    # M126-08 · Recibir piezas en el armado
    # ------------------------------------------------------------------
    def action_confirm_arrival(self, picking_id, lines):
        """``lines``: [{'unit_id', 'state': ok|missing|damaged, 'counted',
        'note', 'photo', 'photo_name'}]."""
        self._check_warehouse_role('assembly')
        self._check_global()
        request = self.sudo()
        data = {line.get('unit_id'): line for line in lines or []}
        units = self._units(list(data)).filtered(
            lambda u: u.state == 'dispatched' and u.out_picking_id.id == (picking_id or False))
        if not units:
            raise UserError(self.env._('No hay muebles por recibir en esta guía.'))
        pairs = []
        for unit in units:
            line = data[unit.id]
            if line.get('state') not in ('ok', 'missing', 'damaged'):
                raise UserError(self.env._('Marca cómo llegó %s.', unit.name))
            if line['state'] == 'missing' and not 0 <= int(
                    line.get('counted') or 0) < unit.package_count:
                raise UserError(self.env._('Escribe cuántos bultos de %s llegaron.', unit.name))
            if line['state'] == 'damaged' and not (line.get('note') or line.get('photo')):
                raise UserError(self.env._('Agrega una foto o una nota del daño de %s.', unit.name))
            pairs += request._unit_moves(unit, 'in') if unit.needs_assembly else [
                (move, move.product_uom._compute_quantity(
                    move.product_uom_qty, move.product_id.uom_id))
                for move in unit.in_move_id if move.state not in ('done', 'cancel')]
        request._validate_moves(pairs)
        for unit in units:
            line = data[unit.id]
            state = line['state']
            values = {'state': {'ok': 'arrived', 'missing': 'incomplete',
                                'damaged': 'damaged'}[state],
                      'counted_count': unit.package_count if state == 'ok'
                      else int(line.get('counted') or 0),
                      'incident_note': line.get('note') or False}
            if line.get('photo'):
                values['incident_attachment_id'] = self.env['ir.attachment'].sudo().create({
                    'name': line.get('photo_name') or self.env._('Daño de %s', unit.name),
                    'datas': line['photo'], 'res_model': self._name, 'res_id': self.id}).id
            unit.write(values)
            if state == 'ok':
                unit._pieces_complete()
            else:
                self.env['construction.pending.piece'].sudo().create({
                    'request_id': self.id, 'unit_id': unit.id, 'origin': 'arrival',
                    'kind': state, 'note': unit.incident_note,
                    'attachment_id': unit.incident_attachment_id.id,
                    'out_picking_id': unit.out_picking_id.id,
                    'description': self.env._(
                        'faltan %(count)s de %(total)s bultos',
                        count=unit.package_count - unit.counted_count, total=unit.package_count)
                    if state == 'missing' else self.env._('piezas dañadas')})
                self._schedule('piece_incident', request._plant_managers('assembly'), note='%s: %s%s' % (
                    unit.name,
                    self.env._('faltan bultos (%(got)s de %(total)s)', got=unit.counted_count,
                               total=unit.package_count) if state == 'missing'
                    else self.env._('piezas dañadas'),
                    '. %s' % unit.incident_note if unit.incident_note else ''))
        if not self.unit_ids.filtered(lambda u: u.state == 'dispatched'):
            request.activity_feedback(['al_construction_planner_mrp_furniture.mail_activity_receive_pieces'])
        bad = units.filtered(lambda u: u.state in ('incomplete', 'damaged'))
        self._log_event(self.env._('Piezas en armado'), self.env._(
            '%(ok)s completos, %(bad)s con incidencia', ok=len(units - bad), bad=len(bad)),
            self.env._('almacén de armado'))
        return True

    def action_resolve_incident(self, unit_id):
        """Lo que faltaba apareció: el mueble queda listo para armar."""
        self._check_warehouse_role('assembly')
        unit = self._units([unit_id]).filtered(lambda u: u.state in ('incomplete', 'damaged'))
        if not unit:
            return True
        pendings = unit._open_pending()
        if any(p._supply() != 'none' for p in pendings):
            raise UserError(self.env._(
                'La reposición de %s ya se pidió: recíbela con «Recibir pieza».', unit.name))
        unit.counted_count = unit.package_count
        if pendings:
            pendings.found = True
            self.sudo()._pending_received(pendings)
        else:
            unit._pieces_complete()
        self._log_event(self.env._('Ya está completo'), unit.name)
        return True

    # ------------------------------------------------------------------
    # M126-09 · Armar por contrata
    # ------------------------------------------------------------------
    def action_assembly_set(self, unit_id, state):
        self._check_assembly_role()
        self._check_global()
        request = self.sudo()
        unit = self._units([unit_id])
        target = {'todo': 'arrived', 'doing': 'assembling', 'done': 'assembled'}.get(state)
        if not unit or not target or not unit.needs_assembly:
            raise UserError(self.env._('Elige el mueble y su estado.'))
        if unit.state == target:
            return True
        pendings = unit._open_pending()
        ready = READY_STATES + (('incomplete', 'damaged')
                                if self.company_id.construction_assemble_pending else ())
        if unit.state not in ready:
            raise UserError(self.env._(
                '%(name)s todavía no se puede armar: %(state)s.', name=unit.name,
                state=dict(unit._fields['state']._description_selection(self.env))[unit.state]))
        if target == 'assembled':
            self._check_no_pending(unit)
        if target == 'arrived' and pendings:
            target = 'damaged' if 'damaged' in pendings.mapped('kind') else 'incomplete'
        now = fields.Datetime.now()
        if target in ('assembling', 'assembled') and not unit.base_consumed:
            request._validate_moves(request._unit_moves(unit, 'prod'))
            unit.base_consumed = True
        values = {'state': target}
        if unit.state == 'assembling' and unit.assembly_start:
            values.update(
                assembly_start=False, assembly_minutes=unit.assembly_minutes
                + (now - unit.assembly_start).total_seconds() / 60)
        if target == 'assembling':
            values['assembly_start'] = now
        unit.write(values)
        order = unit.production_id
        running = self.unit_ids.filtered(
            lambda u: u.production_id == order and u.state == 'assembling')
        workorders = order.workorder_ids.filtered(lambda w: w.state not in ('done', 'cancel'))
        if not running:
            workorders.end_all()
        elif target == 'assembling':
            for workorder in workorders:
                workorder._construction_start_timer()
        pending = self.unit_ids.filtered(
            lambda u: u.needs_assembly and u.state not in ASSEMBLED_STATES)
        if target == 'assembled' and not pending:
            self._log_event(self.env._('Armado terminado'))
        return True

    # ------------------------------------------------------------------
    # M126-10 · Cerrar la orden por los muebles conformes
    # ------------------------------------------------------------------
    def _close_assembly(self, order, units):
        remaining = self.unit_ids.filtered(
            lambda u: u.production_id == order and u.state not in ('stock', 'to_site', 'site'))
        partial = remaining - units
        self._check_no_pending(units)
        # La pieza que espera otro mueble sigue con la orden de ese mueble.
        waiting = order.move_raw_ids.filtered(
            lambda m: m.construction_request_unit_id in partial
            and m.state not in ('done', 'cancel'))
        if waiting:
            waiting.raw_material_production_id = False
        order.qty_producing = order.product_qty if not partial \
            else order.product_qty / len(remaining) * len(units)
        order._set_qty_producing()
        rest_data = self._before_assembly_close(order, units, partial)
        context = {'construction_assembly_close': True, 'skip_consumption': True,
                   'skip_backorder': True, 'skip_redirection': True}
        if partial:
            context['mo_ids_to_backorder'] = order.ids
        result = order.with_context(**context).button_mark_done()
        if order.state != 'done':
            raise UserError(self.env._(
                'Odoo necesita un dato más para cerrar %(order)s: ciérrela en su vista nativa. '
                '%(detail)s', order=order.name,
                detail=isinstance(result, dict) and result.get('name') or ''))
        if partial:
            rest = order.production_group_id.production_ids.filtered(
                lambda p: p.state not in ('done', 'cancel'))[-1:]
            partial.production_id = rest
            rest.construction_space_task_ids = [Command.set(partial.task_id.ids)]
            order.construction_space_task_ids = [Command.set(units.task_id.ids)]
            waiting.raw_material_production_id = rest
            self._after_assembly_split(rest, rest_data)

    def _before_assembly_close(self, order, units, partial):
        """Gancho de la vertical antes de cerrar el armado (lotes de los
        módulos). Lo que devuelve llega a la orden del resto."""
        return None

    def _after_assembly_split(self, rest, data):
        """Gancho de la vertical: la orden de los muebles que quedan."""

    # ------------------------------------------------------------------
    # M126-14 · Pedido complementario para corte
    # ------------------------------------------------------------------
    def action_request_complement(self, reason, unit_ids, materials, date=None, note=None):
        """``materials``: [{'product_id', 'qty'}]."""
        self.ensure_one()
        self._check_plant_manager()
        self._check_global()
        if not self.cut_requested_date:
            raise UserError(self.env._('El complementario es después del pedido para corte.'))
        if reason not in dict(COMPLEMENT_REASONS):
            raise UserError(self.env._('Elige por qué se pide.'))
        if reason == 'other' and not (note or '').strip():
            raise UserError(self.env._('Escribe una nota con el motivo.'))
        units = self._units(unit_ids or [])
        if not units:
            raise UserError(self.env._('Elige al menos un mueble.'))
        closed = units.filtered(lambda u: u.state in ASSEMBLED_STATES)
        if closed:
            raise UserError(self.env._('Ya está terminado o en obra: %s.', ', '.join(
                closed.mapped('name'))))
        quantities = defaultdict(float)
        for data in materials or []:
            product = self.env['product.product'].browse(data.get('product_id') or []).exists()
            if product and float(data.get('qty') or 0) > 0:
                quantities[product.sudo()] += float(data['qty'])
        if not quantities:
            raise UserError(self.env._('Agrega el material.'))
        request = self.sudo()
        order = request._create_complement(
            reason, units, quantities, fields.Date.to_date(date)
            or fields.Date.context_today(self))
        # Siempre lo aprueba la jefatura: es material fuera del pedido.
        order.construction_exceed_state = 'exceeded'
        request._request_cut_excess(order)
        pickings = request._stage_pickings('cut').filtered(
            lambda p: p.move_ids.construction_source_production_id == order)
        for picking in pickings:
            users = picking.picking_type_id.warehouse_id.construction_keeper_id \
                or request._plant_managers()
            self._schedule('prepare_material', users, picking, note=note)
            if note:
                picking.message_post(body=note)
        request.activity_feedback(['al_construction_planner_mrp_furniture.mail_activity_piece_incident'])
        self._log_event(self.env._('Pedido complementario para corte'), '%s · %s' % (
            dict(COMPLEMENT_REASONS)[reason], ', '.join(units.mapped('name'))),
            self.env._('jefe de planta'))
        return order.id

    def _create_complement(self, reason, units, quantities, date):
        picking_type = reason == 'damaged' \
            and self.company_id.construction_urgent_picking_type_id or self._cut_picking_type()
        outputs = defaultdict(float)
        for unit in units:
            outputs[self._unit_base_product(unit)] += 1
        main = next(iter(outputs))
        order = self.env['mrp.production'].with_company(self.company_id).create({
            'product_id': main.id, 'bom_id': False, 'product_qty': outputs[main],
            'product_uom_id': main.uom_id.id, 'picking_type_id': picking_type.id,
            'origin': '%s · %s' % (self.name, self.env._('Complementario')),
            'date_start': fields.Datetime.now(), 'company_id': self.company_id.id,
            'project_id': self.project_id.id, 'construction_plan_id': self.plan_id.id,
            'construction_space_task_ids': [Command.set(units.task_id.ids)],
            'construction_mrp_request_id': self.id, 'construction_is_complement': True,
            'construction_complement_reason': reason,
            'construction_complement_unit_ids': [Command.set(units.ids)],
        })
        if 'piece_costing' in order._fields:
            order.piece_costing = False
        location = picking_type.warehouse_id.construction_pieces_location_id
        if location:
            order.location_dest_id = location
        self._create_cut_workorder(order, {})
        order.construction_date_confirmed = date
        order.flush_recordset()
        self.env['stock.move'].create([
            dict(order._get_move_finished_values(product.id, qty, product.uom_id.id),
                 move_dest_ids=[], location_dest_id=order.location_dest_id.id)
            for product, qty in outputs.items() if product != main])
        self.env['stock.move'].create([
            dict(order._get_move_raw_values(product, qty, product.uom_id),
                 construction_supply_stage='cut', construction_source_production_id=order.id)
            for product, qty in quantities.items()])
        self.reference_id.write({
            'production_ids': [Command.link(order.id)],
            'move_ids': [Command.link(m.id)
                         for m in order.move_raw_ids | order.move_finished_ids]})
        order.with_context(construction_request_confirm=REQUEST_CONFIRM,
                           construction_exceed_checked=EXCEED_CHECKED).action_confirm()
        # El paquete complementario se suma a las piezas de su orden de armado.
        for unit in units.filtered('needs_assembly'):
            assembly = unit.production_id
            product = self._unit_base_product(unit)
            move = self.env['stock.move'].create(dict(
                assembly._get_move_raw_values(product, 1.0, product.uom_id),
                construction_supply_stage='pieces', construction_request_unit_id=unit.id,
                construction_source_production_id=order.id,
                reference_ids=[Command.set(
                    (assembly.reference_ids | self.reference_id).ids)]))
            if assembly.state != 'draft':
                move._adjust_procure_method()
                move._action_confirm(merge=False)
                self._link_pieces_to_cut(order, move)
        return order

    def _after_complement(self, order):
        """Las piezas repuestas vuelven al despacho con su mueble."""
        for unit in order.construction_complement_unit_ids.sudo():
            if not unit.needs_assembly:
                # Entró una unidad por la reposición: la dañada sale.
                product = self._unit_base_product(unit)
                self.env['stock.scrap'].create({
                    'product_id': product.id, 'scrap_qty': 1.0,
                    'product_uom_id': product.uom_id.id, 'origin': order.name,
                    'location_id': order.location_dest_id.id,
                    'company_id': self.company_id.id}).action_validate()
                if unit.state in ('incomplete', 'damaged') and not unit._open_pending():
                    unit._pieces_complete()
        # Un complementario de antes del paquete 1.34: su pieza queda pendiente.
        if not order.construction_complement_unit_ids.sudo().pending_ids.filtered(
                lambda p: p.complement_id == order):
            self._pending_link(order.sudo(), self.env['construction.pending.piece'].sudo())
        self._log_event(self.env._('Complementario cortado'), ', '.join(
            order.construction_complement_unit_ids.mapped('name')))
