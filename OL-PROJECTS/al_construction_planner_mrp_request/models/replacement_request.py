# -*- coding: utf-8 -*-
"""«Pedir reposición a planta» (paquete 1.11, M111-23) con la aprobación de la
planta (paquete 1.36, M136-01).

La obra pide lo que hay que volver a fabricar (falla de fabricación, daño,
pérdida) y la envía a la planta: queda «Por aprobar» y todavía no hay orden. El
encargado la rechaza con un motivo o la aprueba; al aprobar, el sistema crea la
orden confirmada en el tipo de reposición. Quien pide no entra a Fabricación:
la reposición muestra el estado de la orden y del despacho. Al terminar la
orden, la pieza sale a la obra con el «Despacho a obra» del almacén de la
planta. Cada paso avisa al jefe de proyecto y a los supervisores de la obra."""
from odoo import Command, api, fields, models
from odoo.exceptions import AccessError, UserError

STATES = [
    ('draft', 'Borrador'),
    ('to_approve', 'Por aprobar'),
    ('requested', 'Pedida a planta'),
    ('in_production', 'En fabricación'),
    ('produced', 'Fabricada, por despachar'),
    ('dispatched', 'Despachada a obra'),
    ('done', 'Recibida en obra'),
    ('rejected', 'Rechazada'),
    ('cancel', 'Cancelada'),
]
REVIEW_ACTIVITY = 'al_construction_planner_mrp_request.mail_activity_replacement_review'
#: Niveles en los que se identifica lo que se repone, del más amplio al más
#: preciso. El módulo nunca.
REPLACEMENT_LEVELS = [('apartment', 'Departamento'), ('space', 'Ambiente'), ('furniture', 'Mueble')]


class ResCompany(models.Model):
    _inherit = 'res.company'

    construction_replacement_type_id = fields.Many2one(
        'stock.picking.type', string='Tipo de la reposición a planta',
        domain="[('code', '=', 'mrp_operation'), ('company_id', '=', id)]",
        help='Operación de fabricación de la planta para las reposiciones que pide la obra '
             '(«Producción de piezas · reposición»). Vacío: no se piden reposiciones.')
    construction_replacement_product_id = fields.Many2one(
        'product.product', string='Producto de las piezas de reposición',
        domain="[('type', '=', 'consu'), ('company_id', 'in', (False, id))]",
        help='«Piezas de reposición»: lo que fabrica la orden cuando se reponen piezas de un '
             'mueble que no tiene requerimiento de fabricación.')


class ResConfigSettings(models.TransientModel):
    _inherit = 'res.config.settings'

    construction_replacement_type_id = fields.Many2one(
        related='company_id.construction_replacement_type_id', readonly=False)
    construction_replacement_product_id = fields.Many2one(
        related='company_id.construction_replacement_product_id', readonly=False)


class ProjectProject(models.Model):
    _inherit = 'project.project'

    construction_replacement_level = fields.Selection(
        REPLACEMENT_LEVELS, string='Nivel exigido en la reposición', default='furniture',
        help='Hasta qué nivel se identifica la pieza que se pide reponer. Por defecto, el '
             'mueble. Nunca el módulo.')
    construction_replacement_level_options = fields.Json(
        compute='_compute_construction_replacement_level_options')

    @api.depends('construction_level_template_id')
    def _compute_construction_replacement_level_options(self):
        for project in self:
            project.construction_replacement_level_options = \
                project._construction_replacement_terms()

    def _construction_replacement_terms(self):
        """[[nivel, nombre]] que tiene la plantilla de la obra, con sus
        nombres. El mueble se ofrece siempre: si el alcance no lo tiene, el
        ambiente ocupa su lugar."""
        self.ensure_one()
        # sudo: la plantilla de niveles es configuración.
        template_sudo = self.sudo().construction_level_template_id \
            or (self.company_id or self.env.company).sudo().construction_level_template_id
        labels = dict(self._fields['construction_replacement_level']._description_selection(
            self.env))
        if not template_sudo:
            return [[key, labels[key]] for key, _label in REPLACEMENT_LEVELS]
        terms = self.env['construction.level.labels.mixin']._construction_level_terms(
            template_sudo)
        return [[key, terms.get(key) or labels[key]] for key, _label in REPLACEMENT_LEVELS
                if key in terms or key == 'furniture']

    def _construction_replacement_levels(self):
        """Niveles que ofrece la reposición: el exigido o uno más preciso."""
        self.ensure_one()
        keys = [key for key, _label in REPLACEMENT_LEVELS]
        levels = keys[keys.index(self.construction_replacement_level or 'furniture'):]
        # sudo: solo se mira si el alcance de la obra tiene el nivel «Mueble».
        if 'space' not in levels and not self.env['project.task'].sudo().search_count([
                ('project_id', '=', self.id), ('construction_level', '=', 'furniture')], limit=1):
            levels.append('space')
        return levels


class ConstructionReplacementRequest(models.Model):
    _name = 'construction.replacement.request'
    _description = 'Reposición a planta'
    _inherit = ['mail.thread', 'mail.activity.mixin']
    _order = 'id desc'
    _check_company_auto = True

    name = fields.Char(string='Reposición', required=True, readonly=True, copy=False,
                       default=lambda self: self.env._('Nueva'))
    company_id = fields.Many2one('res.company', string='Compañía', required=True,
                                 readonly=True, default=lambda self: self.env.company)
    project_id = fields.Many2one(
        'project.project', string='Obra', required=True, tracking=True, check_company=True,
        domain="[('is_construction_site', '=', True)]")
    task_id = fields.Many2one(
        'project.task', string='Nivel', check_company=True,
        domain="[('project_id', '=', project_id), ('construction_level', 'in', task_levels)]",
        help='Dónde está lo que se repone, con el nivel que exige la obra. Nunca el módulo.')
    task_levels = fields.Json(compute='_compute_task_levels')
    level_label = fields.Char(string='Nombre del nivel', compute='_compute_task_levels')
    mode = fields.Selection(
        [('full', 'Mueble o módulo completo')], string='Qué se repone', required=True,
        compute='_compute_mode', store=True, readonly=False, precompute=True, tracking=True)
    request_id = fields.Many2one(
        'construction.material.request', string='Requerimiento de origen', check_company=True,
        readonly=True, copy=False)
    product_id = fields.Many2one(
        'product.product', string='Producto', tracking=True, check_company=True,
        domain="[('type', '=', 'consu')]")
    product_qty = fields.Float(string='Cantidad', digits='Product Unit', required=True,
                               default=1.0)
    product_uom_id = fields.Many2one(
        'uom.uom', string='Unidad', compute='_compute_product_uom_id', store=True,
        readonly=False, precompute=True)
    reason_id = fields.Many2one(
        'construction.production.reason', string='Motivo', required=True, tracking=True,
        check_company=True,
        domain="['|', ('company_id', '=', False), ('company_id', '=', company_id)]")
    reason_note = fields.Text(string='Qué pasó')
    photo_ids = fields.Many2many(
        'ir.attachment', 'construction_replacement_photo_rel', 'replacement_id', 'attachment_id',
        string='Fotos', copy=False)
    date_required = fields.Date(string='Fecha requerida', tracking=True)
    requested_by = fields.Many2one('res.users', string='Pedida por', required=True,
                                   readonly=True, default=lambda self: self.env.user)
    location_dest_id = fields.Many2one(
        'stock.location', string='Ubicación de obra', check_company=True,
        compute='_compute_location_dest_id', store=True, readonly=False, precompute=True,
        domain="[('usage', '=', 'internal')]")
    picking_type_id = fields.Many2one(
        'stock.picking.type', string='Planta', readonly=True, copy=False,
        check_company=True)
    # Quien pide no lee Fabricación: los datos de la orden y del despacho los
    # da la reposición.
    production_id = fields.Many2one('mrp.production', string='Orden de fabricación',
                                    readonly=True, copy=False, index='btree_not_null')
    production_name = fields.Char(related='production_id.name', string='Orden',
                                  compute_sudo=True)
    production_date = fields.Datetime(
        string='Fecha prevista', compute='_compute_production_info', compute_sudo=True)
    picking_id = fields.Many2one('stock.picking', string='Despacho a obra', readonly=True,
                                 copy=False, index='btree_not_null')
    picking_name = fields.Char(related='picking_id.name', string='Despacho',
                               compute_sudo=True)
    submitted = fields.Boolean(string='Enviada', readonly=True, copy=False)
    rejected = fields.Boolean(string='Rechazada por la planta', readonly=True, copy=False)
    reject_reason = fields.Text(string='Motivo del rechazo', readonly=True, copy=False)
    approved_by_id = fields.Many2one('res.users', string='Aprobada por', readonly=True, copy=False)
    can_approve = fields.Boolean(compute='_compute_approval')
    approval_text = fields.Char(compute='_compute_approval')
    plant_text = fields.Char(string='Planta', compute='_compute_plant_text')
    cancelled = fields.Boolean(readonly=True, copy=False)
    state = fields.Selection(STATES, string='Estado', compute='_compute_state', store=True,
                             tracking=True, compute_sudo=True)

    @api.depends('product_id')
    def _compute_product_uom_id(self):
        for request in self:
            request.product_uom_id = request.product_id.uom_id

    @api.depends('project_id')
    def _compute_location_dest_id(self):
        for request in self:
            request.location_dest_id = request.project_id.construction_location_id

    @api.depends('production_id.date_finished', 'production_id.construction_date_confirmed')
    def _compute_production_info(self):
        for request in self:
            production = request.production_id
            confirmed = production.construction_date_confirmed
            request.production_date = fields.Datetime.to_datetime(confirmed) if confirmed \
                else production.date_finished

    @api.depends('project_id', 'project_id.construction_replacement_level')
    def _compute_task_levels(self):
        for request in self:
            project = request.project_id
            request.task_levels = project._construction_replacement_levels() if project else []
            terms = dict(project._construction_replacement_terms()) if project else {}
            request.level_label = terms.get(project.construction_replacement_level) \
                or self.env._('Nivel')

    @api.depends('product_id')
    def _compute_mode(self):
        for request in self:
            request.mode = request.mode or 'full'

    @api.depends('company_id', 'picking_type_id', 'product_id', 'mode')
    def _compute_plant_text(self):
        for request in self:
            # sudo: quien pide no lee los datos de la planta.
            type_sudo = request.sudo().picking_type_id
            if type_sudo:
                request.plant_text = type_sudo.warehouse_id.name or type_sudo.display_name
                continue
            type_sudo = request.company_id.sudo().construction_replacement_type_id
            request.plant_text = self.env._(
                '%s · la de «Reposición a planta»', type_sudo.warehouse_id.name) \
                if type_sudo else False

    @api.depends('state', 'picking_type_id')
    @api.depends_context('uid')
    def _compute_approval(self):
        for request in self:
            waiting = request.state == 'to_approve'
            request.can_approve = waiting and request._construction_can_approve()
            if not waiting:
                request.approval_text = False
                continue
            text = self.env._('La aprueba %s.', request._construction_approver_label())
            manager = request.project_id.sudo().user_id
            supervisors = request.project_id.sudo().construction_supervisor_ids
            if manager and supervisors:
                text += ' ' + self.env._(
                    'Se avisó al jefe de proyecto y a los supervisores de la obra.')
            elif manager:
                text += ' ' + self.env._('Se avisó al jefe de proyecto de la obra.')
            elif supervisors:
                text += ' ' + self.env._('Se avisó a los supervisores de la obra.')
            request.approval_text = text

    @api.depends('cancelled', 'submitted', 'rejected', 'production_id.state', 'picking_id.state',
                 'picking_id.move_ids.location_dest_id')
    def _compute_state(self):
        for request in self:
            production, picking = request.production_id, request.picking_id
            if request.cancelled or production.state == 'cancel':
                state = 'cancel'
            elif request.rejected:
                state = 'rejected'
            elif not production:
                state = 'to_approve' if request.submitted else 'draft'
            elif production.state in ('draft', 'confirmed'):
                state = 'requested'
            elif production.state != 'done':
                state = 'in_production'
            elif not picking or picking.state == 'cancel':
                state = 'produced'
            elif picking.state == 'done':
                state = 'done'
            else:
                # Fabricada y en camino: la obra todavía no la recibe.
                state = 'dispatched'
            request.state = state

    # ------------------------------------------------------------------
    #: Enlaces que pone el sistema al pedir, fabricar y cancelar. Solo son de
    #: lectura en la vista, y de ellos salen el estado, el nombre de la orden
    #: que se muestra sin permisos y la orden que «Cancelar» anula con sudo:
    #: escritos a mano, un solicitante apuntaría a una orden de fabricación
    #: ajena y la cancelaría.
    _SYSTEM_FIELDS = frozenset({
        'production_id', 'picking_id', 'cancelled', 'state', 'submitted', 'rejected',
        'reject_reason', 'approved_by_id', 'picking_type_id'})
    #: Lo que se pide. Desde que se envía ya no cambia: es lo que la planta
    #: aprueba.
    _DRAFT_FIELDS = frozenset({
        'project_id', 'task_id', 'mode', 'product_id', 'product_qty', 'product_uom_id',
        'reason_id', 'reason_note', 'company_id', 'requested_by', 'location_dest_id'})

    def _construction_check_system_fields(self, fields_written):
        if not self.env.su and self._SYSTEM_FIELDS & set(fields_written):
            raise UserError(self.env._(
                'La orden, el despacho y el estado de la reposición los pone el sistema.'))

    def write(self, vals):
        self._construction_check_system_fields(vals)
        if not self.env.su and self._DRAFT_FIELDS & set(vals):
            for request in self.filtered(lambda r: r.state != 'draft'):
                raise UserError(self.env._(
                    '%s ya se envió a la planta: lo pedido no se cambia.', request.name))
        res = super().write(vals)
        if 'task_id' in vals or 'project_id' in vals:
            self._construction_check_level()
        if 'photo_ids' in vals:
            self._construction_attach_photos()
        return res

    def _construction_attach_photos(self):
        """Las fotos son de la reposición: las ve quien la aprueba."""
        for request in self:
            own = request.photo_ids.filtered(lambda a: not a.res_id)
            own.write({'res_model': self._name, 'res_id': request.id})

    def _construction_check_level(self):
        for request in self.filtered('task_id'):
            task_sudo = request.task_id.sudo()
            if task_sudo.project_id != request.project_id:
                raise UserError(self.env._('Ese nivel no es de la obra.'))
            if task_sudo.construction_level not in request.project_id.sudo() \
                    ._construction_replacement_levels():
                raise UserError(self.env._(
                    'La reposición de esta obra se pide por %s.', request.level_label.lower()))

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            self._construction_check_system_fields(vals)
            if vals.get('name', self.env._('Nueva')) == self.env._('Nueva'):
                # La secuencia es configuración: la usa quien pide.
                vals['name'] = self.env['ir.sequence'].sudo().next_by_code(
                    'construction.replacement.request') or self.env._('Nueva')
        requests = super().create(vals_list)
        requests._construction_check_level()
        requests._construction_attach_photos()
        return requests

    # ------------------------------------------------------------------
    # Quién aprueba y a quién se avisa
    # ------------------------------------------------------------------
    def _construction_replacement_warehouse(self):
        """Almacén de la planta que hace la reposición."""
        self.ensure_one()
        # sudo: quien pide no lee los datos de la planta.
        return self.sudo().picking_type_id.warehouse_id

    def _construction_replacement_heads(self):
        """Quien revisa y aprueba la reposición."""
        self.ensure_one()
        return self.company_id._construction_production_heads()

    def _construction_approver_label(self):
        return self.env._('el jefe de producción')

    def _construction_can_approve(self):
        """El encargado o su respaldo: el jefe de producción de la compañía y
        los administradores de Fabricación."""
        self.ensure_one()
        user = self.env.user
        return user in self._construction_replacement_heads() \
            or user == self.company_id.sudo().construction_production_head_id \
            or user.has_group('mrp.group_mrp_manager')

    def _construction_check_approver(self):
        for request in self:
            if not request._construction_can_approve():
                raise AccessError(self.env._(
                    'La reposición %(name)s la resuelve %(who)s.', name=request.name,
                    who=request._construction_approver_label()))

    def _construction_notify_site(self, body, users=None):
        """Mensaje con aviso al jefe de proyecto y a los supervisores de la
        obra. Sin ellos, queda en el historial."""
        self.ensure_one()
        # sudo: solo se lee a quién avisar.
        project_sudo = self.project_id.sudo()
        recipients = project_sudo.user_id | project_sudo.construction_supervisor_ids
        if users:
            recipients |= users.sudo()
        recipients = recipients.filtered(lambda u: u.active and u != self.env.user)
        # sudo: quien pide desde la obra no escribe en el historial de otros.
        self.sudo().message_post(
            body=body, author_id=self.env.user.partner_id.id, message_type='comment',
            subtype_xmlid='mail.mt_note', partner_ids=recipients.partner_id.ids)

    # ------------------------------------------------------------------
    # Enviar a la planta
    # ------------------------------------------------------------------
    def _construction_check_submit(self):
        """Lo que se pide está completo. Devuelve la operación de la planta."""
        self.ensure_one()
        picking_type = self.company_id.sudo().construction_replacement_type_id
        if not picking_type:
            raise UserError(self.env._(
                'Elija el tipo de la reposición a planta en Ajustes › Fabricación.'))
        if not self.product_id:
            raise UserError(self.env._('Elija el producto que se repone.'))
        if self.product_uom_id.compare(self.product_qty, 0.0) <= 0:
            raise UserError(self.env._('Indique la cantidad de la pieza.'))
        return self._construction_replacement_bom(picking_type)[1]

    def action_submit(self):
        """«Enviar a la planta»: queda por aprobar, sin orden, y avisa a quien
        la aprueba y a la obra."""
        self.check_access('write')
        for request in self:
            if request.state != 'draft':
                raise UserError(self.env._('%s ya se pidió a la planta.', request.name))
            picking_type = request._construction_check_submit()
            # sudo: la planta y la marca de enviada las pone el sistema.
            request_sudo = request.sudo()
            request_sudo.write({'submitted': True, 'picking_type_id': picking_type.id})
            for head in request._construction_replacement_heads():
                request_sudo.activity_schedule(
                    REVIEW_ACTIVITY, user_id=head.id, note=request._construction_summary(),
                    date_deadline=fields.Date.context_today(request))
            request._construction_notify_site(self.env._(
                'Enviada a la planta %(plant)s: %(what)s. La aprueba %(who)s.',
                plant=request_sudo.picking_type_id.warehouse_id.name
                or request_sudo.picking_type_id.display_name,
                what=request._construction_summary(), who=request._construction_approver_label()))
        return True

    def _construction_summary(self):
        """Lo pedido en una línea, para los avisos."""
        self.ensure_one()
        request_sudo = self.sudo()
        return ' · '.join(filter(None, [
            request_sudo.project_id.display_name, request_sudo.task_id.name,
            request_sudo._construction_what_text(), request_sudo.reason_id.name]))

    def _construction_what_text(self):
        self.ensure_one()
        return self.env._('%(qty)g %(product)s', qty=self.product_qty,
                          product=self.product_id.display_name or '')

    # ------------------------------------------------------------------
    # Aprobar y pedir material
    # ------------------------------------------------------------------
    def _construction_needs_material(self):
        """La planta registra el material: lo que se repone no tiene una lista
        con componentes."""
        self.ensure_one()
        bom_sudo = self._construction_replacement_bom(
            self.company_id.sudo().construction_replacement_type_id)[0]
        return not bom_sudo.bom_line_ids

    def action_open_approval(self):
        """Abre el diálogo «Aprobar y pedir material»."""
        self.ensure_one()
        self._construction_check_approver()
        return {'type': 'ir.actions.client', 'tag': 'construction_replacement_approve',
                'params': {'replacement_id': self.id}}

    def action_open_reject(self):
        self.ensure_one()
        self._construction_check_approver()
        return {'type': 'ir.actions.client', 'tag': 'construction_replacement_reject',
                'params': {'replacement_id': self.id, 'name': self.name}}

    def get_approval_data(self):
        """Lo que muestra el diálogo de aprobación."""
        self.ensure_one()
        self._construction_check_approver()
        warehouse_sudo = self._construction_replacement_warehouse()
        today = fields.Date.context_today(self)
        return {
            'name': self.name, 'plant': warehouse_sudo.name or '',
            'needs_material': self._construction_needs_material(),
            'date': fields.Date.to_string(max(self.date_required or today, today)),
            'materials': self._construction_proposed_materials()}

    def _construction_proposed_materials(self):
        """Filas de material con que abre el diálogo."""
        return []

    def _construction_material_row(self, product, stock):
        return {
            'product_id': product.id, 'name': product.name, 'detail': product.default_code or '',
            'family': '', 'unit': product.uom_id.name, 'decimals': 2, 'stock': self.env._(
                'Hay %(qty)g en %(plant)s', qty=round(max(stock, 0.0), 2),
                plant=self._construction_replacement_warehouse().name)}

    def _construction_plant_stock(self, products):
        """{producto: libre} en la planta de la reposición."""
        # sudo: el almacén de la planta puede no ser el del usuario.
        location_sudo = self._construction_replacement_warehouse().lot_stock_id
        if not location_sudo:
            return {}
        return {product.id: quantity - reserved for product, quantity, reserved in
                self.env['stock.quant'].sudo()._read_group(
                    [('product_id', 'in', products.ids),
                     ('location_id', 'child_of', location_sudo.ids)],
                    ['product_id'], ['quantity:sum', 'reserved_quantity:sum'])}

    def search_replacement_material(self, term):
        """Los materiales que coinciden, con lo que hay en la planta."""
        self.ensure_one()
        self._construction_check_approver()
        term = (term or '').strip()
        if len(term) < 3:
            return []
        products = self.env['product.product'].with_company(self.company_id).search(
            [('type', '=', 'consu')] + [
                leaf for word in term.split()
                for leaf in ('|', ('name', 'ilike', word), ('default_code', 'ilike', word))],
            limit=30)
        stock = self._construction_plant_stock(products)
        return [self._construction_material_row(product, stock.get(product.id, 0.0))
                for product in products]

    def action_approve(self, materials=None, date=None, note=None):
        """Aprueba y crea la orden confirmada en la planta. ``materials``:
        [{'product_id', 'qty'}], cuando lo repuesto no tiene una lista con
        componentes."""
        self.ensure_one()
        self._construction_check_approver()
        self.lock_for_update()
        self.invalidate_recordset(['state'])
        if self.state != 'to_approve':
            raise UserError(self.env._('%s ya se resolvió.', self.name))
        quantities = {}
        if self._construction_needs_material():
            for row in materials or []:
                product = self.env['product.product'].browse(
                    row.get('product_id') or []).exists()
                if product and float(row.get('qty') or 0) > 0:
                    quantities[product] = quantities.get(product, 0.0) + float(row['qty'])
            if not quantities:
                raise UserError(self.env._('Agrega el material.'))
        # sudo: la orden la crea el sistema con el control ya hecho.
        order_sudo = self._construction_create_order(
            fields.Date.to_date(date) or self.date_required, (note or '').strip())
        order_sudo.flush_recordset()
        self.env['stock.move'].sudo().create([
            order_sudo._get_move_raw_values(product, qty, product.uom_id)
            for product, qty in quantities.items()])
        # sudo: el enlace con la orden lo pone el sistema.
        self.sudo().write({
            'production_id': order_sudo.id, 'approved_by_id': self.env.user.id,
            'product_id': order_sudo.product_id.id, 'product_qty': order_sudo.product_qty,
            'product_uom_id': order_sudo.product_uom_id.id})
        order_sudo.action_confirm()
        self._construction_notify_material(order_sudo, (note or '').strip())
        self.sudo().activity_feedback([REVIEW_ACTIVITY])
        self._construction_notify_site(self.env._(
            'Aprobada por %(user)s: la planta %(plant)s la fabrica con %(order)s.',
            user=self.env.user.name, plant=self._construction_replacement_warehouse().name,
            order=order_sudo.name), self.requested_by)
        return True

    def _construction_order_output(self):
        """(producto, cantidad, unidad, lista) que fabrica la orden."""
        bom_sudo = self._construction_replacement_bom(
            self.company_id.sudo().construction_replacement_type_id)[0]
        return self.product_id, self.product_qty, self.product_uom_id, bom_sudo

    def _construction_create_order(self, date, note):
        """La orden en borrador, con su motivo y su obra."""
        self.ensure_one()
        company = self.company_id
        product, qty, uom, bom_sudo = self._construction_order_output()
        heads = self._construction_replacement_heads()
        vals = {
            'product_id': product.id, 'product_qty': qty, 'product_uom_id': uom.id,
            'bom_id': bom_sudo.id, 'picking_type_id': self.sudo().picking_type_id.id,
            'company_id': company.id,
            'origin': ' · '.join(filter(None, [
                self.name, self.project_id.display_name, self.task_id.sudo().name])),
            'construction_reason_id': self.reason_id.id,
            'construction_reason_note': '\n'.join(filter(None, [self.reason_note, note])) or False,
            'project_id': self.project_id.id,
            'user_id': (self.env.user if self.env.user in heads else heads[:1]).id,
        }
        if date:
            vals['date_deadline'] = fields.Datetime.to_datetime(date)
        # sudo: la orden la crea el sistema en la planta de la reposición.
        return self.env['mrp.production'].sudo().with_company(company).create(vals)

    def _construction_notify_material(self, order_sudo, note):
        """La nota llega a las entregas del material."""
        if note:
            for picking_sudo in order_sudo.picking_ids:
                picking_sudo.message_post(body=note)

    def action_reject(self, reason):
        """La planta no la hace: pide el motivo y avisa a quien pidió."""
        self.ensure_one()
        self._construction_check_approver()
        if self.state != 'to_approve':
            raise UserError(self.env._('%s ya se resolvió.', self.name))
        reason = (reason or '').strip()
        if not reason:
            raise UserError(self.env._('Escribe el motivo del rechazo.'))
        # sudo: el estado y el motivo los pone el sistema.
        self.sudo().write({'rejected': True, 'reject_reason': reason})
        self.sudo().activity_unlink([REVIEW_ACTIVITY])
        self._construction_notify_site(self.env._(
            'Rechazada por %(user)s: %(reason)s', user=self.env.user.name, reason=reason),
            self.requested_by)
        return True

    def _construction_replacement_bom(self, picking_type):
        """(lista, tipo de operación) de la orden de reposición (paquete 1.12,
        M112-03). La lista del tipo configurado o sin tipo; si no la hay, la
        del producto en otra planta (el plan deja la del módulo en la planta
        de la última etapa), con el tipo de ese almacén que pide motivo. Nunca
        una orden sin lista."""
        self.ensure_one()
        product, company = self.product_id, self.company_id
        # La lista y los tipos de la planta los lee el sistema por quien pide.
        Bom = self.env['mrp.bom'].sudo()
        bom_sudo = Bom._bom_find(
            product, picking_type=picking_type, company_id=company.id)[product]
        if bom_sudo:
            return bom_sudo, picking_type
        bom_sudo = Bom._bom_find(product, company_id=company.id, bom_type='normal')[product]
        if not bom_sudo:
            raise UserError(self.env._(
                '%s no tiene lista de materiales: la planta no puede fabricarla. Pida a '
                'Producción que cree su lista.', product.display_name))
        warehouse = bom_sudo.picking_type_id.warehouse_id
        # Paquete 1.14, M114-05: si la lista es del almacén del tipo de Ajustes,
        # se usa ese tipo aunque el almacén tenga otros que piden motivo.
        if warehouse and picking_type.warehouse_id == warehouse:
            return bom_sudo, picking_type
        other_type_sudo = warehouse and self.env['stock.picking.type'].sudo().search([
            ('warehouse_id', '=', warehouse.id), ('code', '=', 'mrp_operation'),
            ('construction_reason_required', '=', True), ('company_id', '=', company.id),
        ], order='sequence, id', limit=1)
        if not other_type_sudo:
            raise UserError(self.env._(
                'La lista de %(product)s es de %(warehouse)s y ese almacén no tiene una operación '
                'de fabricación que pida motivo (posventa o reposición): configúrela en '
                'Inventario › Configuración › Tipos de operación.',
                product=product.display_name,
                warehouse=warehouse.name or bom_sudo.picking_type_id.display_name))
        return bom_sudo, other_type_sudo

    def action_cancel(self):
        for request in self:
            # Las de antes del paquete 1.36 tienen su orden en borrador.
            order_sudo = request.production_id.sudo()
            if request.state not in ('draft', 'to_approve') and order_sudo.state != 'draft':
                raise UserError(self.env._(
                    '%s ya la aprobó la planta: la cancela la planta.', request.name))
        self.check_access('write')
        # La orden en borrador la cancela el sistema por quien pide.
        self.production_id.sudo().action_cancel()
        self.sudo().activity_unlink([REVIEW_ACTIVITY])
        # sudo: la marca de cancelada la pone el sistema; quien cancela ya
        # pasó el control de acceso y el de estado.
        self.sudo().write({'cancelled': True})
        return True

    def _construction_dispatch_to_site(self):
        """Despacho a obra de la pieza fabricada, desde lo terminado de la
        orden, con el tipo «Despacho a obra» del almacén de la planta."""
        for request in self.filtered(lambda r: not r.picking_id and r.location_dest_id):
            # Lo crea el sistema al terminar la orden en la planta.
            production_sudo = request.production_id.sudo()
            source = production_sudo.location_dest_id
            warehouse = source.warehouse_id or production_sudo.picking_type_id.warehouse_id
            picking_type = warehouse.construction_dispatch_type_id \
                or request.company_id.construction_dispatch_type_id
            if not picking_type:
                continue
            picking_sudo = self.env['stock.picking'].sudo().create({
                'picking_type_id': picking_type.id,
                'location_id': source.id,
                'location_dest_id': request.location_dest_id.id,
                'origin': '%s · %s' % (request.name, production_sudo.name),
                'project_id': request.project_id.id,
                'company_id': request.company_id.id,
                'move_ids': [Command.create({
                    'product_id': request.product_id.id,
                    'product_uom': request.product_uom_id.id,
                    'product_uom_qty': request.product_qty,
                    'location_id': source.id,
                    'location_dest_id': request.location_dest_id.id,
                    'company_id': request.company_id.id,
                })],
            })
            picking_sudo.action_confirm()
            picking_sudo.action_assign()
            request.picking_id = picking_sudo.id
            request._construction_notify_site(self.env._(
                'Fabricada: sale a la obra con %s.', picking_sudo.name))

    def action_view_picking(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'res_model': 'stock.picking',
            'view_mode': 'form',
            'res_id': self.picking_id.id,
        }


class MrpProduction(models.Model):
    _inherit = 'mrp.production'

    construction_replacement_ids = fields.One2many(
        'construction.replacement.request', 'production_id', string='Reposición a planta')

    def button_mark_done(self):
        res = super().button_mark_done()
        done = self.filtered(lambda p: p.state == 'done')
        # La reposición es de la obra: su despacho lo crea el sistema.
        done.sudo().construction_replacement_ids._construction_dispatch_to_site()
        return res


class StockPicking(models.Model):
    _inherit = 'stock.picking'

    def _action_done(self):
        res = super()._action_done()
        # Solo las salidas de una obra pueden ser el despacho de una reposición.
        done = self.filtered(lambda p: p.state == 'done' and p.project_id)
        if done:
            # sudo: quien valida la entrega puede no leer las reposiciones.
            for request_sudo in self.env['construction.replacement.request'].sudo().search(
                    [('picking_id', 'in', done.ids)]):
                request_sudo._construction_notify_site(self.env._(
                    'Recibida en obra con %s.', request_sudo.picking_id.name))
        return res


class ConstructionMaterialRequest(models.Model):
    _inherit = 'construction.material.request'

    def action_construction_replacement(self):
        """«Pedir reposición a planta» desde el requerimiento."""
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': self.env._('Pedir reposición a planta'),
            'res_model': 'construction.replacement.request',
            'view_mode': 'form',
            'target': 'current',
            'context': {
                'default_project_id': self.project_id.id,
                'default_task_id': self.task_id.id,
                'default_request_id': self.id,
                'default_date_required': self.date_required,
            },
        }
