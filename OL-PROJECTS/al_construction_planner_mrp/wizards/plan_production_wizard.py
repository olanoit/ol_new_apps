# -*- coding: utf-8 -*-
"""W-04 «Orden de fabricación» (en su puente desde la v1.7, M17-09): una OF por
agrupador (o por toda la selección) y producto, para los niveles con etapas
de la selección. El producto sale de la línea de producción del plan del
nivel (el spool con su lista de materiales) o, en mobiliario, de la
tipología del ambiente; los componentes de las etapas de fabricación suben
lo consumido de las líneas del plan."""
from collections import defaultdict

from markupsafe import Markup

from odoo import Command, api, fields, models
from odoo.exceptions import UserError

from odoo.addons.al_construction_planner.models.construction_resource_plan import OPEN_STATES

from ..models.manufacturing_request import REQUEST_TYPES


class ConstructionPlanProductionWizard(models.TransientModel):
    _name = 'construction.plan.production.wizard'
    _inherit = 'construction.plan.supply.mixin'
    _description = 'Orden de fabricación desde el plan'

    group_by = fields.Selection(
        [('floor', 'Piso'), ('selection', 'Selección')], string='Una OF por',
        required=True, default='floor',
        help='Piso: una OF por agrupador (piso, línea) y producto. Selección: una OF por '
             'producto para todo lo seleccionado.')
    # Paquete 1.10, M110-03: la planta sale de la lista de materiales de cada
    # orden; el campo solo la fuerza.
    picking_type_id = fields.Many2one(
        'stock.picking.type', string='Forzar planta', check_company=True,
        domain="[('code', '=', 'mrp_operation'), ('company_id', '=', company_id)]",
        help='Vacío: cada orden se crea en la planta de su lista de materiales.')
    date_start = fields.Datetime(string='Fecha', required=True, default=fields.Datetime.now)
    # Paquete 1.36, M136-02: volver a fabricar ambientes ya pedidos.
    request_type = fields.Selection(
        REQUEST_TYPES, string='Tipo', required=True, default='production')
    reason_id = fields.Many2one(
        'construction.production.reason', string='Motivo', check_company=True,
        domain="['|', ('company_id', '=', False), ('company_id', '=', company_id)]")
    replacement_plant = fields.Char(string='Planta', compute='_compute_replacement_plant')
    # Paquete 1.30, M130-03: la obra que fabrica sin plan emite desde el alcance.
    plan_id = fields.Many2one(required=False)
    project_id = fields.Many2one(
        'project.project', string='Obra', compute='_compute_project_id', store=True,
        readonly=False, related=False)
    currency_id = fields.Many2one(
        'res.currency', string='Moneda', compute='_compute_without_plan', related=False)
    without_plan = fields.Boolean(string='Sin plan de recursos', compute='_compute_without_plan')
    line_ids = fields.One2many(
        'construction.plan.production.wizard.line', 'wizard_id', string='Vista previa',
        compute='_compute_line_ids', store=True, readonly=False)
    note = fields.Text(string='Avisos', compute='_compute_line_ids', store=True)
    # Paquete 1.28, M128-11: las órdenes que ya tienen los ambientes elegidos.
    busy_production_ids = fields.Many2many(
        'mrp.production', string='Órdenes con los ambientes', compute='_compute_line_ids',
        store=True)
    nothing_new = fields.Boolean(compute='_compute_line_ids', store=True)

    @api.depends('plan_id')
    def _compute_project_id(self):
        for wizard in self:
            if wizard.plan_id:
                wizard.project_id = wizard.plan_id.project_id
            elif not wizard.project_id:
                wizard.project_id = self.env.context.get('default_project_id') or False

    @api.depends('plan_id', 'project_id')
    def _compute_without_plan(self):
        for wizard in self:
            wizard.currency_id = wizard.plan_id.currency_id \
                or wizard.project_id.company_id.currency_id or self.env.company.currency_id
            wizard.without_plan = bool(wizard.project_id and not wizard.plan_id)

    @api.depends('plan_id', 'project_id')
    @api.depends_context('company')
    def _compute_company_id(self):
        for wizard in self:
            wizard.company_id = wizard.plan_id.company_id or wizard.project_id.company_id \
                or self.env.company

    @api.model
    def default_get(self, fields_list):
        """Paquete 1.30, M130-03: sin plan vigente, la obra que no exige Costo
        emite desde el alcance; las demás siguen pidiendo el plan vigente."""
        ctx = self.env.context
        plan = self.env['construction.resource.plan'].browse(ctx.get('default_plan_id') or (
            ctx.get('active_model') == 'construction.resource.plan' and ctx.get('active_id')))
        project = plan.project_id or self.env['project.project'].browse(
            ctx.get('default_project_id') or (
                ctx.get('active_model') == 'project.project' and ctx.get('active_id')))
        if project and (not plan or plan.state not in OPEN_STATES) \
                and project._construction_operates_without_plan():
            res = super(ConstructionPlanProductionWizard, self.with_context(
                default_plan_id=False, active_model=False, active_id=False)).default_get(
                fields_list)
            res.update(plan_id=False, project_id=project.id)
            return res
        if not plan and project:
            plan = project._construction_plan_or_raise()
            plan._check_supply_wizard_state()
            self = self.with_context(default_plan_id=plan.id)
        res = super().default_get(fields_list)
        # La obra es la del plan, aunque el contexto traiga otra o ninguna.
        if plan and 'project_id' in fields_list:
            res['project_id'] = plan.project_id.id
        return res

    def _get_spaces(self):
        """Ambientes de la selección (los de los módulos marcados, también)."""
        self.ensure_one()
        tasks = self._get_selected_tasks()
        if tasks is None:
            return self.env['project.task'].search([
                ('project_id', '=', self.project_id.id),
                ('construction_level', '=', 'space')])
        return tasks.filtered(lambda t: t.construction_level == 'space') \
            | tasks.construction_space_task_id

    @api.depends('request_type', 'picking_type_id', 'company_id')
    def _compute_replacement_plant(self):
        for wizard in self:
            # sudo: solo el nombre; la planta puede no ser la de quien pide.
            picking_type_sudo = (
                wizard.picking_type_id or wizard._replacement_picking_type()).sudo()
            wizard.replacement_plant = picking_type_sudo.warehouse_id.name \
                or picking_type_sudo.name or False

    def _is_replacement(self):
        self.ensure_one()
        return self.request_type == 'replacement'

    def _replacement_picking_type(self):
        """Gancho: la operación donde se hacen las reposiciones."""
        return self.env['stock.picking.type']

    @api.depends('plan_id', 'project_id', 'task_ids', 'whole_project', 'group_by',
                 'picking_type_id', 'request_type')
    def _compute_line_ids(self):
        for wizard in self:
            commands = [Command.clear()]
            notes, values, busy = [], [], self.env['mrp.production']
            if wizard.project_id:
                values, notes = wizard._prepare_lines()
                commands += [Command.create(vals) for vals in values]
                busy = wizard._busy_productions()
            wizard.line_ids = commands
            wizard.busy_production_ids = busy
            wizard.nothing_new = bool(wizard.project_id and not values and busy)
            mixed = wizard._construction_mixed_spaces()
            if mixed:
                notes.append(wizard._construction_mixed_text(mixed))
            wizard.note = '\n'.join(notes) or False

    def _construction_mixed_spaces(self):
        """Paquete 1.30, M130-03: un requerimiento no mezcla elementos con
        plan y sin plan. Devuelve los ambientes que no van con el resto."""
        self.ensure_one()
        project = self.project_id
        if not project or not project._construction_operates_without_plan():
            return self.env['project.task']
        spaces = self.line_ids.space_task_ids
        # Las líneas del plan las lee el sistema: quien emite no siempre ve el plan.
        lines_sudo = self.env['construction.resource.plan.line'].sudo().search([
            ('plan_id.project_id', '=', project.id), ('plan_id.state', 'in', OPEN_STATES),
            ('space_task_id', 'in', spaces.ids)])
        planned = lines_sudo.space_task_id
        if self.plan_id:
            return spaces - planned if planned else self.env['project.task']
        return planned

    def _construction_mixed_text(self, mixed):
        names = ', '.join(self._space_label(space) for space in mixed[:8])
        more = len(mixed) - 8
        if more > 0:
            names += self.env._(' y %s más', more)
        if self.plan_id:
            return self.env._(
                'La selección mezcla elementos con plan y sin plan: %s no tienen Costo en el '
                'plan. Sepárelos y emítalos desde «Sin plan de recursos».', names)
        return self.env._(
            'La selección mezcla elementos con plan y sin plan: %s tienen Costo en el plan. '
            'Sepárelos y emítalos desde su plan de recursos.', names)

    def _busy_productions(self, spaces=None):
        """Órdenes no anuladas de la obra con alguno de los ambientes."""
        spaces = self._get_spaces() if spaces is None else spaces
        if self._is_replacement():
            # M136-02: la reposición vuelve a pedir lo ya pedido.
            return self.env['mrp.production']
        return self.env['mrp.production'].search([
            ('project_id', '=', self.project_id.id),
            ('state', '!=', 'cancel'),
            ('construction_space_task_ids', 'in', spaces.ids),
        ])

    def _prepare_lines(self):
        self.ensure_one()
        spaces = self._get_spaces()
        productions = self._busy_productions(spaces)
        busy = productions.construction_space_task_ids
        # Metrado con diferencia sin aprobar (v1.6, M16-04): la OF del
        # ambiente espera la aprobación de la jefatura.
        pending = self.env['construction.measurement']._construction_blocked_spaces(spaces - busy)
        groups = defaultdict(lambda: [self.env['project.task'], 0.0])
        no_bom = self.env['project.task']
        for space in (spaces - busy - pending).sorted(lambda t: (t.construction_floor_task_id.id, t.id)):
            source = self._production_source(space)
            if not source:
                no_bom |= space
                continue
            product, bom, qty, typology = source
            floor = space.construction_floor_task_id if self.group_by == 'floor' else False
            group = groups[(floor or self.env['project.task'], product, bom, typology)]
            group[0] |= space
            group[1] += qty
        notes = []
        if spaces & busy:
            # Paquete 1.28, M128-11: cada ambiente con su orden.
            labels = ', '.join('%s (%s)' % (self._space_label(space), ', '.join(
                productions.filtered(lambda p: space in p.construction_space_task_ids)
                .mapped('name'))) for space in (spaces & busy))
            if not spaces - busy:
                notes.append(self.env._(
                    'Los %(count)s ambientes elegidos ya están en una orden de fabricación. No '
                    'hay nada nuevo que pedir.', count=len(spaces)) if len(spaces) > 1 else
                    self.env._('El ambiente elegido ya está en una orden de fabricación. No hay '
                               'nada nuevo que pedir.'))
            notes.append(self.env._('Ya en una OF: %s.', labels))
        if pending:
            notes.append(self.env._('Metrado con diferencia por aprobar: %s.', ', '.join(
                self._space_label(space) for space in pending)))
        if no_bom:
            notes.append(self.env._('Sin producto con lista de materiales: %s.', ', '.join(
                self._space_label(space) for space in no_bom)))
        values = [{
            'group_task_id': floor.id,
            'typology_id': typology.id if typology else False,
            'product_id': product.id,
            'bom_id': bom.id,
            'picking_type_id': self._production_picking_type(bom).id,
            'space_task_ids': [Command.set(group_spaces.ids)],
            'space_count': len(group_spaces),
            'qty': qty,
        } for (floor, product, bom, typology), (group_spaces, qty) in groups.items()]
        return values, notes

    def _space_label(self, space):
        """«401 · Cocina · COCINA07» en los avisos y en la selección
        (paquete 1.7 parte 2, M17-25; paquete 1.28, M128-11): «Cocina» sola no
        dice de qué departamento es."""
        return space._construction_space_label()

    def action_view_busy_orders(self):
        """«Ver órdenes» (M128-11)."""
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window', 'name': self.env._('Órdenes de fabricación'),
            'res_model': 'mrp.production', 'view_mode': 'list,form',
            'domain': [('id', 'in', self.busy_production_ids.ids)],
        }

    def _production_source(self, space):
        """(producto, BOM, cantidad, tipología) que fabrica el nivel: la línea de
        producción del plan del nivel con su lista de materiales. ``None`` si no
        fabrica nada."""
        if not self.plan_id:
            return None
        lines = self.env['construction.resource.plan.line'].search([
            ('plan_id', '=', self.plan_id.id), ('space_task_id', '=', space.id),
            ('resource_type', '=', 'production'), ('product_id', '!=', False)])
        if not lines:
            return None
        product = lines[0].product_id
        bom = self.env['mrp.bom']._bom_find(product, company_id=self.company_id.id)[product]
        if not bom:
            return None
        qty = sum(line._qty_to_product_uom(line.qty_planned)
                  for line in lines.filtered(lambda l: l.product_id == product))
        return product, bom, qty, self.env['construction.typology']

    def _production_picking_type(self, bom):
        """Planta de la orden: la forzada, la de su lista de materiales o, si
        la lista no tiene, la operación de fabricación de la compañía."""
        self.ensure_one()
        return self.picking_type_id or (
            self._is_replacement() and self._replacement_picking_type()
        ) or bom.picking_type_id or self.env['stock.picking.type'].search([
            ('code', '=', 'mrp_operation'), ('company_id', '=', self.company_id.id)], limit=1)

    def _construction_before_emit(self, lines):
        """Gancho antes de crear el requerimiento: cada puente completa lo
        que falta en las líneas (paquete 1.30, M130-04)."""
        return True

    def _production_extra_values(self, line):
        """Valores propios de cada puente para la orden de la línea."""
        return {}

    def _request_plan(self):
        """El plan contra el que se mide lo pedido. La reposición no lo
        consume: sus órdenes van a la obra y a la etapa del motivo."""
        return self.plan_id.browse() if self._is_replacement() else self.plan_id

    def _prepare_request_values(self, lines):
        """Cabecera del requerimiento de fabricación (paquete 1.25, M125-01).
        Sin plan (paquete 1.30, M130-03), guarda con qué autorización se emitió."""
        self.ensure_one()
        project = self.project_id
        company = self.plan_id.company_id or project.company_id or self.company_id
        plan = self._request_plan()
        return {
            'company_id': company.id,
            'project_id': project.id,
            'plan_id': plan.id,
            'operation_request_id': False if self.plan_id
            else project.construction_operation_request_id.id,
            'waived_parts': False if self.plan_id else project.construction_waived_parts,
            'request_type': self.request_type,
            'reason_id': self.reason_id.id if self._is_replacement() else False,
            'date': self.date_start,
            'user_id': self.env.user.id,
            'production_head_ids': [Command.set(
                company._construction_production_heads().ids)],
            'group_by': self.group_by,
            'picking_type_id': self.picking_type_id.id,
            'space_task_ids': [Command.set(lines.space_task_ids.ids)],
        }

    def action_create(self):
        """Crea el requerimiento de fabricación y, con su número, las órdenes
        (paquete 1.25, M125-01). El número llega a la orden de corte y a las
        transferencias con una referencia nativa, como la propia de cada
        orden (M125-02)."""
        self.ensure_one()
        plan = self.plan_id
        project = self.project_id
        if plan:
            plan._check_supply_wizard_state()
        elif not project._construction_operates_without_plan():
            # Paquete 1.30, M130-03: sin plan solo emite la obra que no exige Costo.
            project._construction_plan_or_raise()._check_supply_wizard_state()
        company = plan.company_id or project.company_id or self.company_id
        if self._is_replacement() and not self.reason_id:
            raise UserError(self.env._('Elige el motivo de la reposición.'))
        lines = self.line_ids.filtered(lambda l: l.space_count)
        if not lines:
            raise UserError(self.env._('No hay ambientes por fabricar en esta selección.'))
        mixed = self._construction_mixed_spaces()
        if mixed:
            raise UserError(self._construction_mixed_text(mixed))
        # Paquete 1.30, M130-02: las partes que la empresa exige para fabricar.
        project._construction_operation_raise('manufacture', lines.space_task_ids)
        self._construction_before_emit(lines)
        Request = self.env['construction.manufacturing.request']
        name = Request._construction_next_number(company)
        # La referencia nativa lleva el número del requerimiento; sus órdenes
        # y movimientos se le agregan cuando existen.
        reference = self.env['stock.reference'].create({'name': name})
        request = Request.create(dict(
            self._prepare_request_values(lines), name=name, reference_id=reference.id))
        productions = self.env['mrp.production']
        for line in lines:
            bom = line.bom_id
            vals = {
                'product_id': line.product_id.id,
                'bom_id': bom.id,
                'product_qty': line.qty,
                'product_uom_id': bom.product_uom_id.id,
                'picking_type_id': self._production_picking_type(bom).id,
                'date_start': self.date_start,
                'origin': ' · '.join(filter(None, [
                    request.name, line.group_task_id.display_name,
                    line.typology_id.code or line.product_id.default_code])),
                'company_id': company.id,
                'construction_plan_id': self._request_plan().id,
                'construction_space_task_ids': [Command.set(line.space_task_ids.ids)],
                'project_id': project.id,
                'construction_mrp_request_id': request.id,
                'construction_group_task_id': line.group_task_id.id,
                'construction_typology_id': line.typology_id.id,
            }
            vals.update(self._production_extra_values(line))
            productions |= self.env['mrp.production'].create(vals)
        # La referencia propia de cada orden la crea Odoo al crearla; la del
        # requerimiento se agrega a las órdenes y a sus movimientos, y Odoo la
        # pasa a lo que nace de ellos al confirmar.
        reference.write({
            'production_ids': [Command.set(productions.ids)],
            'move_ids': [Command.set(
                (productions.move_raw_ids | productions.move_finished_ids).ids)],
        })
        productions._construction_sync_allocations()
        # M17-18 y M125-03: el jefe de producción revisa y confirma la fecha;
        # una actividad por requerimiento.
        productions._construction_schedule_date_review()
        if plan:
            if not self._is_replacement():
                plan._mark_in_progress()
            plan.message_post(body=Markup('%s %s') % (
                self.env._('Requerimiento de fabricación'), request._get_html_link()))
        else:
            # La nota va a la obra, que no siempre edita quien emite.
            project.sudo().message_post(body=Markup('%s %s') % (
                self.env._('Requerimiento de fabricación sin plan de recursos'),
                request._get_html_link()))
        return {
            'type': 'ir.actions.act_window',
            'name': self.env._('Requerimiento de fabricación'),
            'res_model': request._name,
            'res_id': request.id,
            'view_mode': 'form',
        }


class ConstructionPlanProductionWizardLine(models.TransientModel):
    _name = 'construction.plan.production.wizard.line'
    _description = 'OF propuesta desde el plan'

    wizard_id = fields.Many2one(
        'construction.plan.production.wizard', string='Asistente', required=True,
        ondelete='cascade')
    group_task_id = fields.Many2one('project.task', string='Agrupador')
    typology_id = fields.Many2one('construction.typology', string='Tipología')
    product_id = fields.Many2one('product.product', string='Producto')
    bom_id = fields.Many2one('mrp.bom', string='Lista de materiales')
    picking_type_id = fields.Many2one('stock.picking.type', string='Planta')
    space_task_ids = fields.Many2many(
        'project.task', 'construction_plan_prod_wiz_line_space_rel', 'wizard_line_id',
        'task_id', string='Ambientes')
    space_count = fields.Integer(string='Niveles')
    qty = fields.Float(string='Cantidad a fabricar', digits='Product Unit')
