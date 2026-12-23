# -*- coding: utf-8 -*-
"""«Generar plan desde la receta» (v1.7, M17-04): una línea del plan por cada
recurso de la receta de cada tarea, con la cantidad por unidad multiplicada
por el metrado planificado de la tarea. Sirve a cualquier rubro; la
tipología de mueble sigue con «Generar plan»."""
from collections import defaultdict

from markupsafe import Markup

from odoo import Command, api, fields, models
from odoo.exceptions import UserError
from odoo.tools.misc import formatLang


class ConstructionPlanRecipeWizard(models.TransientModel):
    _name = 'construction.plan.recipe.wizard'
    _description = 'Generar plan desde la receta'
    _check_company_auto = True

    plan_id = fields.Many2one(
        'construction.resource.plan', string='Plan', required=True, check_company=True)
    company_id = fields.Many2one(related='plan_id.company_id', string='Compañía')
    project_id = fields.Many2one(related='plan_id.project_id', string='Obra')
    currency_id = fields.Many2one(related='plan_id.currency_id', string='Moneda')
    task_ids = fields.Many2many(
        'project.task', string='Niveles', check_company=True,
        domain="[('project_id', '=', project_id), "
               "('construction_execution_template_id', '!=', False)]",
        help='Vacío: todas las tareas de la obra con receta.')
    offered_stage_ids = fields.Many2many(
        'construction.stage', string='Etapas que ofrece la obra',
        compute='_compute_offered_stage_ids')
    stage_ids = fields.Many2many(
        'construction.stage', string='Etapas', domain="[('id', 'in', offered_stage_ids)]",
        default=lambda self: self.env['construction.stage']._offered_with_parents(),
        help='Los recursos sin etapa entran siempre.')
    mode = fields.Selection(
        [('replace', 'Reemplazar lo generado'), ('add', 'Agregar')], string='Si ya hay líneas',
        default='replace', required=True,
        help='Reemplazar borra antes las líneas generadas desde la receta en esas tareas '
             '(conserva las manuales); agregar las suma.')
    preview_html = fields.Html(string='Se creará', compute='_compute_preview', sanitize=False)

    @api.model
    def default_get(self, fields_list):
        res = super().default_get(fields_list)
        ctx = self.env.context
        if 'plan_id' in fields_list and not res.get('plan_id') \
                and ctx.get('active_model') == 'construction.resource.plan':
            res['plan_id'] = ctx.get('active_id')
        if 'stage_ids' in fields_list and not ctx.get('default_stage_ids'):
            plan = self.env['construction.resource.plan'].browse(
                res.get('plan_id') or ctx.get('default_plan_id') or [])
            res['stage_ids'] = [Command.set(
                self.env['construction.stage']._offered_with_parents(plan.project_id).ids)]
        return res

    @api.depends('plan_id')
    def _compute_offered_stage_ids(self):
        for wizard in self:
            wizard.offered_stage_ids = self.env['construction.stage']._offered_with_parents(
                wizard.plan_id.project_id)

    def _get_tasks(self):
        self.ensure_one()
        if self.task_ids:
            return self.task_ids.filtered('construction_execution_template_id')
        return self.env['project.task'].search([
            ('project_id', '=', self.plan_id.project_id.id),
            ('construction_execution_template_id', '!=', False)],
            order='construction_path, id')

    def _price(self, recipe_line, prices):
        if recipe_line.price_unit:
            return recipe_line.price_unit
        if recipe_line.resource_type in ('contract', 'labor') and recipe_line.activity_id:
            key = ('activity', recipe_line.activity_id.id)
            if key not in prices:
                prices[key] = recipe_line.activity_id._get_rate(self.plan_id.project_id)[0]
            return prices[key]
        return recipe_line._construction_default_cost()

    def _collect(self):
        """Valores de las líneas por crear y avisos (tareas sin metrado)."""
        self.ensure_one()
        plan = self.plan_id
        project = plan.project_id
        codes = set(self.env['construction.stage']._selected_codes(self.stage_ids, project))
        analytic = {str(project.account_id.id): 100.0} if project.account_id else False
        prices = {}
        vals_list, warnings = [], defaultdict(list)
        for task in self._get_tasks():
            if not task.construction_qty:
                warnings['no_qty'].append(task.display_name)
                continue
            for vals in self._task_line_values(task, codes, prices, warnings):
                vals['analytic_distribution'] = analytic
                vals_list.append(vals)
        return vals_list, warnings

    def _task_recipe_lines(self, task, codes, warnings):
        """Líneas de la receta de ``task`` que generan: las de las etapas
        elegidas, con su actividad si son de contrata o personal propio."""
        lines = self.env['construction.execution.template.line']
        for recipe_line in task.construction_execution_template_id.line_ids:
            if recipe_line.stage and recipe_line.stage not in codes:
                continue
            if recipe_line.resource_type in ('contract', 'labor') and not recipe_line.activity_id:
                # Se dice qué receta y qué línea (CREVAL v1.0, CR-04).
                warnings['no_activity'].append(recipe_line._construction_line_label())
                continue
            lines |= recipe_line
        return lines

    def _task_line_values(self, task, codes, prices, warnings):
        """Valores de las líneas del plan de ``task``."""
        return [self._prepare_line_vals(task, recipe_line, prices)
                for recipe_line in self._task_recipe_lines(task, codes, warnings)]

    def _prepare_line_vals(self, task, recipe_line, prices):
        """Línea del plan de un recurso de la receta en ``task``."""
        activity = recipe_line.activity_id
        return {
            'plan_id': self.plan_id.id,
            'task_id': task.id,
            'resource_type': recipe_line.resource_type,
            'resource_type_id': recipe_line.resource_type_id.id,
            'stage': recipe_line.stage or activity.stage or False,
            'product_id': (recipe_line.product_id or activity.product_id).id,
            'activity_id': activity.id,
            'product_uom_id': recipe_line.product_uom_id.id,
            'qty_planned': recipe_line.qty * task.construction_qty,
            'price_unit_planned': self._price(recipe_line, prices),
            'source': 'recipe',
            'source_ref': recipe_line.template_id.code,
        }

    @api.depends('plan_id', 'task_ids', 'stage_ids', 'mode')
    def _compute_preview(self):
        for wizard in self:
            if not wizard.plan_id:
                wizard.preview_html = False
                continue
            vals_list, warnings = wizard._collect()
            total = sum(v['qty_planned'] * v['price_unit_planned'] for v in vals_list)
            body = Markup('<p>%s</p>') % self.env._(
                '%(lines)s líneas en %(tasks)s niveles por %(amount)s.',
                lines=len(vals_list), tasks=len({v['task_id'] for v in vals_list}),
                amount=formatLang(self.env, total, currency_obj=wizard.currency_id))
            if warnings['no_qty']:
                body += Markup('<p class="text-warning">%s</p>') % self.env._(
                    'Sin cantidad presupuestada (no generan): %s',
                    ', '.join(warnings['no_qty'][:10]))
            if warnings['no_activity']:
                body += Markup('<p class="text-danger">%s</p>') % \
                    wizard._no_activity_message(warnings['no_activity'])
            wizard.preview_html = body

    def _no_activity_message(self, labels):
        labels = list(dict.fromkeys(labels))
        return self.env._(
            'Las líneas de contrata y de personal propio necesitan su actividad (driver). Falta '
            'en: %(lines)s%(more)s. Complete la actividad en la receta.',
            lines='; '.join(labels[:10]),
            more=self.env._(' y %s más', len(labels) - 10) if len(labels) > 10 else '')

    def action_generate(self):
        self.ensure_one()
        plan = self.plan_id
        plan._check_draft()
        tasks = self._get_tasks()
        if not tasks:
            raise UserError(self.env._(
                'No hay tareas con receta en la selección. Asigne la receta y la cantidad '
                'planificado a las partidas.'))
        vals_list, warnings = self._collect()
        if warnings['no_activity']:
            raise UserError(self._no_activity_message(warnings['no_activity']))
        predecessors = {}
        if self.mode == 'replace':
            # CR-23: también las copias de la versión anterior que vienen de
            # la receta; la línea nueva hereda su línea anterior.
            replaced = plan.line_ids.filtered(
                lambda l: l.task_id in tasks)._construction_recipe_generated()
            for line in replaced.filtered('previous_line_id'):
                predecessors.setdefault(line._construction_successor_key(), line.previous_line_id)
            # CR-31 (paquete 4 de CREVAL): la línea nueva conserva «Suministro
            # del cliente» de la que reemplaza (o de su línea anterior).
            client_supply = {line._construction_successor_key() for line in replaced
                             if line.is_client_supply or line.previous_line_id.is_client_supply}
            replaced.unlink()
            for vals in vals_list:
                key = (vals.get('task_id'), vals.get('resource_type'),
                       vals.get('product_id') or False, vals.get('activity_id') or False,
                       vals.get('stage') or False)
                previous = predecessors.pop(key, False)
                if previous:
                    vals['previous_line_id'] = previous.id
                if key in client_supply and not vals.get('is_client_supply'):
                    vals.update(is_client_supply=True, price_unit_planned=0.0)
        lines = self.env['construction.resource.plan.line'].with_context(
            construction_plan_generating=True).create(vals_list)
        lines._apply_analytic_rules()
        stages = self.env['construction.space.stage']._sync_from_plan(plan)
        plan.message_post(body=self.env._(
            'Plan generado desde la receta: %(lines)s líneas en %(tasks)s niveles y %(stages)s '
            'etapas en el cronograma.', lines=len(lines), tasks=len(lines.task_id),
            stages=len(stages)))
        return plan.action_view_lines()


class ConstructionPlanRecipeWizardCalc(models.TransientModel):
    """Forma de cálculo, moneda y fuente del APU (CREVAL v1.0, 6.1, 6.2 y 6.5)."""
    _inherit = 'construction.plan.recipe.wizard'

    def _prepare_line_vals(self, task, recipe_line, prices):
        vals = super()._prepare_line_vals(task, recipe_line, prices)
        vals.update(calc_method=recipe_line.calc_method, calc_pct=recipe_line.calc_pct,
                    calc_scope=recipe_line.calc_scope, calc_task_id=recipe_line.calc_task_id.id,
                    is_client_supply=recipe_line.is_client_supply)
        if recipe_line.is_client_supply:
            vals['price_unit_planned'] = 0.0
        company = self.plan_id.company_id or self.env.company
        if recipe_line.line_currency_id and recipe_line.line_currency_id != company.currency_id:
            vals.update(price_currency_id=recipe_line.line_currency_id.id,
                        price_unit_currency=recipe_line.price_unit)
        return vals

    def action_generate(self):
        """Con la fuente «Work Items de la venta» (6.2), las recetas enlazadas a
        un Work Item de la obra se toman de él antes de generar."""
        self.ensure_one()
        project = self.plan_id.project_id
        if project.construction_apu_source == 'work_item' and 'x_work_item' in self.env:
            recipes = self._get_tasks().construction_execution_template_id.filtered(
                'work_item_id')
            items = recipes._work_item_read(recipes.mapped('work_item_id'))
            recipes._check_work_item_sync(items)
            # Solo lo que cambió en la cotización; un cambio hecho en la receta
            # se resuelve antes con «Sincronizar con el Work Item».
            for recipe in recipes.filtered(lambda r: r.sync_state == 'work_item'):
                item = items[recipe.work_item_id]
                recipe._apply_work_item_to_template(item)
                recipe._mark_synced(item)
        return super().action_generate()


class ConstructionPlanRecipeWizardMode(models.TransientModel):
    """Modalidad de ejecución por partida (CREVAL v1.0, 6.4): en las
    modalidades de contrata, la mano de obra (y las herramientas) o la receta
    entera van en una sola línea de contrata."""
    _inherit = 'construction.plan.recipe.wizard'

    def _task_line_values(self, task, codes, prices, warnings):
        mode = task.construction_execution_mode or 'own'
        if mode == 'own':
            return super()._task_line_values(task, codes, prices, warnings)
        recipe = task.construction_execution_template_id
        lines = self._task_recipe_lines(task, codes, warnings)
        if mode == 'labor_contract':
            # La mano de obra propia y las herramientas por % de la mano de
            # obra pasan a la contrata; materiales, equipos y contratas de la
            # receta siguen en su línea.
            into_contract = lines.filtered(
                lambda l: l.resource_type == 'labor' or l.calc_method == 'pct_labor')
        else:
            # El % del costo directo de un grupo depende de otras partidas:
            # sigue en su línea.
            into_contract = lines.filtered(lambda l: l.calc_method != 'pct_group')
        own_activity = recipe.contract_activity_id or lines.filtered(
            lambda l: l.resource_type == 'contract')[:1].activity_id
        # Paquete 14, CR-110: la contrata elegida para la partida (pestaña
        # CONTRATAS de la hoja) manda sobre la de su receta.
        chosen_id, chosen_cost = (self.env.context.get('construction_contract_services')
                                  or {}).get(task.id, (False, 0.0))
        activity = self.env['construction.labor.activity'].browse(chosen_id or []) \
            or own_activity
        if not activity:
            warnings['no_activity'].append(self.env._(
                '%(recipe)s (modalidad «%(mode)s»: falta la actividad de la contrata)',
                recipe=recipe.code or recipe.name,
                mode=dict(task._fields['construction_execution_mode']._description_selection(
                    self.env))[mode]))
            return []
        if mode == 'labor_contract':
            # La línea de contrata de la receta es la misma contrata.
            into_contract |= lines.filtered(
                lambda l: l.resource_type == 'contract'
                and l.activity_id in (activity, own_activity))
        rest = lines - into_contract
        values = [self._prepare_line_vals(task, line, prices) for line in rest]
        labor_base = sum(line.qty * self._price(line, prices) for line in into_contract
                         if line.resource_type in ('labor', 'contract')
                         and line.calc_method not in ('pct_labor', 'pct_group'))
        unit_cost, detail = 0.0, []
        for line in into_contract:
            if line.calc_method == 'pct_labor':
                cost = line.calc_pct / 100.0 * labor_base
            else:
                cost = line.qty * self._price(line, prices)
            unit_cost += cost
            detail.append('%s: %s × %s = %s' % (
                line._construction_line_label(), round(line.qty, 6),
                round(self._price(line, prices), 4), round(cost, 4)))
        if not into_contract and not chosen_cost:
            return values
        unit_cost = chosen_cost or unit_cost
        qty = recipe.uom_id._compute_quantity(task.construction_qty, activity.uom_id) \
            if recipe.uom_id and activity.uom_id and recipe.uom_id != activity.uom_id \
            and recipe.uom_id._has_common_reference(activity.uom_id) else task.construction_qty
        # El costo es por unidad de la receta; en otra unidad, el mismo total.
        if qty and qty != task.construction_qty:
            unit_cost = unit_cost * task.construction_qty / qty
        values.append({
            'plan_id': self.plan_id.id,
            'task_id': task.id,
            'resource_type': 'contract',
            'resource_type_id': self.env['construction.resource.type']._default_for(
                'contract').id,
            'stage': activity._construction_stage_for(
                self.plan_id.project_id, into_contract[:1].stage),
            'product_id': activity.product_id.id,
            'activity_id': activity.id,
            'product_uom_id': activity.uom_id.id or recipe.uom_id.id,
            'qty_planned': qty,
            'price_unit_planned': unit_cost,
            'source': 'recipe',
            'source_ref': recipe.code,
            'construction_apu_detail': '\n'.join(detail) if mode == 'full_contract' else False,
        })
        return values
