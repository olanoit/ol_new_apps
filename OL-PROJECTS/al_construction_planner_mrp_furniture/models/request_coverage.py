# -*- coding: utf-8 -*-
"""Paquete 1.33, M133-04: el material que falta.

Cada material de una parte se cubre en este orden: las existencias de su
planta, las de la otra planta (traslado por la ruta de reabastecimiento) y un
requerimiento de compra. Se ve antes de pedir y, al pedir, la entrega queda
partida: lo que hay sale enseguida y el resto espera su traslado o su compra
(``move_dest_ids``)."""
from collections import defaultdict
from math import floor

from odoo import Command, api, fields, models
from odoo.exceptions import AccessError, UserError
from odoo.tools.misc import format_date, formatLang

from .request_global import ACTIVITY
from .request_material import REQUEST_STAGES

COVER_MODES = [
    ('auto', 'Automática'),
    ('buy', 'Comprar en lugar de traer'),
    ('skip', 'No pedir ahora'),
]


class ConstructionManufacturingRequestMaterial(models.Model):
    _inherit = 'construction.manufacturing.request.material'

    cover_mode = fields.Selection(
        COVER_MODES, string='Cobertura del faltante', default='auto', required=True)


class PurchaseRequest(models.Model):
    _inherit = 'purchase.request'

    construction_mrp_request_id = fields.Many2one(
        'construction.manufacturing.request', string='Requerimiento de fabricación',
        index='btree_not_null', copy=False, readonly=True)

    @api.depends('construction_mrp_request_id.project_id')
    def _compute_construction_project_id(self):
        own = self.filtered('construction_mrp_request_id')
        for request in own:
            request.construction_project_id = request.construction_mrp_request_id.project_id
        super(PurchaseRequest, self - own)._compute_construction_project_id()

    @api.depends('construction_mrp_request_id')
    def _compute_construction_approver_label(self):
        super()._compute_construction_approver_label()
        for request in self:
            if request.construction_mrp_request_id and not request.assigned_to:
                request.construction_approver_label = self.env._(
                    '(aprobado en el requerimiento de fabricación)')

    def _al_site_name(self):
        return super()._al_site_name() or \
            self.construction_mrp_request_id.sudo().project_id.name or ''


class StockMove(models.Model):
    _inherit = 'stock.move'

    construction_shortage_stage = fields.Selection(
        REQUEST_STAGES, string='Trae el faltante de', readonly=True, copy=True,
        help='Traslado entre plantas del material que faltaba en el requerimiento de fabricación.')

    @api.model
    def _prepare_merge_moves_distinct_fields(self):
        return super()._prepare_merge_moves_distinct_fields() + ['construction_shortage_stage']

    def _key_assign_picking(self):
        keys = super()._key_assign_picking()
        return keys + (self.construction_shortage_stage,) if self.construction_shortage_stage \
            else keys

    def _search_picking_for_assignation_domain(self):
        # Las piezas y los accesorios pueden ir de una planta a la otra: el
        # traslado del faltante no se mezcla con ellos.
        domain = super()._search_picking_for_assignation_domain()
        if not self.construction_shortage_stage:
            return domain
        return list(domain) + [
            ('move_ids.construction_shortage_stage', '=', self.construction_shortage_stage)]

    def _prepare_procurement_values(self):
        values = super()._prepare_procurement_values()
        if self.construction_shortage_stage:
            values['construction_shortage_stage'] = self.construction_shortage_stage
        return values

    def _construction_shortage_open(self):
        """Sale de las existencias y no espera un traslado ni una compra."""
        self.ensure_one()
        return self.state not in ('draft', 'done', 'cancel') and not self.picked \
            and not self._construction_open_purchase() \
            and not self.move_orig_ids.filtered(lambda m: m.state != 'cancel')

    def _construction_open_purchase(self):
        """La línea de compra que este movimiento espera; vacía si se canceló."""
        self.ensure_one()
        # sudo: el almacén ve de qué compra llega, sin leer Compras.
        line_sudo = self.sudo().created_purchase_request_line_id
        return line_sudo if line_sudo and not line_sudo.cancelled \
            and line_sudo.request_id.state != 'rejected' else line_sudo.browse()


class StockRule(models.Model):
    _inherit = 'stock.rule'

    def _get_custom_move_fields(self):
        return super()._get_custom_move_fields() + ['construction_shortage_stage']


class ConstructionManufacturingRequest(models.Model):
    _inherit = 'construction.manufacturing.request'

    shortage_purchase_ids = fields.One2many(
        'purchase.request', 'construction_mrp_request_id', string='Compras del faltante',
        readonly=True)

    # ------------------------------------------------------------------
    # Con qué se cubre
    # ------------------------------------------------------------------
    def _other_warehouse(self, stage):
        """La otra planta del requerimiento; vacía con una sola."""
        self.ensure_one()
        own = self._stage_warehouse(stage)
        other = self._stage_warehouse('assembly' if stage == 'cut' else 'cut')
        return other if other and other != own else own.browse()

    def _shortage_route(self, stage):
        """La ruta que trae material de la otra planta: la de la compañía si
        va en este sentido; si no, la que una los dos almacenes."""
        self.ensure_one()
        own, other = self._stage_warehouse(stage), self._other_warehouse(stage)
        Route_sudo = self.env['stock.route'].sudo()
        if not own or not other:
            return Route_sudo
        company = self.company_id.sudo()
        if company.construction_shortage_route_id \
                and company.construction_shortage_route_id.supplier_wh_id == other \
                and company.construction_shortage_route_id.supplied_wh_id == own:
            return company.construction_shortage_route_id
        return Route_sudo.search([
            ('supplier_wh_id', '=', other.id), ('supplied_wh_id', '=', own.id)], limit=1)

    def _shortage_free(self, product, warehouse):
        """Lo libre en las existencias de un almacén. De un tablero, planchas
        enteras: media plancha no cubre nada."""
        location = warehouse.lot_stock_id
        if not location:
            return 0.0
        # sudo (M129-03): la otra planta puede no ser la del usuario.
        free = max(self.env['stock.quant'].sudo()._get_available_quantity(product, location), 0.0)
        if product._construction_is_whole(self.company_id, 'production'):
            free = float(floor(product.uom_id.round(free) + 1e-6))
        return free

    def _shortage_demand(self, product, qty):
        """Lo que sale del almacén para esa cantidad (planchas enteras)."""
        if product._construction_is_whole(self.company_id, 'production'):
            return product._construction_whole_qty(qty, self.company_id)
        return qty

    def _cover_modes(self, stage):
        modes = {}
        for line in self._stage_lines(stage):
            if line.cover_mode != 'auto':
                modes[line.product_id] = line.cover_mode
        return modes

    def _cover_quantities(self, stage, product, demand, plant, mode='auto', other=None,
                          route=None):
        """{'plant', 'transfer', 'buy', 'missing'} que suman ``demand``.
        ``plant``: lo que hay en la planta para esto; «none»: lo que ninguna
        planta tiene, se compre o no."""
        uom, company = product.uom_id, self.company_id
        cover = {'plant': min(plant, demand), 'transfer': 0.0, 'buy': 0.0, 'missing': 0.0,
                 'none': 0.0}
        rest = demand - cover['plant']
        if uom.compare(rest, 0.0) <= 0:
            return dict(cover, plant=demand)
        away = min(self._shortage_free(product, other), rest) if other else 0.0
        cover['none'] = rest - away if uom.compare(rest, away) > 0 else 0.0
        if mode != 'skip':
            if mode == 'auto' and company.construction_shortage_transfer and route:
                cover['transfer'] = away
                rest -= away
            if company.construction_shortage_purchase and uom.compare(rest, 0.0) > 0:
                cover['buy'], rest = rest, 0.0
        cover['missing'] = max(rest, 0.0) if uom.compare(rest, 0.0) > 0 else 0.0
        return cover

    def _stage_coverage(self, stage):
        """{producto: cobertura} de lo que se va a pedir en la parte."""
        self.ensure_one()
        request = self.sudo()
        warehouse, other = request._stage_warehouse(stage), request._other_warehouse(stage)
        route, modes = request._shortage_route(stage), request._cover_modes(stage)
        result = {}
        for product, qty in request._stage_totals(stage).items():
            demand = request._shortage_demand(product, qty)
            mode = modes.get(product, 'auto')
            result[product] = dict(request._cover_quantities(
                stage, product, demand, request._shortage_free(product, warehouse), mode, other,
                route), mode=mode, demand=demand)
        return result

    def action_set_cover(self, stage, product_id, mode):
        """«Comprar en lugar de traer» y «No pedir ahora»; otra vez, vuelve a
        la automática."""
        self.ensure_one()
        self._check_stage_editable(stage)
        if mode not in dict(COVER_MODES):
            raise UserError(self.env._('Elige una de las opciones.'))
        # sudo: el bloque lo escribe el requerimiento, ya comprobado quién.
        self._stage_lines(stage).filtered(
            lambda m: m.product_id.id == product_id).sudo().cover_mode = mode
        return True

    # ------------------------------------------------------------------
    # Al pedir
    # ------------------------------------------------------------------
    def _supply_moves(self, stage):
        """Los movimientos que sacan el material de las existencias de la
        planta para esta parte."""
        self.ensure_one()
        request = self.sudo()
        orders = request.global_cut_id if stage == 'cut' else request._assembly_orders()
        moves = self.env['stock.move'].sudo()
        for raw in orders.move_raw_ids.filtered(
                lambda m: m.construction_supply_stage == stage
                and m.state not in ('done', 'cancel')):
            levels = request._levels(raw)
            moves |= levels[-1] if levels else raw
        return moves.filtered(lambda m: m.state not in ('done', 'cancel'))

    def _cover_shortage(self, stage, moves=None, modes=None):
        """Parte la entrega según la cobertura y crea el traslado y la compra.
        Lo que ya espera un traslado o una compra no se vuelve a pedir."""
        self.ensure_one()
        request = self.sudo()
        warehouse, other = request._stage_warehouse(stage), request._other_warehouse(stage)
        route = request._shortage_route(stage)
        modes = request._cover_modes(stage) if modes is None else modes
        moves = moves if moves is not None else request._supply_moves(stage)
        by_product = defaultdict(lambda: self.env['stock.move'].sudo())
        for move in moves.filtered(lambda m: m._construction_shortage_open()):
            by_product[move.product_id] |= move
        transfers, purchases = {}, {}
        for product, own in by_product.items():
            demand = sum(move.product_uom._compute_quantity(
                move.product_uom_qty, product.uom_id, round=False) for move in own)
            own._do_unreserve()
            # Con su compra o su traslado anulados, vuelve a salir de las existencias.
            loose = own.filtered(lambda m: m.procure_method == 'make_to_order')
            loose.write({'procure_method': 'make_to_stock',
                         'created_purchase_request_line_id': False})
            loose._recompute_state()
            cover = request._cover_quantities(
                stage, product, demand, request._shortage_free(product, warehouse),
                modes.get(product, 'auto'), other, route)
            if cover['transfer']:
                transfers[product] = [cover['transfer'], request._split_shortage(
                    own, cover['transfer'])]
            if cover['buy']:
                purchases[product] = [cover['buy'], request._split_shortage(own, cover['buy'])]
            own.exists().filtered(lambda m: m.state not in ('done', 'cancel'))._action_assign()
        request._create_shortage_transfer(stage, transfers, warehouse, other, route)
        purchase = request._create_shortage_purchase(stage, purchases, warehouse)
        if purchase:
            self._after_shortage_purchase(stage, purchase)
        return bool(transfers or purchases)

    def _after_shortage_purchase(self, stage, purchase):
        """Gancho: hay material que ninguna planta tiene (M133-09)."""

    def _split_shortage(self, moves, qty):
        """Aparta ``qty`` (en la unidad del producto) de los movimientos, de
        atrás hacia adelante, y devuelve los apartados sin confirmar."""
        taken = self.env['stock.move'].sudo()
        product = moves.product_id
        for move in moves.sorted('id', reverse=True):
            if product.uom_id.compare(qty, 0.0) <= 0:
                break
            own = move.product_uom._compute_quantity(
                move.product_uom_qty, product.uom_id, round=False)
            if product.uom_id.compare(own, 0.0) <= 0:
                continue
            part = min(own, qty)
            qty -= part
            if product.uom_id.compare(own, part) <= 0:
                taken |= move
                continue
            values = move._split(part)
            taken |= self.env['stock.move'].sudo().create(values)
        # El resto de la cadena no se cancela si se anula el traslado o la
        # compra: la línea vuelve a las existencias.
        taken.write({'procure_method': 'make_to_order', 'propagate_cancel': False})
        return taken

    def _confirm_shortage(self, moves):
        drafts = moves.filtered(lambda m: m.state == 'draft')
        # Sin abastecimiento: lo trae el traslado o la compra ya creados.
        drafts._action_confirm(merge=False, create_proc=False)
        (moves - drafts).filtered(lambda m: m.state not in ('done', 'cancel')).write(
            {'state': 'waiting'})

    def _shortage_moment(self, stage):
        date = self.date_cut if stage == 'cut' else self.date_assembly
        return self._cut_start_moment(date)

    def _create_shortage_transfer(self, stage, transfers, warehouse, other, route):
        if not transfers:
            return self.env['stock.picking']
        Rule = self.env['stock.rule'].sudo()
        moment = self._shortage_moment(stage)
        before = self.env['stock.picking'].sudo().search([
            ('reference_ids', 'in', self.reference_id.ids)])
        procurements = []
        for product, (qty, moves) in transfers.items():
            self._confirm_shortage(moves)
            procurements.append(Rule.Procurement(
                product, qty, product.uom_id, warehouse.lot_stock_id, self.name, self.name,
                self.company_id, {
                    'date_planned': moment, 'date_deadline': moment, 'warehouse_id': warehouse,
                    'route_ids': route, 'move_dest_ids': moves,
                    'reference_ids': self.reference_id,
                    'construction_shortage_stage': stage}))
        Rule.run(procurements)
        pickings = self.env['stock.picking'].sudo().search([
            ('reference_ids', 'in', self.reference_id.ids),
            ('move_ids.construction_shortage_stage', '=', stage)]) - before
        self._notify_transfer(pickings, stage, warehouse, other)
        return pickings

    def _notify_transfer(self, pickings, stage, warehouse, other):
        """M133-04, punto 6: cada almacenero, el suyo."""
        for picking in pickings:
            source = picking.picking_type_id.warehouse_id == other
            own = other if source else warehouse
            users = own.construction_keeper_id or (
                self._plant_managers('assembly' if (stage == 'cut') == source else 'cut'))
            name = 'ship_transfer' if source else 'receive_transfer'
            text = self.env._('Despachar traslado a %s', self._warehouse_name(warehouse)) \
                if source else self.env._('Recibir traslado de %s', self._warehouse_name(other))
            for user in users:
                # sudo: el aviso es del sistema.
                picking.sudo().activity_schedule(
                    ACTIVITY % name, user_id=user.id, summary=text,
                    date_deadline=self._activity_day(
                        self.date_cut if stage == 'cut' else self.date_assembly))

    def _create_shortage_purchase(self, stage, purchases, warehouse):
        """Un requerimiento de compra por pedido, aprobado: el material ya se
        aprobó en el requerimiento. La orden sigue con su aprobación."""
        if not purchases:
            return self.env['purchase.request']
        day = self.date_cut if stage == 'cut' else self.date_assembly
        analytic = self.project_id._get_analytic_distribution() or False
        products = list(purchases)
        # sudo: el encargado de planta no crea ni aprueba compras; lo hace el
        # pedido, ya comprobado quién lo pide.
        purchase_sudo = self.env['purchase.request'].sudo().with_company(self.company_id).create({
            'origin': self.name, 'requested_by': self.env.user.id,
            'company_id': self.company_id.id, 'picking_type_id': warehouse.in_type_id.id,
            'construction_mrp_request_id': self.id,
            'description': '%s · %s' % (self._title(), dict(
                self.env['construction.manufacturing.request.material']._fields['stage']
                ._description_selection(self.env))[stage]),
            'line_ids': [Command.create({
                'product_id': product.id, 'name': product.display_name,
                'product_uom_id': product.uom_id.id, 'product_qty': purchases[product][0],
                'date_required': self._activity_day(day),
                'analytic_distribution': analytic}) for product in products]})
        for product, line in zip(products, purchase_sudo.line_ids):
            moves = purchases[product][1]
            moves.created_purchase_request_line_id = line
            self._confirm_shortage(moves)
        purchase_sudo.button_approved()
        return purchase_sudo

    def action_request_cut(self, date=None):
        res = super().action_request_cut(date)
        self._cover_shortage('cut')
        return res

    def _after_assembly_request(self, orders):
        super()._after_assembly_request(orders)
        self._cover_shortage('assembly')

    # ------------------------------------------------------------------
    # Anular
    # ------------------------------------------------------------------
    def _cancel_shortage(self, lines, transfers):
        """M133-04, punto 10: la compra sin ordenar se cancela; de la ordenada
        se avisa a Compras. El traslado sin despachar también se cancela."""
        ordered = lines.filtered(
            lambda line: line.purchase_lines.filtered(lambda p: p.state != 'cancel'))
        (lines - ordered).filtered(lambda line: not line.cancelled).do_cancel()
        for purchase in ordered.request_id:
            own = ordered.filtered(lambda line, p=purchase: line.request_id == p)
            orders = own.purchase_lines.order_id.filtered(lambda o: o.state != 'cancel')
            for user in purchase.construction_buyer_id | orders.user_id:
                purchase.activity_schedule(
                    'mail.mail_activity_data_todo', user_id=user.id,
                    summary=self.env._('Se anuló el pedido de %s', self.name),
                    note=self.env._('Ya ordenado: %s. Revisa si la compra sigue.', ', '.join(
                        own.product_id.mapped('display_name'))))
        if transfers and all(p.state != 'done' for p in transfers):
            transfers.activity_unlink([ACTIVITY % 'ship_transfer', ACTIVITY % 'receive_transfer'])
            transfers.action_cancel()

    def action_cancel_cut(self):
        self.ensure_one()
        self._check_stage_manager('cut')
        # sudo: compras y traslados de la otra planta los anula el sistema.
        moves_sudo = self.sudo()._supply_moves('cut')
        lines_sudo = moves_sudo.created_purchase_request_line_id
        chain = level = moves_sudo.move_orig_ids.filtered('construction_shortage_stage')
        while level:
            level = level.move_orig_ids - chain
            chain |= level
        res = super().action_cancel_cut()
        self.sudo()._cancel_shortage(lines_sudo, chain.picking_id)
        return res

    def _can_request_missing(self, stage):
        """El encargado de la parte y el almacén de su planta."""
        self.ensure_one()
        user = self.env.user
        if not user.has_group('stock.group_stock_user'):
            return False
        keeper = self._stage_warehouse(stage).construction_keeper_id
        return user == keeper or self._can_operate_stage(stage, strict=bool(keeper))


class StockPicking(models.Model):
    _inherit = 'stock.picking'

    def _action_done(self):
        """Cada aviso se cierra al validar lo suyo, desde cualquier pantalla."""
        waiting = self.filtered(lambda p: p.state != 'done')
        res = super()._action_done()
        for picking in waiting.filtered(lambda p: p.state == 'done'):
            stage = picking._construction_delivery_stage()
            request = picking.construction_mrp_request_id
            if not stage or not request.is_global:
                continue
            # sudo: el aviso puede ser de otra persona.
            picking.sudo().activity_feedback([
                ACTIVITY % 'prepare_material', ACTIVITY % 'prepare_accessories'])
            request._log_event(self.env._('Entregó el material para corte.')
                               if stage == 'cut' else self.env._('Entregó los accesorios.'))
        done = self.filtered(lambda p: p.state == 'done' and any(
            p.move_ids.mapped('construction_shortage_stage')))
        if done:
            # sudo: el aviso puede ser de otra persona.
            done.sudo().activity_feedback([
                ACTIVITY % 'ship_transfer', ACTIVITY % 'receive_transfer'])
        return res

    # ------------------------------------------------------------------
    # «Preparar material»
    # ------------------------------------------------------------------
    def _construction_waits(self, move):
        """Espera su traslado o su compra: todavía no hay nada que separar."""
        return move.state == 'waiting' or bool(
            move._construction_open_purchase()
            and move.state == 'confirmed' and not move.move_line_ids)

    def _construction_supply_tag(self, move, alone):
        """La etiqueta de una línea que espera: de dónde viene y su documento.
        ``alone``: la fila no tiene otro origen, no hace falta la cantidad."""
        request, uom = self.construction_mrp_request_id, move.product_uom
        qty = formatLang(self.env, move.product_uom_qty, digits=2)
        # sudo: el almacén ve de dónde llega, aunque el documento sea de Compras
        # o de la otra planta.
        chain_sudo = level = move.sudo().move_orig_ids.filtered(
            lambda m: m.construction_shortage_stage and m.state != 'cancel')
        if chain_sudo:
            while level.move_orig_ids:
                level = level.move_orig_ids
                chain_sudo |= level
            pending = level.filtered(lambda m: m.state != 'done') \
                or chain_sudo.filtered(lambda m: m.state != 'done')
            picking = pending[:1].picking_id
            source = level[:1].picking_type_id.warehouse_id
            return {
                'kind': 'transfer', 'model': 'stock.picking', 'res_id': picking.id,
                'text': self.env._('En camino desde %(plant)s · %(name)s',
                                   plant=request._warehouse_name(source), name=picking.name)
                if alone else self.env._('%(qty)s en camino · %(name)s', qty=qty,
                                         name=picking.name)}
        line_sudo = move._construction_open_purchase()
        if not line_sudo:
            return False
        ordered = line_sudo.purchase_lines.filtered(
            lambda p: p.state == 'purchase' and p.date_planned).sorted('date_planned')
        when = self.env._('llega el %s', format_date(
            self.env, ordered[-1:].date_planned, date_format='dd/MM')) if ordered \
            else self.env._('por ordenar')
        name = line_sudo.request_id.name
        return {
            'kind': 'buy', 'model': 'purchase.request', 'res_id': line_sudo.request_id.id,
            'text': self.env._('En compra · %(name)s · %(when)s', name=name, when=when)
            if alone else self.env._('%(qty)s en compra · %(name)s · %(when)s', qty=qty,
                                     name=name, when=when)}

    def action_request_missing(self):
        """M133-04, punto 9: «Pedir lo que falta» de un pedido ya hecho."""
        self.ensure_one()
        request = self.construction_mrp_request_id
        stage = self._construction_delivery_stage()
        if not request or not stage:
            raise UserError(self.env._('No es una entrega de un requerimiento de fabricación.'))
        if not request._can_request_missing(stage):
            raise AccessError(self.env._(
                'El faltante lo pide el encargado de la planta o su almacén.'))
        self.lock_for_update()
        moves = self.sudo().move_ids.filtered(lambda m: m.construction_supply_stage == stage)
        # «Pedir lo que falta» cubre todo, también lo que se dejó sin pedir.
        request._cover_shortage(stage, moves=moves, modes={})
        return True

    def _construction_delivery_stage(self):
        """La parte que entrega: corte, armado o ninguna."""
        self.ensure_one()
        stages = set(self.move_ids.mapped('construction_supply_stage'))
        return next((stage for stage in ('cut', 'assembly') if stage in stages), False)
