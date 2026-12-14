# -*- coding: utf-8 -*-
"""Base de los asistentes de abastecimiento (W-02 a W-04): reciben la
selección del árbol (P-02) en el contexto, la expanden a sus descendientes y
filtran las líneas del plan vigente."""
from odoo import Command, api, fields, models

# Unidades «de medida»: se compran con decimales (m de tapacanto). Las demás
# (planchas, juegos, unidades) se redondean a entero hacia arriba (P-10).
MEASURE_UOMS = (
    'uom.product_uom_meter', 'uom.product_uom_kgm', 'uom.product_uom_litre',
    'uom.product_uom_square_meter', 'uom.product_uom_cubic_meter', 'uom.product_uom_hour',
)


class ConstructionPlanSupplyMixin(models.AbstractModel):
    _name = 'construction.plan.supply.mixin'
    _description = 'Selección del plan para los asistentes de abastecimiento'
    _check_company_auto = True

    plan_id = fields.Many2one(
        'construction.resource.plan', string='Plan', required=True, check_company=True,
        domain="[('state', 'in', ('approved', 'in_progress'))]")
    # CREVAL 8, CR-71: sin plan (asistente abierto desde el menú), la compañía
    # activa; con un relacionado al plan, el dominio de compañía del propio
    # campo «Plan» quedaba en «ninguna» y la lista salía vacía.
    company_id = fields.Many2one(
        'res.company', string='Compañía', compute='_compute_company_id')
    project_id = fields.Many2one(related='plan_id.project_id', string='Obra')
    currency_id = fields.Many2one(related='plan_id.currency_id', string='Moneda')
    task_ids = fields.Many2many(
        'project.task', string='Selección', check_company=True,
        domain="[('project_id', '=', project_id), ('construction_level', '!=', False)]",
        help='Niveles marcados en el árbol; incluyen todo lo que cuelga de ellos.')
    whole_project = fields.Boolean(string='Toda la obra')
    offered_stage_ids = fields.Many2many(
        'construction.stage', string='Etapas que ofrece la obra',
        compute='_compute_offered_stage_ids')
    stage_ids = fields.Many2many(
        'construction.stage', string='Etapas', domain="[('id', 'in', offered_stage_ids)]",
        default=lambda self: self.env['construction.stage']._offered_with_parents(),
        help='Etapas del catálogo que entran en la selección.')

    @api.depends('plan_id')
    @api.depends_context('company')
    def _compute_company_id(self):
        for wizard in self:
            wizard.company_id = wizard.plan_id.company_id or self.env.company

    @api.onchange('task_ids')
    def _onchange_task_ids_whole_project(self):
        """CR-71: «Toda la obra» sigue a la «Selección»; así no queda una
        selección que el asistente ignora."""
        self.whole_project = not self.task_ids

    @api.onchange('whole_project')
    def _onchange_whole_project_selection(self):
        if self.whole_project and self.task_ids:
            self.task_ids = [Command.clear()]

    @api.model
    def default_get(self, fields_list):
        res = super().default_get(fields_list)
        ctx = self.env.context
        plan_id = ctx.get('default_plan_id') or (
            ctx.get('active_model') == 'construction.resource.plan' and ctx.get('active_id'))
        if plan_id and 'plan_id' in fields_list:
            res['plan_id'] = plan_id
            self.env['construction.resource.plan'].browse(plan_id)._check_supply_wizard_state()
        task_ids = [i for i in ctx.get('construction_selection_task_ids') or [] if i]
        if 'task_ids' in fields_list and task_ids:
            res['task_ids'] = [Command.set(task_ids)]
        if 'whole_project' in fields_list:
            res['whole_project'] = bool(ctx.get('construction_selection_project')) or not task_ids
        # Etapas marcadas en el cronograma (P-15): solo esas quedan activas.
        stages = ctx.get('construction_selection_stages') or []
        if stages and 'stage_ids' in fields_list:
            res['stage_ids'] = [Command.set(self.env['construction.stage'].search(
                [('code', 'in', stages)]).ids)]
        elif 'stage_ids' in fields_list:
            # Solo las etapas del perfil de la obra del plan (paquete 14, CR-118).
            plan = self.env['construction.resource.plan'].browse(plan_id or [])
            res['stage_ids'] = [Command.set(
                self.env['construction.stage']._offered_with_parents(plan.project_id).ids)]
        return res

    @api.depends('plan_id')
    def _compute_offered_stage_ids(self):
        for wizard in self:
            wizard.offered_stage_ids = self.env['construction.stage']._offered_with_parents(
                wizard.plan_id.project_id)

    @api.onchange('plan_id')
    def _onchange_plan_id_stages(self):
        """Al elegir otro plan, las etapas de su obra (paquete 14, CR-118)."""
        if self.stage_ids - self.offered_stage_ids or not self.stage_ids:
            self.stage_ids = self.offered_stage_ids

    def _get_stages(self):
        self.ensure_one()
        return self.env['construction.stage']._selected_codes(
            self.stage_ids, self.plan_id.project_id)

    def _get_selected_tasks(self):
        """Tareas de la selección con sus descendientes; ``None`` = toda la obra."""
        self.ensure_one()
        if self.whole_project or not self.task_ids:
            return None
        return self.env['project.task'].search([
            ('id', 'child_of', self.task_ids.ids),
            ('project_id', '=', self.project_id.id)])

    def _get_selected_lines(self, domain=None):
        self.ensure_one()
        PlanLine = self.env['construction.resource.plan.line']
        if not self.plan_id:
            return PlanLine
        # Las herramientas y gastos por porcentaje (CREVAL v1.0, 6.1) no se
        # piden, no se compran ni se asignan.
        domain = [('plan_id', '=', self.plan_id.id),
                  ('stage', 'in', self._get_stages()),
                  ('calc_method', 'not in', ('pct_labor', 'pct_group')),
                  # Lo que entrega el cliente no se compra ni se pide (CR-06).
                  ('is_client_supply', '=', False)] + (domain or [])
        tasks = self._get_selected_tasks()
        if tasks is not None:
            domain.append(('task_id', 'in', tasks.ids))
        return PlanLine.search(domain)

    @api.model
    def _is_whole_uom(self, uom):
        for xmlid in MEASURE_UOMS:
            measure = self.env.ref(xmlid, raise_if_not_found=False)
            if measure and uom._has_common_reference(measure):
                return False
        return True

    def _get_selection_label(self):
        self.ensure_one()
        if self.whole_project or not self.task_ids:
            return self.env._('Toda la obra')
        names = self.task_ids.mapped('display_name')
        return ', '.join(names[:5]) + (' …' if len(names) > 5 else '')
