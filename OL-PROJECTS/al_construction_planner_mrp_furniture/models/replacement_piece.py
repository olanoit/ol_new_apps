# -*- coding: utf-8 -*-
"""Reposición de piezas (paquete 1.36, M136-01): la obra pide las piezas de un
mueble ya despachado, elegidas de su despiece o escritas a mano. La planta las
aprueba con el material que va a cortar y las fabrica como el paquete de piezas
del mueble."""
import math
from collections import defaultdict

from odoo import Command, api, fields, models
from odoo.exceptions import UserError
from odoo.tools import format_list

from .request_global import ACTIVITY

EDGES = ('edge_l1_id', 'edge_l2_id', 'edge_a1_id', 'edge_a2_id')
SIZES = ('length_mm', 'width_mm', 'thickness_mm')


class ConstructionReplacementPiece(models.Model):
    _name = 'construction.replacement.piece'
    _description = 'Pieza de una reposición a planta'
    _order = 'request_id, id'

    request_id = fields.Many2one(
        'construction.replacement.request', string='Reposición', required=True,
        ondelete='cascade', index=True)
    company_id = fields.Many2one(related='request_id.company_id', store=True, index=True)
    piece_type_id = fields.Many2one('construction.piece.type', string='Tipo de pieza')
    name = fields.Char(string='Pieza', required=True, compute='_compute_name', store=True,
                       readonly=False, precompute=True)
    length_mm = fields.Float(string='Largo (mm)')
    width_mm = fields.Float(string='Ancho (mm)')
    thickness_mm = fields.Float(string='Espesor (mm)')
    size = fields.Char(string='Medida (mm)', compute='_compute_size')
    product_id = fields.Many2one('product.product', string='Material',
                                 domain="[('type', '=', 'consu')]")
    edge_l1_id = fields.Many2one('product.product', string='Canto largo 1')
    edge_l2_id = fields.Many2one('product.product', string='Canto largo 2')
    edge_a1_id = fields.Many2one('product.product', string='Canto ancho 1')
    edge_a2_id = fields.Many2one('product.product', string='Canto ancho 2')
    edges = fields.Char(string='Cantos L1·L2·A1·A2', compute='_compute_edges')
    qty = fields.Integer(string='Cantidad', default=1, required=True)
    from_breakdown = fields.Boolean(string='Del despiece', readonly=True)

    _positive = models.Constraint('CHECK(qty > 0)', 'Indique cuántas piezas se reponen.')

    @api.depends('piece_type_id')
    def _compute_name(self):
        for piece in self:
            piece.name = piece.piece_type_id.name or piece.name

    @api.depends(*SIZES)
    def _compute_size(self):
        for piece in self:
            piece.size = piece._size_text(*(piece[name] for name in SIZES))

    @api.model
    def _size_text(self, length, width, thickness):
        """«2100 × 300 · 18»."""
        size = ' × '.join('%g' % side for side in (length, width) if side)
        return ' · '.join(filter(None, [size, '%g' % thickness if thickness else '']))

    @api.depends(*EDGES)
    def _compute_edges(self):
        letter = self.env['construction.manufacturing.request']._edge_letter
        for piece in self:
            # sudo: la letra sale de la medida del canto.
            piece.edges = ' · '.join(letter(piece.sudo()[name]) for name in EDGES)

    # ------------------------------------------------------------------
    # Lo enviado no cambia
    # ------------------------------------------------------------------
    def _check_draft(self):
        if not self.env.su and any(p.request_id.state != 'draft' for p in self):
            raise UserError(self.env._(
                'La reposición ya se envió a la planta: sus piezas no se cambian.'))

    @api.model_create_multi
    def create(self, vals_list):
        pieces = super().create(vals_list)
        pieces._check_draft()
        return pieces

    def write(self, vals):
        self._check_draft()
        res = super().write(vals)
        self._check_draft()
        return res

    @api.ondelete(at_uninstall=False)
    def _unlink_only_draft(self):
        self._check_draft()

    def _text(self):
        self.ensure_one()
        return '%s %s%s' % (self.qty, self.name, ' (%s)' % self.size if self.size else '')


class ConstructionReplacementRequest(models.Model):
    _inherit = 'construction.replacement.request'

    mode = fields.Selection(
        selection_add=[('pieces', 'Piezas'), ('full',)], ondelete={'pieces': 'cascade'})
    piece_ids = fields.One2many(
        'construction.replacement.piece', 'request_id', string='Piezas')
    # Quien pide no lee Fabricación: el número del requerimiento lo da la
    # reposición.
    manufacturing_request_id = fields.Many2one(
        'construction.manufacturing.request', string='Requerimiento de fabricación',
        compute='_compute_manufacturing_request', compute_sudo=True)
    manufacturing_request_name = fields.Char(
        string='Requerimiento', compute='_compute_manufacturing_request', compute_sudo=True)
    has_breakdown = fields.Boolean(
        compute='_compute_manufacturing_request', compute_sudo=True)

    @api.model
    def _construction_task_requests(self, tasks):
        """{tarea: (requerimiento, mueble)}: el requerimiento más reciente sin
        cancelar, aunque todavía no se haya pedido su armado."""
        # En el formulario las tareas llegan como registros por guardar.
        tasks = tasks._origin
        spaces = tasks | tasks.construction_space_task_id
        # sudo: solo se busca el requerimiento del mueble.
        requests_sudo = self.env['construction.manufacturing.request'].sudo().search(
            [('space_task_ids', 'in', spaces.ids), ('state', '!=', 'cancel')], order='id desc')
        by_space = {}
        for request in requests_sudo:
            for space in request.space_task_ids:
                by_space.setdefault(space.id, (request, space))
        # Un departamento no es un mueble: no señala ninguno.
        found = {task: by_space.get(task.id) or by_space.get(task.construction_space_task_id.id)
                 for task in tasks}
        return {task: match for task, match in found.items() if match}

    @api.depends('task_id')
    def _compute_manufacturing_request(self):
        found = self._construction_task_requests(self.task_id)
        nothing = (self.env['construction.manufacturing.request'], self.env['project.task'])
        for request in self:
            manufacturing, space = found.get(request.task_id._origin, nothing)
            request.manufacturing_request_id = manufacturing
            request.manufacturing_request_name = manufacturing.name
            request.has_breakdown = bool(space) and space in manufacturing.piece_ids.task_id

    @api.depends('task_id')
    def _compute_mode(self):
        """Un mueble con requerimiento propone reponer sus piezas."""
        super()._compute_mode()
        for request in self:
            if not request.product_id and request.manufacturing_request_id:
                request.mode = 'pieces'

    # ------------------------------------------------------------------
    # Elegir del despiece
    # ------------------------------------------------------------------
    def _breakdown_rows(self, task):
        return self._breakdown_rows_by_task(task).get(task.id, [])

    def _breakdown_rows_by_task(self, tasks):
        """{mueble: filas}: las piezas iguales de cada mueble, juntas."""
        found = self._construction_task_requests(tasks)
        groups = {}
        spaces = {}
        for request, space in found.values():
            spaces[request] = spaces.get(request, space) | space
        for request, own in spaces.items():
            for piece in request.piece_ids.filtered(lambda p, own=own: p.task_id in own):
                key = (piece.piece_type, *(piece[name] for name in SIZES), piece.product_id,
                       *(piece[name] for name in EDGES))
                rows = groups.setdefault((request, piece.task_id), {})
                rows[key] = rows.get(key, piece.browse()) | piece
        Piece = self.env['construction.replacement.piece']
        letter = self.env['construction.manufacturing.request']._edge_letter
        return {task.id: [{
            'id': pieces[0].id,
            'name': pieces[0].piece_type or self.env._('Pieza'),
            'size': Piece._size_text(*(pieces[0][name] for name in SIZES)),
            'material': pieces[0].product_id.construction_plant_name
            or pieces[0].product_id.name or pieces[0].material_code or '',
            'edges': ' · '.join(letter(pieces[0][name]) for name in EDGES),
            'qty': int(sum(pieces.mapped('qty')))}
            for pieces in sorted(groups.get((request, space), {}).values(),
                                 key=lambda p: -p[0].area_m2)]
            for task, (request, space) in found.items()}

    def action_open_breakdown(self):
        self.ensure_one()
        if not self._breakdown_rows(self.task_id):
            raise UserError(self.env._('Ese nivel no tiene despiece: escriba la pieza.'))
        return {'type': 'ir.actions.client', 'tag': 'construction_replacement_pieces',
                'params': {'replacement_id': self.id}}

    def get_breakdown_rows(self):
        self.ensure_one()
        self.check_access('read')
        task_sudo = self.sudo().task_id
        return {'title': task_sudo.with_context(construction_short_route=True).display_name,
                'rows': self._breakdown_rows(self.task_id)}

    def _breakdown_piece_vals(self, picked):
        """``picked``: {pieza del despiece: cantidad}. Solo valen las piezas
        del mueble elegido y no más de las que tiene."""
        self.ensure_one()
        rows = {row['id']: row for row in self._breakdown_rows(self.task_id)}
        picked = {int(piece_id): qty for piece_id, qty in picked.items()}
        if picked.keys() - rows.keys():
            raise UserError(self.env._('Esa pieza no es de este mueble.'))
        vals_list = []
        # En el orden del despiece, como en el diálogo.
        for piece_id, row in rows.items():
            if piece_id not in picked:
                continue
            qty = picked[piece_id]
            if not 0 < int(qty) <= row['qty']:
                raise UserError(self.env._(
                    '%(piece)s: el mueble tiene %(qty)s.', piece=row['name'], qty=row['qty']))
            # sudo: quien pide elige del despiece sin leer Fabricación.
            piece_sudo = self.env['construction.breakdown.piece'].sudo().browse(row['id'])
            vals = {name: piece_sudo[name].id for name in ('product_id',) + EDGES}
            vals.update({name: piece_sudo[name] for name in SIZES})
            vals_list.append(dict(
                vals, name=row['name'], qty=int(qty), from_breakdown=True,
                piece_type_id=piece_sudo.piece_type_id.id))
        return vals_list

    def action_add_breakdown_pieces(self, picked):
        self.ensure_one()
        self.write({'piece_ids': [
            Command.create(vals) for vals in self._breakdown_piece_vals(picked)]})
        return True

    # ------------------------------------------------------------------
    # Enviar y aprobar
    # ------------------------------------------------------------------
    def _construction_check_submit(self):
        if self.mode != 'pieces':
            return super()._construction_check_submit()
        picking_type = self.company_id.sudo().construction_replacement_type_id
        if not picking_type:
            raise UserError(self.env._(
                'Elija el tipo de la reposición a planta en Ajustes › Fabricación.'))
        if not self.task_id:
            raise UserError(self.env._('Elija dónde están las piezas.'))
        if not self.piece_ids:
            raise UserError(self.env._('Agregue al menos una pieza.'))
        self._construction_piece_output()
        return picking_type

    def _construction_piece_output(self):
        """Lo que fabrica la orden: el paquete de piezas del mueble o, sin
        requerimiento, el producto «Piezas de reposición» de Ajustes."""
        self.ensure_one()
        request_sudo, space = self._construction_task_requests(self.task_id).get(
            self.task_id, (self.env['construction.manufacturing.request'], None))
        unit_sudo = request_sudo.unit_ids.filtered(lambda u: u.task_id == space)[:1]
        product_sudo = request_sudo._unit_base_product(unit_sudo) if unit_sudo else None
        product_sudo = product_sudo or self.company_id.sudo().construction_replacement_product_id
        if not product_sudo:
            raise UserError(self.env._(
                'El mueble no tiene un requerimiento con su armado pedido: elija el producto «Piezas '
                'de reposición» en Ajustes › Manufactura.'))
        return product_sudo

    def _construction_what_text(self):
        if self.mode != 'pieces':
            return super()._construction_what_text()
        return format_list(self.env, [piece._text() for piece in self.piece_ids])

    def _construction_needs_material(self):
        return self.mode == 'pieces' or super()._construction_needs_material()

    def _construction_order_output(self):
        if self.mode != 'pieces':
            return super()._construction_order_output()
        product = self._construction_piece_output()
        return product, 1.0, product.uom_id, self.env['mrp.bom']

    def _construction_create_order(self, date, note):
        order_sudo = super()._construction_create_order(date, note)
        if self.mode == 'pieces' and 'piece_costing' in order_sudo._fields:
            order_sudo.piece_costing = False
        return order_sudo

    def _construction_notify_material(self, order_sudo, note):
        """El almacenero de la planta recibe «Preparar material»."""
        super()._construction_notify_material(order_sudo, note)
        warehouse_sudo = self._construction_replacement_warehouse()
        keepers = warehouse_sudo.construction_keeper_id or self._construction_replacement_heads()
        for picking_sudo in order_sudo.picking_ids.filtered(
                lambda p: p.state not in ('done', 'cancel')):
            for keeper in keepers:
                picking_sudo.activity_schedule(
                    ACTIVITY % 'prepare_material', user_id=keeper.id, note=note or self.name)

    # ------------------------------------------------------------------
    # Material: el buscador del pedido complementario
    # ------------------------------------------------------------------
    def _construction_searcher(self):
        return self.env['construction.manufacturing.request'].new(
            {'company_id': self.company_id.id})

    def _construction_material_row(self, product, stock):
        searcher = self._construction_searcher()
        family = self.env['construction.material.family'].sudo()._by_product(product)[product]
        data = searcher._product_data(product, family)
        free = max(stock, 0.0)
        return {
            'product_id': product.id, 'name': data['name'], 'detail': data['detail'],
            'family': family.name or '', 'decimals': 2 if data['kind'] == 'board' else 0,
            'unit': searcher._unit_label(product, data['kind'], 2),
            'stock': self.env._(
                'Hay %(qty)s%(unit)s en %(plant)s', qty=searcher._qty_text(free),
                unit=' m' if data['kind'] == 'edge' else '',
                plant=self._construction_replacement_warehouse().name)}

    def search_replacement_material(self, term):
        self.ensure_one()
        self._construction_check_approver()
        found = self._construction_searcher()._search_material(
            'cut', term, self._construction_replacement_warehouse())
        products = self.env['product.product'].browse(
            [row['product_id'] for group in found['groups'] for row in group['rows']])
        stock = self._construction_plant_stock(products)
        return [self._construction_material_row(product, stock.get(product.id, 0.0))
                for product in products]

    def _construction_proposed_materials(self):
        """El tablero y los cantos de las piezas: una plancha y los metros
        redondeados hacia arriba. El encargado los corrige."""
        if self.mode != 'pieces':
            return super()._construction_proposed_materials()
        quantities = defaultdict(float)
        for piece in self.sudo().piece_ids:
            if piece.product_id:
                quantities[piece.product_id] = 1.0
        for piece in self.sudo().piece_ids:
            for name in EDGES:
                if piece[name]:
                    side = piece.length_mm if name.startswith('edge_l') else piece.width_mm
                    quantities[piece[name]] += side / 1000 * piece.qty
        products = self.env['product.product'].union(*quantities) if quantities \
            else self.env['product.product']
        stock = self._construction_plant_stock(products)
        return [dict(self._construction_material_row(product, stock.get(product.id, 0.0)),
                     qty=math.ceil(qty - 1e-6)) for product, qty in quantities.items()]
