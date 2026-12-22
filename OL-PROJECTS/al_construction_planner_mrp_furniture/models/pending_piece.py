# -*- coding: utf-8 -*-
"""Pieza pendiente de un mueble (paquete 1.34, M134-02, M134-03 y M134-07): lo
que faltó al contar o al recibir, el mueble que espera y cómo va su
reposición. Las piezas de un mueble son un solo paquete en su orden: el stock
no distingue la que falta."""
from odoo import fields, models
from odoo.exceptions import UserError

from odoo.addons.al_construction_planner.models.common import plural_label

from .request_flow import ASSEMBLED_STATES

SUPPLY = {
    'none': ('error', 'Sin pedir'), 'cut': ('doing', 'En corte'),
    'transit': ('todo', 'En camino'), 'received': ('done', 'Recibida'),
}
#: Estados del mueble desde que sus piezas dejan la planta de corte.
LEFT_STATES = ('dispatched', 'incomplete', 'damaged', 'arrived', 'assembling')


class ResCompany(models.Model):
    _inherit = 'res.company'

    construction_assemble_pending = fields.Boolean(
        string='Armar con piezas pendientes', default=True)


class ResConfigSettings(models.TransientModel):
    _inherit = 'res.config.settings'

    construction_assemble_pending = fields.Boolean(
        related='company_id.construction_assemble_pending', readonly=False)


class ConstructionPendingPiece(models.Model):
    _name = 'construction.pending.piece'
    _description = 'Pieza pendiente de un mueble'
    _order = 'request_id, id'

    request_id = fields.Many2one(
        'construction.manufacturing.request', string='Requerimiento', required=True,
        ondelete='cascade', index=True)
    company_id = fields.Many2one(related='request_id.company_id', store=True, index=True)
    unit_id = fields.Many2one(
        'construction.manufacturing.request.unit', string='Mueble que espera',
        ondelete='cascade', index=True)
    line_id = fields.Many2one(
        'construction.packing.line', string='Medida', ondelete='set null', index='btree_not_null')
    piece_type_id = fields.Many2one('construction.piece.type', string='Tipo de pieza')
    length_mm = fields.Float(string='Largo (mm)')
    width_mm = fields.Float(string='Ancho (mm)')
    thickness_mm = fields.Float(string='Espesor (mm)')
    material_code = fields.Char(string='Material del archivo')
    product_id = fields.Many2one('product.product', string='Material')
    qty = fields.Integer(string='Piezas', default=1)
    description = fields.Char(string='Detalle', help='Cuando se cuenta por mueble: qué faltó.')
    origin = fields.Selection([
        ('packing', 'Packing de piezas'), ('arrival', 'Llegada de piezas'),
        ('complement', 'Pedido complementario')], string='Detectada en', required=True)
    kind = fields.Selection([('missing', 'Falta'), ('damaged', 'Dañada')], string='Qué pasó',
                            default='missing', required=True)
    pack_id = fields.Many2one('construction.packing.pack', string='Bulto', ondelete='set null')
    out_picking_id = fields.Many2one('stock.picking', string='Guía')
    note = fields.Text(string='Nota')
    attachment_id = fields.Many2one('ir.attachment', string='Foto')
    complement_id = fields.Many2one('mrp.production', string='Pedido complementario', index=True)
    dispatched = fields.Boolean(string='Despachada')
    dispatch_picking_id = fields.Many2one('stock.picking', string='Traslado')
    received = fields.Boolean(string='Recibida', index=True)
    found = fields.Boolean(string='Apareció')
    received_date = fields.Datetime(string='Recibida el')
    received_user_id = fields.Many2one('res.users', string='Recibida por')

    def _text(self, qty=None):
        """«1 lateral 720 × 560 × 18, BL.FAN18»."""
        self.ensure_one()
        if not self.piece_type_id:
            return self.description or self.env._('Piezas del mueble')
        return self.request_id._piece_text(
            self.piece_type_id, self._size(), self.material_code, qty or self.qty)

    def _size(self):
        return self.request_id._piece_size(self.length_mm, self.width_mm, self.thickness_mm)

    def _kit_moves(self):
        """El paquete complementario en la orden de armado del mueble."""
        self.ensure_one()
        return self.unit_id.production_id.move_raw_ids.filtered(
            lambda m: m.construction_request_unit_id == self.unit_id and m.state != 'cancel'
            and m.construction_source_production_id == self.complement_id)

    def _moves(self, kind):
        """[(movimiento, cantidad)] por hacer del paquete complementario: su
        despacho («out»), su recepción («in») o su entrega a producción
        («prod»)."""
        self.ensure_one()
        levels = self.request_id._levels(self._kit_moves())
        chosen = {'prod': levels[:1], 'in': levels[1:-1], 'out': levels[-1:]}[kind] \
            if len(levels) > 1 else levels if kind == 'prod' else []
        return [(move, move.product_uom._compute_quantity(
            move.product_uom_qty, move.product_id.uom_id))
            for level in chosen for move in level if move.state not in ('done', 'cancel')]

    def _supply(self):
        """Abastecimiento: none, cut, transit o received (M134-07, punto 3)."""
        self.ensure_one()
        if self.received:
            return 'received'
        if not self.complement_id or self.complement_id.state == 'cancel':
            return 'none'
        if self.complement_id.state != 'done':
            return 'cut'
        return 'transit' if self.dispatched or not self._needs_dispatch() else 'cut'

    def _needs_dispatch(self):
        """Falta el traslado: con el corte y el armado en una planta no hay."""
        self.ensure_one()
        if self.unit_id.needs_assembly:
            return bool(self._moves('out'))
        return self.unit_id.destination == 'site' or bool(self.unit_id.in_move_id)

    def _data(self):
        self.ensure_one()
        supply = self._supply()
        tone, label = SUPPLY[supply]
        if supply == 'transit' and self.dispatch_picking_id:
            label = '%s · %s' % (label, self.request_id._guide_name(self.dispatch_picking_id))
        document = self.dispatch_picking_id if supply == 'transit' else self.complement_id \
            if supply == 'cut' else self.browse()
        return {
            'id': self.id, 'text': self._text(), 'note': self.note or '', 'kind': self.kind,
            'size': self._size() if self.piece_type_id else '',
            'material': self.material_code or '', 'type': self.piece_type_id.name or self._text(),
            'qty': self.qty, 'supply': supply, 'supply_label': label, 'supply_tone': tone,
            'document': {'model': document._name, 'id': document.id} if document else False,
            'unit_id': self.unit_id.id or False, 'unit': self.unit_id.name or '',
            'unit_state': self.unit_id._tree_state()[1] if self.unit_id else '',
            'dispatchable': bool(self.complement_id.state == 'done' and not self.received
                                 and not self.dispatched and self._needs_dispatch()),
        }


class ConstructionManufacturingRequestUnit(models.Model):
    _inherit = 'construction.manufacturing.request.unit'

    pending_ids = fields.One2many('construction.pending.piece', 'unit_id', string='Piezas pendientes')

    def _open_pending(self):
        return self.pending_ids.filtered(lambda p: not p.received)


class ConstructionManufacturingRequest(models.Model):
    _inherit = 'construction.manufacturing.request'

    pending_piece_ids = fields.One2many(
        'construction.pending.piece', 'request_id', string='Piezas pendientes', readonly=True)

    def _construction_protected_fields(self):
        return super()._construction_protected_fields() | {'pending_piece_ids'}

    # ------------------------------------------------------------------
    # Palabras
    # ------------------------------------------------------------------
    def _piece_size(self, length, width, thickness):
        return ' × '.join('%g' % value for value in (length, width, thickness) if value)

    def _piece_text(self, piece_type, size, material, qty=1):
        name = piece_type.name or self.env._('pieza')
        name = (name if qty == 1 else plural_label(name)).lower()
        return ', '.join(filter(None, ['%s %s %s' % (qty, name, size), material or '']))

    # ------------------------------------------------------------------
    # Pedir la reposición
    # ------------------------------------------------------------------
    def _pendings(self, pending_ids):
        """Las pendientes de este requerimiento, con sudo: planta y almacén las
        ven según su pantalla, que ya comprobó el rol."""
        return self.sudo().pending_piece_ids.filtered(lambda p: p.id in (pending_ids or []))

    def _check_replacement_role(self):
        """Quien cuenta, quien recibe y quien arma pueden pedir la reposición
        de una pieza registrada como pendiente."""
        self._check_screen()
        if self._can('_check_plant_manager') or self._can('_check_warehouse_role', 'cut') \
                or self._can('_check_warehouse_role', 'assembly') \
                or self._can('_check_assembly_role'):
            return
        self._check_plant_manager()

    def get_replacement_data(self, pending_ids):
        """Lo que carga el pedido complementario: muebles y material de las
        piezas, con su canto."""
        self._check_replacement_role()
        pendings = self._pendings(pending_ids).filtered(lambda p: p._supply() == 'none')
        if not pendings:
            raise UserError(self.env._('Esa pieza ya se pidió.'))
        totals = {}
        meter = self.env.ref('uom.product_uom_meter')
        square = self.env.ref('uom.product_uom_square_meter', raise_if_not_found=False)
        for pending in pendings.filtered('product_id'):
            product = pending.product_id
            area = pending.length_mm * pending.width_mm / 1e6 * pending.qty
            if product.uom_id != square:
                area = area / product.construction_sheet_area_m2 \
                    if product.construction_sheet_area_m2 else pending.qty
            totals[product] = totals.get(product, 0.0) + area
            sample = self.sudo().piece_ids.filtered(lambda p, own=pending: (
                p.piece_type_id == own.piece_type_id and p.length_mm == own.length_mm
                and p.width_mm == own.width_mm and p.thickness_mm == own.thickness_mm
                and p.material_code == own.material_code))[:1]
            for edge, meters in (sample._edge_meters() if sample else {}).items():
                totals[edge] = totals.get(edge, 0.0) + meter._compute_quantity(
                    meters / (sample.qty or 1.0) * pending.qty, edge.uom_id,
                    raise_if_failure=False)
        families = self.env['construction.material.family'].sudo()._by_product(totals)
        materials = []
        for product, qty in totals.items():
            data = self._product_data(product, families[product])
            digits = 4 if data['kind'] == 'board' else 2
            materials.append(dict(
                data, qty=round(qty, digits), decimals=2,
                unit=self._unit_label(product, data['kind'], 2)))
        return {'reason': 'damaged', 'unit_ids': pendings.unit_id.ids, 'materials': materials,
                'pending_ids': pendings.ids,
                'note': ', '.join(p._text() for p in pendings)}

    def get_complement_data(self, pending_ids=None):
        """``pending_ids``: la reposición de piezas pendientes la pide también
        quien cuenta, recibe o arma."""
        request = self
        if pending_ids:
            self._check_replacement_role()
            # sudo: el rol de la pantalla ya se comprobó.
            request = self.sudo()
        data = super(ConstructionManufacturingRequest, request).get_complement_data()
        data['can_search'] = self._can('_check_stage_manager', 'cut')
        return data

    def action_request_complement(self, reason, unit_ids, materials, date=None, note=None,
                                  pending_ids=None):
        self.ensure_one()
        request = self
        pendings = self._pendings(pending_ids)
        if pending_ids:
            self._check_replacement_role()
            if not pendings or any(p._supply() != 'none' for p in pendings):
                raise UserError(self.env._('Esa pieza ya se pidió.'))
            if pendings.unit_id - self._units(unit_ids or []):
                raise UserError(self.env._('Deja en el pedido el mueble que espera la pieza.'))
            # sudo: el rol de la pantalla ya se comprobó; el pedido lo aprueba
            # la jefatura, como siempre.
            request = self.sudo()
        order_id = super(ConstructionManufacturingRequest, request).action_request_complement(
            reason, unit_ids, materials, date, note)
        # sudo: la pieza pendiente es un dato del requerimiento.
        self.sudo()._pending_link(self.env['mrp.production'].sudo().browse(order_id), pendings)
        return order_id

    def _pending_link(self, order, pendings):
        """Une el complementario a las piezas que repone. El mueble que ya
        salió de la planta de corte queda con una pieza pendiente: su paquete
        viaja aparte y el mueble no retrocede (M134-07, punto 5)."""
        pendings.write({'complement_id': order.id})
        for unit in order.construction_complement_unit_ids - pendings.unit_id:
            if unit.state not in LEFT_STATES:
                continue
            waiting = unit._open_pending().filtered(lambda p: p._supply() == 'none')
            if waiting:
                waiting.complement_id = order
                continue
            label = dict(order._fields['construction_complement_reason']
                         ._description_selection(self.env))[order.construction_complement_reason]
            self.env['construction.pending.piece'].create({
                'request_id': self.id, 'unit_id': unit.id, 'origin': 'complement',
                'kind': 'damaged' if order.construction_complement_reason == 'damaged'
                else 'missing', 'description': label, 'complement_id': order.id})
            if unit.state == 'arrived':
                unit.state = 'incomplete'

    def _pending_orders(self):
        """Complementarios cuyo paquete viaja aparte de su mueble."""
        return self.pending_piece_ids.complement_id

    # ------------------------------------------------------------------
    # Despachar y recibir la pieza
    # ------------------------------------------------------------------
    def _pending_same_kit(self, pendings):
        """Las que van en el mismo paquete complementario."""
        kits = {(p.complement_id, p.unit_id) for p in pendings}
        return self.sudo().pending_piece_ids.filtered(
            lambda p: not p.received and (p.complement_id, p.unit_id) in kits)

    def action_dispatch_replacements(self, pending_ids, transport=None):
        """La planta de corte despacha las piezas ya repuestas."""
        self._check_warehouse_role('cut')
        self._check_global()
        self.lock_for_update()
        pendings = self._pending_same_kit(self._pendings(pending_ids).filtered(
            lambda p: p._data()['dispatchable']))
        if not pendings:
            raise UserError(self.env._('No hay piezas repuestas por despachar.'))
        pairs, seen = [], set()
        for pending in pendings:
            if (pending.complement_id, pending.unit_id) not in seen:
                seen.add((pending.complement_id, pending.unit_id))
                pairs += pending._moves('out') if pending.unit_id.needs_assembly else []
        pickings = self.sudo()._validate_moves(pairs)
        self._post_transport(pickings, transport)
        pendings.write({'dispatched': True, 'dispatch_picking_id': pickings[:1].id})
        to_site = pendings.filtered(
            lambda p: not p.unit_id.needs_assembly and p.unit_id.destination == 'site')
        self._pending_received(to_site)
        rest = pendings - to_site
        if rest:
            self._schedule('receive_pieces', self._arrival_keepers())
        self._log_event(self.env._('Reposición despachada'),
                        ', '.join(p._text() for p in pendings))
        return pickings.ids

    def _arrival_keepers(self):
        # sudo: el almacén de armado puede no ser el del usuario.
        warehouse_sudo = self.sudo()._assembly_orders()[:1].picking_type_id.warehouse_id
        return warehouse_sudo.construction_keeper_id or self.sudo()._plant_managers('assembly')

    def action_receive_pending(self, pending_id):
        """«Recibir pieza»: valida su traslado y habilita «Armado»."""
        self._check_warehouse_role('assembly')
        self._check_global()
        self.lock_for_update()
        pendings = self._pendings([pending_id])
        if not pendings or pendings._supply() != 'transit':
            raise UserError(self.env._('Esa pieza todavía no está en camino.'))
        pendings = self._pending_same_kit(pendings)
        pending = pendings[:1]
        request = self.sudo()
        if pending.unit_id.needs_assembly:
            request._validate_moves(pending._moves('in'))
            if pending.unit_id.base_consumed:
                request._validate_moves(pending._moves('prod'))
        request._pending_received(pendings)
        self._log_event(self.env._('Pieza recibida'), '%s · %s' % (
            ', '.join(p._text() for p in pendings), pending.unit_id.name))
        return True

    def action_found_pending(self, pending_id):
        """«Apareció la pieza»: estaba en la planta."""
        self._check_warehouse_role('assembly')
        self._check_global()
        pending = self._pendings([pending_id])
        if not pending or pending._supply() != 'none':
            raise UserError(self.env._(
                'La reposición ya se pidió: recíbela con «Recibir pieza».'))
        pending.found = True
        self.sudo()._pending_received(pending)
        self._log_event(self.env._('Apareció la pieza'), '%s · %s' % (
            pending._text(), pending.unit_id.name))
        return True

    def _pending_received(self, pendings):
        """Marca lo recibido; el mueble sin más pendientes sigue su camino."""
        pendings.write({'received': True, 'received_date': fields.Datetime.now(),
                        'received_user_id': self.env.user.id})
        for unit in pendings.unit_id:
            if unit._open_pending():
                continue
            if unit.state in ('incomplete', 'damaged'):
                unit._pieces_complete()
            if unit.needs_assembly and unit.state in ('arrived', 'assembling'):
                self._schedule('piece_ready', self.sudo()._plant_managers('assembly'),
                               note=self.env._('Ya puedes cerrar %s', unit.name))

    # ------------------------------------------------------------------
    # Pantalla «Armado»
    # ------------------------------------------------------------------
    def get_assembly_screen(self):
        """Cada mueble con sus piezas pendientes: las recibidas se ven hasta
        que se arma."""
        data = super().get_assembly_screen()
        units = self.sudo().unit_ids
        pendings = self.sudo().pending_piece_ids.grouped('unit_id')
        allowed = self.company_id.construction_assemble_pending
        # Lo demás del resumen lo cuentan los muebles, con su filtro.
        data['meta'] = data['meta'][2:]
        for row in data['units']:
            assembled = row['state'] in ASSEMBLED_STATES
            own = pendings.get(units.browse(row['id']), self.env['construction.pending.piece'])
            waiting = bool(own.filtered(lambda p: not p.received)) and not assembled
            row.update(
                assembled=assembled, waiting=waiting, blocked=waiting and not allowed,
                pendings=[] if assembled else [p._data() for p in own])
        return data

    # ------------------------------------------------------------------
    # Candados de M134-07
    # ------------------------------------------------------------------
    def _check_no_pending(self, units):
        for unit in units:
            pendings = unit._open_pending()
            if pendings:
                raise UserError(self.env._(
                    '%(name)s espera una pieza: %(pieces)s. Se cierra cuando el almacén la reciba.',
                    name=unit.name, pieces=', '.join(p._text() for p in pendings)))


class MrpProduction(models.Model):
    _inherit = 'mrp.production'

    def button_mark_done(self):
        """La orden de armado no se cierra por fuera con un mueble que espera
        una pieza (M134-07, punto 2)."""
        if not self.env.context.get('construction_assembly_close'):
            for order in self.filtered(lambda p: p.construction_mrp_request_id.is_global
                                       and not p.construction_is_complement):
                # sudo: Fabricación puede no leer los muebles del requerimiento.
                request_sudo = order.construction_mrp_request_id.sudo()
                request_sudo._check_no_pending(request_sudo.unit_ids.filtered(
                    lambda u, own=order: u.production_id == own and u.needs_assembly))
        return super().button_mark_done()
