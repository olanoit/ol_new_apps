# -*- coding: utf-8 -*-
"""Orden de fabricación global por requerimiento (paquete 1.26).

M126-01 y M126-02: el material por etapa, en un bloque o por nivel.
M126-03: el pedido para corte y la orden de corte global.
M126-04: el pedido para armado, uno por requerimiento y con sus contratas."""
from collections import defaultdict
from datetime import datetime, time

import pytz
from markupsafe import Markup, escape

from odoo import Command, api, fields, models
from odoo.exceptions import AccessError, UserError

from odoo.addons.al_construction_planner.models.common import EXCEED_CHECKED, PLAN_FORCE

from .global_order_config import PLANT_MANAGER_GROUP
from .request_global_production import REQUEST_CONFIRM

ACTIVITY = 'al_construction_planner_mrp_furniture.mail_activity_%s'
PROJECT_HEAD = 'al_construction_planner.group_planner_project_head'


class ConstructionManufacturingRequest(models.Model):
    _inherit = 'construction.manufacturing.request'

    is_global = fields.Boolean(string='Con orden de corte global', readonly=True, copy=False)
    material_ids = fields.One2many(
        'construction.manufacturing.request.material', 'request_id', string='Material',
        readonly=True)
    contract_ids = fields.One2many(
        'construction.manufacturing.request.contract', 'request_id',
        string='Armado por contrata', readonly=True)
    manual_space_ids = fields.Many2many(
        'project.task', 'construction_mrp_request_manual_space_rel', 'request_id', 'task_id',
        string='Muebles a mano', readonly=True, copy=False,
        help='Paquete 1.29, M129-04: muebles sin lista de fabricación por etapa pedidos con '
             'material agregado a mano.')
    global_cut_id = fields.Many2one(
        'mrp.production', string='Orden de corte', readonly=True, copy=False)
    date_cut = fields.Date(string='Fecha confirmada de corte', readonly=True)
    date_cut_plan = fields.Date(
        string='Fecha del plan al pedir el corte', readonly=True, copy=False,
        help='Confirmar la orden de corte mueve su etapa del cronograma a la fecha confirmada: '
             'aquí queda la que tenía antes.')
    date_assembly = fields.Date(string='Fecha confirmada de armado', readonly=True)
    cut_requested_date = fields.Datetime(string='Pedido para corte', readonly=True)
    cut_requested_by = fields.Many2one('res.users', string='Pidió para corte', readonly=True)
    assembly_requested_date = fields.Datetime(string='Pedido para armado', readonly=True)
    assembly_requested_by = fields.Many2one('res.users', string='Pidió para armado', readonly=True)
    currency_id = fields.Many2one(related='company_id.currency_id', string='Moneda')
    cut_cost_difference = fields.Monetary(
        string='Diferencia del requerimiento', readonly=True, currency_field='currency_id',
        help='Costo del corte menos el de las partidas del plan de sus muebles.')

    @api.model
    def _construction_protected_fields(self):
        return super()._construction_protected_fields() | {
            'is_global', 'material_ids', 'contract_ids', 'global_cut_id', 'date_cut',
            'date_cut_plan', 'date_assembly', 'cut_requested_date', 'cut_requested_by',
            'assembly_requested_date', 'assembly_requested_by', 'cut_cost_difference'}

    @api.depends('production_ids.construction_absorbed_by_id')
    def _compute_state(self):
        return super()._compute_state()

    @api.model_create_multi
    def create(self, vals_list):
        requests = super().create(vals_list)
        for request_sudo in requests.sudo():
            request_sudo.is_global = request_sudo.company_id.construction_global_order
        return requests

    # ------------------------------------------------------------------
    # Permisos
    # ------------------------------------------------------------------
    def _check_plant_manager(self):
        if not self.env.su and not self.env.user.has_group(PLANT_MANAGER_GROUP):
            raise AccessError(self.env._(
                'Solo el jefe de planta de producción pide material del requerimiento.'))
        self.check_access('read')

    def _check_stage_operator(self, stage, strict=True):
        """Gancho: la parte la opera su encargado (paquete 1.31, M131-01)."""

    def _check_stage_manager(self, stage):
        self._check_plant_manager()
        self._check_stage_operator(stage)

    def _check_global(self):
        self.ensure_one()
        if not self.is_global:
            raise UserError(self.env._(
                '%s es de antes de la orden de corte global: sus órdenes se trabajan una por '
                'una.', self.name))
        if self.state == 'cancel':
            raise UserError(self.env._('%s está cancelado.', self.name))

    # ------------------------------------------------------------------
    # Etapas y muebles
    # ------------------------------------------------------------------
    def _once(self, key, compute):
        """Paquete 1.33, M133-07: dentro del tablero, lo que se lee del plan y
        del catálogo se lee una vez. El tablero abre la memoria en el contexto
        y termina con él: fuera de ahí siempre se lee de nuevo."""
        memo = self.env.context.get('construction_request_memo')
        if memo is None:
            return compute()
        if key not in memo.values:
            memo.values[key] = compute()
        return memo.values[key]

    def _stage_codes(self, stage):
        return self._once(('codes', self.company_id.id, self.sudo().project_id.id, stage),
                          lambda: self._read_stage_codes(stage))

    def _read_stage_codes(self, stage):
        """Etapas del plan del pedido: «corte», lo que consume la primera
        orden de la cadena; «armado», lo de las siguientes. Sin cadena de dos
        plantas, todo es corte. Una etapa sin planta va con la siguiente."""
        self.ensure_one()
        # El catálogo de etapas es del planificador: solo se leen sus códigos.
        Stage_sudo = self.env['construction.stage'].sudo()
        codes = Stage_sudo._production_codes(self.sudo().project_id)
        chain = Stage_sudo._production_chain(self.company_id)
        if len(chain) < 2:
            return tuple(codes) if stage == 'cut' else ()
        groups, pending = {'cut': [], 'assembly': []}, []
        current = 'cut'
        stages = Stage_sudo._tree_sorted(Stage_sudo.with_context(active_test=False).search(
            [('code', 'in', codes)]))
        for record in stages:
            pending.append(record.code)
            if record in chain:
                groups[current] += pending
                pending, current = [], 'assembly'
        groups['assembly'] += pending
        return tuple(groups[stage])

    def _cut_picking_type(self):
        return self._catalog_cut_type()

    def _catalog_cut_type(self):
        """La operación de la primera etapa de fabricación del catálogo."""
        self.ensure_one()
        chain = self.env['construction.stage'].sudo()._production_chain(self.company_id)
        return chain[:1].with_company(self.company_id).production_picking_type_id.sudo(False) \
            or self._first_level_orders()[:1].picking_type_id

    def _first_level_orders(self):
        return self.production_ids.filtered(
            lambda p: p.state != 'cancel' and not p.construction_is_global_cut)

    def _piece_moves(self, order):
        return order.move_raw_ids.filtered(
            lambda m: m.state != 'cancel' and order._construction_is_intermediate(m))

    def _assembly_orders(self):
        """Órdenes que arman: reciben piezas o fabrican una etapa de armado."""
        self.ensure_one()
        codes = set(self._stage_codes('assembly'))
        return self._first_level_orders().filtered(
            lambda p: self._piece_moves(p) or (codes and not (
                set(p._construction_order_stages()) - codes)))

    def _cut_only_orders(self):
        return self._first_level_orders() - self._assembly_orders()

    def _assembly_spaces(self):
        return self._assembly_orders().construction_space_task_ids

    # ------------------------------------------------------------------
    # Material por etapa
    # ------------------------------------------------------------------
    def _plan_material(self, stage):
        """Líneas de material del plan de la etapa, en los ambientes pedidos."""
        self.ensure_one()
        return self._once(('plan', self.id, stage), lambda: self._read_plan_material(stage))

    def _read_plan_material(self, stage):
        # La planta no ve el plan: lo lee el sistema.
        return self.env['construction.resource.plan.line'].sudo().search([
            ('plan_id', '=', self.plan_id.id), ('resource_type', '=', 'material'),
            ('product_id', '!=', False), ('stage', 'in', self._stage_codes(stage)),
            ('space_task_id', 'in', self.space_task_ids.ids)])

    def _plan_qty(self, stage):
        """{ambiente: {producto: cantidad en su unidad}} del plan."""
        return self._once(('qty', self.id, stage), lambda: self._read_plan_qty(stage))

    def _read_plan_qty(self, stage):
        result = defaultdict(lambda: defaultdict(float))
        for line in self._plan_material(stage):
            result[line.space_task_id][line.product_id] += line._qty_to_product_uom(
                line.qty_planned)
        return result

    def _load_plan_material(self):
        """M126-01, punto 9: el bloque empieza con la suma del plan."""
        Material_sudo = self.env['construction.manufacturing.request.material'].sudo()
        for request in self.filtered('is_global'):
            values = []
            for stage in ('cut', 'assembly'):
                if request._stage_requested(stage) or request.material_ids.filtered(
                        lambda m, s=stage: m.stage == s):
                    continue
                totals = defaultdict(float)
                for by_product in request._plan_qty(stage).values():
                    for product, qty in by_product.items():
                        totals[product] += qty
                values += [{
                    'request_id': request.id, 'stage': stage, 'product_id': product.id,
                    # Paquete 1.33, M133-08: el tablero empieza en planchas enteras.
                    'qty': request._compare_plan(product, qty),
                    'qty_plan': qty} for product, qty in totals.items()]
            Material_sudo.create(values)

    def _stage_requested(self, stage):
        self.ensure_one()
        return bool(self.cut_requested_date if stage == 'cut' else self.assembly_requested_date)

    def _stage_has_plan(self, stage):
        return bool(self._plan_material(stage))

    def _stage_lines(self, stage):
        return self.material_ids.filtered(lambda m: m.stage == stage)

    def _stage_totals(self, stage):
        totals = defaultdict(float)
        for line in self._stage_lines(stage):
            totals[line.product_id] += line.qty
        return {product: qty for product, qty in totals.items()
                if not product.uom_id.is_zero(qty)}

    def _exact_qty(self, product, qty, plan_qty):
        """Paquete 1.33, M133-08: «A pedir» va en planchas enteras. Mientras
        sea el plan redondeado, lo que se necesita es el plan exacto: el
        redondeo no es consumo ni desvío."""
        self.ensure_one()
        compare = self._compare_plan(product, plan_qty)
        if compare != plan_qty and not product.uom_id.compare(qty, compare):
            return plan_qty
        return qty

    def _stage_order_totals(self, stage):
        """{producto: necesidad} con que se crea la orden de la parte."""
        plan = defaultdict(float)
        for by_product in self._plan_qty(stage).values():
            for product, qty in by_product.items():
                plan[product] += qty
        return {product: self._exact_qty(product, qty, plan.get(product, 0.0))
                for product, qty in self._stage_totals(stage).items()}

    def _check_stage_editable(self, stage):
        self._check_stage_manager(stage)
        self._check_global()
        if stage not in ('cut', 'assembly') or self._stage_requested(stage):
            raise UserError(self.env._('El material de esta etapa ya se pidió.'))

    def _check_level(self, task):
        """El nivel es un ambiente del requerimiento o uno de sus padres."""
        node, allowed = self.space_task_ids, self.env['project.task']
        while node:
            allowed |= node
            node = node.parent_id
        if task and task not in allowed:
            raise UserError(self.env._('El nivel no es de este requerimiento.'))

    def action_material_set(self, line_id, qty, known_qty=None):
        """Cambia una cantidad. Si otra persona la cambió antes, no escribe y
        devuelve lo guardado."""
        self.ensure_one()
        line = self.material_ids.filtered(lambda m: m.id == line_id)
        if not line:
            raise UserError(self.env._('El material ya no está en el requerimiento.'))
        self._check_stage_editable(line.stage)
        uom = line.product_uom_id
        if known_qty is not None and uom.compare(line.qty, known_qty):
            return {'qty': line.qty, 'changed_at': fields.Datetime.context_timestamp(
                self, line.write_date).strftime('%H:%M')}
        if qty < 0:
            raise UserError(self.env._('La cantidad no puede ser negativa.'))
        # sudo: el bloque lo escribe el requerimiento, ya comprobado quién.
        line.sudo().qty = qty
        return {'qty': line.qty}

    def action_material_add(self, stage, product_id, qty, task_id=False):
        """Agrega material a un nivel; lo ya cargado ahí se suma."""
        self.ensure_one()
        self._check_stage_editable(stage)
        task = self.env['project.task'].browse(task_id or [])
        self._check_level(task)
        if qty <= 0:
            raise UserError(self.env._('La cantidad debe ser mayor que cero.'))
        product = self.env['product.product'].browse(product_id).exists()
        if not product:
            raise UserError(self.env._('Elige un material.'))
        line = self._stage_lines(stage).filtered(
            lambda m: m.product_id == product and m.task_id == task)
        if line:
            line.sudo().qty += qty
            return {'added': True}
        self.env['construction.manufacturing.request.material'].sudo().create({
            'request_id': self.id, 'stage': stage, 'product_id': product.id,
            'task_id': task.id, 'qty': qty})
        return {'added': False}

    def action_material_remove(self, line_id):
        self.ensure_one()
        line = self.material_ids.filtered(lambda m: m.id == line_id)
        if line:
            self._check_stage_editable(line.stage)
            line.sudo().unlink()
        return True

    def _compare_plan(self, product, plan_qty):
        """Paquete 1.28, M128-02: el plan con que se mide el desvío. Un
        tablero que se entrega en planchas enteras se compara con el plan
        redondeado a planchas; lo demás, con el plan exacto."""
        self.ensure_one()
        if plan_qty and product._construction_is_whole(self.company_id, 'production'):
            return product._construction_whole_qty(plan_qty, self.company_id)
        return plan_qty

    def _excess_rows(self, stage):
        """[(producto, pedido, plan de comparación)] que pasan la tolerancia
        del plan. El saldo y la tolerancia son los del control de la orden; un
        tablero en planchas enteras se mide contra su plan en planchas
        (M128-02)."""
        self.ensure_one()
        if not self.plan_id:
            # Paquete 1.30, M130-03: sin presupuesto no hay tolerancia que pasar.
            return []
        lines = self._plan_material(stage)
        orders = self._first_level_orders() | self.global_cut_id
        own = orders.sudo().construction_allocation_ids
        by_product = lines.grouped('product_id')
        rows = []
        for product, qty in self._stage_totals(stage).items():
            plan_lines = by_product.get(product, lines.browse())
            plan_qty = sum(line._qty_to_product_uom(line.qty_planned) for line in plan_lines)
            compare = self._compare_plan(product, plan_qty)
            if plan_lines:
                _balance, tolerance, excess = plan_lines._supply_check(qty, own)
                if plan_qty and compare != plan_qty:
                    # El redondeo a planchas no es desvío; la tolerancia, sobre las planchas.
                    excess -= compare - plan_qty
                    tolerance *= compare / plan_qty
                if product.uom_id.compare(excess, tolerance) <= 0:
                    continue
            rows.append((product, qty, compare))
        return rows

    # ------------------------------------------------------------------
    # M126-03 · Pedido para corte
    # ------------------------------------------------------------------
    def _cut_outputs(self):
        """[(producto, unidad, cantidad, muebles)] que entrega el corte."""
        self.ensure_one()
        outputs = {}
        for order in self._assembly_orders():
            for move in self._piece_moves(order):
                data = outputs.setdefault(
                    move.product_id, [0.0, self.env['project.task']])
                data[0] += move.product_uom._compute_quantity(
                    move.product_uom_qty, move.product_id.uom_id)
                data[1] |= order.construction_space_task_ids
        for order in self._cut_only_orders():
            data = outputs.setdefault(order.product_id, [0.0, self.env['project.task']])
            data[0] += order.product_uom_id._compute_quantity(
                order.product_qty, order.product_id.uom_id)
            data[1] |= order.construction_space_task_ids
        return outputs

    def _cut_cost_weights(self):
        """({ambiente: costo}, por_partida). Con plan, el costo de la partida;
        sin él, lo cargado en cada nivel, en partes iguales entre sus muebles."""
        self.ensure_one()
        weights = dict.fromkeys(self.space_task_ids, 0.0)
        lines = self._plan_material('cut')
        for line in lines:
            weights[line.space_task_id] += line.amount_planned
        if lines:
            return weights, True
        for line in self._stage_lines('cut'):
            spaces = self.space_task_ids
            if line.task_id:
                path = line.task_id.construction_path or ''
                spaces = spaces.filtered(
                    lambda s, p=path: (s.construction_path or '').startswith(p))
            amount = line.qty * line.product_id.with_company(self.company_id).standard_price
            for space in spaces:
                weights[space] += amount / len(spaces)
        return weights, False

    def _output_spaces(self):
        """{producto que entrega el corte: sus muebles}."""
        self.ensure_one()
        result = defaultdict(lambda: self.env['project.task'])
        for order in self._assembly_orders():
            for move in self._piece_moves(order):
                result[move.product_id] |= order.construction_space_task_ids
        absorbed = self.production_ids.filtered('construction_absorbed_by_id')
        for order in absorbed | self._cut_only_orders():
            result[order.product_id] |= order.construction_space_task_ids
        return result

    def _check_cut_ready(self):
        if not self._stage_totals('cut'):
            raise UserError(self.env._('No hay material para pedir.'))
        if not self._first_level_orders():
            raise UserError(self.env._('El requerimiento no tiene órdenes por fabricar.'))
        pieces = self._cut_outputs()
        if not pieces:
            raise UserError(self.env._(
                'Ninguna orden del requerimiento recibe piezas del corte: revise las listas de '
                'materiales por etapa.'))
        mixed = self._no_stage_bom_orders()
        if mixed and not self._manual_no_stage_bom(mixed):
            raise UserError(self.env._(
                'Sin lista de materiales por etapa: %s. Vuelva a importar su receta.',
                ', '.join(mixed.mapped('product_id.display_name'))))

    def _no_stage_bom_orders(self):
        """Órdenes de muebles que se arman pero no traen lista de fabricación
        por etapa (todo en una lista)."""
        codes = set(self._stage_codes('assembly'))
        if not codes:
            return self.env['mrp.production']
        return self._cut_only_orders().filtered(
            lambda p: set(p._construction_order_stages()) & codes)

    def _manual_no_stage_bom(self, mixed):
        """Paquete 1.29, M129-04: con «Pedirlos a mano», los muebles sin
        lista no detienen el pedido. Paquete 1.30, M130-04: tampoco lo
        detienen si ningún mueble trae lista, ni en una obra que opera sin
        Materiales; el material es el registrado a mano."""
        if self.company_id.construction_no_stage_bom == 'manual':
            return True
        # Las partes de la obra las lee el sistema: la planta no ve la obra.
        project_sudo = self.sudo().project_id
        return 'materials' not in project_sudo._construction_effective_parts()

    def _manual_spaces(self):
        """Los muebles marcados «A mano»: los guardados al pedir o, antes,
        los que se pedirían así."""
        request = self.sudo()
        if request.cut_requested_date:
            return request.manual_space_ids
        mixed = request._no_stage_bom_orders()
        if mixed and request._manual_no_stage_bom(mixed):
            return mixed.construction_space_task_ids
        return self.env['project.task'].sudo()

    def action_request_cut(self, date=None):
        """Un pedido, una orden de corte y una entrega para el piso."""
        self.ensure_one()
        self._check_stage_editable('cut')
        # Dos pedidos a la vez: el segundo espera y ve que ya está pedido.
        self.lock_for_update()
        self.invalidate_recordset(['cut_requested_date'])
        self._check_stage_editable('cut')
        # La planta no administra órdenes ni lee el plan: el pedido lo arma el
        # sistema después de comprobar quién lo hace.
        request = self.sudo()
        request._check_cut_ready()
        # Antes de confirmar la orden, que mueve la etapa a la fecha pedida.
        planned = request._needed_date()
        date = fields.Date.to_date(date) or planned or fields.Date.context_today(self)
        assembly = request._assembly_orders()
        cut_only = request._cut_only_orders()
        # M129-04: los muebles sin lista se piden con la orden global y quedan
        # marcados «A mano».
        request.manual_space_ids = request._manual_spaces()
        cut = request._create_cut_order(date)
        request.global_cut_id = cut
        # Lo de solo corte lo entrega la orden global: su orden no se usa.
        cut_only.construction_absorbed_by_id = cut
        cut_only.with_context(skip_activity=True).action_cancel()
        confirm = {'construction_request_confirm': REQUEST_CONFIRM,
                   'construction_exceed_checked': EXCEED_CHECKED}
        cut._construction_sync_allocations()
        exceeded = bool(cut._construction_get_excess())
        # Paquete 1.27, M127-05: lo aprobado en el análisis no se vuelve a pedir.
        preapproved = exceeded and request._cut_excess_preapproved()
        if exceeded and not preapproved \
                and cut.construction_plan_id._exceed_policy_for('production') == 'block':
            raise UserError(self.env._(
                'El plan bloquea el exceso:\n%s',
                cut._construction_excess_text(cut._construction_get_excess())))
        # Paquete 1.28, M128-03: con el exceso ya aprobado, la orden no avisa
        # al confirmarse que espera una aprobación.
        cut.with_context(**confirm, construction_excess_preapproved=preapproved).action_confirm()
        if preapproved:
            request._cut_mark_preapproved(cut)
        elif exceeded:
            cut.construction_exceed_state = 'exceeded'
        request._confirm_assembly(assembly, date)
        request._schedule_cut_pickings(date)
        request._release_pieces(cut, assembly.move_raw_ids.filtered(
            lambda m: m.construction_supply_stage == 'pieces'))
        request.write({
            'cut_requested_date': fields.Datetime.now(), 'cut_requested_by': self.env.user.id,
            'date_cut': date, 'date_cut_plan': planned})
        request._request_cut_excess(cut)
        request._construction_close_review()
        self._notify_keeper('cut')
        self._log_event(self.env._('Pidió el material para corte, para el %s.',
                                   self._day_label(date)))
        return True

    def _release_pieces(self, cut, moves):
        """Las piezas del armado viajan desde donde las deja el corte."""
        moves._construction_release_supply()
        self._link_pieces_to_cut(cut, moves)

    def _cut_excess_preapproved(self):
        """Gancho: el exceso del corte ya se aprobó antes de pedirlo."""
        return False

    def _cut_mark_preapproved(self, cut):
        """El exceso del corte queda aprobado por la aprobación del análisis.
        El puente con Aprobaciones de Fabricación anota quién, cuándo y cuánto
        (paquete 1.28, M128-03)."""
        cut.construction_exceed_state = 'approved'

    def _cut_start_moment(self, date):
        """Paquete 1.28, M128-01: el inicio previsto del corte. Hoy o antes,
        ahora; un día futuro, la primera hora de trabajo de ese día en la zona
        horaria de quien pide (sin calendario, las 8:00)."""
        self.ensure_one()
        now = fields.Datetime.now()
        if not date or date <= fields.Date.context_today(self):
            return now
        tz = pytz.timezone(self.env.user.tz or self.company_id.partner_id.tz or 'UTC')
        calendar = self.company_id.resource_calendar_id
        hours = calendar.attendance_ids.filtered(
            lambda a: int(a.dayofweek) == date.weekday() and a.day_period != 'lunch'
        ).mapped('hour_from')
        hour = min(hours) if hours else 8.0
        local = tz.localize(datetime.combine(date, time(int(hour), int(round(hour % 1 * 60)))))
        return local.astimezone(pytz.utc).replace(tzinfo=None)

    def _schedule_cut_pickings(self, date):
        """M128-01: la entrega de material para corte, para el día pedido."""
        self.ensure_one()
        moment = self._cut_start_moment(date)
        for picking in self._stage_pickings('cut').filtered(
                lambda p: p.state not in ('done', 'cancel')):
            picking.scheduled_date = moment

    def _activity_day(self, date):
        """M128-01: un aviso vence el día pedido; si ya pasó, hoy."""
        today = fields.Date.context_today(self)
        return max(date, today) if date else today

    def _needed_date(self):
        """La fecha de necesidad del plan: fin de la etapa de corte."""
        self.ensure_one()
        stages = self.sudo().space_task_ids.construction_stage_ids.filtered(
            lambda s: s.stage in self._stage_codes('cut') and s.date_end)
        return min(stages.mapped('date_end')) if stages else False

    def _create_cut_order(self, date):
        self.ensure_one()
        outputs = self._cut_outputs()
        weights, _by_plan = self._cut_cost_weights()
        main = max(outputs, key=lambda p: (sum(weights.get(s, 0.0) for s in outputs[p][1]), p.id))
        picking_type = self._cut_picking_type()
        cut = self.env['mrp.production'].with_company(self.company_id).create({
            'product_id': main.id,
            'bom_id': False,
            'product_qty': outputs[main][0],
            'product_uom_id': main.uom_id.id,
            'picking_type_id': picking_type.id,
            'origin': '%s · %s' % (self.name, self.env._('Corte')),
            # Paquete 1.28, M128-01: la entrega al corte se programa para el día pedido.
            'date_start': self._cut_start_moment(date),
            'company_id': self.company_id.id,
            'project_id': self.project_id.id,
            'construction_plan_id': self.plan_id.id,
            'construction_space_task_ids': [Command.set(self.space_task_ids.ids)],
            'construction_mrp_request_id': self.id,
            'construction_is_global_cut': True,
        })
        destination = picking_type.warehouse_id.construction_pieces_location_id
        if destination:
            cut.location_dest_id = destination
        # Antes que los subproductos: la orden de trabajo mueve la fecha de fin
        # y Odoo rehace las salidas de una orden en borrador.
        self._create_cut_workorder(cut, outputs)
        cut.construction_date_confirmed = date
        cut.flush_recordset()
        # Salidas: los demás paquetes o muebles, como subproductos.
        cut.move_finished_ids.location_dest_id = cut.location_dest_id
        self.env['stock.move'].create([
            dict(cut._get_move_finished_values(product.id, qty, product.uom_id.id),
                 move_dest_ids=[], location_dest_id=cut.location_dest_id.id)
            for product, (qty, _spaces) in outputs.items() if product != main])
        self.env['stock.move'].create([
            dict(cut._get_move_raw_values(product, qty, product.uom_id),
                 construction_supply_stage='cut')
            for product, qty in self._stage_order_totals('cut').items()])
        reference = self.reference_id
        reference.write({
            'production_ids': [Command.link(cut.id)],
            'move_ids': [Command.link(m.id) for m in cut.move_raw_ids | cut.move_finished_ids]})
        return cut

    def _create_cut_workorder(self, cut, outputs):
        """Una sola orden de trabajo en la estación de la etapa de corte."""
        stage = self.env['construction.stage']._production_chain(
            self.company_id)[:1].with_company(self.company_id)
        workcenter = self._cut_workcenter(cut, stage)
        if not workcenter:
            return
        self.env['mrp.workorder'].create({
            'name': stage.name, 'production_id': cut.id, 'workcenter_id': workcenter.id,
            'duration_expected': stage.production_time_cycle * len(
                set().union(*(spaces.ids for _qty, spaces in outputs.values())))})

    def _cut_workcenter(self, cut, stage):
        """Gancho: el centro de trabajo donde se corta la orden."""
        return stage.production_workcenter_id

    def _confirm_assembly(self, orders, date):
        """Confirma las órdenes de armado con sus dos partes en espera."""
        drafts = orders.filtered(lambda p: p.state == 'draft')
        for order in drafts:
            pieces = self._piece_moves(order)
            rest = order.move_raw_ids - pieces
            pieces.write({'construction_supply_stage': 'pieces', 'construction_supply_hold': True})
            rest.write({'construction_supply_stage': 'assembly', 'construction_supply_hold': True})
            self.reference_id.move_ids = [Command.link(m.id) for m in order.move_raw_ids]
        if date:
            orders.construction_date_confirmed = date
        drafts.with_context(construction_request_confirm=REQUEST_CONFIRM,
                            construction_exceed_checked=EXCEED_CHECKED).action_confirm()

    def _link_pieces_to_cut(self, cut, raw_moves):
        """El traslado más lejano de cada pieza sale de donde la deja el corte.
        Con una ruta «de existencias o, si no hay, otra regla» Odoo no enlaza
        la salida con la orden que la produce."""
        for raw in raw_moves:
            levels = self._levels(raw)
            for move in levels[-1] if levels else raw.browse():
                output = cut.move_finished_ids.filtered(
                    lambda m: m.product_id == move.product_id
                    and m.state not in ('done', 'cancel'))[:1]
                if not output or move.move_orig_ids or move.state in ('done', 'cancel'):
                    continue
                move._do_unreserve()
                move.write({'location_id': output.location_dest_id.id,
                            'procure_method': 'make_to_order'})
                output.move_dest_ids = [Command.link(move.id)]
                move._recompute_state()

    def _request_cut_excess(self, cut):
        """Una solicitud por pedido. Con la aplicación Aprobaciones, la de su
        ruta; si no, un aviso a la jefatura, que aprueba en el requerimiento."""
        if not cut._construction_global_excess_pending():
            return
        # Sin ruta para la orden no hay solicitud: el pedido sale igual y la
        # jefatura recibe el aviso.
        if hasattr(cut, '_construction_submit_approval') and cut._construction_excess_pending():
            try:
                with self.env.cr.savepoint():
                    if cut._construction_submit_approval():
                        return
            except UserError as error:
                self._log_event(str(error))
        self._schedule('request_excess', self.user_id)

    def action_approve_cut_excess(self, reason=None):
        """La jefatura aprueba el exceso del corte (motor sin Aprobaciones)."""
        self.ensure_one()
        if not self.env.user.has_group(PROJECT_HEAD):
            raise UserError(self.env._('El exceso lo aprueba la jefatura de proyectos.'))
        cut_sudo = self.global_cut_id.sudo().filtered(
            lambda p: p._construction_global_excess_pending())
        if not cut_sudo:
            return True
        if hasattr(cut_sudo, '_construction_excess_pending') \
                and cut_sudo._construction_excess_pending():
            raise UserError(self.env._('El exceso se aprueba en la aplicación Aprobaciones.'))
        rows = cut_sudo._construction_get_excess()
        cut_sudo.write({'construction_exceed_state': 'approved',
                        'construction_exceed_reason': reason or False})
        plan_sudo = cut_sudo.construction_plan_id
        self.env['construction.exceed.log']._log([{
            'kind': 'excess', 'plan_id': plan_sudo.id, 'project_id': plan_sudo.project_id.id,
            'company_id': self.company_id.id, 'product_id': product.id, 'qty': excess,
            'uom_id': product.uom_id.id, 'reason': reason, 'document': cut_sudo.name,
            'res_model': cut_sudo._name, 'res_id': cut_sudo.id,
        } for product, _balance, _qty, excess in rows])
        self.sudo().activity_feedback([ACTIVITY % 'request_excess'])
        self._log_event(self.env._('Aprobó el exceso del corte.'))
        return True

    # ------------------------------------------------------------------
    # Anular
    # ------------------------------------------------------------------
    def action_cancel_cut(self):
        """M126-03, punto 7: antes de que el almacén entregue."""
        self.ensure_one()
        self._check_stage_manager('cut')
        self._check_global()
        request = self.sudo()
        cut = request.global_cut_id
        if not cut or not self.cut_requested_date:
            raise UserError(self.env._('No hay un pedido para corte que anular.'))
        pickings = request._stage_pickings('cut')
        if any(p.state == 'done' for p in pickings) or cut.state in ('progress', 'to_close', 'done'):
            raise UserError(self.env._(
                'El almacén ya entregó el material: lo que sobre vuelve con una devolución.'))
        absorbed = request.production_ids.filtered(
            lambda p: p.construction_absorbed_by_id == cut)
        assembly = request._assembly_orders()
        pieces = assembly.move_raw_ids.filtered(
            lambda m: m.construction_supply_stage == 'pieces' and m.state != 'cancel')
        # Los traslados de las piezas se cancelan sin arrastrar el componente.
        chain, level = self.env['stock.move'], pieces.move_orig_ids
        while level:
            chain |= level
            level = level.move_orig_ids - chain
        chain = chain.filtered(lambda m: not m.production_id and m.state not in ('done', 'cancel'))
        cut.move_finished_ids.move_dest_ids = [Command.clear()]
        chain.propagate_cancel = False
        chain.move_dest_ids = [Command.clear()]
        chain._action_cancel()
        pickings.move_ids.propagate_cancel = False
        pickings.filtered(lambda p: p.state != 'cancel').action_cancel()
        cut.with_context(skip_activity=True).action_cancel()
        pieces.write({'construction_supply_hold': True, 'state': 'waiting'})
        if not request.assembly_requested_date:
            for order in assembly:
                (order.move_raw_ids | order.move_finished_ids).filtered(
                    lambda m: m.state not in ('done', 'cancel')).write({'state': 'draft'})
                order.write({'state': 'draft'})
        for order in absorbed:
            request._restore_absorbed(order)
        pickings.activity_unlink([ACTIVITY % 'prepare_material'])
        request.activity_unlink([ACTIVITY % 'request_excess'])
        request.write({'global_cut_id': False, 'cut_requested_date': False,
                       'cut_requested_by': False, 'date_cut': False, 'date_cut_plan': False,
                       'manual_space_ids': [Command.clear()]})
        request._construction_schedule_review()
        self._log_event(self.env._('Anuló el pedido para corte.'))
        return True

    def _restore_absorbed(self, order):
        """La orden de solo corte vuelve en borrador; la cancelada queda como
        historia."""
        copied = order.copy({
            'construction_plan_id': order.construction_plan_id.id,
            'construction_space_task_ids': [Command.set(order.construction_space_task_ids.ids)],
            'construction_mrp_request_id': self.id,
            'construction_group_task_id': order.construction_group_task_id.id,
            'construction_typology_id': order.construction_typology_id.id,
            'project_id': order.project_id.id,
            'origin': order.origin,
        })
        if 'construction_module_task_ids' in order._fields:
            copied.construction_module_task_ids = order.construction_module_task_ids
        order.construction_absorbed_by_id = False
        self.reference_id.write({
            'production_ids': [Command.link(copied.id)],
            'move_ids': [Command.link(m.id)
                         for m in copied.move_raw_ids | copied.move_finished_ids]})
        copied._construction_sync_allocations()
        return copied

    # ------------------------------------------------------------------
    # M126-04 · Pedido para armado
    # ------------------------------------------------------------------
    def _assembly_contracts(self):
        """[(contrata, muebles)]: la del plan; sin ella, un grupo por tipo de
        mueble, que espera que la elijan."""
        self.ensure_one()
        spaces = self._assembly_spaces()
        lines = self.env['construction.resource.plan.line'].sudo().search([
            ('plan_id', '=', self.plan_id.id), ('resource_type', '=', 'contract'),
            ('stage', 'in', self._stage_codes('assembly')),
            ('space_task_id', 'in', spaces.ids)])
        Partner = self.env['res.partner']
        partner_by_space = {}
        for line in lines.filtered('partner_id'):
            partner_by_space.setdefault(line.space_task_id.id, line.partner_id)
        types = spaces._construction_space_types()
        groups = {}
        for space in spaces:
            partner = partner_by_space.get(space.id, Partner)
            key = ('partner', partner.id) if partner else (
                'type', types.get(space.id, (False, ''))[0])
            group = groups.setdefault(key, [partner, self.env['project.task']])
            group[1] |= space
        return list(groups.values())

    def action_request_assembly(self, date=None, contracts=None):
        """``contracts``: [{'partner_id', 'space_ids'}] elegidos en la ventana."""
        self.ensure_one()
        self._check_stage_editable('assembly')
        self.lock_for_update()
        self.invalidate_recordset(['assembly_requested_date'])
        self._check_stage_editable('assembly')
        request = self.sudo()
        orders = request._assembly_orders()
        if not orders:
            raise UserError(self.env._('Este requerimiento no tiene muebles por armar.'))
        contracts = self._check_contracts(contracts or [])
        date = fields.Date.to_date(date) or fields.Date.context_today(self)
        drafts = orders.filtered(lambda p: p.state == 'draft')
        request._apply_assembly_block(orders)
        request._confirm_assembly(orders, date if drafts else False)
        orders.move_raw_ids.filtered(
            lambda m: m.construction_supply_stage == 'assembly')._construction_release_supply()
        request.write({
            'assembly_requested_date': fields.Datetime.now(),
            'assembly_requested_by': self.env.user.id, 'date_assembly': date,
            'contract_ids': [Command.clear()] + [Command.create({
                'partner_id': partner.id, 'space_task_ids': [Command.set(spaces.ids)]})
                for partner, spaces in contracts]})
        request._write_plan_contracts(contracts)
        request._after_assembly_request(orders)
        self._notify_keeper('assembly')
        self._log_event(self.env._('Pidió el material para armado, para el %s.',
                                   self._day_label(date)))
        return True

    def _after_assembly_request(self, orders):
        """Gancho: las órdenes de armado ya llevan su parte del material."""

    def _check_contracts(self, contracts):
        """[(contrata, muebles)], una fila por contrata aunque se haya elegido
        en más de un grupo (paquete 1.31, M131-04)."""
        spaces = self._assembly_spaces()
        result, seen = {}, self.env['project.task']
        for data in contracts:
            partner = self.env['res.partner'].browse(data.get('partner_id') or []).exists()
            own = spaces.filtered(lambda s, d=data: s.id in (d.get('space_ids') or []))
            if partner and own:
                partner.check_access('read')
                result[partner] = result.get(partner, self.env['project.task']) | (own - seen)
                seen |= own
        if spaces - seen:
            raise UserError(self.env._(
                'Elige la contrata de: %s.', ', '.join((spaces - seen).mapped('name'))))
        return list(result.items())

    def _apply_assembly_block(self, orders):
        """Gancho: el material del bloque llega a las órdenes de armado según
        el reparto (paquete 1.31, M131-03, ``request_assembly_split``)."""

    def _write_plan_contracts(self, contracts):
        """La contrata elegida vuelve al plan, con su nota."""
        Line = self.env['construction.resource.plan.line']
        notes = []
        for partner, spaces in contracts:
            lines = Line.search([
                ('plan_id', '=', self.plan_id.id), ('resource_type', '=', 'contract'),
                ('stage', 'in', self._stage_codes('assembly')),
                ('space_task_id', 'in', spaces.ids), ('partner_id', '!=', partner.id)])
            if lines:
                lines.with_context(construction_plan_force=PLAN_FORCE).partner_id = partner
                notes.append('%s: %s' % (partner.name, ', '.join(
                    lines.space_task_id.mapped('name'))))
        if notes:
            self.plan_id.message_post(body=Markup('%s<br/>%s') % (
                self.env._('Contrata de armado elegida en %s:', self.name),
                Markup('<br/>').join(escape(note) for note in notes)))

    # ------------------------------------------------------------------
    # Entregas y avisos
    # ------------------------------------------------------------------
    def _stage_pickings(self, stage):
        """Entregas a producción de una parte del pedido."""
        self.ensure_one()
        if not self.reference_id:
            return self.env['stock.picking']
        return self.env['stock.picking'].search([
            ('reference_ids', 'in', self.reference_id.ids),
            ('move_ids.construction_supply_stage', '=', stage)])

    def _plant_managers(self, stage='cut'):
        """``stage``: la parte del aviso (paquete 1.31, M131-01)."""
        self.ensure_one()
        return self.production_head_ids or self.company_id._construction_production_heads() \
            or self.user_id

    def _schedule(self, name, users, record=None, note=None, date=None):
        """``date``: el día en que vence (M128-01); sin él, hoy."""
        record = record if record is not None else self
        for user in users:
            # El aviso es del sistema: quien pide no asigna actividades a otros.
            record.sudo().activity_schedule(
                ACTIVITY % name, user_id=user.id, note=note,
                date_deadline=self._activity_day(date))

    def _notify_keeper(self, stage):
        for picking in self.sudo()._stage_pickings(stage).filtered(
                lambda p: p.state not in ('done', 'cancel')):
            users = picking.picking_type_id.warehouse_id.construction_keeper_id \
                or self._plant_managers(stage)
            self._schedule('prepare_material' if stage == 'cut' else 'prepare_accessories',
                           users, picking, date=self.date_cut if stage == 'cut' else None)

    def _log_event(self, text):
        self.message_post(body='%s: %s' % (self.env.user.name, text))

    def _construction_schedule_review(self):
        self._load_plan_material()
        return super()._construction_schedule_review()
