# -*- coding: utf-8 -*-
"""Pedido complementario para corte (M126-14) con su planta, su motivo de
fabricación y la aceptación del encargado (paquete 1.36, M136-03).

Quien pide elige la planta: la de corte del requerimiento o una con una
operación «Corta piezas». Si no es el encargado de esa planta, la orden espera
en borrador hasta que la acepte. La jefatura de proyectos ya no la aprueba."""
import math
from collections import defaultdict

from odoo import Command, api, fields, models
from odoo.exceptions import AccessError, UserError

from odoo.addons.al_construction_planner.models.common import EXCEED_CHECKED

from .global_order_config import PLANT_MANAGER_GROUP
from .pending_piece import LEFT_STATES
from .plant_heads import PLANT_HEAD_FIELD
from .request_flow import ASSEMBLED_STATES, COMPLEMENT_REASONS
from .request_global import ACTIVITY
from .request_global_production import REQUEST_CONFIRM

SHOWN_MATERIALS = 2


class ConstructionProductionReason(models.Model):
    _inherit = 'construction.production.reason'

    complement_reason = fields.Selection(
        COMPLEMENT_REASONS, string='Se propone para',
        help='El pedido complementario para corte propone este motivo cuando se elige esa '
             'respuesta en «¿Por qué?».')


class StockPickingType(models.Model):
    _inherit = 'stock.picking.type'

    construction_cuts_pieces = fields.Boolean(
        string='Corta piezas',
        help='Esta operación de fabricación puede cortar piezas de mobiliario: su planta se '
             'ofrece en el pedido complementario para corte.')


class StockWarehouse(models.Model):
    _inherit = 'stock.warehouse'

    @api.model
    def _construction_plant_types(self):
        """La planta que corta piezas también tiene encargado."""
        result = super()._construction_plant_types()
        # sudo: catálogo técnico; solo se leen el tipo y el nombre.
        for picking_type in self.env['stock.picking.type'].sudo().search([
                ('construction_cuts_pieces', '=', True), ('code', '=', 'mrp_operation'),
                ('company_id', 'in', self.env.companies.ids)]):
            result.setdefault(picking_type, [])
        return result


class MrpProduction(models.Model):
    _inherit = 'mrp.production'

    construction_complement_user_id = fields.Many2one(
        'res.users', string='Complementario pedido por', readonly=True, copy=False)
    construction_complement_origin_id = fields.Many2one(
        'stock.warehouse', string='Planta que pidió', readonly=True, copy=False)

    @api.model
    def _construction_control_fields(self):
        return super()._construction_control_fields() | {
            'construction_complement_user_id', 'construction_complement_origin_id'}

    def _construction_get_excess(self):
        """M136-03, punto 5: el complementario no pasa por el control de
        exceso; su costo va a los muebles y a la etapa del motivo."""
        if self.construction_is_complement:
            return []
        return super()._construction_get_excess()


class ConstructionManufacturingRequest(models.Model):
    _inherit = 'construction.manufacturing.request'

    # ------------------------------------------------------------------
    # Plantas que cortan y sus encargados
    # ------------------------------------------------------------------
    def _complement_types(self):
        """{almacén: operación} donde se puede cortar el complementario."""
        self.ensure_one()
        # sudo: la planta elegida puede no ser la del usuario.
        cut_type_sudo = self.sudo()._cut_picking_type().sudo()
        urgent_sudo = self.company_id.sudo().construction_urgent_picking_type_id
        result = {cut_type_sudo.warehouse_id: cut_type_sudo}
        for type_sudo in self.env['stock.picking.type'].sudo().search([
                ('company_id', '=', self.company_id.id), ('code', '=', 'mrp_operation'),
                ('construction_cuts_pieces', '=', True), ('warehouse_id', '!=', False)],
                order='warehouse_id, sequence, id'):
            warehouse = type_sudo.warehouse_id
            if warehouse not in result:
                result[warehouse] = urgent_sudo if urgent_sudo.warehouse_id == warehouse \
                    else type_sudo
        return result

    def _complement_plant(self, units):
        """La planta que se propone: donde están las piezas de los muebles."""
        cut = self._stage_warehouse('cut')
        if any(unit.state in LEFT_STATES for unit in units):
            assembly = self._stage_warehouse('assembly')
            if assembly in self._complement_types():
                return assembly
        return cut

    def _complement_heads(self, warehouse):
        """Quién acepta en esa planta: su encargado o el jefe de producción."""
        return warehouse.sudo()[PLANT_HEAD_FIELD].sudo(False) \
            or self.company_id._construction_production_heads() or self.user_id

    def _is_complement_head(self, warehouse):
        """El encargado de la planta o su respaldo. Mientras ninguna planta
        tenga encargado, cualquiera con el rol de jefe de planta."""
        if self._is_backup_head():
            return True
        head = warehouse.sudo()[PLANT_HEAD_FIELD]
        if head or self.cut_head_id or self.assembly_head_id:
            return self.env.user in self._complement_heads(warehouse)
        return self.env.user.has_group(PLANT_MANAGER_GROUP)

    def _user_plant(self, user):
        """La planta de quien pide: donde es encargado o almacenero."""
        plants = self._stage_warehouse('cut') | self._stage_warehouse('assembly')
        for name in (PLANT_HEAD_FIELD, 'construction_pieces_keeper_id', 'construction_keeper_id'):
            found = plants.filtered(lambda w, field=name: w[field] == user)[:1]
            if found:
                return found
        return plants.browse()

    # ------------------------------------------------------------------
    # Quién opera la orden
    # ------------------------------------------------------------------
    def _can_operate_order(self, order, strict=True):
        """El corte global es de la parte de corte; un complementario, de la
        planta que lo corta."""
        warehouse = order.sudo().picking_type_id.warehouse_id
        if not order.sudo().construction_is_complement \
                or warehouse == self._stage_warehouse('cut'):
            return self._can_operate_stage('cut', strict)
        if warehouse == self._stage_warehouse('assembly'):
            return self._can_operate_stage('assembly', strict)
        return self.env.su or not strict or self._is_complement_head(warehouse)

    def _check_order_operator(self, order, strict=True):
        if not self._can_operate_order(order, strict):
            raise AccessError(self.env._(
                'Esta parte la trabaja el encargado de producción de %s. La ves sin poder '
                'cambiarla.', self._warehouse_name(order.sudo().picking_type_id.warehouse_id)))

    def _check_cut_operator(self, order):
        self._check_plant_manager()
        self._check_order_operator(order)

    # ------------------------------------------------------------------
    # Datos del diálogo
    # ------------------------------------------------------------------
    def _complement_reasons(self):
        # sudo: el catálogo lo leen también el almacén y el supervisor de armado.
        return self.env['construction.production.reason'].sudo().search(
            [('company_id', 'in', (False, self.company_id.id))])

    def get_complement_data(self, pending_ids=None):
        """``pending_ids``: la reposición de piezas pendientes la pide también
        quien cuenta, recibe o arma."""
        self._check_screen()
        if pending_ids:
            self._check_replacement_role()
        else:
            self._check_plant_manager()
        units = self.sudo().unit_ids.filtered(lambda u: u.state not in ASSEMBLED_STATES)
        labels = dict(units._fields['state']._description_selection(self.env))
        cut = self._stage_warehouse('cut')
        return {
            'title': self._title(),
            'reasons': [{'key': key, 'label': label} for key, label in COMPLEMENT_REASONS],
            'motives': [{
                'id': reason.id, 'name': reason.name, 'proposed': reason.complement_reason or '',
                'analytic': reason.analytic_account_id.display_name or ''}
                for reason in self._complement_reasons()],
            'plants': [{
                'id': warehouse.id, 'name': warehouse.name, 'is_cut': warehouse == cut,
                'is_assembly': warehouse == self._stage_warehouse('assembly'),
                'accepts': self._is_complement_head(warehouse)}
                for warehouse in self._complement_types()],
            'date': fields.Date.to_string(fields.Date.context_today(self)),
            'can_search': self._can('_check_plant_manager'),
            'units': [{
                'id': u.id, 'name': u.name, 'bad': u.state in ('incomplete', 'damaged'),
                'left': u.state in LEFT_STATES, 'moving': u.state == 'dispatched',
                'state': labels[u.state]} for u in units]}

    def search_complement_material(self, term, warehouse_id):
        """Los materiales de corte con las existencias de la planta elegida."""
        self._check_screen()
        self._check_plant_manager()
        warehouse = next(
            (w for w in self._complement_types() if w.id == warehouse_id),
            self._stage_warehouse('cut'))
        return self._search_material('cut', term, warehouse)

    # ------------------------------------------------------------------
    # Pedir
    # ------------------------------------------------------------------
    def action_request_complement(self, reason, unit_ids, materials, date=None, note=None,
                                  pending_ids=None, reason_id=None, warehouse_id=None):
        """``materials``: [{'product_id', 'qty'}]. ``reason_id``: el motivo de
        fabricación. ``warehouse_id``: la planta; sin ella, donde están las
        piezas."""
        self.ensure_one()
        pendings = self._pendings(pending_ids)
        if pending_ids:
            self._check_replacement_role()
        else:
            self._check_plant_manager()
        self._check_global()
        self.lock_for_update()
        if pending_ids and (not pendings or any(p._supply() != 'none' for p in pendings)):
            raise UserError(self.env._('Esa pieza ya se pidió.'))
        if not self.cut_requested_date:
            raise UserError(self.env._('El complementario es después del pedido para corte.'))
        if reason not in dict(COMPLEMENT_REASONS):
            raise UserError(self.env._('Elige por qué se pide.'))
        if reason == 'other' and not (note or '').strip():
            raise UserError(self.env._('Escribe una nota con el motivo.'))
        motive = self._complement_reasons().filtered(lambda r: r.id == reason_id)
        if not motive:
            raise UserError(self.env._('Elige el motivo de fabricación.'))
        units = self._units(unit_ids or [])
        if not units:
            raise UserError(self.env._('Elige al menos un mueble.'))
        if pendings.unit_id - units:
            raise UserError(self.env._('Deja en el pedido el mueble que espera la pieza.'))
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
        types = self._complement_types()
        warehouse = next((w for w in types if w.id == warehouse_id), None) if warehouse_id \
            else self._complement_plant(units)
        if not warehouse:
            raise UserError(self.env._('Esa planta no corta piezas.'))
        # sudo: el rol ya se comprobó; quien pide no escribe órdenes.
        request = self.sudo()
        order = request._create_complement(
            reason, units, quantities, fields.Date.to_date(date)
            or fields.Date.context_today(self), types[warehouse], motive, note)
        pendings |= units._open_pending().filtered(lambda p: p._supply() == 'none')
        pendings.write({'complement_id': order.id})
        request.activity_feedback([ACTIVITY % 'piece_incident'])
        self._log_event(self.env._('Pedido complementario para corte'), '%s · %s · %s' % (
            self._warehouse_name(warehouse), motive.name, ', '.join(units.mapped('name'))))
        asked = self.env._('%(user)s pidió %(order)s para cortar en %(plant)s.',
                           user=self.env.user.name, order=order.name, plant=warehouse.name)
        if self._is_complement_head(warehouse):
            self._confirm_complement(order)
            self._notify_complement(order, self.env._('pedido complementario'), [
                asked, self.env._('Quedó aceptado al pedirlo.')])
        else:
            heads = self._complement_heads(warehouse)
            self._schedule('accept_complement', heads, note='%s · %s' % (
                order.name, self._complement_text(order)))
            self._notify_complement(order, self.env._('pedido complementario'), [
                asked, self.env._('Lo acepta %s.', ', '.join(heads.mapped('name')))])
        return order.id

    def _create_complement(self, reason, units, quantities, date, picking_type, motive,
                           note=None):
        """La orden queda en borrador; ``_confirm_complement`` la confirma."""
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
            'construction_complement_user_id': self.env.user.id,
            'construction_complement_origin_id': self._user_plant(self.env.user).id,
            'construction_reason_id': motive.id, 'construction_reason_note': note or False,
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
        return order

    def _cut_workcenter(self, cut, stage):
        """Un complementario que se corta en otra planta usa el centro de esa
        planta, si el catálogo de etapas lo tiene."""
        warehouse = cut.picking_type_id.warehouse_id
        if cut.construction_is_complement and warehouse != self._stage_warehouse('cut'):
            for own in self.env['construction.stage'].sudo()._production_chain(
                    self.company_id).with_company(self.company_id):
                if own.production_picking_type_id.warehouse_id == warehouse \
                        and own.production_workcenter_id:
                    return own.production_workcenter_id
        return super()._cut_workcenter(cut, stage)

    # ------------------------------------------------------------------
    # Aceptar, rechazar y cancelar
    # ------------------------------------------------------------------
    def _confirm_complement(self, order):
        """Confirma la orden, suma su paquete al armado y avisa al almacén."""
        request, order = self.sudo(), order.sudo()
        order.with_context(construction_request_confirm=REQUEST_CONFIRM,
                           construction_exceed_checked=EXCEED_CHECKED).action_confirm()
        order.construction_exceed_state = 'ok'
        warehouse = order.picking_type_id.warehouse_id
        for unit in order.construction_complement_unit_ids.filtered('needs_assembly'):
            request._link_complement(order, unit)
        request._pending_link(order)
        pickings = request._stage_pickings('cut').filtered(
            lambda p: p.move_ids.construction_source_production_id == order)
        note = order.construction_reason_note
        for picking in pickings:
            self._schedule('prepare_material', warehouse.construction_keeper_id
                           or self._complement_heads(warehouse), picking, note=note)
            if note:
                picking.message_post(body=note)

    def _complement_stays(self, warehouse):
        """Lo cortado en esa planta ya está donde se arma. Con el corte y el
        armado del catálogo en una planta, siguen las reglas de siempre."""
        return warehouse == self._stage_warehouse('assembly') \
            and (warehouse != self._stage_warehouse('cut') or self._pieces_stay())

    def _link_complement(self, order, unit):
        """El paquete complementario se suma a las piezas de su orden de
        armado. Cortado en la planta que arma, no viaja: el armado lo toma de
        donde lo deja el corte."""
        assembly = unit.production_id
        product = self._unit_base_product(unit)
        move = self.env['stock.move'].create(dict(
            assembly._get_move_raw_values(product, 1.0, product.uom_id),
            construction_supply_stage='pieces', construction_request_unit_id=unit.id,
            construction_source_production_id=order.id,
            reference_ids=[Command.set((assembly.reference_ids | self.reference_id).ids)]))
        warehouse = order.picking_type_id.warehouse_id
        if self._complement_stays(warehouse):
            output = order.move_finished_ids.filtered(
                lambda m: m.product_id == product and m.state not in ('done', 'cancel'))[:1]
            move.write({'location_id': output.location_dest_id.id,
                        'procure_method': 'make_to_order'})
            output.move_dest_ids = [Command.link(move.id)]
            if assembly.state != 'draft':
                move._action_confirm(merge=False)
        elif assembly.state != 'draft':
            move._adjust_procure_method()
            move._action_confirm(merge=False)
            self._link_pieces_to_cut(order, move)

    def _pending_link(self, order):
        """El mueble que ya salió de la planta de corte queda con una pieza
        pendiente: su paquete viaja aparte y el mueble no retrocede (M134-07,
        punto 5)."""
        for unit in order.construction_complement_unit_ids:
            if unit.state not in LEFT_STATES or unit.pending_ids.filtered(
                    lambda p: p.complement_id == order):
                continue
            label = dict(order._fields['construction_complement_reason']
                         ._description_selection(self.env))[order.construction_complement_reason]
            self.env['construction.pending.piece'].create({
                'request_id': self.id, 'unit_id': unit.id, 'origin': 'complement',
                'kind': 'damaged' if order.construction_complement_reason == 'damaged'
                else 'missing', 'description': label, 'complement_id': order.id})
            if unit.state == 'arrived':
                unit.state = 'incomplete'

    def _draft_complement(self, order_id):
        """El complementario por aceptar; con candado, para que dos personas
        no lo resuelvan a la vez."""
        self.ensure_one()
        self._check_screen()
        self.lock_for_update()
        order = self.sudo().complement_ids.filtered(lambda p: p.id == order_id)
        order.invalidate_recordset(['state'])
        if order.state != 'draft':
            raise UserError(self.env._('Ese pedido complementario ya se resolvió.'))
        return order

    def _check_complement_head(self, order):
        warehouse = order.picking_type_id.warehouse_id
        if not self._is_complement_head(warehouse):
            raise AccessError(self.env._(
                'Lo acepta el encargado de producción de %s.', self._warehouse_name(warehouse)))

    def _close_complement_activity(self, order, feedback=False):
        kind = self.env.ref(ACTIVITY % 'accept_complement')
        activities = self.sudo().activity_ids.filtered(
            lambda a: a.activity_type_id == kind and order.name in (a.note or ''))
        if feedback:
            activities.action_feedback()
        else:
            activities.unlink()

    def action_accept_complement(self, order_id):
        order = self._draft_complement(order_id)
        self._check_complement_head(order)
        self._confirm_complement(order)
        self._close_complement_activity(order, feedback=True)
        self._log_event(self.env._('Aceptó el pedido complementario'), order.name)
        self._notify_complement(order, self.env._('pedido complementario aceptado'), [
            self.env._('%(user)s aceptó %(order)s.', user=self.env.user.name, order=order.name)],
            order.construction_complement_user_id)
        return True

    def action_reject_complement(self, order_id, reason):
        order = self._draft_complement(order_id)
        self._check_complement_head(order)
        reason = (reason or '').strip()
        if not reason:
            raise UserError(self.env._('Escribe el motivo del rechazo.'))
        self._cancel_complement(order)
        self._log_event(self.env._('Rechazó el pedido complementario'), '%s · %s' % (
            order.name, reason))
        self._notify_complement(order, self.env._('pedido complementario rechazado'), [
            self.env._('%(user)s rechazó %(order)s: %(reason)s', user=self.env.user.name,
                       order=order.name, reason=reason)], order.construction_complement_user_id)
        return True

    def action_cancel_complement(self, order_id):
        """Quien pidió se equivocó: lo cancela mientras no se acepta."""
        order = self._draft_complement(order_id)
        if self.env.user != order.construction_complement_user_id and not self._is_backup_head():
            raise AccessError(self.env._('Lo cancela quien lo pidió.'))
        self._cancel_complement(order)
        self._log_event(self.env._('Canceló el pedido complementario'), order.name)
        return True

    def _cancel_complement(self, order):
        order.with_context(skip_activity=True).action_cancel()
        self._close_complement_activity(order)

    # ------------------------------------------------------------------
    # Textos y avisos
    # ------------------------------------------------------------------
    def _complement_material(self, order):
        """«1 plancha de Melamina blanca»: los tableros, en planchas enteras."""
        moves = order.move_raw_ids.filtered(lambda m: m.state != 'cancel')
        families = self.env['construction.material.family'].sudo()._by_product(moves.product_id)
        texts = []
        for move in moves:
            product, kind = move.product_id, families[move.product_id].kind
            qty = move.product_uom._compute_quantity(move.product_uom_qty, product.uom_id)
            if kind == 'board':
                qty = math.ceil(qty - 1e-6)
            texts.append(self.env._(
                '%(qty)s %(unit)s de %(name)s', qty=self._qty_text(qty),
                unit=self._unit_label(product, kind, qty),
                name=product.construction_plant_name or product.name))
        more = len(texts) - SHOWN_MATERIALS
        if more > 0:
            texts[SHOWN_MATERIALS:] = [self.env._('1 material más') if more == 1
                                       else self.env._('%s materiales más', more)]
        return ', '.join(texts)

    def _complement_text(self, order):
        return ' · '.join([
            ', '.join(order.construction_complement_unit_ids.mapped('name')),
            self._complement_material(order), order.construction_reason_id.name or ''])

    def _notify_complement(self, order, what, lines, users=None):
        """Al jefe de producción y a los supervisores de la obra; al resolver,
        también a quien pidió."""
        self.ensure_one()
        # sudo: solo se lee a quién avisar.
        recipients = self.company_id.sudo().construction_production_head_id \
            | self.sudo().project_id.construction_supervisor_ids \
            | (users or self.env['res.users'])
        self._notify_users(
            recipients.sudo(False), what, lines + [self._complement_text(order.sudo())], self)

    def _work_complements(self):
        """La franja «Por aceptar» de la vista de trabajo."""
        result = []
        for order in self.sudo().complement_ids.filtered(lambda p: p.state == 'draft'):
            warehouse = order.picking_type_id.warehouse_id
            accepts = self._is_complement_head(warehouse)
            asker = order.construction_complement_user_id
            result.append({
                'id': order.id, 'name': order.name,
                'origin': self._warehouse_name(order.construction_complement_origin_id)
                or asker.name or '',
                'plant': self._warehouse_name(warehouse), 'text': self._complement_text(order),
                'note': order.construction_reason_note or '', 'can_accept': accepts,
                'can_cancel': not accepts and asker == self.env.user})
        return result

    def _work_data(self):
        return dict(super()._work_data(), complements=self._work_complements())


class StockPicking(models.Model):
    _inherit = 'stock.picking'

    def _construction_complement(self):
        """El complementario cuyo material entrega esta transferencia."""
        return self.move_ids.filtered(
            lambda m: m.construction_supply_stage == 'cut').construction_source_production_id[:1]

    def _check_stage_keeper(self):
        order = self._construction_complement()
        if order:
            self.construction_mrp_request_id._check_order_operator(order, strict=False)
        else:
            super()._check_stage_keeper()

    def _construction_delivery_managers(self, stage):
        """El material de un complementario se avisa a la planta que lo corta."""
        order = self._construction_complement()
        if order:
            request = self.construction_mrp_request_id
            return request._complement_heads(order.sudo().picking_type_id.warehouse_id)
        return super()._construction_delivery_managers(stage)
