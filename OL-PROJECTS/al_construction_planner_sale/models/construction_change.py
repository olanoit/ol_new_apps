# -*- coding: utf-8 -*-
"""Adicionales, deductivos y dependencias de terceros (v1.5, fase 19:
M15-12, M15-13 y P-32).

Un **cambio** de obra (``construction.change.order``) junta lo que se agrega
o se quita de una o varias unidades después de aprobado el plan: adicional,
deductivo, neto (agrega y quita) o rehacer (costo propio, no se cobra). Cada
línea dice qué recurso cambia y en qué cantidad (negativa en lo que se
quita); la regla de precio al cliente se propone según el estado de la
unidad:

* aún no producida → **diferencia** de precio;
* producida o en obra → **pieza suelta**;
* instalada o entregada → **reinstalación** (pieza más desmontaje y
  reinstalación).

Al aprobarlo, sus líneas entran al plan vigente con origen «Cambio» y su
monto se suma al presupuesto analítico del plan.

Las dependencias de terceros están en el núcleo (construction_dependency.py).
"""
from odoo import api, fields, models
from odoo.exceptions import UserError, ValidationError

from odoo.addons.al_construction_planner.models.common import (
    PROJECT_HEAD_GROUPS, RESOURCE_TYPES, UNIT_STATE_RANK, UNIT_STATES, stage_selection,
)
from odoo.addons.al_construction_planner.models.common import PLAN_FORCE

CHANGE_KINDS = [
    ('additional', 'Adicional'),
    ('deductive', 'Deductivo'),
    ('net', 'Neto'),
    ('rework', 'Rehacer'),
]
CHANGE_STATES = [
    ('draft', 'Borrador'),
    ('approved', 'Aprobado'),
    ('cancel', 'Anulado'),
]
PRICE_RULES = [
    ('difference', 'Diferencia de precio'),
    ('loose_part', 'Pieza suelta'),
    ('reinstall', 'Reinstalación'),
    ('new_price', 'Precio nuevo'),
]
def _price_rule_for_state(state):
    """Regla de precio que se propone según el estado de la unidad."""
    rank = UNIT_STATE_RANK.get(state or 'planned', 0)
    if rank >= UNIT_STATE_RANK['installed']:
        return 'reinstall'
    if rank >= UNIT_STATE_RANK['produced']:
        return 'loose_part'
    return 'difference'


class ConstructionChangeOrder(models.Model):
    _name = 'construction.change.order'
    _description = 'Cambio de obra (adicional o deductivo)'
    _inherit = ['construction.tier.document.mixin', 'construction.responsibles.mixin']
    _order = 'date desc, id desc'
    _check_company_auto = True
    _state_from = ['draft']
    _state_to = ['approved']
    _cancel_state = 'cancel'

    name = fields.Char(string='Número', required=True, readonly=True, copy=False, default='/')
    project_id = fields.Many2one(
        'project.project', string='Obra', required=True, index=True, check_company=True,
        domain="[('is_construction_site', '=', True)]", tracking=True)
    company_id = fields.Many2one(
        'res.company', string='Compañía', compute='_compute_company_id', store=True, index=True,
        precompute=True)
    currency_id = fields.Many2one(related='company_id.currency_id', string='Moneda')
    # Paquete 27 de CREVAL, CR-207, punto 10: el precio al cliente va en la
    # moneda de la venta; el costo, en la de la compañía.
    sale_currency_id = fields.Many2one(
        'res.currency', string='Moneda de la venta', compute='_compute_sale_currency_id',
        store=True)
    plan_id = fields.Many2one(
        'construction.resource.plan', string='Plan', compute='_compute_plan_id', store=True,
        readonly=False, check_company=True, domain="[('project_id', '=', project_id)]",
        help='El plan vigente de la obra: allí entran las líneas al aprobar el cambio.')
    contract_id = fields.Many2one(
        'construction.contract', string='Contrato', check_company=True,
        domain="[('project_id', '=', project_id)]",
        help='Contrato con el cliente al que se suma lo que se cobra del cambio.')
    kind = fields.Selection(CHANGE_KINDS, string='Tipo', required=True, default='additional',
                            tracking=True)
    date = fields.Date(string='Fecha', required=True, default=fields.Date.context_today)
    requested_by = fields.Selection(
        [('client', 'Cliente'), ('internal', 'Interno'), ('contractor', 'Contrata')],
        string='Lo pide', required=True, default='client')
    client_order_ref = fields.Char(
        string='Orden del cliente', help='Referencia de la orden o carta del cliente que pide el '
                                         'cambio.')
    task_ids = fields.Many2many(
        'project.task', string='Unidades', compute='_compute_task_ids', store=True,
        help='Unidades que toca el cambio (las de sus líneas).')
    reason = fields.Text(string='Motivo', required=True)
    state = fields.Selection(CHANGE_STATES, string='Estado', required=True, default='draft',
                             tracking=True, copy=False)
    line_ids = fields.One2many('construction.change.order.line', 'change_id', string='Líneas',
                               copy=True)
    plan_line_ids = fields.One2many(
        'construction.resource.plan.line', 'change_id', string='Líneas del plan', readonly=True)
    amount_cost = fields.Monetary(
        string='Costo', compute='_compute_amounts', store=True,
        help='Lo que el cambio suma (o resta) al costo planificado.')
    amount_sale = fields.Monetary(
        string='Precio al cliente', compute='_compute_amounts', store=True,
        currency_field='sale_currency_id',
        help='Lo que se cobra (o se descuenta) al cliente. Rehacer no se cobra.')
    # Paquete 7 de CREVAL, CR-64: el cambio cobrable sube la venta.
    billing = fields.Selection(
        [('billable', 'Cobrable'), ('not_billable', 'No cobrable'), ('pending', 'En trámite')],
        string='Cobro', compute='_compute_billing', store=True,
        help='Cobrable: aprobado y con precio al cliente; entra a la orden de venta del contrato. '
             'No cobrable: rehacer o sin precio al cliente; es margen que se pierde. En trámite: '
             'en borrador.')
    sale_line_id = fields.Many2one('sale.order.line', string='Línea de venta', readonly=True,
                                   copy=False, index='btree_not_null')
    amount_margin = fields.Monetary(string='Efecto en el margen', compute='_compute_billing',
                                    store=True, currency_field='currency_id',
                                    help='Precio al cliente − costo, en la moneda de la '
                                         'compañía.')
    approved_by_id = fields.Many2one('res.users', string='Aprobado por', readonly=True,
                                     copy=False)
    date_approved = fields.Datetime(string='Aprobado el', readonly=True, copy=False)

    def _construction_short_number(self):
        """El número sin el prefijo de la compañía: desde «CAM»; con otra
        numeración, completo."""
        self.ensure_one()
        name = self.name or ''
        return name[name.find('CAM'):] if 'CAM' in name else name

    @api.depends('project_id.company_id')
    def _compute_company_id(self):
        for change in self:
            change.company_id = change.project_id.company_id or change.company_id \
                or self.env.company

    @api.depends('contract_id.sale_order_id.currency_id', 'company_id',
                 'project_id.construction_sale_order_id.currency_id')
    def _compute_sale_currency_id(self):
        for change in self:
            # sudo: quien registra el cambio no siempre ve la venta; solo se
            # lee su moneda.
            order_sudo = change.sudo()._construction_sale_order()
            change.sale_currency_id = order_sudo.currency_id or change.company_id.currency_id

    def _construction_sale_order(self):
        """La venta a la que va el precio del cambio."""
        self.ensure_one()
        return self.contract_id.sale_order_id or self.project_id.construction_sale_order_id

    def _construction_sale_company_amount(self):
        """El precio al cliente en la moneda de la compañía."""
        self.ensure_one()
        currency = self.sale_currency_id or self.currency_id
        if currency == self.currency_id or not self.amount_sale:
            return self.amount_sale
        return currency._convert(self.amount_sale, self.currency_id, self.company_id,
                                 self.date or fields.Date.context_today(self))

    @api.depends('line_ids.task_id')
    def _compute_task_ids(self):
        for change in self:
            tasks = change.line_ids.task_id
            change.task_ids = tasks.construction_apartment_task_id | tasks.filtered(
                lambda t: t.construction_level in ('group', 'floor', 'apartment'))

    @api.depends('project_id')
    def _compute_plan_id(self):
        for change in self:
            change.plan_id = change.project_id._construction_current_plan() \
                if change.project_id else False

    @api.depends('line_ids.amount_cost', 'line_ids.amount_sale', 'kind')
    def _compute_amounts(self):
        for change in self:
            change.amount_cost = sum(change.line_ids.mapped('amount_cost'))
            change.amount_sale = 0.0 if change.kind == 'rework' else sum(
                change.line_ids.mapped('amount_sale'))

    @api.depends('state', 'kind', 'amount_sale', 'amount_cost', 'sale_currency_id', 'date')
    def _compute_billing(self):
        for change in self:
            change.amount_margin = change._construction_sale_company_amount() - change.amount_cost
            if change.state == 'cancel':
                change.billing = False
            elif change.kind == 'rework' or change.currency_id.is_zero(change.amount_sale):
                change.billing = 'not_billable'
            elif change.state == 'draft':
                change.billing = 'pending'
            else:
                change.billing = 'billable'

    def _construction_add_sale_line(self):
        """CR-64, punto 2: el cambio cobrable aprobado agrega una línea a la
        orden de venta del contrato con su precio (negativo si es deductivo),
        ligada al cambio."""
        self.ensure_one()
        if self.kind == 'rework' or self.currency_id.is_zero(self.amount_sale) or \
                self.sale_line_id:
            return False
        order = self._construction_sale_order()
        if not order:
            self.message_post(body=self.env._(
                'Cambio cobrable sin orden de venta del contrato: el precio no llegó a la venta.'))
            return False
        if order.locked or order.state == 'cancel':
            self.message_post(body=self.env._(
                'La orden %s está bloqueada: el precio del cambio no llegó a la venta.',
                order.name))
            return False
        product = self.company_id.construction_change_product_id
        if not product:
            raise UserError(self.env._(
                'Indique el producto «Adicional de obra» en Ajustes › Planificación de obra '
                '(Indicadores de obra) para llevar los cambios cobrables a la venta.'))
        # sudo: la jefatura aprueba el cambio aunque no administre Ventas; la
        # línea la agrega el sistema a la orden del contrato.
        line_sudo = self.env['sale.order.line'].sudo().create({
            'order_id': order.id, 'product_id': product.id, 'product_uom_qty': 1.0,
            'price_unit': self.amount_sale,
            'name': '%s · %s' % (self.name, (self.reason or '').splitlines()[0]),
            'construction_budget_item': self.name,
        })
        self.sale_line_id = line_sudo.id
        return line_sudo

    @api.constrains('kind', 'line_ids')
    def _check_signs(self):
        for change in self:
            lines = change.line_ids
            if change.kind in ('additional', 'rework') and lines.filtered(lambda l: l.qty < 0):
                raise ValidationError(self.env._(
                    'Un adicional o un rehacer solo agrega: %s tiene cantidades negativas.',
                    change.display_name))
            if change.kind == 'deductive' and lines.filtered(lambda l: l.qty > 0):
                raise ValidationError(self.env._(
                    'Un deductivo solo quita: use cantidades negativas en %s.',
                    change.display_name))

    @api.model_create_multi
    def create(self, vals_list):
        # Paquete 21, CR-166.
        self.env['project.project']._construction_number_vals(vals_list, self._name, 'CAM')
        for vals in vals_list:
            if vals.get('name', '/') == '/':
                vals['name'] = self.env['ir.sequence'].next_by_code(
                    'construction.change.order') or '/'
        return super().create(vals_list)

    def write(self, vals):
        # «Aprobado» lo escribe el sistema desde «Aprobar», que es de la
        # jefatura y además mete las líneas al plan: escrito a mano, el cambio
        # figuraría aprobado sin ella. Descartar y retomar sigue libre.
        if 'state' in vals and not self.env.su and any(
                change.state != vals['state']
                and (change.state, vals['state']) not in (('draft', 'cancel'), ('cancel', 'draft'))
                for change in self):
            raise UserError(self.env._(
                'El cambio de obra se aprueba con «Aprobar» (jefatura de proyectos).'))
        return super().write(vals)

    def action_approve(self):
        """Aprueba el cambio: sus líneas entran al plan vigente con origen
        «Cambio» y su costo se suma al presupuesto analítico del plan."""
        # El sistema (env.su) aprueba el cambio que otra aprobación ya
        # autorizó (paquete 10, CR-92: el de material de un consumo).
        if not self.env.su and not self.env.user.has_groups(PROJECT_HEAD_GROUPS):
            raise UserError(self.env._('Solo la jefatura de proyectos aprueba cambios.'))
        self._construction_check_tier()
        for change in self:
            if change.state != 'draft':
                raise UserError(self.env._('%s ya no está en borrador.', change.display_name))
            if not change.line_ids:
                raise UserError(self.env._('%s no tiene líneas.', change.display_name))
            plan = change.plan_id
            if not plan or plan.state not in ('approved', 'in_progress', 'draft'):
                raise UserError(self.env._(
                    'La obra %s no tiene un plan vigente ni en preparación.',
                    change.project_id.display_name))
            lines = change._create_plan_lines(plan)
            plan._construction_lines_added(lines)
            # sudo: el estado lo escribe el sistema; la jefatura ya pasó su
            # comprobación arriba.
            change.sudo().write({'state': 'approved', 'approved_by_id': self.env.user.id,
                          'date_approved': fields.Datetime.now()})
            sale_line = change._construction_add_sale_line()
            if sale_line:
                change.message_post(body=self.env._(
                    'Cambio cobrable: %(amount)s agregados a la orden %(order)s.',
                    amount=change.sale_currency_id.format(change.amount_sale),
                    order=sale_line.order_id.name))
            change.message_post(body=self.env._(
                '%(count)s líneas entraron al plan %(plan)s (costo %(amount)s).',
                count=len(lines), plan=plan.display_name,
                amount=change.currency_id.format(change.amount_cost)))
        return True

    def action_construction_request_approval(self):
        for change in self:
            if not change.line_ids:
                raise UserError(self.env._('%s no tiene líneas.', change.display_name))
        return super().action_construction_request_approval()

    def _construction_tier_approved(self):
        # CR-121: con el último nivel, el cambio entra al plan y a la venta.
        self.action_approve()

    def _construction_check_lines_editable(self):
        """Mientras se revisa, lo que se aprueba no cambia."""
        if self.env.su:
            return
        for change in self:
            if change.state == 'draft' and change.review_ids \
                    and change.validation_status != 'rejected':
                raise UserError(self.env._(
                    '%s está en aprobación: sus líneas no se cambian.', change.display_name))

    def _create_plan_lines(self, plan):
        self.ensure_one()
        vals_list = [line._plan_line_vals(plan) for line in self.line_ids]
        # Las líneas de un plan aprobado no se editan: el cambio aprobado es
        # la vía para sumarlas (como la replanificación).
        lines = self.env['construction.resource.plan.line'].with_context(
            construction_plan_force=PLAN_FORCE).create(vals_list)
        lines._apply_analytic_rules()
        if plan.state != 'draft':
            for line in lines:
                line.with_context(construction_plan_force=PLAN_FORCE).amount_budgeted = \
                    line.amount_planned
        return lines

    def action_cancel(self):
        if self.filtered(lambda c: c.state == 'approved'):
            raise UserError(self.env._(
                'Un cambio aprobado ya está en el plan: regístrelo al revés con otro cambio.'))
        self.state = 'cancel'

    def action_draft(self):
        self.filtered(lambda c: c.state == 'cancel').state = 'draft'

    def action_view_plan_lines(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': self.env._('Líneas del plan · %s', self.name),
            'res_model': 'construction.resource.plan.line',
            'view_mode': 'list',
            'domain': [('change_id', '=', self.id)],
        }


class ConstructionChangeOrderLine(models.Model):
    _name = 'construction.change.order.line'
    _inherit = ['construction.resource.type.mixin']
    _description = 'Línea del cambio de obra'
    _order = 'change_id, sequence, id'
    _check_company_auto = True

    change_id = fields.Many2one('construction.change.order', string='Cambio', required=True,
                                ondelete='cascade', index=True)
    sequence = fields.Integer(default=10)
    project_id = fields.Many2one(related='change_id.project_id', store=True)
    company_id = fields.Many2one(related='change_id.company_id', store=True, index=True)
    currency_id = fields.Many2one(related='change_id.currency_id')
    sale_currency_id = fields.Many2one(related='change_id.sale_currency_id')
    task_id = fields.Many2one(
        'project.task', string='Nivel', required=True, check_company=True,
        domain="[('project_id', '=', project_id), ('construction_level', '!=', False)]",
        help='Unidad, ambiente, mueble o módulo al que se agrega o del que se quita.')
    unit_state = fields.Selection(
        UNIT_STATES, string='Estado de la unidad', compute='_compute_unit_state',
        help='El más avanzado de los módulos del nivel.')
    resource_type = fields.Selection(RESOURCE_TYPES, string='Comportamiento', required=True,
                                     default='material')
    stage = fields.Selection(stage_selection, string='Etapa')
    product_id = fields.Many2one('product.product', string='Producto', check_company=True)
    activity_id = fields.Many2one('construction.labor.activity', string='Actividad (driver)',
                                  check_company=True)
    partner_id = fields.Many2one('res.partner', string='Contrata o proveedor',
                                 check_company=True)
    product_uom_id = fields.Many2one(
        'uom.uom', string='Unidad', compute='_compute_product_uom_id', store=True,
        readonly=False)
    qty = fields.Float(string='Cantidad', digits='Product Unit', required=True, default=1.0,
                       help='Negativa en lo que se quita.')
    price_unit = fields.Monetary(string='Costo unitario', currency_field='currency_id')
    amount_cost = fields.Monetary(string='Costo', compute='_compute_amounts', store=True,
                                  currency_field='currency_id')
    price_rule = fields.Selection(
        PRICE_RULES, string='Regla de precio', compute='_compute_price_rule', store=True,
        readonly=False, help='Propuesta según el estado de la unidad; se puede cambiar.')
    sale_price_unit = fields.Monetary(
        string='Precio unitario al cliente', currency_field='sale_currency_id',
        help='Diferencia de precio: lo que cuesta de más (o de menos) la pieza nueva. Pieza '
             'suelta, reinstalación y precio nuevo: el precio de la pieza.')
    reinstall_amount = fields.Monetary(
        string='Desmontaje y reinstalación', currency_field='sale_currency_id',
        help='Solo con la regla «Reinstalación»: lo que se cobra por desmontar y volver a '
             'instalar.')
    amount_sale = fields.Monetary(string='Precio al cliente', compute='_compute_amounts',
                                  store=True, currency_field='sale_currency_id')
    # Paquete 27, CR-206, punto 7: el recurso del plan no siempre se llama
    # como lo ve el cliente.
    client_description = fields.Char(
        string='Descripción para el cliente',
        help='Sale en el detalle de la valorización que recibe el cliente. Vacía: el producto o '
             'la actividad.')

    @api.depends('task_id', 'task_id.construction_unit_state')
    def _compute_unit_state(self):
        Task = self.env['project.task']
        for line in self:
            task = line.task_id
            if not task:
                line.unit_state = False
                continue
            modules = task if task.construction_level == 'module' else Task.search([
                ('id', 'child_of', task.id), ('construction_level', '=', 'module')])
            states = [m.construction_unit_state or 'planned' for m in modules]
            line.unit_state = max(states, key=lambda s: UNIT_STATE_RANK[s]) if states \
                else 'planned'

    @api.depends('task_id', 'task_id.construction_unit_state')
    def _compute_price_rule(self):
        for line in self:
            line.price_rule = _price_rule_for_state(line.unit_state)

    @api.depends('product_id', 'activity_id')
    def _compute_product_uom_id(self):
        for line in self:
            line.product_uom_id = line.product_id.uom_id or line.activity_id.uom_id \
                or line.product_uom_id

    @api.depends('qty', 'price_unit', 'sale_price_unit', 'reinstall_amount', 'price_rule')
    def _compute_amounts(self):
        for line in self:
            line.amount_cost = line.qty * line.price_unit
            sale = line.qty * line.sale_price_unit
            if line.price_rule == 'reinstall':
                sale += line.reinstall_amount
            line.amount_sale = sale

    @api.constrains('resource_type', 'product_id', 'activity_id', 'qty')
    def _check_resource(self):
        for line in self:
            if line.resource_type == 'contract' and not line.activity_id:
                raise ValidationError(self.env._(
                    'La línea de contrata de %s necesita la actividad.', line.change_id.name))
            if line.resource_type in ('material', 'service', 'equipment') and not line.product_id:
                raise ValidationError(self.env._(
                    'La línea de %s necesita el producto.', line.change_id.name))
            if not line.qty:
                raise ValidationError(self.env._(
                    'Las líneas de %s necesitan una cantidad distinta de cero.',
                    line.change_id.name))

    @api.model_create_multi
    def create(self, vals_list):
        lines = super().create(vals_list)
        lines.change_id._construction_check_lines_editable()
        return lines

    def write(self, vals):
        self.change_id._construction_check_lines_editable()
        return super().write(vals)

    def unlink(self):
        self.change_id._construction_check_lines_editable()
        return super().unlink()

    def _plan_line_vals(self, plan):
        self.ensure_one()
        uom = self.product_uom_id or self.product_id.uom_id or self.activity_id.uom_id \
            or self.env.ref('uom.product_uom_unit')
        return {
            'plan_id': plan.id,
            'task_id': self.task_id.id,
            'resource_type': self.resource_type,
            'resource_type_id': self.resource_type_id.id,
            'stage': self.stage,
            'product_id': self.product_id.id,
            'activity_id': self.activity_id.id,
            'partner_id': self.partner_id.id,
            'product_uom_id': uom.id,
            'qty_planned': self.qty,
            'price_unit_planned': self.price_unit,
            'source': 'change',
            'source_ref': self.change_id.name,
            'change_id': self.change_id.id,
        }


class ConstructionResourcePlanLine(models.Model):
    _inherit = 'construction.resource.plan.line'

    source = fields.Selection(selection_add=[('change', 'Cambio')],
                              ondelete={'change': 'set default'})
    change_id = fields.Many2one('construction.change.order', string='Cambio', readonly=True,
                                index='btree_not_null', copy=False, check_company=True)

    def _construction_executor_parts(self, partner=None):
        """CR-207, punto 9: quien registra distingue la línea de un cambio de
        la del contrato. Va primero, para que se vea en 360 px."""
        parts = super()._construction_executor_parts(partner)
        # sudo: quien registra el avance puede no leer los cambios; solo el número.
        change_sudo = self.sudo().change_id
        if change_sudo:
            number = change_sudo._construction_short_number()
            label = {'additional': self.env._('Adicional %s', number),
                     'deductive': self.env._('Deductivo %s', number)}.get(
                         change_sudo.kind) or self.env._('Cambio %s', number)
            parts['details'].insert(0, label)
        return parts

    def copy_data(self, default=None):
        # CR-207, punto 8: la versión nueva del plan conserva el cambio del
        # que nació cada línea.
        vals_list = super().copy_data(default)
        previous = (default or {}).get('previous_line_id')
        for line, vals in zip(self, vals_list):
            if previous == line.id and line.change_id:
                vals['change_id'] = line.change_id.id
        return vals_list


class ConstructionContract(models.Model):
    _inherit = 'construction.contract'

    change_order_ids = fields.One2many('construction.change.order', 'contract_id',
                                       string='Cambios')
    amount_changes = fields.Monetary(
        string='Adicionales y deductivos', compute='_compute_amount_changes',
        help='Precio al cliente de los cambios aprobados del contrato.')

    @api.depends('change_order_ids.state', 'change_order_ids.amount_sale')
    def _compute_amount_changes(self):
        for contract in self:
            contract.amount_changes = sum(
                change.sale_currency_id._convert(
                    change.amount_sale, contract.currency_id, contract.company_id,
                    change.date or fields.Date.context_today(self))
                if change.sale_currency_id not in (contract.currency_id, change.env['res.currency'])
                else change.amount_sale
                for change in contract.change_order_ids if change.state == 'approved')


class ProjectTask(models.Model):
    _inherit = 'project.task'

    construction_contract_id = fields.Many2one(
        'construction.contract', string='Contrato', compute='_compute_construction_contract_id',
        help='Contrato de obra vigente (o en borrador) que cubre la unidad.')

    def _compute_construction_contract_id(self):
        Contract = self.env['construction.contract']
        for task in self:
            unit = task if task.construction_level == 'apartment' \
                else task.construction_apartment_task_id
            # Tarea nueva o sin unidad: sin contrato (y no la tarea vacía).
            unit_ids = unit._origin.ids
            task.construction_contract_id = Contract.search([
                ('task_ids', 'in', unit_ids), ('state', 'in', ('active', 'draft'))],
                order='state, id', limit=1) if unit_ids else Contract


class ConstructionChangeOrderLineStageOffer(models.Model):
    """Etapas que se ofrecen: las del perfil de la obra (paquete 1.16, M116-01)."""
    _name = 'construction.change.order.line'
    _inherit = ['construction.change.order.line', 'construction.stage.offer.mixin']
    _construction_stage_project_path = 'project_id'
