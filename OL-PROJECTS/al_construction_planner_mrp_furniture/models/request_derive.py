# -*- coding: utf-8 -*-
"""Paquete 1.36, M136-05: el corte de un requerimiento en otra planta.

La planta de corte sale de la cadena de etapas de la compañía. «Planta de
corte» la cambia en un requerimiento, antes de pedir el material: la orden de
corte, la entrega, el packing y el encargado siguen a esa planta. Si ahí mismo
se arma, las piezas no viajan: el armado las toma de donde las deja el corte."""
from odoo import Command, api, fields, models
from odoo.exceptions import AccessError, UserError

from .plant_heads import PLANT_REVIEW

DERIVE_GROUP = 'al_construction_planner_mrp_furniture.group_derive_cut'


class ConstructionManufacturingRequest(models.Model):
    _inherit = 'construction.manufacturing.request'

    cut_picking_type_id = fields.Many2one(
        'stock.picking.type', string='Planta de corte', readonly=True, copy=False,
        help='La operación de fabricación donde se corta este requerimiento. Vacío: la del '
             'catálogo de etapas.')
    cut_origin_type_id = fields.Many2one(
        'stock.picking.type', string='Corte derivado de', readonly=True, copy=False,
        help='La operación que tenía el corte antes de derivarlo a otra planta.')

    @api.model
    def _construction_protected_fields(self):
        return super()._construction_protected_fields() | {
            'cut_picking_type_id', 'cut_origin_type_id'}

    def _split_values(self, spaces):
        return dict(super()._split_values(spaces), cut_picking_type_id=self.cut_picking_type_id.id,
                    cut_origin_type_id=self.cut_origin_type_id.id)

    # ------------------------------------------------------------------
    # La planta de corte
    # ------------------------------------------------------------------
    def _cut_picking_type(self):
        self.ensure_one()
        # sudo: la operación puede ser de un almacén que el usuario no ve.
        own_sudo = self.sudo().cut_picking_type_id
        return own_sudo.sudo(self.env.su) if own_sudo else super()._cut_picking_type()

    def _pieces_stay(self):
        """Se corta y se arma en la misma planta, por la planta de corte de
        este requerimiento: las piezas no viajan."""
        self.ensure_one()
        request_sudo = self.sudo()
        return bool(request_sudo.cut_picking_type_id) \
            and request_sudo._stage_warehouse('cut') == request_sudo._stage_warehouse('assembly')

    def _cut_workcenter(self, cut, stage):
        """El centro de la planta donde se corta, si el catálogo de etapas lo
        tiene."""
        warehouse = cut.picking_type_id.warehouse_id
        if self.cut_picking_type_id and not cut.construction_is_complement:
            for own in self.env['construction.stage'].sudo()._production_chain(
                    self.company_id).with_company(self.company_id):
                if own.production_picking_type_id.warehouse_id == warehouse \
                        and own.production_workcenter_id:
                    return own.production_workcenter_id
        return super()._cut_workcenter(cut, stage)

    # ------------------------------------------------------------------
    # Derivar
    # ------------------------------------------------------------------
    def _can_derive_cut(self):
        self.ensure_one()
        return bool(
            self.is_global and self.state not in ('done', 'cancel') and not self.cut_requested_date
            and (self._is_backup_head() or self.env.user.has_group(DERIVE_GROUP)))

    def _check_derive_cut(self):
        self._check_screen()
        if not (self._is_backup_head() or self.env.user.has_group(DERIVE_GROUP)):
            raise AccessError(self.env._(
                'El corte lo derivan el jefe de producción, los administradores de Fabricación '
                'y quienes tienen el permiso «Deriva el corte a otra planta».'))
        if self.cut_requested_date:
            raise UserError(self.env._(
                '%s ya pidió el material para corte: anula el pedido antes de derivarlo.',
                self.name))

    def _derive_types(self):
        """Las operaciones donde se puede cortar, una por planta: la de hoy,
        la de origen y las marcadas «Corta piezas»."""
        self.ensure_one()
        # sudo: la planta elegida puede no ser la del usuario.
        request_sudo = self.sudo()
        types_sudo = request_sudo._cut_picking_type() | request_sudo.cut_origin_type_id \
            | self.env['stock.picking.type'].sudo().search([
                ('company_id', '=', self.company_id.id), ('code', '=', 'mrp_operation'),
                ('construction_cuts_pieces', '=', True), ('warehouse_id', '!=', False)],
                order='warehouse_id, sequence, id')
        result = {}
        for type_sudo in types_sudo:
            result.setdefault(type_sudo.warehouse_id, type_sudo)
        return result

    def get_derive_data(self):
        self._check_derive_cut()
        current = self._stage_warehouse('cut')
        assembly = self._stage_warehouse('assembly')
        # sudo: la carga de cada planta, también de las obras que no ve.
        cutting = self.sudo().search([
            ('company_id', '=', self.company_id.id), ('is_global', '=', True),
            ('state', 'not in', ('done', 'cancel')), ('board_stage', '=', 'cut')])
        load = {}
        for request in cutting:
            warehouse = request._stage_warehouse('cut')
            load[warehouse] = load.get(warehouse, 0) + 1
        return {
            'number': self.name,
            'assembly': self._warehouse_name(assembly) if assembly else '',
            'plants': [{
                'id': warehouse.id, 'name': warehouse.name, 'short': self._warehouse_name(warehouse),
                'operation': type_sudo.name, 'current': warehouse == current,
                'is_assembly': warehouse == assembly, 'cutting': load.get(warehouse, 0)}
                for warehouse, type_sudo in self._derive_types().items()]}

    def action_derive_cut(self, warehouse_id, reason):
        self.ensure_one()
        self._check_derive_cut()
        self.lock_for_update()
        self.invalidate_recordset(['cut_requested_date', 'state'])
        self._check_derive_cut()
        reason = (reason or '').strip()
        if not reason:
            raise UserError(self.env._('Escribe el motivo: va en el aviso y en el historial.'))
        request = self.sudo()
        source = request._stage_warehouse('cut')
        found = [(warehouse, picking_type) for warehouse, picking_type
                 in self._derive_types().items() if warehouse.id == warehouse_id]
        if not found or found[0][0] == source:
            raise UserError(self.env._('Elige otra planta que corte piezas.'))
        target, picking_type = found[0]
        before = request._stage_heads('cut')
        origin = request.cut_origin_type_id or request._cut_picking_type()
        # Los avisos de revisar se vuelven a emitir con los encargados nuevos.
        review = self.env.ref(PLANT_REVIEW)
        request.activity_ids.filtered(lambda a: a.activity_type_id == review).unlink()
        request.write({
            'cut_picking_type_id': picking_type.id,
            'cut_origin_type_id': False if origin.warehouse_id == target else origin.id})
        if request._cut_picking_type() == request._catalog_cut_type():
            request.cut_picking_type_id = False
        request._construction_schedule_review()
        heads = request._stage_heads('cut')
        if not request.activity_ids.filtered(
                lambda a: a.activity_type_id == review and a.user_id in heads):
            for user in heads:
                request.activity_schedule(
                    PLANT_REVIEW, user_id=user.id,
                    date_deadline=fields.Date.context_today(self))
        names = {'origin': self._warehouse_name(source), 'target': self._warehouse_name(target)}
        text = self.env._('Derivó el corte de %(origin)s a %(target)s', **names)
        self._log_event(text, self.env._('Motivo: %s', reason))
        self._notify_users(
            (before - heads - self.env.user).sudo(False),
            self.env._('el corte ya no es de %s', names['origin']),
            [self.env._('%(user)s derivó el corte de %(origin)s a %(target)s.',
                        user=self.env.user.name, **names),
             self.env._('Motivo: %s', reason)], self)
        return True

    # ------------------------------------------------------------------
    # Sin traslado: el armado toma las piezas de donde las deja el corte
    # ------------------------------------------------------------------
    def _release_pieces(self, cut, moves):
        if not self._pieces_stay():
            return super()._release_pieces(cut, moves)
        outputs = {move.product_id: move for move in cut.move_finished_ids
                   if move.state not in ('done', 'cancel')}
        own = moves.filtered(lambda m: m.product_id in outputs)
        own.write({'construction_supply_hold': False})
        for move in own:
            output = outputs[move.product_id]
            move._do_unreserve()
            move.write({'location_id': output.location_dest_id.id,
                        'procure_method': 'make_to_order'})
            output.move_dest_ids = [Command.link(move.id)]
        own._recompute_state()
        rest = moves - own
        return super()._release_pieces(cut, rest) if rest else None

    def action_cancel_cut(self):
        self.ensure_one()
        stay = self._pieces_stay()
        res = super().action_cancel_cut()
        if stay:
            # La próxima vez puede cortarse en otra planta.
            for order in self.sudo()._assembly_orders():
                pieces = order.move_raw_ids.filtered(
                    lambda m: m.construction_supply_stage == 'pieces'
                    and m.state not in ('done', 'cancel'))
                pieces.write({'location_id': order.location_src_id.id})
                pieces._adjust_procure_method()
        return res

    def _dispatch_units(self, units, transport=None, detail=''):
        stay = units.filtered(lambda u: u.destination == 'assembly') \
            if self._pieces_stay() else units.browse()
        pickings = self._hand_over_pieces(stay) if stay else self.env['stock.picking'].sudo()
        if units - stay:
            pickings |= super()._dispatch_units(units - stay, transport, detail)
        return pickings

    def _hand_over_pieces(self, units):
        """Las piezas pasan al armado en la misma planta. El mueble de solo
        corte se mueve al almacén de la planta."""
        request = self.sudo()
        source = request.global_cut_id.location_dest_id
        warehouse = request._stage_warehouse('assembly')
        pairs = []
        for unit in units.filtered(lambda u: not u.needs_assembly and not u.base_dispatched):
            if source == warehouse.lot_stock_id:
                continue
            for product, qty in request._unit_products(unit).items():
                move = request._new_piece_move(
                    unit, product, qty, warehouse.int_type_id, source, warehouse.lot_stock_id)
                unit.in_move_id = move
                pairs.append((move, qty))
        pickings = request._validate_moves(pairs)
        for unit in units:
            unit.write({'base_dispatched': True, 'counted_count': unit.package_count})
            waiting = unit._open_pending()
            if waiting:
                unit.write({'state': 'incomplete',
                            'incident_note': ', '.join(p._text() for p in waiting)})
            else:
                unit._pieces_complete()
        self._log_event(self.env._('Piezas en armado'), self.env._(
            '%s muebles, sin traslado', len(units)) if len(units) != 1
            else self.env._('1 mueble, sin traslado'))
        return pickings

    def action_receive_piece(self, unit_id, packages):
        res = super().action_receive_piece(unit_id, packages)
        unit = self._units([unit_id])
        if unit.needs_assembly and self._pieces_stay():
            unit.destination = 'assembly'
            self._hand_over_pieces(unit)
        return res

    def action_packing_close(self):
        res = super().action_packing_close()
        request = self.sudo()
        if request._pieces_stay():
            packs = request.packing_group_ids.pack_ids.filtered(
                lambda p: p.group_id.destination == 'assembly' and p.state == 'packed')
            for pack in packs:
                pack.write({'state': 'received', 'arrival': 'ok', 'qty_received': pack.qty})
            request._packing_store(request._packing_assign())
            units = request.unit_ids.filtered(
                lambda u: u.state == 'received' and u.destination == 'assembly')
            if units:
                self._hand_over_pieces(units)
        return res

    # ------------------------------------------------------------------
    # Vista de trabajo
    # ------------------------------------------------------------------
    def _work_menu(self):
        return dict(super()._work_menu(), derive=self._can_derive_cut())

    def _work_stage_rows(self, rows):
        """Se corta donde se arma: las piezas no se trasladan."""
        rows = super()._work_stage_rows(rows)
        if self._pieces_stay():
            rows = rows.filtered(lambda r: r.key != 'transfer' or r == self.sudo().board_stage_id)
        return rows

    def _work_stage_name(self, row):
        """El packing de piezas lleva el nombre de la planta de corte del
        catálogo; aquí se corta en otra."""
        if row.key != 'cut_packing' or not self.sudo().cut_picking_type_id:
            return super()._work_stage_name(row)
        if self._pieces_stay():
            return self.env._('Packing de piezas')
        return self.env._('Packing %s', self._warehouse_name(self._stage_warehouse('cut')))

    def _work_plants(self, other=None):
        data = super()._work_plants(other)
        origin_sudo = self.sudo().cut_origin_type_id
        if origin_sudo and data:
            data[0]['chip'] = self.env._(
                'Derivado de %s', self._warehouse_name(origin_sudo.warehouse_id))
        return data
