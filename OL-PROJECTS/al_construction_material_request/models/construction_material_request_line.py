# -*- coding: utf-8 -*-
from odoo import _, api, fields, models
from odoo.exceptions import UserError, ValidationError

LOGISTICS_GROUP = 'al_construction_material_request.group_construction_logistics'
#: Campos de la línea que definen lo pedido y su atención: fuera del borrador
#: solo los cambia Logística o el sistema. La vista ya lo impide; el control
#: está aquí porque el Solicitante tiene permiso de escritura sobre sus líneas
#: y una llamada directa cambiaría lo aprobado.
LOCKED_FIELDS = frozenset({
    'request_id', 'product_id', 'product_qty', 'product_uom_id', 'task_id',
    'location_dest_id', 'location_src_id', 'warehouse_src_id', 'supply_mode',
    'analytic_distribution', 'cancelled', 'closed_with_received',
    'qty_to_dispatch', 'qty_to_purchase', 'qty_available_at_approval', 'qty_rounding',
})

LINE_STATES = [
    ('pending', 'Pendiente'),
    ('partial', 'Parcial'),
    # Transferencia creada y aún sin validar por el almacén (H-21).
    ('dispatched', 'Por despachar'),
    ('purchasing', 'En compra'),
    ('done', 'Completo'),
    ('cancel', 'Cancelado'),
]


class ConstructionMaterialRequestLine(models.Model):
    _name = 'construction.material.request.line'
    _description = 'Línea de requerimiento de materiales de obra'
    _inherit = ['analytic.mixin']
    _order = 'request_id, sequence, id'
    _check_company_auto = True

    request_id = fields.Many2one(
        'construction.material.request', string='Requerimiento', required=True,
        ondelete='cascade', index=True,
        check_company=True)
    sequence = fields.Integer(string='Secuencia', default=10)
    company_id = fields.Many2one(related='request_id.company_id', store=True, index=True)
    state = fields.Selection(related='request_id.state', string='Estado del requerimiento')
    project_id = fields.Many2one(related='request_id.project_id', store=True, index=True)
    date_required = fields.Date(related='request_id.date_required', store=True)
    product_id = fields.Many2one(
        'product.product', string='Material', required=True, check_company=True,
        domain="[('type', '=', 'consu')]")
    allowed_uom_ids = fields.Many2many(
        'uom.uom', string='Unidades permitidas', compute='_compute_allowed_uom_ids')
    product_uom_id = fields.Many2one(
        'uom.uom', string='Unidad', required=True,
        compute='_compute_product_uom_id', store=True, readonly=False, precompute=True,
        domain="[('id', 'in', allowed_uom_ids)]")
    product_qty = fields.Float(
        string='Cantidad', required=True, default=1.0, digits='Product Unit')
    # Como purchase.order.line.product_uom_qty / stock.move.product_qty: la
    # cantidad en la UdM del producto, base de stock y valorización.
    product_uom_qty = fields.Float(
        string='Cantidad en unidad del producto', compute='_compute_product_uom_qty',
        store=True)
    task_id = fields.Many2one(
        'project.task', string='Tarea', check_company=True,
        compute='_compute_task_id', store=True, readonly=False, precompute=True,
        domain="[('project_id', '=', parent.project_id)]")
    # Destino por línea (v19): normalmente la ubicación de la obra; un puente
    # puede mandar algunas líneas a otro destino (preproducción de la planta)
    # y el despacho sale en una transferencia por destino.
    location_dest_id = fields.Many2one(
        'stock.location', string='Destino', check_company=True,
        compute='_compute_location_dest_id', store=True, readonly=False, precompute=True,
        domain="[('usage', '=', 'internal')]",
        help='Adónde se despacha la línea. Vacío: la ubicación de obra del requerimiento.')
    # Origen por línea (paquete 1.11, M111-20 C): el almacén que abastece el
    # destino según las rutas nativas (producto, categoría y almacén). Sin
    # regla, el almacén por defecto del requerimiento.
    location_src_id = fields.Many2one(
        'stock.location', string='Ubicación de origen', check_company=True,
        compute='_compute_location_src_id', store=True, readonly=False, precompute=True,
        domain="[('usage', '=', 'internal')]",
        help='De dónde sale la línea: la regla de la ruta que abastece su destino o, sin '
             'regla, el almacén por defecto del requerimiento.')
    # Verificación del 24-oct: la línea muestra el almacén, no la ubicación.
    # Elegir otro almacén lleva la línea a su ubicación de existencias.
    warehouse_src_id = fields.Many2one(
        'stock.warehouse', string='Pedir al almacén', check_company=True,
        compute='_compute_warehouse_src_id', inverse='_inverse_warehouse_src_id',
        help='Almacén de donde sale la línea (el de su ubicación de origen).')
    supply_mode = fields.Selection(
        [('central', 'Vía almacén central'), ('direct', 'Directo a obra')],
        string='Si hay que comprar', default='central', required=True,
        help='Vía almacén central: la compra llega al central y sale a la obra '
             'por una transferencia ya encadenada. Directo a obra: el proveedor '
             'entrega en la ubicación de la obra.')

    qty_available_now = fields.Float(
        string='Disponible en origen', compute='_compute_qty_available_now',
        digits='Product Unit',
        help='Cantidad libre (no reservada) hoy en el origen y sus sububicaciones.')
    qty_available_at_approval = fields.Float(
        string='Disponible al procesar', readonly=True, copy=False, digits='Product Unit')
    qty_to_dispatch = fields.Float(
        string='A despachar', readonly=True, copy=False, digits='Product Unit')
    qty_to_purchase = fields.Float(
        string='A comprar', readonly=True, copy=False, digits='Product Unit')
    qty_dispatched = fields.Float(
        string='Despachado', compute='_compute_qties', store=True, digits='Product Unit')
    qty_purchased = fields.Float(
        string='Comprado', compute='_compute_qties', store=True, digits='Product Unit')
    qty_received_on_site = fields.Float(
        string='Recibido en obra', compute='_compute_qties', store=True, digits='Product Unit')
    # Paquete 1.17, M117-11: lo que volvió de la obra y el cierre con lo recibido.
    qty_returned_from_site = fields.Float(
        string='Devuelto de la obra', compute='_compute_qties', store=True, digits='Product Unit')
    closed_with_received = fields.Boolean(string='Cerrada con lo recibido', readonly=True,
                                          copy=False)
    line_state = fields.Selection(
        LINE_STATES, string='Situación', compute='_compute_line_state', store=True)
    cancelled = fields.Boolean(string='Cancelada', readonly=True, copy=False)
    # Planchas enteras (paquete 1.11, M111-12): lo que se despacha y compra
    # de más por entregar planchas enteras de un tablero indivisible.
    qty_rounding = fields.Float(
        string='Redondeo a plancha entera', readonly=True, copy=False, digits='Product Unit')
    is_indivisible = fields.Boolean(
        related='product_id.construction_is_indivisible', string='Plancha indivisible')

    move_ids = fields.One2many(
        'stock.move', 'construction_request_line_id', string='Movimientos')
    purchase_request_line_ids = fields.One2many(
        'purchase.request.line', 'construction_request_line_id',
        string='Líneas de requerimiento de compra')

    _qty_positive = models.Constraint(
        'CHECK(product_qty > 0)', 'La cantidad pedida debe ser mayor que cero.')

    def _construction_split_whole(self, free):
        """Reparte un tablero indivisible en planchas enteras: se despachan
        solo planchas enteras libres y se compra el resto del entero. ``free``
        en la UdM del producto; devuelve lo despachado en esa unidad."""
        self.ensure_one()
        product = self.product_id
        uom = product.uom_id
        need = self.product_uom_qty
        whole = product._construction_whole_qty(need, self.company_id)
        dispatch = min(float(int(uom.round(free))), whole)
        purchase = whole - dispatch

        def to_line_uom(qty):
            return uom._compute_quantity(qty, self.product_uom_id, rounding_method='HALF-UP')

        self.write({
            'qty_available_at_approval': to_line_uom(free),
            'qty_to_dispatch': to_line_uom(dispatch),
            'qty_to_purchase': to_line_uom(purchase),
            'qty_rounding': to_line_uom(whole - need),
        })
        return dispatch

    def _construction_net_qty(self):
        """M117-11: lo que cuenta como pedido, en la unidad del producto: lo pedido
        menos lo devuelto de la obra; cerrada, lo recibido neto. Lo pendiente de
        despacho sigue contando para que la compra no vuelva a comprarlo."""
        self.ensure_one()
        to_product = lambda qty: self.product_uom_id._compute_quantity(
            qty, self.product_id.uom_id, rounding_method='HALF-UP')
        if self.closed_with_received:
            return max(to_product(self.qty_received_on_site), 0.0)
        return max(self.product_uom_qty - to_product(self.qty_returned_from_site), 0.0)

    def _construction_moves_done(self):
        """Gancho: terminó un movimiento de estas líneas."""

    def _construction_check_request_open(self, requests=None):
        """El pedido solo cambia en borrador. Después lo ajustan Logística
        (al procesar) y el sistema (sudo): ni el contexto ni la vista lo
        deciden."""
        if self.env.su or self.env.user.has_group(LOGISTICS_GROUP):
            return
        requests = self.request_id if requests is None else requests
        locked = requests.filtered(lambda r: r.state != 'draft')
        if locked:
            raise UserError(_(
                'Los materiales de %s ya no se cambian: el requerimiento salió de borrador. '
                'Vuelva a borrador para corregirlo o pídalo a Logística.',
                ', '.join(locked.mapped('name'))))

    @api.model_create_multi
    def create(self, vals_list):
        requests = self.env['construction.material.request'].browse(
            {vals['request_id'] for vals in vals_list if vals.get('request_id')})
        self._construction_check_request_open(requests)
        return super().create(vals_list)

    def write(self, vals):
        if LOCKED_FIELDS & set(vals):
            self._construction_check_request_open()
        return super().write(vals)

    @api.ondelete(at_uninstall=False)
    def _unlink_only_in_draft(self):
        self._construction_check_request_open()

    def _construction_close_with_received(self):
        """Da las líneas por terminadas con lo que hay en la obra."""
        self.check_access('write')
        self.move_ids.filtered(lambda m: m.state not in ('done', 'cancel'))._action_cancel()
        # sudo: la marca de cierre es del sistema; quien cierra ya pasó el
        # control de acceso a la línea y el de inventario al cancelar lo pendiente.
        self.sudo().write({'closed_with_received': True})
        self._construction_moves_done()
        self.request_id._check_done()

    def _get_report_level_label(self):
        """Nivel de la línea en los vales: el puente de compras da su ruta."""
        self.ensure_one()
        return self.task_id.name or ''

    def _get_report_analytic_label(self):
        """Cuentas analíticas de la línea para el vale («Estructuras ·
        02.01 Concreto simple»)."""
        self.ensure_one()
        ids = {int(i) for key in (self.analytic_distribution or {}) for i in key.split(',')}
        # Quien imprime (residente) puede no tener acceso a la contabilidad
        # analítica: solo se leen los nombres para mostrarlos.
        accounts_sudo = self.env['account.analytic.account'].sudo().browse(ids).exists()
        return ' · '.join(accounts_sudo.mapped('name'))

    @api.depends('product_id')
    def _compute_allowed_uom_ids(self):
        for line in self:
            line.allowed_uom_ids = line.product_id.uom_id | line.product_id.uom_ids

    @api.depends('product_id')
    def _compute_product_uom_id(self):
        for line in self:
            if not line.product_uom_id or line.product_uom_id not in line.allowed_uom_ids:
                line.product_uom_id = line.product_id.uom_id

    @api.depends('request_id.task_id')
    def _compute_task_id(self):
        for line in self:
            if not line.task_id:
                line.task_id = line.request_id.task_id

    @api.depends('request_id.location_dest_id')
    def _compute_location_dest_id(self):
        for line in self:
            line.location_dest_id = line._get_default_location_dest()

    def _get_default_location_dest(self):
        """Destino de la línea: la ubicación de obra del requerimiento."""
        self.ensure_one()
        return self.request_id.location_dest_id

    @api.depends('product_id', 'location_dest_id', 'request_id.location_src_id',
                 'request_id.location_dest_id')
    def _compute_location_src_id(self):
        for line in self:
            line.location_src_id = line._get_route_source() or line.request_id.location_src_id

    @api.depends('location_src_id', 'request_id.location_src_id')
    def _compute_warehouse_src_id(self):
        for line in self:
            line.warehouse_src_id = line._get_source_location().warehouse_id

    def _inverse_warehouse_src_id(self):
        for line in self:
            warehouse = line.warehouse_src_id
            if warehouse and line._get_source_location().warehouse_id != warehouse:
                line.location_src_id = warehouse.lot_stock_id

    def _get_route_source(self):
        """Origen que da la regla nativa que abastece el destino de la línea
        (stock.rule._get_rule, como un abastecimiento): solo una regla de
        «tomar de» con origen; una de compra o fabricación no cuenta."""
        self.ensure_one()
        destination = self.location_dest_id or self.request_id.location_dest_id
        if not (self.product_id and destination):
            return self.env['stock.location']
        # Quien pide puede no leer las rutas ni las reglas: solo se consulta
        # el origen que dan.
        rule_sudo = self.env['stock.rule'].sudo()._get_rule(
            self.product_id, destination, {'company_id': self.company_id or self.env.company})
        if rule_sudo.action in ('pull', 'pull_push') and rule_sudo.location_src_id \
                and rule_sudo.location_src_id.usage == 'internal':
            return rule_sudo.location_src_id.sudo(False)
        return self.env['stock.location']

    def _get_source_location(self):
        """Origen de la línea (el almacén por defecto si no tiene)."""
        self.ensure_one()
        return self.location_src_id or self.request_id.location_src_id

    def _get_site_location(self):
        """Ubicación que cuenta como «recibido» de la línea."""
        self.ensure_one()
        return self.location_dest_id or self.request_id.location_dest_id

    @api.depends('request_id.analytic_distribution')
    def _compute_analytic_distribution(self):
        for line in self:
            # Interno: todas las líneas van al área del requerimiento.
            if line.request_id.request_type == 'internal' or not line.analytic_distribution:
                line.analytic_distribution = line.request_id.analytic_distribution

    @api.depends('product_id', 'product_uom_id', 'product_qty')
    def _compute_product_uom_qty(self):
        # Patrón de purchase.order.line._compute_product_uom_qty: solo se
        # convierte con material y unidad (en el onchange pueden faltar).
        for line in self:
            if line.product_id and line.product_uom_id and line.product_id.uom_id != line.product_uom_id:
                line.product_uom_qty = line.product_uom_id._compute_quantity(
                    line.product_qty, line.product_id.uom_id, rounding_method='HALF-UP')
            else:
                line.product_uom_qty = line.product_qty

    @api.constrains('product_id', 'product_uom_id')
    def _check_uom(self):
        for line in self:
            if line.product_id and line.product_uom_id and not line.product_uom_id._has_common_reference(
                    line.product_id.uom_id):
                raise ValidationError(_(
                    'La unidad %(uom)s no es compatible con la del material %(product)s.',
                    uom=line.product_uom_id.name, product=line.product_id.display_name))

    @api.depends('product_id', 'product_uom_id', 'location_src_id', 'request_id.location_src_id')
    def _compute_qty_available_now(self):
        for line in self:
            location = line._get_source_location()
            if not (line.product_id and location):
                line.qty_available_now = 0.0
                continue
            # ``location`` en el contexto incluye las sububicaciones (child_of).
            # El residente no tiene acceso a inventario y free_qty lee
            # movimientos de stock: solo se consulta la cantidad libre.
            product_sudo = line.product_id.sudo()
            free = product_sudo.with_context(location=location.id).free_qty
            line.qty_available_now = line.product_id.uom_id._compute_quantity(
                free, line.product_uom_id or line.product_id.uom_id, rounding_method='HALF-UP')

    @api.depends('move_ids.state', 'move_ids.quantity', 'move_ids.location_id',
                 'move_ids.location_dest_id', 'move_ids.forecasted_location_id', 'supply_mode',
                 'purchase_request_line_ids.purchased_qty',
                 'purchase_request_line_ids.qty_done',
                 'location_dest_id', 'request_id.location_dest_id',
                 'location_src_id', 'request_id.location_src_id')
    def _compute_qties(self):
        for line in self:
            site = line._get_site_location()
            source = line._get_source_location()
            dispatched = received = returned = 0.0
            # Como purchase_stock (_prepare_qty_received): movimientos hechos
            # convertidos a la UdM de la línea con HALF-UP; lo que sale de la
            # obra (devolución al almacén) resta.
            for move in line.move_ids.filtered(lambda m: m.state == 'done'):
                if not site or not line.product_uom_id:
                    continue
                qty = move._construction_request_line_qty(line.product_uom_id)
                into_site = move.location_dest_id._child_of(site)
                out_of_site = move.location_id._child_of(site) and not into_site
                from_source = source and move.location_id._child_of(source)
                if into_site and not move.location_id._child_of(site):
                    # Despacho de un paso o recepción encadenada (M121-02).
                    received += qty
                    if from_source:
                        dispatched += qty
                elif from_source and move._construction_bound_for(site):
                    # Salida al tránsito (M121-01): despachado, aún no recibido.
                    dispatched += qty
                elif source and move.location_dest_id._child_of(source) \
                        and move.origin_returned_move_id._construction_bound_for(site):
                    # «Devolver» una salida al tránsito antes de recibirla.
                    dispatched -= qty
                elif out_of_site:
                    received -= qty
                    returned += qty
                    if source and move.location_dest_id._child_of(source):
                        dispatched -= qty
            if line.supply_mode == 'direct':
                # Entrega directa: lo recibido sale de las asignaciones OCA
                # (una línea de OC puede juntar varias líneas de compra).
                received += sum(line.purchase_request_line_ids.mapped('qty_done'))
            line.qty_dispatched = dispatched
            line.qty_received_on_site = received
            line.qty_returned_from_site = returned
            line.qty_purchased = sum(line.purchase_request_line_ids.mapped('purchased_qty'))

    @api.depends('cancelled', 'product_qty', 'qty_to_dispatch', 'qty_to_purchase',
                 'qty_received_on_site', 'move_ids.state', 'purchase_request_line_ids',
                 'closed_with_received')
    def _compute_line_state(self):
        for line in self:
            uom = line.product_uom_id
            if line.cancelled:
                line.line_state = 'cancel'
            elif not line.product_id or not uom or uom.is_zero(line.product_qty):
                # Línea a medio rellenar (onchange de una línea nueva): como en
                # stock.move, sin material no se compara nada.
                line.line_state = 'pending'
            elif line.closed_with_received:
                line.line_state = 'done'
            elif uom.compare(line.qty_received_on_site, line.product_qty) >= 0:
                line.line_state = 'done'
            elif uom.compare(line.qty_received_on_site, 0.0) > 0:
                line.line_state = 'partial'
            elif line.purchase_request_line_ids and uom.is_zero(line.qty_to_dispatch):
                line.line_state = 'purchasing'
            elif line.move_ids.filtered(lambda m: m.state != 'cancel'):
                line.line_state = 'dispatched'
            else:
                line.line_state = 'pending'
