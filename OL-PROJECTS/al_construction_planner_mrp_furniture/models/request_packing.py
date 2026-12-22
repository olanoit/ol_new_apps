# -*- coding: utf-8 -*-
"""Packing de piezas en la planta de corte y su recepción en la de armado
(paquete 1.34, M134-02 y M134-03).

Las piezas se cuentan contra el despiece por medida y material, y se embalan
en bultos de un solo tipo de pieza (o departamento) y un solo destino. Cada
bulto es un paquete de Odoo. El stock sigue moviéndose por mueble, con su
paquete de piezas de siempre: el bulto guarda qué piezas de qué muebles lleva,
y el mueble sale (o llega) cuando salieron (o llegaron) todos sus bultos."""
from collections import defaultdict

from odoo import api, fields, models
from odoo.exceptions import UserError

PACKING_BY = [('type', 'Tipo de pieza'), ('unit', 'Mueble'), ('apartment', 'Departamento')]
#: Con más piezas de menos en un bulto, se agrupan por medida y mueble.
ONE_BY_ONE = 10


class ResCompany(models.Model):
    _inherit = 'res.company'

    construction_packing_by = fields.Selection(
        PACKING_BY, string='Los bultos de piezas se arman por', default='unit', required=True)


class ResConfigSettings(models.TransientModel):
    _inherit = 'res.config.settings'

    construction_packing_by = fields.Selection(
        related='company_id.construction_packing_by', readonly=False)


class ConstructionPackingGroup(models.Model):
    _name = 'construction.packing.group'
    _description = 'Grupo del packing de piezas'
    _order = 'request_id, destination, sequence, id'

    request_id = fields.Many2one(
        'construction.manufacturing.request', string='Requerimiento', required=True,
        ondelete='cascade', index=True)
    company_id = fields.Many2one(related='request_id.company_id', store=True, index=True)
    destination = fields.Selection(
        [('assembly', 'Armado'), ('site', 'Obra')], string='Destino', required=True)
    piece_type_id = fields.Many2one(
        'construction.piece.type', string='Tipo de pieza', ondelete='restrict')
    apartment_task_id = fields.Many2one('project.task', string='Departamento')
    sequence = fields.Integer(string='Orden')
    line_ids = fields.One2many('construction.packing.line', 'group_id', string='Medidas')
    pack_ids = fields.One2many('construction.packing.pack', 'group_id', string='Bultos')
    # Sin despiece: lo que escribe el almacén.
    manual = fields.Boolean(string='Sin despiece')
    manual_packs = fields.Integer(string='Bultos escritos')
    manual_pieces = fields.Integer(string='Piezas escritas')

    def _label(self):
        self.ensure_one()
        if self.piece_type_id:
            return self.piece_type_id.name
        # sudo: solo el nombre; la planta puede no leer las tareas de la obra.
        return self.apartment_task_id.sudo().name or self.env._('Sin departamento')

    def _order_qty(self):
        return sum(self.line_ids.mapped('qty_order'))

    def _counted_qty(self):
        return sum(self.line_ids.mapped('qty_counted')) if not self.manual else self.manual_pieces

    def _is_counted(self):
        self.ensure_one()
        if self.manual:
            return bool(self.manual_packs and self.manual_pieces)
        return all(self.line_ids.mapped('counted'))

    def _balance_packs(self, before=None):
        """Los bultos suman lo contado: el último toma la diferencia si antes
        cuadraban; el primero nace al completar el conteo del tipo."""
        self.ensure_one()
        packs, counted = self.pack_ids, self._counted_qty()
        if not packs:
            if counted and self._is_counted():
                self._split_packs(1)
            return
        total = sum(packs.mapped('qty'))
        if total == counted or before is not None and total != before:
            return
        if not counted:
            packs.unlink()
        elif packs[-1:].qty + counted - total >= 1:
            packs[-1:].qty += counted - total
        else:
            self._split_packs(min(len(packs), counted))

    def _split_packs(self, count):
        """``count`` bultos en partes iguales."""
        self.ensure_one()
        counted = self._counted_qty()
        if count > counted:
            raise UserError(self.env._('No hay piezas para %s bultos.', count))
        packs = self.pack_ids
        packs[count:].unlink()
        packs = packs[:count]
        packs |= self.env['construction.packing.pack'].create([
            {'group_id': self.id} for _number in range(count - len(packs))])
        base, extra = divmod(counted, count)
        for number, pack in enumerate(packs, start=1):
            pack.write({'number': number, 'qty': base + (1 if number <= extra else 0)})


class ConstructionPackingLine(models.Model):
    _name = 'construction.packing.line'
    _description = 'Medida contada en el packing'
    _order = 'group_id, qty_order desc, id'

    group_id = fields.Many2one(
        'construction.packing.group', required=True, ondelete='cascade', index=True)
    request_id = fields.Many2one(related='group_id.request_id', store=True, index=True)
    company_id = fields.Many2one(related='request_id.company_id', store=True, index=True)
    piece_type_id = fields.Many2one(
        'construction.piece.type', string='Tipo de pieza', ondelete='restrict')
    length_mm = fields.Float(string='Largo (mm)')
    width_mm = fields.Float(string='Ancho (mm)')
    thickness_mm = fields.Float(string='Espesor (mm)')
    material_code = fields.Char(string='Material del archivo')
    product_id = fields.Many2one('product.product', string='Material')
    qty_order = fields.Integer(string='En la orden')
    qty_counted = fields.Integer(string='Contadas')
    counted = fields.Boolean(string='Contada')
    pending_ids = fields.One2many('construction.pending.piece', 'line_id', string='Faltantes')

    def _key(self):
        self.ensure_one()
        return (self.piece_type_id.id, self.length_mm, self.width_mm, self.thickness_mm,
                self.material_code or '')

    def _size(self):
        return self.request_id._piece_size(self.length_mm, self.width_mm, self.thickness_mm)

    def _pending_values(self, unit, qty=1, **values):
        """La pieza de esta medida que espera ``unit``."""
        self.ensure_one()
        return dict({
            'request_id': self.request_id.id, 'unit_id': unit.id, 'line_id': self.id,
            'piece_type_id': self.piece_type_id.id, 'length_mm': self.length_mm,
            'width_mm': self.width_mm, 'thickness_mm': self.thickness_mm,
            'material_code': self.material_code, 'product_id': self.product_id.id, 'qty': qty,
        }, **values)


class ConstructionPackingPack(models.Model):
    _name = 'construction.packing.pack'
    _description = 'Bulto de piezas'
    _order = 'group_id, number, id'

    group_id = fields.Many2one(
        'construction.packing.group', required=True, ondelete='cascade', index=True)
    request_id = fields.Many2one(related='group_id.request_id', store=True, index=True)
    company_id = fields.Many2one(related='request_id.company_id', store=True, index=True)
    number = fields.Integer(string='Bulto', default=1)
    qty = fields.Integer(string='Piezas')
    package_id = fields.Many2one('stock.package', string='Paquete', index=True)
    state = fields.Selection([
        ('packed', 'Embalado'), ('dispatched', 'En camino'), ('received', 'Recibido')],
        string='Estado', default='packed', required=True)
    trip = fields.Integer(string='Viaje')
    out_picking_id = fields.Many2one('stock.picking', string='Salida')
    arrival = fields.Selection([
        ('ok', 'Completo'), ('missing', 'Falta'), ('damaged', 'Dañado')], string='Llegó')
    qty_received = fields.Integer(string='Piezas que llegaron')
    content_ids = fields.One2many('construction.packing.content', 'pack_id', string='Contenido')

    @api.model_create_multi
    def create(self, vals_list):
        packs = super().create(vals_list)
        # sudo: el paquete lo numera Inventario; quien cuenta ya pasó su rol.
        packages_sudo = self.env['stock.package'].sudo().create([{} for _pack in packs])
        for pack, package in zip(packs, packages_sudo):
            pack.package_id = package
        return packs

    def unlink(self):
        packages_sudo = self.package_id.sudo()
        res = super().unlink()
        packages_sudo.filtered(lambda p: not p.quant_ids).unlink()
        return res

    def _label_values(self):
        """La etiqueta de 100 × 50 mm (M134-02, punto 6)."""
        labels = []
        for pack in self:
            request = pack.request_id
            source = request._warehouse_label('cut')
            target = self.env._('Obra') if pack.group_id.destination == 'site' \
                else request._warehouse_label('assembly') or source
            labels.append({
                'number': request.name, 'title': request._title(),
                'content': pack.group_id._label(),
                'pieces': self.env._('1 pieza') if pack.qty == 1
                else self.env._('%s piezas', pack.qty),
                'package': self.env._('%(n)s de %(total)s', n=pack.number,
                                      total=len(pack.group_id.pack_ids)),
                'route': '%s → %s' % (source.title(), target.title()),
                'code': pack.package_id.name})
        return labels


class ConstructionPackingContent(models.Model):
    _name = 'construction.packing.content'
    _description = 'Contenido de un bulto de piezas'
    _order = 'pack_id, line_id, id'

    pack_id = fields.Many2one(
        'construction.packing.pack', required=True, ondelete='cascade', index=True)
    company_id = fields.Many2one(related='pack_id.company_id', store=True, index=True)
    line_id = fields.Many2one(
        'construction.packing.line', string='Medida', required=True, ondelete='cascade',
        index=True)
    unit_id = fields.Many2one(
        'construction.manufacturing.request.unit', string='Mueble', ondelete='cascade',
        index=True)
    qty = fields.Integer(string='Piezas')


class ConstructionManufacturingRequest(models.Model):
    _inherit = 'construction.manufacturing.request'

    packing_mode = fields.Selection(
        PACKING_BY, string='Bultos por', readonly=True, copy=False,
        help='Con qué se empezó a contar este requerimiento. Vacío: el ajuste de la compañía.')
    packing_closed_date = fields.Datetime(string='Packing cerrado', readonly=True, copy=False)
    packing_closed_user_id = fields.Many2one(
        'res.users', string='Packing cerrado por', readonly=True, copy=False)
    packing_group_ids = fields.One2many(
        'construction.packing.group', 'request_id', string='Packing de piezas', readonly=True)

    def _construction_protected_fields(self):
        return super()._construction_protected_fields() | {
            'packing_mode', 'packing_closed_date', 'packing_closed_user_id', 'packing_group_ids'}

    def _packing_by(self):
        self.ensure_one()
        return self.packing_mode or self.company_id.construction_packing_by

    # ------------------------------------------------------------------
    # Lo que pide la orden
    # ------------------------------------------------------------------
    def _solo_destination(self, unit):
        return 'assembly' if unit.needs_assembly else \
            unit.destination or self._default_destination(unit)

    def _packing_rows(self):
        """{(destino, grupo): {clave de medida: {'product', 'units': {mueble:
        piezas}}}} del despiece."""
        units = {unit.task_id: unit for unit in self.unit_ids}
        destinations = {unit: self._solo_destination(unit) for unit in self.unit_ids}
        # Lo que no calza con un mueble va con lo que se arma.
        default = 'assembly' if 'assembly' in destinations.values() or not destinations \
            else 'site'
        empty = self.env['construction.manufacturing.request.unit']
        rows = {}
        for piece in self.piece_ids:
            unit = units.get(piece.task_id, empty)
            group = piece.piece_type_id if self._packing_by() == 'type' \
                else piece.task_id.construction_apartment_task_id
            key = (piece.piece_type_id.id, piece.length_mm, piece.width_mm, piece.thickness_mm,
                   piece.material_code or '')
            row = rows.setdefault((destinations.get(unit, default), group), {}).setdefault(
                key, {'product': piece.product_id, 'units': defaultdict(int)})
            row['units'][unit] += int(round(piece.qty))
        return rows

    def _packing_sync(self):
        """Pone los grupos y sus medidas como los pide el despiece. Lo contado
        de una medida que cambió se vuelve a contar."""
        self.ensure_one()
        if self.packing_closed_date or not self.unit_ids or self._packing_by() == 'unit':
            return
        Group, Line = self.env['construction.packing.group'], self.env['construction.packing.line']
        if not self.piece_ids:
            self.packing_group_ids.filtered(lambda g: not g.manual).unlink()
            if self._packing_by() == 'apartment':
                self._packing_manual_apartments()
            return
        self.packing_group_ids.filtered('manual').unlink()
        existing = {(g.destination, g.piece_type_id if self._packing_by() == 'type'
                     else g.apartment_task_id): g for g in self.packing_group_ids}
        wanted = self._packing_rows()
        for (destination, owner), rows in wanted.items():
            group = existing.pop((destination, owner), None)
            if not group:
                group = Group.create({
                    'request_id': self.id, 'destination': destination,
                    'piece_type_id': owner.id if self._packing_by() == 'type' else False,
                    'apartment_task_id': owner.id if self._packing_by() != 'type' else False})
            sequence = owner.sequence if owner else 9999
            if group.sequence != sequence:
                group.sequence = sequence
            lines = {line._key(): line for line in group.line_ids}
            values, before = [], group._counted_qty()
            for key, row in rows.items():
                qty = sum(row['units'].values())
                line = lines.pop(key, None)
                if line is None:
                    values.append({
                        'group_id': group.id, 'piece_type_id': key[0], 'length_mm': key[1],
                        'width_mm': key[2], 'thickness_mm': key[3], 'material_code': key[4],
                        'product_id': row['product'].id, 'qty_order': qty})
                elif line.qty_order != qty:
                    line.pending_ids.filtered(lambda p: p._supply() == 'none').unlink()
                    line.write({'qty_order': qty, 'qty_counted': 0, 'counted': False})
            Line.union(*lines.values()).unlink()
            Line.create(values)
            if group._counted_qty() != before:
                group._balance_packs()
        Group.union(*existing.values()).unlink()

    def _packing_manual_apartments(self):
        """Sin despiece y por departamento: una fila por departamento."""
        have = {(g.destination, g.apartment_task_id) for g in self.packing_group_ids}
        wanted = {(self._solo_destination(unit), unit.task_id.construction_apartment_task_id)
                  for unit in self.unit_ids}
        self.packing_group_ids.filtered(
            lambda g: (g.destination, g.apartment_task_id) not in wanted).unlink()
        self.env['construction.packing.group'].create([{
            'request_id': self.id, 'destination': destination, 'manual': True,
            'apartment_task_id': apartment.id, 'sequence': apartment.sequence}
            for destination, apartment in sorted(
                wanted - have, key=lambda item: (item[0], item[1].name or ''))])

    # ------------------------------------------------------------------
    # Mueble que espera
    # ------------------------------------------------------------------
    def _unit_date(self, unit):
        """La fecha en que se necesita el mueble: el fin de su armado en el
        plan (o de su corte) o, sin plan, la de su orden."""
        codes = self._stage_codes('assembly') if unit.needs_assembly else []
        stages = unit.task_id.construction_stage_ids.filtered('date_end')
        own = stages.filtered(lambda s: s.stage in codes) or stages.filtered(
            lambda s: s.stage in self._stage_codes('cut'))
        if own:
            return max(own.mapped('date_end'))
        order = unit.production_id
        return order.construction_date_confirmed or (
            order.date_start and order.date_start.date()) or fields.Date.context_today(self)

    def _packing_needs(self):
        """{medida: {mueble (vacío: sin mueble): piezas de la orden}}."""
        lines = {}
        for group in self.packing_group_ids:
            owner = group.piece_type_id if self._packing_by() == 'type' else group.apartment_task_id
            for line in group.line_ids:
                lines[group.destination, owner, line._key()] = line
        result = {}
        for (destination, owner), rows in self._packing_rows().items():
            for key, row in rows.items():
                line = lines.get((destination, owner, key))
                if line:
                    result[line] = dict(row['units'])
        return result

    def _packing_candidates(self, line, needs, taken, dates):
        """Muebles que pueden esperar una pieza de ``line``, el de fecha más
        lejana primero, y cuántas les quedan por asignar. Las piezas sin
        mueble admiten cualquiera de los que van a ese destino."""
        by_unit = {unit: qty for unit, qty in needs.get(line, {}).items() if unit}
        if not by_unit:
            by_unit = dict.fromkeys(self.unit_ids.filtered(
                lambda u: self._solo_destination(u) == line.group_id.destination), line.qty_order)
        units = sorted(by_unit, key=lambda u: (dates[u], u.id), reverse=True)
        return [(unit, by_unit[unit] - taken.get((line, unit), 0)) for unit in units]

    def _packing_taken(self, exclude=None):
        """{(medida, mueble): piezas que ya se registraron como pendientes}."""
        taken = defaultdict(int)
        for pending in self.pending_piece_ids - (exclude or self.env['construction.pending.piece']):
            if pending.line_id:
                taken[pending.line_id, pending.unit_id] += pending.qty
        return taken

    def _packing_propose(self, line, count, needs, taken, dates):
        """[(mueble, piezas)] que esperan ``count`` piezas de esa medida."""
        result = []
        for unit, left in self._packing_candidates(line, needs, taken, dates):
            qty = min(left, count)
            if qty > 0:
                result.append((unit, qty))
                count -= qty
        if count:
            candidates = self._packing_candidates(line, needs, taken, dates)
            if candidates:
                result.append((candidates[0][0], count))
        return result

    def _unit_dates(self):
        return {unit: self._unit_date(unit) for unit in self.unit_ids}

    def _packing_missing(self, line):
        """Una pendiente por pieza que falta de la medida; las que ya se
        pidieron o ya aparecieron no se tocan."""
        own = line.pending_ids.filtered(lambda p: p.origin == 'packing')
        missing = line.qty_order - line.qty_counted if line.counted else 0
        loose = own.filtered(lambda p: p._supply() == 'none')
        extra = len(own) - missing
        if extra > 0:
            if extra > len(loose):
                raise UserError(self.env._(
                    'La reposición de esa pieza ya se pidió: cuéntala cuando llegue.'))
            loose[-extra:].unlink()
        elif extra < 0:
            needs, taken, dates = self._packing_needs(), self._packing_taken(), self._unit_dates()
            self.env['construction.pending.piece'].create([
                line._pending_values(unit, origin='packing')
                for unit, qty in self._packing_propose(line, -extra, needs, taken, dates)
                for _piece in range(qty)])

    # ------------------------------------------------------------------
    # Contar y embalar
    # ------------------------------------------------------------------
    def _packing_open(self):
        """Comprueba el rol y que se pueda contar. Devuelve el requerimiento
        con sudo: el almacén no edita sus datos por fuera de la pantalla."""
        self._check_warehouse_role('cut')
        self._check_global()
        if self._packing_by() == 'unit':
            raise UserError(self.env._('Este requerimiento se embala por mueble.'))
        if self.packing_closed_date:
            raise UserError(self.env._('El packing ya se cerró: reábrelo para corregir.'))
        if not self.unit_ids or 'waiting' in self.unit_ids.mapped('state'):
            raise UserError(self.env._('El corte todavía no termina.'))
        self.lock_for_update()
        request = self.sudo()
        request._packing_sync()
        if not request.packing_mode:
            request.packing_mode = request._packing_by()
        return request

    def _packing_find(self, model, record_id):
        record = self.env[model].browse(int(record_id or 0)).exists()
        if not record or record.request_id != self:
            raise UserError(self.env._('Esa fila ya cambió: vuelve a abrir la pantalla.'))
        return record

    def action_packing_count(self, line_id, qty):
        """Lo contado de una medida."""
        request = self._packing_open()
        line = request._packing_find('construction.packing.line', line_id)
        qty = int(qty or 0)
        if not 0 <= qty <= line.qty_order:
            raise UserError(self.env._(
                'La orden pide %(qty)s de %(size)s: escribe un número entre 0 y %(qty)s.',
                qty=line.qty_order, size=line._size()))
        before = line.group_id._counted_qty()
        line.write({'qty_counted': qty, 'counted': True})
        request._packing_missing(line)
        line.group_id._balance_packs(before)
        return True

    def action_packing_all(self, group_id):
        """«Todo completo»: lo contado iguala a la orden en ese tipo."""
        request = self._packing_open()
        group = request._packing_find('construction.packing.group', group_id)
        before = group._counted_qty()
        for line in group.line_ids:
            line.write({'qty_counted': line.qty_order, 'counted': True})
            request._packing_missing(line)
        group._balance_packs(before)
        return True

    def action_packing_waiting(self, pending_id, unit_id):
        """Cambia el mueble que espera la pieza."""
        request = self._packing_open()
        pending = request._packing_find('construction.pending.piece', pending_id)
        if pending._supply() != 'none':
            raise UserError(self.env._('La reposición de esa pieza ya se pidió.'))
        left = {unit.id: qty for unit, qty in request._packing_candidates(
            pending.line_id, request._packing_needs(), request._packing_taken(pending),
            request._unit_dates())}
        if left.get(unit_id, 0) < pending.qty:
            raise UserError(self.env._('Ese mueble no lleva más piezas de esa medida.'))
        pending.unit_id = unit_id
        return True

    def action_packing_add_pack(self, group_id):
        """«+ Bulto»: uno más, en partes iguales."""
        request = self._packing_open()
        group = request._packing_find('construction.packing.group', group_id)
        if not group._counted_qty():
            raise UserError(self.env._('Cuenta las piezas antes de armar los bultos.'))
        group._split_packs(len(group.pack_ids) + 1)
        return True

    def action_packing_set_pack(self, pack_id, qty):
        """Las piezas de un bulto; con cero, se quita."""
        request = self._packing_open()
        pack = request._packing_find('construction.packing.pack', pack_id)
        qty = int(qty or 0)
        group = pack.group_id
        if qty < 0 or qty > group._counted_qty():
            raise UserError(self.env._('Solo hay %s piezas contadas.', group._counted_qty()))
        if qty:
            pack.qty = qty
        else:
            pack.unlink()
            for number, other in enumerate(group.pack_ids, start=1):
                other.number = number
        return True

    def action_packing_destination(self, unit_id, destination):
        """A dónde van las piezas de un mueble de solo corte: se cuentan y
        embalan aparte las que van directo a obra."""
        request = self._packing_open()
        unit = request.unit_ids.filtered(lambda u: u.id == unit_id and not u.needs_assembly)
        if not unit or destination not in ('assembly', 'site'):
            raise UserError(self.env._('Elige el mueble de solo corte y su destino.'))
        unit.destination = destination
        request._packing_sync()
        return True

    def action_packing_manual(self, values):
        """Sin despiece: ``values`` = {'group_id' o 'piece_type_id' y
        'destination', 'packs', 'pieces', 'remove'}."""
        request = self._packing_open()
        if request.piece_ids:
            raise UserError(self.env._('Este requerimiento tiene despiece: cuenta contra la orden.'))
        Group = request.env['construction.packing.group']
        if values.get('group_id'):
            group = request._packing_find('construction.packing.group', values['group_id'])
            if values.get('remove'):
                group.unlink()
                return True
        else:
            piece_type = request.env['construction.piece.type'].browse(
                int(values.get('piece_type_id') or 0)).exists()
            destination = values.get('destination') or 'assembly'
            if not piece_type or piece_type.company_id != request.company_id:
                raise UserError(self.env._('Elige un tipo de pieza de la lista.'))
            if request.packing_group_ids.filtered(lambda g: g.piece_type_id == piece_type
                                                  and g.destination == destination):
                raise UserError(self.env._('%s ya está en la lista.', piece_type.name))
            group = Group.create({
                'request_id': request.id, 'manual': True, 'piece_type_id': piece_type.id,
                'destination': destination, 'sequence': piece_type.sequence})
        packs = int(values.get('packs', group.manual_packs) or 0)
        pieces = int(values.get('pieces', group.manual_pieces) or 0)
        if min(packs, pieces) < 0 or max(packs, pieces) > 99999 or packs > 999:
            raise UserError(self.env._('Escribe números enteros.'))
        if packs and pieces and packs > pieces:
            raise UserError(self.env._('No hay piezas para %s bultos.', packs))
        group.write({'manual_packs': packs, 'manual_pieces': pieces})
        if packs and pieces:
            group._split_packs(packs)
        else:
            group.pack_ids.unlink()
        return True

    # ------------------------------------------------------------------
    # Cerrar y reabrir
    # ------------------------------------------------------------------
    def _packing_noun(self, count):
        if self._packing_by() == 'apartment':
            return self.env._('1 departamento') if count == 1 \
                else self.env._('%s departamentos', count)
        return self.env._('1 tipo') if count == 1 else self.env._('%s tipos', count)

    def _packing_why(self):
        """El primer impedimento para cerrar, en palabras; vacío si se puede."""
        groups = self.packing_group_ids
        manual = not self.piece_ids
        if not groups:
            return self.env._('Agrega los tipos de pieza')
        open_groups = [g for g in groups if not g._is_counted()]
        if open_groups:
            count = len(open_groups)
            text = self._packing_noun(count)
            if manual:
                return self.env._('Falta %s por completar', text) if count == 1 \
                    else self.env._('Faltan %s por completar', text)
            return self.env._('Falta %s por contar', text) if count == 1 \
                else self.env._('Faltan %s por contar', text)
        for group in groups:
            loose = group._counted_qty() - sum(group.pack_ids.mapped('qty'))
            if loose > 0:
                return self.env._('%(type)s: 1 pieza sin bulto', type=group._label()) \
                    if loose == 1 else self.env._(
                        '%(type)s: %(count)s piezas sin bulto', type=group._label(), count=loose)
            if loose < 0:
                return self.env._('%(type)s: los bultos suman %(count)s de más',
                                  type=group._label(), count=-loose)
        if any(not p.unit_id for p in self.pending_piece_ids if p.origin == 'packing'):
            return self.env._('Falta elegir el mueble que espera una pieza')
        return ''

    def action_packing_close(self):
        request = self._packing_open()
        why = request._packing_why()
        if why:
            raise UserError(self.env._('Todavía no se puede cerrar: %s.', why))
        request._packing_fill()
        packs = request.packing_group_ids.pack_ids
        for unit in request.unit_ids:
            unit.write({'state': 'received', 'destination': request._solo_destination(unit),
                        'package_count': len(request._unit_packs(unit))})
        request.write({'packing_closed_date': fields.Datetime.now(),
                       'packing_closed_user_id': self.env.user.id})
        missing = sum(request.pending_piece_ids.filtered(
            lambda p: p.origin == 'packing').mapped('qty'))
        pieces = sum(packs.mapped('qty'))
        request.activity_feedback(
            ['al_construction_planner_mrp_furniture.mail_activity_receive_cut_pieces'])
        self._log_event(self.env._('Packing cerrado'), self.env._(
            '%(pieces)s piezas en %(packs)s bultos, %(missing)s', pieces=pieces,
            packs=len(packs), missing=self.env._('sin faltantes') if not missing
            else self.env._('1 faltante') if missing == 1
            else self.env._('%s faltantes', missing)))
        return True

    def action_packing_reopen(self):
        """«Reabrir packing», mientras no se despache."""
        self._check_warehouse_role('cut')
        self._check_global()
        self.lock_for_update()
        request = self.sudo()
        packs = request.packing_group_ids.pack_ids
        if not request.packing_closed_date or packs.filtered(lambda p: p.state != 'packed'):
            raise UserError(self.env._('El packing ya se despachó: no se puede reabrir.'))
        packs.content_ids.unlink()
        request.unit_ids.filtered(lambda u: u.state == 'received').write(
            {'state': 'cut', 'package_count': 0})
        request.write({'packing_closed_date': False, 'packing_closed_user_id': False})
        self._log_event(self.env._('Packing reabierto'))
        return True

    # ------------------------------------------------------------------
    # Qué piezas de qué muebles van en cada bulto
    # ------------------------------------------------------------------
    def _packing_fill(self):
        """Contenido de cada bulto por medida, en el orden de la lista."""
        for group in self.packing_group_ids.filtered(lambda g: not g.manual):
            left = [[line, line.qty_counted] for line in group.line_ids if line.qty_counted]
            for pack in group.pack_ids:
                room, values = pack.qty, []
                while room and left:
                    line, qty = left[0]
                    take = min(room, qty)
                    values.append({'pack_id': pack.id, 'line_id': line.id, 'qty': take})
                    room -= take
                    left[0][1] -= take
                    if not left[0][1]:
                        left.pop(0)
                self.env['construction.packing.content'].create(values)
        self._packing_store(self._packing_assign())

    def _packing_amounts(self):
        """{(bulto, medida): piezas que lleva}."""
        amounts = defaultdict(int)
        for content in self.packing_group_ids.pack_ids.content_ids:
            amounts[content.pack_id, content.line_id] += content.qty
        return amounts

    def _packing_assign(self, amounts=None, taken=None, received=None):
        """{(bulto, medida, mueble): piezas}. Las piezas iguales van primero a
        los muebles que ya avanzaron y luego a los de fecha más próxima, con
        los bultos recibidos primero, después los que están en camino (M134-03,
        punto 4). ``received``: bultos que se dan por recibidos."""
        amounts = self._packing_amounts() if amounts is None else amounts
        taken = self._packing_taken() if taken is None else taken
        needs, dates = self._packing_needs(), self._unit_dates()
        received = received or self.env['construction.packing.pack']
        rank = {'received': 0, 'dispatched': 1, 'packed': 2}
        packs = self.packing_group_ids.pack_ids.sorted(lambda p: (
            0 if p in received else rank[p.state], p.trip, p.group_id.sequence, p.number, p.id))
        advanced = {'waiting': 2, 'cut': 2, 'received': 2, 'dispatched': 1}
        result = defaultdict(int)
        empty = self.env['construction.manufacturing.request.unit']
        for line, by_unit in needs.items():
            loose = by_unit.get(empty, 0)
            queue = []
            waiting = {unit for (own, unit) in taken if own == line}
            for unit in set(by_unit) - {empty} | waiting:
                rest = by_unit.get(unit, 0) - taken.get((line, unit), 0)
                if rest < 0:
                    # Espera una pieza que el archivo no le ponía: sale de las sueltas.
                    loose += rest
                    rest = 0
                queue.append([unit, rest])
            queue.sort(key=lambda row: (
                advanced.get(row[0].state, 0), dates.get(row[0], fields.Date.today()), row[0].id))
            queue.append([empty, max(loose, 0)])
            for pack in packs:
                room = amounts.get((pack, line), 0)
                for row in queue:
                    take = min(room, row[1])
                    if take > 0:
                        result[pack, line, row[0]] += take
                        row[1] -= take
                        room -= take
                if room > 0:
                    result[pack, line, empty] += room
        return result

    def _packing_store(self, assigned):
        self.packing_group_ids.pack_ids.content_ids.unlink()
        self.env['construction.packing.content'].create([{
            'pack_id': pack.id, 'line_id': line.id, 'unit_id': unit.id, 'qty': qty}
            for (pack, line, unit), qty in assigned.items()])

    def _packing_unit_packs(self, assigned=None):
        """{mueble: bultos que llevan algo suyo}. El que no trae piezas en el
        archivo, o el requerimiento sin despiece, depende de todos los bultos
        de su destino (y de su departamento, si se embala así)."""
        packs = self.packing_group_ids.pack_ids
        result = {unit: self.env['construction.packing.pack'] for unit in self.unit_ids}
        if assigned is None:
            for content in packs.content_ids:
                if content.unit_id:
                    result[content.unit_id] |= content.pack_id
        else:
            for pack, _line, unit in assigned:
                if unit:
                    result[unit] |= pack
        for unit, own in result.items():
            if own:
                continue
            apartment = unit.task_id.construction_apartment_task_id
            result[unit] = packs.filtered(
                lambda p, u=unit, a=apartment: p.group_id.destination == self._solo_destination(u)
                and (not p.group_id.apartment_task_id or p.group_id.apartment_task_id == a))
        return result

    def _unit_packs(self, unit):
        return self._packing_unit_packs()[unit]

    # ------------------------------------------------------------------
    # Despachar bultos
    # ------------------------------------------------------------------
    def action_dispatch_packs(self, pack_ids, transport=None):
        """Un viaje con esos bultos. El mueble sale cuando salieron todos los
        suyos: su paquete de piezas va en la transferencia de ese viaje."""
        self._check_warehouse_role('cut')
        self._check_global()
        self.lock_for_update()
        request = self.sudo()
        if not request.packing_closed_date:
            raise UserError(self.env._('Cierra el packing antes de despachar.'))
        packs = request.packing_group_ids.pack_ids.filtered(
            lambda p: p.id in (pack_ids or []) and p.state == 'packed')
        if not packs:
            raise UserError(self.env._('Marca al menos un bulto para despachar.'))
        trip = max(request.packing_group_ids.pack_ids.mapped('trip') or [0]) + 1
        packs.write({'state': 'dispatched', 'trip': trip})
        request._packing_store(request._packing_assign())
        units = self.env['construction.manufacturing.request.unit'].sudo()
        for unit, own in request._packing_unit_packs().items():
            if unit.state == 'received' and not own.filtered(lambda p: p.state == 'packed'):
                units |= unit
        detail = self.env._('Viaje %(trip)s: %(packs)s bultos, %(pieces)s piezas', trip=trip,
                            packs=len(packs), pieces=sum(packs.mapped('qty')))
        pickings = self.env['stock.picking'].sudo()
        if units:
            pickings = request._dispatch_units(units, transport, detail)
            for unit in units:
                unit.package_count = len(request._unit_packs(unit))
        else:
            self._log_event(self.env._('Piezas despachadas'), detail)
            self._schedule('receive_pieces', self._arrival_keepers())
        for destination, own in packs.grouped(lambda p: p.group_id.destination).items():
            moved = units.filtered(lambda u, d=destination: u.destination == d)
            own.out_picking_id = moved.out_picking_id[:1]
        packs.filtered(lambda p: p.group_id.destination == 'site').write(
            {'state': 'received', 'arrival': 'ok'})
        return pickings.ids

    # ------------------------------------------------------------------
    # Recibir bultos en el armado (M134-03)
    # ------------------------------------------------------------------
    def _trip_packs(self, trip):
        return self.sudo().packing_group_ids.pack_ids.filtered(
            lambda p: p.state == 'dispatched' and p.trip == trip
            and p.group_id.destination == 'assembly')

    def _arrival_rows(self, packs, lines):
        """Completa lo que escribe el almacén: {bulto: {state, arrived,
        missing: [{line_id, unit_id, qty}]}}. Donde falta decir la medida o el
        mueble que espera, propone; y dice qué otros se pueden elegir."""
        needs, dates = self._packing_needs(), self._unit_dates()
        taken = self._packing_taken()
        amounts = self._packing_amounts()
        result = {}
        for pack in packs:
            data = lines.get(pack) or {}
            state = data.get('state') or 'ok'
            if state not in ('ok', 'missing', 'damaged'):
                raise UserError(self.env._('Marca cómo llegó cada bulto.'))
            arrived = pack.qty if state == 'ok' else min(max(int(
                pack.qty if data.get('arrived') is None else data['arrived']), 0), pack.qty)
            lost = pack.qty - arrived
            own = {line.id: line for line in pack.content_ids.line_id}
            left = {line: amounts[pack, line] for line in own.values()}
            missing = []
            for row in data.get('missing') or []:
                line = own.get(row.get('line_id'))
                qty = min(int(row.get('qty') or 1), lost, left.get(line, 0)) if line else 0
                if qty < 1:
                    continue
                unit = self.unit_ids.filtered(lambda u, i=row.get('unit_id'): u.id == i)
                options = dict(self._packing_candidates(line, needs, taken, dates))
                if not unit or options.get(unit, 0) < qty:
                    unit = self.env['construction.manufacturing.request.unit']
                missing += self._arrival_missing(line, qty, unit, needs, taken, dates)
                left[line] -= qty
                lost -= qty
            for line in sorted(left, key=lambda l: -left[l]):
                qty = min(lost, left[line])
                if qty > 0:
                    missing += self._arrival_missing(line, qty, None, needs, taken, dates,
                                                     split=pack.qty - arrived <= ONE_BY_ONE)
                    lost -= qty
            result[pack] = {'state': state, 'arrived': arrived, 'missing': missing}
        return result

    def _arrival_missing(self, line, qty, unit, needs, taken, dates, split=False):
        rows = []
        pairs = [(unit, qty)] if unit else self._packing_propose(line, qty, needs, taken, dates)
        for owner, count in pairs:
            for part in ([1] * count if split else [count]):
                rows.append({'line': line, 'unit': owner, 'qty': part})
                taken[line, owner] += part
        return rows

    def _arrival_result(self, packs, rows):
        """Cómo queda cada mueble al confirmar: {mueble: listo | espera}, con
        el reparto nuevo de las piezas."""
        amounts, taken = self._packing_amounts(), self._packing_taken()
        waiting = {unit for unit in self.unit_ids if unit._open_pending()}
        for pack, data in rows.items():
            for row in data['missing']:
                amounts[pack, row['line']] -= row['qty']
                taken[row['line'], row['unit']] += row['qty']
                waiting.add(row['unit'])
        assigned = self._packing_assign(amounts, taken, packs)
        states = {}
        for unit, own in self._packing_unit_packs(assigned).items():
            if unit.state == 'dispatched' and not (own - packs).filtered(
                    lambda p: p.state != 'received'):
                states[unit] = 'waiting' if unit in waiting else 'ready'
        return states, assigned

    def _arrival_input(self, packs, lines):
        by_id = {pack.id: pack for pack in packs}
        return {by_id[row['pack_id']]: row for row in lines or [] if row.get('pack_id') in by_id}

    def get_arrival_preview(self, trip, lines):
        """Los «Muebles al confirmar» y el detalle de lo que falta, sin
        guardar nada."""
        self._check_screen()
        request = self.sudo()
        packs = self._trip_packs(trip)
        if not packs:
            return {'lines': {}, 'figures': [], 'got': 0, 'sent': 0}
        rows = request._arrival_rows(packs, self._arrival_input(packs, lines))
        states, _assigned = request._arrival_result(packs, rows)
        needs, dates = request._packing_needs(), request._unit_dates()
        ready = [u for u, state in states.items() if u.needs_assembly and state == 'ready']
        waiting = [u for u, state in states.items() if state == 'waiting']
        solo = [u for u, state in states.items() if not u.needs_assembly and state == 'ready']
        later = request.unit_ids.filtered(
            lambda u: u.state in ('received', 'dispatched') and u.destination == 'assembly'
            and u not in states)

        def names(units):
            return sorted(unit.name for unit in units)

        figures = [
            {'key': 'ready', 'count': len(ready), 'units': names(ready),
             'label': self.env._('listo para armar') if len(ready) == 1
             else self.env._('listos para armar')},
            {'key': 'waiting', 'count': len(waiting), 'units': names(waiting),
             'label': self.env._('espera una pieza') if len(waiting) == 1
             else self.env._('esperan una pieza')},
            {'key': 'solo', 'count': len(solo), 'units': names(solo),
             'label': self.env._('solo corte, al almacén')}]
        if later:
            figures.append({'key': 'later', 'count': len(later), 'units': names(later),
                            'label': self.env._('con bultos en otro viaje')})
        sent = sum(packs.mapped('qty'))
        return {
            'figures': figures, 'sent': sent, 'got': sum(r['arrived'] for r in rows.values()),
            'lines': {pack.id: {
                'state': data['state'], 'arrived': data['arrived'],
                'missing': [{
                    'line_id': row['line'].id, 'unit_id': row['unit'].id, 'qty': row['qty'],
                    'unit': row['unit'].name,
                    'text': request._piece_text(row['line'].piece_type_id, row['line']._size(),
                                                row['line'].material_code, row['qty']),
                    'options': [{'id': unit.id, 'name': unit.name}
                                for unit, _left in request._packing_candidates(
                                    row['line'], needs, {}, dates)]}
                    for row in data['missing']]} for pack, data in rows.items()}}

    def action_confirm_packs(self, trip, lines):
        """``lines``: [{'pack_id', 'state': ok|missing|damaged, 'arrived',
        'missing': [{'line_id', 'unit_id', 'qty'}], 'note', 'photo',
        'photo_name'}]."""
        self._check_warehouse_role('assembly')
        self._check_global()
        self.lock_for_update()
        request = self.sudo()
        packs = self._trip_packs(trip)
        if not packs:
            raise UserError(self.env._('No hay bultos por recibir en esta guía.'))
        data = self._arrival_input(packs, lines)
        rows = request._arrival_rows(packs, data)
        for pack, row in rows.items():
            own, name = data.get(pack) or {}, self.env._(
                '%(type)s, bulto %(number)s', type=pack.group_id._label(), number=pack.number)
            if row['state'] == 'missing' and row['arrived'] == pack.qty:
                raise UserError(self.env._('Escribe cuántas piezas llegaron de %s.', name))
            if row['state'] == 'damaged' and row['arrived'] == pack.qty:
                raise UserError(self.env._('Escribe cuántas piezas llegaron sanas de %s.', name))
            if row['state'] == 'damaged' and not (own.get('note') or own.get('photo')):
                raise UserError(self.env._('Agrega una foto o una nota del daño de %s.', name))
        states, assigned = request._arrival_result(packs, rows)
        guide = packs.out_picking_id[:1]
        pendings = self.env['construction.pending.piece'].sudo()
        for pack, row in rows.items():
            own, photo = data.get(pack) or {}, False
            if own.get('photo') and row['state'] == 'damaged':
                photo = self.env['ir.attachment'].sudo().create({
                    'name': own.get('photo_name') or self.env._('Daño de %s', pack.package_id.name),
                    'datas': own['photo'], 'res_model': self._name, 'res_id': self.id}).id
            pendings |= pendings.create([
                item['line']._pending_values(
                    item['unit'], item['qty'], origin='arrival', kind=row['state'],
                    pack_id=pack.id, out_picking_id=guide.id, note=own.get('note') or False,
                    attachment_id=photo) for item in row['missing']])
            pack.write({'state': 'received', 'arrival': row['state'],
                        'qty_received': row['arrived']})
            if not pack.content_ids and row['arrived'] < pack.qty:
                request._arrival_manual_difference(pack, row, own, guide, photo)
        request._packing_store(assigned)
        units = self.env['construction.manufacturing.request.unit'].sudo().union(*states)
        pairs = []
        for unit in units:
            pairs += request._unit_moves(unit, 'in') if unit.needs_assembly else [
                (move, move.product_uom._compute_quantity(
                    move.product_uom_qty, move.product_id.uom_id))
                for move in unit.in_move_id if move.state not in ('done', 'cancel')]
        request._validate_moves(pairs)
        for unit in units:
            waiting = unit._open_pending()
            unit.counted_count = unit.package_count
            if waiting:
                unit.write({
                    'state': 'damaged' if 'damaged' in waiting.mapped('kind') else 'incomplete',
                    'incident_note': ', '.join(p._text() for p in waiting)})
            else:
                unit._pieces_complete()
        request._arrival_done(trip, packs, units, pendings, guide)
        return True

    def _arrival_manual_difference(self, pack, row, own, guide, photo):
        """Sin despiece no se sabe la medida: la diferencia espera en el mueble
        de fecha más lejana de los que van en el bulto."""
        dates = self._unit_dates()
        units = [unit for unit, packs in self._packing_unit_packs().items() if pack in packs]
        if units:
            self.env['construction.pending.piece'].create({
                'request_id': self.id, 'unit_id': max(units, key=lambda u: (dates[u], u.id)).id,
                'origin': 'arrival', 'kind': row['state'], 'qty': pack.qty - row['arrived'],
                'pack_id': pack.id, 'out_picking_id': guide.id, 'attachment_id': photo,
                'note': own.get('note') or False,
                'description': self.env._(
                    '%(type)s, bulto %(number)s: llegaron %(got)s de %(sent)s',
                    type=pack.group_id._label(), number=pack.number, got=row['arrived'],
                    sent=pack.qty)})

    def _arrival_done(self, trip, packs, units, pendings, guide):
        """Historial, avisos y la diferencia del traslado con su guía."""
        if not self.packing_group_ids.pack_ids.filtered(lambda p: p.state == 'dispatched'):
            self.activity_feedback(
                ['al_construction_planner_mrp_furniture.mail_activity_receive_pieces'])
        sent, got = sum(packs.mapped('qty')), sum(packs.mapped('qty_received'))
        name = self._guide_name(guide) if guide else self.env._('viaje %s', trip)
        self._log_event(self.env._('Piezas en armado'), self.env._(
            '%(guide)s: %(got)s de %(sent)s piezas, %(units)s muebles', guide=name, got=got,
            sent=sent, units=len(units)), self.env._('almacén de armado'))
        if got == sent:
            return
        lost = self.pending_piece_ids.filtered(lambda p: p.pack_id in packs and not p.received)
        detail = '; '.join('%s → %s' % (p._text(), p.unit_id.name) for p in lost)
        note = self.env._('Guía %(guide)s: llegaron %(got)s de %(sent)s piezas. %(detail)s',
                          guide=name, got=got, sent=sent, detail=detail)
        self._add_event(self.env._('Diferencia de traslado'), note)
        if guide:
            guide.message_post(body=note)
        self._schedule('arrival_difference',
                       self._plant_managers('cut') | self._plant_managers('assembly'), note=note)

    # ------------------------------------------------------------------
    # Despiece y packing
    # ------------------------------------------------------------------
    def _breakdown_store_pieces(self, load, products):
        """Con el packing cerrado las piezas ya están en sus bultos: el
        despiece nuevo no las cambia."""
        if self.packing_closed_date:
            return None
        res = super()._breakdown_store_pieces(load, products)
        if self.packing_group_ids:
            self._packing_sync()
        return res

    def action_cancel_cut(self):
        res = super().action_cancel_cut()
        # sudo: el requerimiento ya comprobó quién cancela.
        self.sudo().packing_group_ids.unlink()
        self.sudo().packing_mode = False
        return res
