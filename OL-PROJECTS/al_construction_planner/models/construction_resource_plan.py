# -*- coding: utf-8 -*-
from collections import defaultdict
from datetime import timedelta

from lxml import etree
from markupsafe import Markup

from odoo import api, fields, models
from odoo.exceptions import UserError, ValidationError
from odoo.tools import float_compare, split_every
from odoo.tools.misc import formatLang

from .common import (
    DRIVER_TYPES, PLAN_APPROVER_GROUPS, PLAN_PLANNER_GROUP, RESOURCE_TYPES, stage_group_selection,
    stage_selection,
)
from odoo.addons.al_construction_planner.models.common import PLAN_FORCE, PROGRESS_FORCE

PLAN_STATES = [
    ('draft', 'Borrador'),
    ('to_approve', 'En aprobación'),
    ('approved', 'Aprobado'),
    ('in_progress', 'En ejecución'),
    ('closed', 'Cerrado'),
    ('replaced', 'Reemplazado'),
    ('cancel', 'Cancelado'),
]
# Estados en los que el plan es el vigente de la obra.
OPEN_STATES = ('approved', 'in_progress')
# Estados de una versión en preparación.
DRAFT_STATES = ('draft', 'to_approve')


class ConstructionResourcePlan(models.Model):
    """Plan de recursos de una obra (una versión). Sus líneas cuelgan de los
    niveles de la obra y se acumulan hacia arriba en el árbol."""
    _name = 'construction.resource.plan'
    _description = 'Plan de recursos de obra'
    _inherit = ['mail.thread', 'mail.activity.mixin', 'tier.validation',
                'construction.responsibles.mixin']
    _order = 'project_id, version desc'
    _check_company_auto = True
    # M125-05: en un campo de plan también se busca por el nombre de la obra.
    _rec_names_search = ['name', 'project_id.name']
    # Aprobación multinivel (OCA base_tier_validation), mismo patrón que
    # al_construction_material_request: las revisiones se piden con
    # «Solicitar aprobación» y la última aprobación pasa el plan a «Aprobado».
    _state_from = ['draft', 'to_approve']
    _state_to = ['approved']
    _cancel_state = 'cancel'
    _tier_validation_manual_config = False

    name = fields.Char(string='Número', required=True, readonly=True, copy=False, default='/')
    # Paquete 1.20, M120-03: las funciones de nivel de la plantilla de la obra,
    # para mostrar en las líneas solo las columnas de los niveles que tiene.
    construction_level_functions = fields.Char(compute='_compute_construction_level_functions')
    # M120-08: opciones de «Programar ▾» y «Ejecutar ▾» de la cabecera.
    construction_header_actions = fields.Json(compute='_compute_construction_header_actions')
    # M120-05: los tipos de recurso del perfil de la obra (montos y políticas).
    construction_resource_type_codes = fields.Char(
        compute='_compute_construction_resource_type_codes')
    project_id = fields.Many2one(
        'project.project', string='Obra', required=True, index=True, check_company=True,
        domain=[('is_construction_site', '=', True)], tracking=True)
    company_id = fields.Many2one(
        'res.company', string='Compañía', required=True, index=True, store=True,
        compute='_compute_company_id', precompute=True, readonly=False,
        default=lambda self: self.env.company,
        help='La de la obra; si la obra es compartida entre compañías, la activa al crearlo.')
    currency_id = fields.Many2one(
        related='company_id.currency_id', string='Moneda', store=True)
    user_id = fields.Many2one(
        'res.users', string='Responsable', required=True, default=lambda self: self.env.user,
        tracking=True)
    version = fields.Integer(string='Versión', default=1, readonly=True, copy=False)
    parent_id = fields.Many2one(
        'construction.resource.plan', string='Versión anterior', readonly=True, copy=False,
        check_company=True)
    replan_reason = fields.Text(string='Motivo de la versión', tracking=True)
    state = fields.Selection(
        PLAN_STATES, string='Estado', required=True, default='draft', tracking=True, copy=False)
    can_cancel_open = fields.Boolean(
        string='Puede cancelar en ejecución', compute='_compute_can_cancel_open',
        help='La compañía permite cancelar planes aprobados o en ejecución y el usuario está '
             'en el grupo que lo hace (Ajustes ‣ Planificación de obra).')
    date_start = fields.Date(string='Inicio', required=True, tracking=True)
    date_end = fields.Date(string='Fin', required=True, tracking=True)
    exceed_policy = fields.Selection(
        [('warn', 'Solo alerta'), ('approval', 'Aprobación adicional'), ('block', 'Bloquear')],
        string='Si se excede el saldo', required=True, default='approval', tracking=True,
        help='Qué pasa cuando un documento pide más de lo que queda en el plan.')
    exceed_tolerance = fields.Float(
        string='Tolerancia (%)', digits=(5, 2), default=0.0,
        help='Exceso permitido sobre el saldo antes de aplicar la política.')
    lead_days_material = fields.Integer(
        string='Anticipación de material (días)', default=7,
        help='Días antes del inicio de la tarea en que se necesita el material.')
    lead_days_contract = fields.Integer(string='Anticipación de contrata (días)', default=3)
    lead_days_production = fields.Integer(string='Anticipación de producción (días)', default=7)
    line_ids = fields.One2many(
        'construction.resource.plan.line', 'plan_id', string='Líneas', copy=True)
    line_count = fields.Integer(string='Nº de líneas', compute='_compute_amounts', store=True)
    allocation_ids = fields.One2many(
        'construction.resource.plan.allocation', 'plan_id', string='Asignaciones')
    allocation_count = fields.Integer(
        string='Nº de asignaciones', compute='_compute_allocation_count')
    amount_material = fields.Monetary(
        string='Material', compute='_compute_amounts', store=True, currency_field='currency_id')
    amount_service = fields.Monetary(
        string='Servicios', compute='_compute_amounts', store=True, currency_field='currency_id')
    amount_contract = fields.Monetary(
        string='Contratas', compute='_compute_amounts', store=True, currency_field='currency_id')
    amount_labor = fields.Monetary(
        string='Personal propio', compute='_compute_amounts', store=True,
        currency_field='currency_id')
    amount_production = fields.Monetary(
        string='Producción', compute='_compute_amounts', store=True,
        currency_field='currency_id')
    amount_equipment = fields.Monetary(
        string='Equipos', compute='_compute_amounts', store=True,
        currency_field='currency_id')
    amount_total = fields.Monetary(
        string='Planificado', compute='_compute_amounts', store=True,
        currency_field='currency_id')
    unstaged_line_count = fields.Integer(
        string='Líneas sin etapa', compute='_compute_warnings')
    unpriced_line_count = fields.Integer(
        string='Líneas sin costo', compute='_compute_warnings')
    amount_budgeted = fields.Monetary(
        string='Presupuesto', compute='_compute_execution', currency_field='currency_id',
        help='Monto congelado en las líneas al aprobar el plan; en una versión en '
             'preparación, el de la versión vigente.')
    amount_committed = fields.Monetary(
        string='Comprometido', compute='_compute_execution', currency_field='currency_id')
    amount_actual = fields.Monetary(
        string='Real', compute='_compute_execution', currency_field='currency_id')
    amount_remaining = fields.Monetary(
        string='Saldo', compute='_compute_execution', currency_field='currency_id',
        help='Planificado menos comprometido menos real.')
    stage_summary_html = fields.Html(
        string='Resumen por etapa', compute='_compute_stage_summary_html', sanitize=False)
    control_html = fields.Html(
        string='Análisis de control', compute='_compute_control_html', sanitize=False,
        help='Planificado, comprometido, real, saldo y % ejecutado por etapa y tipo de '
             'recurso (P-13).')
    version_count = fields.Integer(string='Versiones', compute='_compute_version_count')
    date_approved = fields.Datetime(string='Aprobado el', readonly=True, copy=False)
    date_closed = fields.Date(string='Cerrado el', readonly=True, copy=False)

    def _compute_allocation_count(self):
        counts = dict(self.env['construction.resource.plan.allocation']._read_group(
            [('plan_id', 'in', self.ids)], ['plan_id'], ['__count']))
        for plan in self:
            plan.allocation_count = counts.get(plan, 0)

    @api.depends('project_id')
    def _compute_company_id(self):
        for record in self:
            record.company_id = (record.project_id.company_id or record.company_id
                                 or self.env.company)

    @api.depends('line_ids.amount_planned', 'line_ids.resource_type')
    def _compute_amounts(self):
        Line = self.env['construction.resource.plan.line']
        totals = {}
        if self.ids:
            for plan, rtype, amount, count in Line._read_group(
                    [('plan_id', 'in', self.ids)], groupby=['plan_id', 'resource_type'],
                    aggregates=['amount_planned:sum', '__count']):
                totals.setdefault(plan.id, {})[rtype] = (amount, count)
        for plan in self:
            data = totals.get(plan.id, {})
            if not plan.id or not data:
                # Registro nuevo o sin líneas en BD: suma en memoria.
                data = {}
                for line in plan.line_ids:
                    amount, count = data.get(line.resource_type, (0.0, 0))
                    data[line.resource_type] = (amount + line.amount_planned, count + 1)
            plan.amount_material = data.get('material', (0.0, 0))[0]
            plan.amount_service = data.get('service', (0.0, 0))[0]
            plan.amount_contract = data.get('contract', (0.0, 0))[0]
            plan.amount_labor = data.get('labor', (0.0, 0))[0]
            plan.amount_production = data.get('production', (0.0, 0))[0]
            plan.amount_equipment = data.get('equipment', (0.0, 0))[0]
            plan.amount_total = sum(amount for amount, _count in data.values())
            plan.line_count = sum(count for _amount, count in data.values())

    def _compute_warnings(self):
        Line = self.env['construction.resource.plan.line']
        unstaged = dict(Line._read_group(
            [('plan_id', 'in', self.ids), ('stage', '=', False)], ['plan_id'], ['__count']))
        # «= False» en un número da «IN (0) OR IS NULL»; «= 0» (solo o con
        # «|») deja fuera los costos vacíos de las líneas manuales.
        unpriced = dict(Line._read_group(
            [('plan_id', 'in', self.ids), ('price_unit_planned', '=', False),
             ('is_client_supply', '=', False)], ['plan_id'],
            ['__count']))
        for plan in self:
            plan.unstaged_line_count = unstaged.get(plan, 0)
            plan.unpriced_line_count = unpriced.get(plan, 0)

    def _get_stage_amounts(self):
        """Montos por etapa del plan: {etapa: {columna: monto}}. La etapa
        vacía (False) es «Sin etapa». Comprometido y real salen de
        ``construction.resource.plan.line._get_execution_amounts`` (cero
        hasta las fases de asignaciones, contratas y producción)."""
        self.ensure_one()
        Line = self.env['construction.resource.plan.line']
        stages = defaultdict(lambda: dict.fromkeys(
            ('material', 'contract', 'planned', 'budgeted', 'committed', 'actual'), 0.0))
        if not self.id:
            return stages
        for stage, rtype, planned in Line._read_group(
                [('plan_id', '=', self.id)], groupby=['stage', 'resource_type'],
                aggregates=['amount_planned:sum']):
            data = stages[stage]
            # «Contrata» reúne la mano de obra (contrata y personal propio).
            column = 'contract' if rtype in ('contract', 'labor') else 'material'
            data[column] += planned
            data['planned'] += planned
        # Presupuesto: el de este plan si ya se aprobó; en una versión en
        # preparación, el de la versión vigente (la diferencia es lo que
        # cambia la versión nueva).
        budget_plan = self if self.date_approved else self.parent_id.filtered('date_approved')
        if budget_plan:
            for stage, budgeted in Line._read_group(
                    [('plan_id', '=', budget_plan.id)], groupby=['stage'],
                    aggregates=['amount_budgeted:sum']):
                stages[stage]['budgeted'] += budgeted
        for stage, (committed, actual) in self.line_ids._get_execution_amounts().items():
            stages[stage]['committed'] += committed
            stages[stage]['actual'] += actual
        return stages

    @api.depends('line_ids.amount_planned', 'line_ids.amount_budgeted')
    def _compute_execution(self):
        for plan in self:
            stages = plan._get_stage_amounts()
            plan.amount_budgeted = sum(d['budgeted'] for d in stages.values())
            plan.amount_committed = sum(d['committed'] for d in stages.values())
            plan.amount_actual = sum(d['actual'] for d in stages.values())
            plan.amount_remaining = (plan.amount_total - plan.amount_committed
                                     - plan.amount_actual)

    @api.depends('line_ids.amount_planned', 'line_ids.amount_budgeted', 'line_ids.stage',
                 'parent_id.line_ids.amount_budgeted')
    def _compute_stage_summary_html(self):
        """Resumen por etapa (P-03): material, contrata, planificado,
        presupuesto, diferencia, comprometido, real y saldo."""
        headers = [self.env._('Etapa'), self.env._('Material'), self.env._('Contrata'),
                   self.env._('Planificado'), self.env._('Presupuesto'),
                   self.env._('Diferencia'), self.env._('Comprometido'), self.env._('Real'),
                   self.env._('Saldo')]
        keys = ('material', 'contract', 'planned', 'budgeted', 'committed', 'actual')
        for plan in self:
            stages = plan._get_stage_amounts()
            if not stages:
                plan.stage_summary_html = False
                continue

            def fmt(value):
                return formatLang(plan.env, value, digits=2) if value else '—'

            # En el orden del árbol de etapas: cada etapa padre con la suma de
            # sus sub etapas y, debajo, las sub etapas (v1.8, M18-02).
            rows, total = [], dict.fromkeys(keys, 0.0)
            for node in self.env['construction.stage']._get_tree(active_only=False):
                present = [code for code in node['leaves'] if code in stages]
                if not present:
                    continue
                data = {key: sum(stages[code][key] for code in present) for key in keys}
                if node['leaf']:
                    for key in total:
                        total[key] += data[key]
                rows.append((node['label'], data, '', node['depth'], not node['leaf']))
            if False in stages:
                data = stages[False]
                for key in total:
                    total[key] += data[key]
                rows.append((self.env._('Sin etapa'), data, 'table-danger', 0, False))
            rows.append((self.env._('Total'), total, 'fw-bold', 0, False))
            body = Markup('')
            for label, data, row_class, depth, is_group in rows:
                remaining = data['planned'] - data['committed'] - data['actual']
                cells = [data['material'], data['contract'], data['planned'], data['budgeted'],
                         data['planned'] - data['budgeted'], data['committed'], data['actual'],
                         remaining]
                if is_group:
                    row_class = 'fw-bold table-light'
                body += Markup('<tr class="%s"><td style="padding-left: %spx">%s</td>%s</tr>') % (
                    row_class, 4 + 16 * depth, label,
                    Markup('').join(Markup('<td class="text-end">%s</td>') % fmt(value)
                                    for value in cells))
            head = Markup('').join(
                Markup('<th class="%s">%s</th>') % ('' if i == 0 else 'text-end', h)
                for i, h in enumerate(headers))
            plan.stage_summary_html = Markup(
                '<table class="table table-sm o_construction_stage_summary">'
                '<thead><tr>%s</tr></thead><tbody>%s</tbody></table>') % (head, body)

    def _get_control_data(self):
        """Análisis de control (P-13): {(etapa, tipo de recurso del catálogo):
        {planned, committed, actual}} con los montos guardados en las líneas."""
        self.ensure_one()
        result = {}
        if not self.id:
            return result
        for stage, rtype, planned, committed, actual in self.env[
                'construction.resource.plan.line']._read_group(
                [('plan_id', '=', self.id)], groupby=['stage', 'resource_type_id'],
                aggregates=['amount_planned:sum', 'amount_committed:sum', 'amount_actual:sum']):
            result[(stage, rtype)] = {
                'planned': planned, 'committed': committed, 'actual': actual}
        return result

    @api.depends('line_ids.amount_planned', 'line_ids.amount_committed',
                 'line_ids.amount_actual')
    def _compute_control_html(self):
        """Tabla P-13: etapa › tipo de recurso con planificado, comprometido,
        real, saldo y % ejecutado (real entre planificado)."""
        headers = [self.env._('Etapa › Tipo de recurso'), self.env._('Planificado'),
                   self.env._('Comprometido'), self.env._('Real'), self.env._('Saldo'),
                   self.env._('% ejecutado')]
        for plan in self:
            data = plan._get_control_data()
            if not data:
                plan.control_html = False
                continue

            def cells(values):
                remaining = values['planned'] - values['committed'] - values['actual']
                pct = values['actual'] / values['planned'] if values['planned'] else 0.0
                amounts = [values['planned'], values['committed'], values['actual'], remaining]
                return Markup('').join(
                    Markup('<td class="text-end">%s</td>') % (
                        formatLang(plan.env, value, digits=2) if value else '—')
                    for value in amounts) + Markup('<td class="text-end">%s %%</td>') % (
                        formatLang(plan.env, pct * 100, digits=1))

            def add(total, values):
                for key in ('planned', 'committed', 'actual'):
                    total[key] += values[key]

            body = Markup('')
            grand = dict.fromkeys(('planned', 'committed', 'actual'), 0.0)
            # Árbol de etapas (v1.8, M18-02): etapa padre con su subtotal,
            # sub etapas y, en cada una, sus tipos de recurso.
            nodes = [(node['label'], node['leaves'], node['depth'], node['leaf'])
                     for node in self.env['construction.stage']._get_tree(active_only=False)]
            nodes.append((self.env._('Sin etapa'), [False], 0, True))
            for label, leaves, depth, is_leaf in nodes:
                rows = [(rtype, values) for (st, rtype), values in data.items() if st in leaves]
                if not rows:
                    continue
                subtotal = dict.fromkeys(('planned', 'committed', 'actual'), 0.0)
                for _rtype, values in rows:
                    add(subtotal, values)
                if not is_leaf:
                    body += Markup(
                        '<tr class="fw-bold table-light"><td style="padding-left: %spx">%s</td>'
                        '%s</tr>') % (4 + 16 * depth, label, cells(subtotal))
                    continue
                add(grand, subtotal)
                body += Markup('<tr class="fw-bold%s"><td style="padding-left: %spx">%s</td>'
                               '%s</tr>') % (
                    '' if leaves != [False] else ' table-danger', 4 + 16 * depth, label,
                    cells(subtotal))
                for rtype, values in sorted(rows, key=lambda r: (r[0].sequence, r[0].id)):
                    body += Markup('<tr><td style="padding-left: %spx">%s</td>%s</tr>') % (
                        20 + 16 * depth, rtype.name or self.env._('Sin tipo'), cells(values))
            body += Markup('<tr class="fw-bold table-active"><td>%s</td>%s</tr>') % (
                self.env._('Total obra'), cells(grand))
            head = Markup('').join(
                Markup('<th class="%s">%s</th>') % ('' if i == 0 else 'text-end', h)
                for i, h in enumerate(headers))
            plan.control_html = Markup(
                '<table class="table table-sm o_construction_control">'
                '<thead><tr>%s</tr></thead><tbody>%s</tbody></table>') % (head, body)

    def action_refresh_control(self):
        """«Actualizar control»: recalcula el estado y los montos de las líneas."""
        self.line_ids._refresh_control()
        return True

    def action_open_control_analysis(self):
        """Análisis de control (P-13) del plan en pivote y gráfico."""
        self.ensure_one()
        self.line_ids._refresh_control()
        action = self.env['ir.actions.act_window']._for_xml_id(
            'al_construction_planner.action_construction_plan_control')
        action['name'] = self.env._('Análisis de control · %s', self.display_name)
        action['domain'] = [('plan_id', '=', self.id)]
        # Filas por los niveles de la plantilla hasta el nivel con etapas
        # (piso › departamento › ambiente); con «APU en cualquier nivel», hasta
        # el nivel más profundo (especialidad › sub-especialidad › partida ›
        # subpartidas; paquete 1.16, M116-11).
        template = self.project_id.construction_level_template_id
        lines = template.line_ids.sorted(lambda l: (l.sequence, l.id))
        depth = len(lines) if template.apu_any_level and lines else next(
            (index for index, line in enumerate(lines, start=1) if line.role == 'space'), 3)
        action['context'] = {
            'pivot_row_groupby': ['level_%s_id' % depth for depth in range(1, min(depth, 6) + 1)],
            'pivot_column_groupby': ['resource_type_id'],
            'pivot_measures': ['amount_planned', 'amount_baseline', 'amount_committed',
                               'amount_actual', 'amount_deviation'],
        }
        return action

    def _compute_version_count(self):
        counts = dict(self.with_context(active_test=False)._read_group(
            [('project_id', 'in', self.project_id.ids)], ['project_id'], ['__count']))
        for plan in self:
            plan.version_count = counts.get(plan.project_id, 0)

    @api.constrains('parent_id', 'replan_reason')
    def _check_replan_reason(self):
        for plan in self:
            if plan.parent_id and not (plan.replan_reason or '').strip():
                raise ValidationError(self.env._(
                    'Una versión nueva del plan necesita su motivo.'))

    @api.constrains('project_id', 'state')
    def _check_single_version(self):
        """Por obra: una sola versión vigente (aprobada o en ejecución) y una
        sola en preparación (borrador o en aprobación)."""
        for plan in self:
            for states in (OPEN_STATES, DRAFT_STATES):
                if plan.state in states and self.search_count([
                        ('project_id', '=', plan.project_id.id),
                        ('state', 'in', states), ('id', '!=', plan.id)]):
                    raise ValidationError(self.env._(
                        'La obra %s ya tiene un plan %s.', plan.project_id.display_name,
                        'vigente' if states == OPEN_STATES else 'en preparación'))

    @api.constrains('date_start', 'date_end')
    def _check_dates(self):
        for plan in self:
            if plan.date_start and plan.date_end and plan.date_start > plan.date_end:
                raise ValidationError(self.env._('El plan termina antes de empezar.'))

    @api.onchange('project_id')
    def _onchange_project_id(self):
        project = self.project_id
        if project:
            self.date_start = self.date_start or project.date_start or fields.Date.context_today(self)
            self.date_end = self.date_end or project.date or (
                self.date_start + timedelta(days=90))

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            project = self.env['project.project'].browse(vals.get('project_id'))
            last = self.with_context(active_test=False).search(
                [('project_id', '=', project.id)], order='version desc', limit=1) \
                if project else self.browse()
            if project and 'version' not in vals:
                vals['version'] = (last.version or 0) + 1
            if vals.get('name', '/') == '/':
                previous = self.browse(vals.get('parent_id')) or last
                vals['name'] = self._construction_plan_number(
                    project, previous, vals.get('version') or 1) \
                    or self.env['ir.sequence'].next_by_code('construction.resource.plan') or '/'
            if project:
                vals.setdefault('date_start', project.date_start or fields.Date.context_today(self))
                vals.setdefault('date_end', project.date or fields.Date.to_date(
                    vals['date_start']) + timedelta(days=90))
        return super().create(vals_list)

    @api.model
    def _construction_plan_number(self, project, previous, version):
        """Paquete 21 de CREVAL, CR-165: «<código de la obra>-PL-v<versión>».
        Las versiones de un plan comparten el número: una versión nueva solo
        cambia la versión, y la de un plan anterior al paquete conserva su
        número de secuencia. Vacío: el plan toma la secuencia."""
        # sudo: quien planifica puede no leer la ficha de la obra; solo se lee
        # su código y el ajuste de su compañía.
        project_sudo = project.sudo()
        if not project_sudo or not project_sudo._construction_numbers_documents():
            return False
        if previous and not previous._construction_has_version_number():
            return previous.name
        base = previous.name[:-len('v%s' % previous.version)] if previous \
            else project_sudo._construction_document_prefix('PL')
        return '%sv%s' % (base, version)

    def _construction_has_version_number(self):
        """¿El número ya dice la versión («…-PL-v2»)?"""
        self.ensure_one()
        return (self.name or '').endswith('-PL-v%s' % self.version)

    # Lo que escribe en el plan quien ejecuta sin planificar (CREVAL v1.0,
    # capítulo 5): el paso a «En ejecución» al lanzar un documento.
    _EXEC_WRITABLE = {'state'}

    def _check_plan_planner(self, vals=None):
        """Editar un plan en borrador, o los datos de un plan aprobado, es de
        Plan: planificador; Ejecución solo lo pasa a «En ejecución»."""
        if self.env.su or self.env.context.get('construction_plan_force') is PLAN_FORCE \
                or self.env.user.has_group(PLAN_PLANNER_GROUP):
            return
        # Sin permiso de escritura, el error de acceso de siempre.
        self.check_access('write')
        if vals is not None and set(vals) <= self._EXEC_WRITABLE \
                and all(plan.state != 'draft' for plan in self) \
                and self._construction_state_step_allowed(vals.get('state')):
            return
        raise UserError(self.env._(
            'Edita el plan de recursos quien planifica (grupo Plan: planificador).'))

    def _construction_state_step_allowed(self, state):
        """Pasos de estado de quien no planifica, sobre un plan que ya no
        está en borrador. Ejecución solo lo pasa de «Aprobado» a «En
        ejecución»; cerrar y devolver a borrador es de quien aprueba planes;
        cancelar uno vigente, del grupo que fija la compañía. «Reemplazado» y
        el rechazo de una revisión los escribe el sistema (sudo). Antes
        bastaba poder escribir el plan para poner cualquier estado."""
        if state == 'in_progress':
            return all(plan.state == 'approved' for plan in self)
        if self.env.user.has_groups(PLAN_APPROVER_GROUPS):
            return True
        if state == 'cancel':
            return all(plan.state in OPEN_STATES and plan._construction_cancel_open_allowed()
                       for plan in self)
        return False

    def write(self, vals):
        self._check_plan_planner(vals)
        res = super().write(vals)
        # El estado de las líneas sigue al plan (cancelada) y la tolerancia
        # decide cuándo una línea está excedida.
        if {'state', 'exceed_tolerance'} & set(vals):
            self.line_ids._refresh_control()
        return res

    @api.ondelete(at_uninstall=False)
    def _unlink_except_approved(self):
        if any(plan.state not in ('draft', 'cancel') for plan in self):
            raise UserError(self.env._(
                'Solo se elimina un plan en borrador o cancelado: los aprobados quedan como '
                'historia de la obra.'))

    @api.depends('name', 'project_id', 'version')
    @api.depends_context('construction_plan_short_name')
    def _compute_display_name(self):
        """Paquete 1.25, M125-05: «número · vN · obra», para reconocer el plan
        en cualquier campo, lista o mensaje. Donde la pantalla ya muestra la
        obra, el contexto ``construction_plan_short_name`` deja «número · vN».
        Paquete 21, CR-165: el número con el código de la obra ya dice la obra
        y la versión: «número · obra sin su código»."""
        short = self.env.context.get('construction_plan_short_name')
        for plan in self:
            if not plan.name:
                plan.display_name = ''
                continue
            label = plan._construction_short_name()
            # Solo el nombre de la obra del plan: quien ve el plan puede no
            # tener acceso a la ficha de la obra (planta, almacén).
            project_sudo = plan.project_id.sudo()
            site = project_sudo._construction_name_without_code() \
                if project_sudo and plan._construction_has_version_number() \
                else project_sudo.display_name
            plan.display_name = label if short or not project_sudo \
                else '%s · %s' % (label, site)

    def _construction_short_name(self):
        """«número · vN»: el nombre del plan sin la obra (M125-05). El número
        que ya dice la versión va solo (paquete 21, CR-165)."""
        self.ensure_one()
        if self._construction_has_version_number():
            return self.name
        return '%s · v%s' % (self.name, self.version) if self.name else ''

    # ------------------------------------------------------------------
    # Acciones
    # ------------------------------------------------------------------
    def _check_draft(self):
        for plan in self:
            if plan.state != 'draft':
                raise UserError(self.env._(
                    'El plan %s ya no está en borrador: créele una versión nueva.', plan.name))

    def action_open_recipe_wizard(self):
        self.ensure_one()
        self._check_draft()
        return {
            'type': 'ir.actions.act_window',
            'name': self.env._('Generar plan desde la receta'),
            'res_model': 'construction.plan.recipe.wizard',
            'view_mode': 'form',
            'target': 'new',
            'context': {'default_plan_id': self.id},
        }

    def _check_state(self, allowed):
        if any(plan.state not in allowed for plan in self):
            raise UserError(self.env._(
                'La acción no está permitida en el estado actual del plan.'))

    def _get_approval_issues(self):
        """Motivos que impiden pedir la aprobación, con las líneas afectadas."""
        self.ensure_one()
        issues = []
        lines = self.line_ids.filtered(lambda l: l.line_state != 'cancel')
        if not lines:
            issues.append(self.env._('El plan no tiene líneas.'))
        checks = [
            (lines.filtered(lambda l: not l.stage), self.env._('Líneas sin etapa')),
            (lines.filtered(lambda l: l.qty_planned and not l.price_unit_planned
                            and not l.is_client_supply),
             self.env._('Líneas sin costo (aplique el costo con «Aplicar costo»)')),
            (lines.filtered(lambda l: l.resource_type in ('contract', 'labor')
                            and not l.activity_id),
             self.env._('Contratas sin actividad')),
        ]
        if not self.project_id.account_id:
            checks.append((lines.filtered(lambda l: not l.analytic_distribution),
                           self.env._('Líneas sin distribución analítica (la obra no tiene '
                                      'cuenta analítica)')))
        for faulty, title in checks:
            if faulty:
                issues.append('%s: %s\n%s' % (title, len(faulty), faulty._get_issue_summary()))
        return issues

    def action_apply_analytic_rules(self):
        """Vuelve a aplicar las reglas analíticas a las líneas del plan en
        preparación (etapa, partida y área: v1.5, M15-12)."""
        for plan in self:
            plan._check_draft()
            plan.line_ids._apply_analytic_rules()
        return True

    def action_request_approval(self):
        """Pide las revisiones que apliquen; si ninguna regla aplica, aprueba
        directamente."""
        self._check_state(('draft',))
        self.project_id._construction_check_manager()
        for plan in self:
            issues = plan._get_approval_issues()
            if issues:
                raise UserError(self.env._(
                    'El plan %(plan)s no se puede enviar a aprobación:\n\n%(issues)s',
                    plan=plan.display_name, issues='\n'.join(issues)))
        self.write({'state': 'to_approve'})
        for plan in self:
            reviews = plan.request_validation() if plan.need_validation else False
            if not reviews:
                plan._write_approved()

    def _write_approved(self):
        """Última aprobación: montos congelados en las líneas (y, con el puente
        de presupuesto, el presupuesto analítico) y la versión vigente
        anterior pasa a «Reemplazado»."""
        # need_validation no tiene depends: su caché conserva el valor de
        # antes de crear las revisiones y OCA intentaría pedirlas de nuevo.
        self.invalidate_recordset(['need_validation', 'review_ids', 'validation_status'])
        for plan in self:
            previous = plan._get_previous_open_version()
            lines = plan.line_ids.with_context(construction_plan_force=PLAN_FORCE)
            for amount, same_amount in lines.grouped('amount_planned').items():
                same_amount.write({'amount_budgeted': amount})
            values = plan._construction_on_approve(previous)
            if previous:
                previous._transfer_to_new_version(plan)
                # sudo: «Reemplazado» lo escribe el sistema al aprobarse la
                # versión nueva, sea quien sea el último revisor.
                previous.sudo().write({'state': 'replaced'})
                previous.message_post(body=self.env._(
                    'Reemplazado por la versión %s.', plan.display_name))
            # Guarda de reentrada: al escribir «Aprobado», tier.validation
            # puede volver a llamar a _validate_tier.
            plan.with_context(al_construction_approving=True).write(dict(
                values, state='approved', date_approved=fields.Datetime.now()))
            plan._construction_after_approve()

    def _construction_after_approve(self):
        """Gancho: la versión ya es la vigente y aún no se guarda su línea base."""
        self.ensure_one()

    def _construction_refresh_budget(self):
        """Gancho: el puente de presupuesto regenera el presupuesto nativo con
        la distribución actual de las líneas (paquete 1.16, M116-05)."""
        return True

    def _construction_on_approve(self, previous):
        """Gancho de la aprobación (antes de reemplazar ``previous``): devuelve
        valores que se escriben con el estado «Aprobado». El puente de
        presupuesto crea aquí el presupuesto analítico."""
        self.ensure_one()
        return {}

    def _get_previous_open_version(self):
        self.ensure_one()
        return self.search([
            ('project_id', '=', self.project_id.id), ('state', 'in', OPEN_STATES),
            ('id', '!=', self.id)], limit=1)

    def _transfer_to_new_version(self, new_plan):
        """Gancho de la versión aprobada que reemplaza a ``self``: las
        asignaciones abiertas pasan a la línea nueva que la continúa
        (``previous_line_id``). Las cerradas (documento hecho o cancelado) se
        quedan en la versión anterior como historia, igual que los avances
        liquidados; los no liquidados pasan a la línea nueva."""
        self.ensure_one()
        successors = {
            line.previous_line_id: line
            for line in new_plan.line_ids.filtered(lambda l: l.previous_line_id.plan_id == self)
        }
        # Quien da la última aprobación (un revisor de la regla) puede no
        # tener permiso de escritura en las asignaciones: solo se cambia su
        # línea del plan, sin tocar los documentos.
        allocations_sudo = self.allocation_ids.sudo().filtered(lambda a: a.state == 'open')
        moved = self.env['construction.resource.plan.allocation']
        for line, allocations in allocations_sudo.grouped('plan_line_id').items():
            successor = successors.get(line)
            if successor:
                allocations.write({'plan_line_id': successor.id})
                moved |= allocations
        left = allocations_sudo - moved
        # Avances no liquidados (reportados, validados o rechazados fuera de
        # una liquidación aprobada) pasan con su línea; los liquidados quedan
        # como historia de esta versión.
        progress_sudo = self.env['construction.task.progress'].sudo().search([
            ('plan_id', '=', self.id), ('settled', '=', False)])
        moved_progress = 0
        for line, progresses in progress_sudo.grouped('plan_line_id').items():
            successor = successors.get(line)
            if successor:
                progresses.with_context(construction_progress_force=PROGRESS_FORCE).write(
                    {'plan_line_id': successor.id})
                moved_progress += len(progresses)
        if moved_progress:
            new_plan.message_post(body=self.env._(
                'Avances no liquidados pasados a %(plan)s: %(count)s.',
                plan=new_plan.display_name, count=moved_progress))
        if moved or left:
            body = self.env._('Asignaciones abiertas pasadas a %(plan)s: %(count)s.',
                              plan=new_plan.display_name, count=len(moved))
            if left:
                body += ' ' + self.env._(
                    'Se quedan en esta versión %(count)s cuyas líneas no continúan en la '
                    'nueva (%(docs)s).', count=len(left),
                    docs=', '.join(sorted(set(left.mapped('document_name')))[:10]))
            new_plan.message_post(body=body)

    def _validate_tier(self, tiers=False):
        res = super()._validate_tier(tiers)
        if not self.env.context.get('al_construction_approving'):
            for plan in self:
                if plan.state == 'to_approve' and plan.validation_status == 'validated':
                    plan._write_approved()
        return res

    def _rejected_tier(self, tiers=False):
        res = super()._rejected_tier(tiers)
        for plan in self:
            if plan.state == 'to_approve' and plan.validation_status == 'rejected':
                # Rechazo: vuelve a borrador (diagrama de estados). Lo escribe
                # el revisor, que no puede editar el plan en revisión: se omite
                # ese control solo para el estado.
                # sudo: lo escribe el sistema tras el rechazo de un revisor
                # que OCA ya comprobó.
                plan.sudo().with_context(skip_validation_check=True).write({'state': 'draft'})
                plan.message_post(body=self.env._('Rechazado: el plan vuelve a borrador.'))
        return res

    def action_draft(self):
        self._check_state(('to_approve', 'cancel'))
        # En «En aprobación» las revisiones siguen vivas: se reinician.
        self.filtered(lambda p: p.state == 'to_approve').restart_validation()
        self.write({'state': 'draft'})

    @api.depends('company_id', 'state')
    @api.depends_context('uid')
    def _compute_can_cancel_open(self):
        for plan in self:
            plan.can_cancel_open = plan.state in OPEN_STATES and plan._construction_cancel_open_allowed()

    def _construction_cancel_open_allowed(self):
        """La compañía del plan permite cancelarlo en ejecución y el usuario
        está en el grupo configurado (por defecto, el administrador)."""
        self.ensure_one()
        company = self.company_id or self.env.company
        if not company.construction_plan_cancel_open:
            return False
        # sudo: el grupo configurado y los grupos del usuario los lee también
        # quien no administra usuarios ni grupos.
        company_sudo = company.sudo()
        group = company_sudo.construction_plan_cancel_group_id \
            or self.env.ref('al_construction_planner.group_planner_manager')
        user_sudo = self.env.user.sudo()
        return group in user_sudo.all_group_ids

    def action_cancel(self):
        running = self.filtered(lambda p: p.state in OPEN_STATES)
        (self - running)._check_state(('draft', 'to_approve'))
        for plan in running:
            plan._construction_check_cancel_open()
        self.write({'state': 'cancel'})
        for plan in running:
            plan._construction_on_cancel()
            plan.message_post(body=self.env._(
                'Plan cancelado en ejecución por %s: no tenía documentos abiertos ni consumos.',
                self.env.user.name))

    def _construction_check_cancel_open(self):
        """Un plan aprobado o en ejecución se cancela solo si la compañía lo
        permite, el usuario está en el grupo y no tiene documentos abiertos ni
        nada despachado o consumido (lo devuelto ya no cuenta)."""
        self.ensure_one()
        if not self._construction_cancel_open_allowed():
            raise UserError(self.env._(
                'No puede cancelar el plan %s en ejecución: la compañía no lo permite o usted '
                'no está en el grupo que lo hace (Ajustes ‣ Planificación de obra).',
                self.display_name))
        allocations = self.allocation_ids
        open_docs = sorted(set(allocations.filtered(lambda a: a.state == 'open').mapped('document_name')))
        if open_docs:
            raise UserError(self.env._(
                'El plan %(plan)s tiene documentos abiertos: %(docs)s. Termínelos o cancélelos '
                'antes de cancelar el plan.', plan=self.display_name,
                docs=', '.join(open_docs[:10]) + (' …' if len(open_docs) > 10 else '')))
        used = sorted(set(allocations.filtered(
            lambda a: a.state != 'cancel' and (float_compare(a.qty_dispatched, 0.0, precision_digits=4) > 0
                                               or float_compare(a.qty_consumed, 0.0, precision_digits=4) > 0)
        ).mapped('document_name')))
        if used:
            raise UserError(self.env._(
                'El plan %(plan)s ya tiene despachos o consumos: %(docs)s. Devuélvalos antes de '
                'cancelar el plan, o ciérrelo.', plan=self.display_name,
                docs=', '.join(used[:10]) + (' …' if len(used) > 10 else '')))
        self._construction_check_cancellable()

    def _construction_check_cancellable(self):
        """Gancho de la cancelación en ejecución: el puente de contratas no
        cancela con liquidaciones vivas."""
        self.ensure_one()

    def _construction_on_cancel(self):
        """Gancho después de cancelar un plan aprobado o en ejecución: el
        puente de presupuesto cancela el presupuesto analítico."""
        self.ensure_one()

    def _mark_in_progress(self):
        """Primer documento generado desde el plan (fases 4 a 6): «Aprobado»
        pasa a «En ejecución»."""
        self.filtered(lambda p: p.state == 'approved').write({'state': 'in_progress'})

    def action_close(self):
        """Cierra el plan vigente: queda de solo lectura y su presupuesto
        analítico pasa a «Hecho». No se cierra con documentos abiertos
        (asignaciones de compras, requerimientos, OF u OC de servicio sin
        terminar) ni con liquidaciones de contrata pendientes."""
        if not self.env.user.has_groups(PLAN_APPROVER_GROUPS):
            raise UserError(self.env._('Cierra un plan quien aprueba planes (grupo Plan: aprueba).'))
        self._check_state(OPEN_STATES)
        for plan in self:
            open_allocations = plan.allocation_ids.filtered(lambda a: a.state == 'open')
            if open_allocations:
                docs = sorted(set(open_allocations.mapped('document_name')))
                raise UserError(self.env._(
                    'El plan %(plan)s tiene documentos abiertos: %(docs)s. Termínelos o '
                    'cancélelos antes de cerrar el plan.',
                    plan=plan.display_name,
                    docs=', '.join(docs[:10]) + (' …' if len(docs) > 10 else '')))
            plan._construction_check_closable()
        self.write({'state': 'closed', 'date_closed': fields.Date.context_today(self)})
        self._construction_on_close()

    def _construction_lines_added(self, lines):
        """Gancho de las líneas que entran a un plan aprobado (cambio de obra):
        el puente de presupuesto las suma al presupuesto analítico."""
        self.ensure_one()

    def _construction_check_closable(self):
        """Gancho del cierre: el puente de contratas no cierra con
        liquidaciones pendientes."""
        self.ensure_one()

    def _construction_on_close(self):
        """Gancho después del cierre: el puente de presupuesto da por hecho
        el presupuesto analítico."""

    def action_open_replan_wizard(self):
        self.ensure_one()
        self._check_state(OPEN_STATES)
        return {
            'type': 'ir.actions.act_window',
            'name': self.env._('Nueva versión del plan'),
            'res_model': 'construction.plan.replan.wizard',
            'view_mode': 'form',
            'target': 'new',
            'context': {'default_plan_id': self.id},
        }

    def action_view_versions(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': self.env._('Versiones de %s', self.project_id.display_name),
            'res_model': 'construction.resource.plan',
            'view_mode': 'list,form',
            'domain': [('project_id', '=', self.project_id.id)],
            'context': {'active_test': False, 'create': False},
        }

    def action_view_allocations(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': self.env._('Asignaciones de %s', self.display_name),
            'res_model': 'construction.resource.plan.allocation',
            'view_mode': 'list,pivot',
            'domain': [('plan_id', '=', self.id)],
            'context': {'create': False, 'search_default_group_kind': 1},
        }

    def _check_supply_wizard_state(self):
        """Los asistentes de abastecimiento (W-02 a W-04) trabajan sobre el plan
        vigente."""
        for plan in self:
            if plan.state not in OPEN_STATES:
                raise UserError(self.env._(
                    'El plan %s no está vigente: apruébelo antes de comprar, pedir o '
                    'fabricar desde él.', plan.display_name))

    def action_view_lines(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': self.env._('Líneas de %s', self.display_name),
            'res_model': 'construction.resource.plan.line',
            'view_mode': 'list,pivot,graph,form',
            'domain': [('plan_id', '=', self.id)],
            'context': {'default_plan_id': self.id, 'search_default_group_stage': 1},
        }

    def _get_to_validate_message(self):
        # El es.po de base_tier_validation no traduce este aviso: se da aquí
        # en español.
        icon = Markup('<i class="fa fa-lg fa-info-circle"></i>')
        pending = self.review_ids.filtered(lambda r: r.status == 'pending')[:1]
        if pending and pending.todo_by:
            # Paquete 4 de CREVAL, CR-37: el grupo con su eje
            # («Planificación de obra: ejecución › Aprueba»), no «Grupo Aprueba».
            group = pending.reviewer_group_id
            todo_by = ' › '.join(filter(None, [group.privilege_id.name, group.name])) \
                if group else pending.todo_by
            text = self.env._('Pendiente de aprobación por %s', todo_by)
        else:
            text = self.env._('Este plan de recursos necesita aprobación')
        return Markup('%s %s') % (icon, text)

    @api.model
    def get_view(self, view_id=None, view_type='form', **options):
        """Quita los botones OCA «Request/Restart Validation»: el flujo usa
        «Solicitar aprobación» y «Volver a borrador», que además mueven el
        estado. Se conservan validar/rechazar y el bloque de revisiones."""
        res = super().get_view(view_id=view_id, view_type=view_type, **options)
        if view_type == 'form':
            doc = etree.XML(res['arch'])
            for node in doc.xpath(
                    "//button[@name='request_validation' or @name='restart_validation']"):
                node.getparent().remove(node)
            res['arch'] = etree.tostring(doc, encoding='unicode')
        return res


class ConstructionResourcePlanLevelFunctions(models.Model):
    _inherit = 'construction.resource.plan'

    def _construction_header_actions(self):
        """Opciones de la cabecera del plan (paquete 1.20, M120-08):
        [{menu: 'program' o 'execute', sequence, label, kind: 'action' u 'object',
        target: XMLID de la acción o método, groups: [XMLID] (basta uno),
        states, lines: si pide líneas}]. Cada puente suma las suyas."""
        p = 'al_construction_planner.'
        running = ('approved', 'in_progress')
        return [
            {'menu': 'program', 'sequence': 40, 'label': self.env._('Cambiar fechas'),
             'kind': 'action', 'target': p + 'action_plan_reschedule_wizard',
             'groups': [p + 'group_planner_plan_planner', p + 'group_planner_user'],
             'states': running},
            {'menu': 'program', 'sequence': 50, 'label': self.env._('Crear etapas del cronograma'),
             'kind': 'object', 'target': 'action_sync_space_stages',
             'groups': [p + 'group_planner_plan_planner'],
             'states': ('draft', 'to_approve', 'approved', 'in_progress'), 'lines': True},
            {'menu': 'execute', 'sequence': 10, 'label': self.env._('Registrar avance'),
             'kind': 'action', 'target': p + 'action_plan_progress_wizard',
             'groups': [p + 'group_planner_feature_progress'], 'states': running},
        ]

    @api.depends('state', 'line_count')
    def _compute_construction_header_actions(self):
        user = self.env.user
        for plan in self:
            items = []
            for index, item in enumerate(sorted(plan._construction_header_actions(),
                                                key=lambda i: (i['menu'], i['sequence']))):
                if plan.state not in item['states'] or (item.get('lines') and not plan.line_count):
                    continue
                if item.get('groups') and not any(user.has_group(g) for g in item['groups']):
                    continue
                entry = {'key': '%s_%s' % (item['menu'], index), 'menu': item['menu'],
                         'label': item['label'], 'kind': item['kind'], 'target': item['target']}
                if item['kind'] == 'action':
                    action = self.env.ref(item['target'], raise_if_not_found=False)
                    if not action:
                        continue
                    entry['action_id'] = action.id
                items.append(entry)
            plan.construction_header_actions = items

    @api.depends('project_id.construction_profile_id', 'company_id')
    def _compute_construction_resource_type_codes(self):
        from .construction_vertical_profile import profile_resource_type_codes
        for plan in self:
            profile = plan.project_id.construction_profile_id \
                or plan.company_id.construction_profile_id
            plan.construction_resource_type_codes = profile_resource_type_codes(self.env, profile)

    @api.depends('project_id.construction_level_template_id', 'company_id')
    def _compute_construction_level_functions(self):
        Labels = self.env['construction.level.labels.mixin']
        for plan in self:
            template = plan.project_id.construction_level_template_id \
                or plan.company_id.construction_level_template_id
            plan.construction_level_functions = Labels._construction_level_functions(template)


class ConstructionResourcePlanLine(models.Model):
    """Recurso planificado en un nivel de la obra: material, servicio,
    contrata, personal propio o producción."""
    _name = 'construction.resource.plan.line'
    _description = 'Línea del plan de recursos'
    _inherit = ['analytic.mixin', 'construction.resource.type.mixin',
                'construction.level.labels.mixin']
    _order = 'plan_id, floor_task_id, apartment_task_id, space_task_id, module_task_id, stage, id'
    _check_company_auto = True

    plan_id = fields.Many2one(
        'construction.resource.plan', string='Plan', required=True, ondelete='cascade',
        index=True, check_company=True)
    plan_state = fields.Selection(related='plan_id.state', string='Estado del plan')
    project_id = fields.Many2one(
        related='plan_id.project_id', string='Obra', store=True, index=True)
    company_id = fields.Many2one(
        related='plan_id.company_id', string='Compañía', store=True, index=True)
    currency_id = fields.Many2one(related='plan_id.currency_id', string='Moneda')
    task_id = fields.Many2one(
        'project.task', string='Nivel', index=True, check_company=True,
        help='Tarea de piso, departamento, ambiente o módulo. Vacía: la obra.')
    task_level = fields.Selection(
        string='Tipo de nivel', related='task_id.construction_level', store=True)
    task_path = fields.Char(
        string='Ruta del nivel', related='task_id.construction_path', store=True, index=True)
    # Control por cualquier nivel de la plantilla (v1.7, M17-13): el ancestro
    # de cada profundidad (torre o disciplina, piso o subpartida, unidad o
    # partida…), para agrupar el análisis sin recorrer el árbol.
    level_1_id = fields.Many2one(
        'project.task', string='Nivel 1', compute='_compute_level_ids', store=True, index=True,
        help='Primer nivel de la plantilla de la obra (torre, disciplina, área).')
    level_2_id = fields.Many2one(
        'project.task', string='Nivel 2', compute='_compute_level_ids', store=True, index=True)
    level_3_id = fields.Many2one(
        'project.task', string='Nivel 3', compute='_compute_level_ids', store=True, index=True)
    level_4_id = fields.Many2one(
        'project.task', string='Nivel 4', compute='_compute_level_ids', store=True, index=True)
    level_5_id = fields.Many2one(
        'project.task', string='Nivel 5', compute='_compute_level_ids', store=True, index=True)
    level_6_id = fields.Many2one(
        'project.task', string='Nivel 6', compute='_compute_level_ids', store=True, index=True)
    # Ancestros por nivel: base de la acumulación del árbol y del filtro por
    # selección (read_group por nivel, sin recursión en Python).
    floor_task_id = fields.Many2one(
        'project.task', string='Piso', compute='_compute_ancestors', store=True, index=True,
        check_company=True)
    apartment_task_id = fields.Many2one(
        'project.task', string='Departamento', compute='_compute_ancestors', store=True,
        index=True, check_company=True)
    space_task_id = fields.Many2one(
        'project.task', string='Ambiente', compute='_compute_ancestors', store=True, index=True,
        check_company=True)
    furniture_task_id = fields.Many2one(
        'project.task', string='Mueble', compute='_compute_ancestors', store=True, index=True,
        check_company=True)
    module_task_id = fields.Many2one(
        'project.task', string='Módulo', compute='_compute_ancestors', store=True, index=True,
        check_company=True)
    resource_type = fields.Selection(
        RESOURCE_TYPES, string='Comportamiento', required=True, default='material',
        help='Lo que hace el planificador con la línea; sale del tipo de recurso.')
    stage = fields.Selection(stage_selection, string='Etapa')
    stage_parent = fields.Selection(
        stage_group_selection, string='Etapa padre', compute='_compute_stage_parent',
        store=True, index=True,
        help='La etapa de primer nivel de la sub etapa («1 Producción» de «1.2 Armado»): '
             'agrupa el análisis.')
    product_id = fields.Many2one(
        'product.product', string='Producto', check_company=True, index=True)
    activity_id = fields.Many2one(
        'construction.labor.activity', string='Actividad (driver)', check_company=True,
        index=True)
    partner_id = fields.Many2one(
        'res.partner', string='Contrata o proveedor', check_company=True, index=True)
    uses_level_driver = fields.Boolean(
        string='En el driver del nivel', compute='_compute_uses_level_driver', store=True,
        readonly=False,
        help='La contrata o la cuadrilla se mide en el driver de la partida: su avance es el '
             'avance físico de la partida (v1.8, M18-12). Sale de la actividad.')
    typology_id = fields.Many2one(
        'construction.typology', string='Tipología', check_company=True)
    product_uom_id = fields.Many2one('uom.uom', string='Unidad', required=True)
    qty_planned = fields.Float(string='Cantidad', digits='Product Unit', required=True)
    # Precisión de «Precio del producto»; el monto se redondea una vez (CR-03).
    price_unit_planned = fields.Float(
        string='Costo unitario', digits='Product Price',
        help='Lo escribe el planificador después de revisar los precios de compra; en '
             'contratas, la tarifa vigente es la referencia.')
    amount_planned = fields.Monetary(
        string='Monto', compute='_compute_amount_planned', store=True,
        currency_field='currency_id')
    price_basis = fields.Char(
        string='Base del costo',
        help='Qué miró el planificador al fijar el costo (p. ej. «media móvil 4 semanas '
             'al 28/09: 122.84»).')
    price_basis_date = fields.Date(string='Fecha de la base')
    # Paquete 1.18, M118-04: referencia a la vista para decidir el costo; no
    # cambia el costo planificado, que sigue siendo una decisión.
    price_reference = fields.Float(
        string='Costo de referencia', digits='Product Price', readonly=True,
        help='Costo del producto en el maestro, en la unidad de la línea, al generar el plan.')
    price_reference_date = fields.Date(string='Fecha de la referencia', readonly=True)
    amount_budgeted = fields.Monetary(
        string='Presupuesto', readonly=True, copy=False, currency_field='currency_id',
        help='Monto de la línea congelado al aprobar el plan.')
    amount_baseline = fields.Monetary(
        string='Línea base', compute='_compute_baseline', store=True,
        currency_field='currency_id',
        help='Presupuesto de la versión aprobada: el congelado de la línea o, en una versión '
             'en preparación, el de su línea anterior.')
    amount_version_diff = fields.Monetary(
        string='Cambio contra la línea base', compute='_compute_baseline', store=True,
        currency_field='currency_id', help='Planificado menos línea base.')
    amount_deviation = fields.Monetary(
        string='Desvío', compute='_compute_deviation', store=True, currency_field='currency_id',
        help='Comprometido más real menos la línea base: positivo es gasto por encima de lo '
             'aprobado.')
    # Control (P-13): almacenados para filtrar, agrupar y analizar en pivote.
    # No dependen de campos almacenados (salen de compras, inventario,
    # fabricación, avances, turnos y hojas de horas): los actualiza
    # ``_refresh_control`` con cada evento de esos documentos y la acción
    # programada de control (ver DISENO_TECNICO.md, fase 7).
    amount_committed = fields.Monetary(
        string='Comprometido', readonly=True, copy=False, currency_field='currency_id',
        help='Pedido o comprado sin consumir, OC de servicio sin recibir y turnos sin horas '
             'registradas.')
    amount_actual = fields.Monetary(
        string='Real', readonly=True, copy=False, currency_field='currency_id',
        help='Consumido al costo del plan, recibido en la OC de servicio y horas registradas '
             'por el costo hora del empleado.')
    amount_remaining = fields.Monetary(
        string='Saldo', readonly=True, copy=False, currency_field='currency_id',
        help='Planificado menos comprometido menos real.')
    executed_pct = fields.Float(
        string='% ejecutado', readonly=True, copy=False, aggregator='avg',
        help='Real entre planificado.')
    date_needed = fields.Date(
        string='Fecha de necesidad', compute='_compute_date_needed', store=True,
        readonly=False, help='Inicio de la tarea menos la anticipación del tipo de recurso.')
    supply_mode = fields.Selection(
        [('central', 'Almacén central'), ('direct', 'Directo a obra')],
        string='Abastecimiento', default='central')
    source = fields.Selection(
        [('generated', 'Generada'), ('recipe', 'Receta'), ('manual', 'Manual'),
         ('replan', 'Replanificación')],
        string='Origen', default='manual', readonly=True)
    source_ref = fields.Char(string='Referencia del origen', readonly=True)
    previous_line_id = fields.Many2one(
        'construction.resource.plan.line', string='Línea anterior', readonly=True,
        check_company=True)
    allocation_ids = fields.One2many(
        'construction.resource.plan.allocation', 'plan_line_id', string='Asignaciones')
    # Cantidades de ejecución (especificación, «Reglas de cálculo»), en la
    # unidad de la línea. Se leen sin los permisos de compras, inventario y
    # fabricación del usuario: solo se muestran.
    qty_requested = fields.Float(
        string='Pedido', compute='_compute_execution_qty', digits='Product Unit',
        compute_sudo=True,
        help='Material: requerimientos de obra y producción en taller. Contrata: OC de '
             'servicio. Personal propio: horas de turnos.')
    qty_purchased = fields.Float(
        string='Comprado', compute='_compute_execution_qty', digits='Product Unit',
        compute_sudo=True,
        help='Compra masiva y compras confirmadas del faltante de los requerimientos.')
    qty_dispatched = fields.Float(
        string='Despachado', compute='_compute_execution_qty', digits='Product Unit',
        compute_sudo=True, help='Llegado a la obra y entregado al taller para la producción.')
    qty_consumed = fields.Float(
        string='Consumido', compute='_compute_execution_qty', digits='Product Unit',
        compute_sudo=True, help='Consumo en obra y componentes consumidos en la producción en '
                                 'taller.')
    qty_remaining = fields.Float(
        string='Saldo por pedir', compute='_compute_execution_qty', digits='Product Unit',
        compute_sudo=True, help='Planificado menos pedido.')
    resource_name = fields.Char(
        string='Actividad o producto', compute='_compute_resource_name',
        help='La actividad (driver) de contratas y personal propio; el producto o el rol en '
             'las demás líneas.')
    # Avance por driver (fase 5): la contrata reporta unidades y el sistema
    # calcula el porcentaje.
    progress_ids = fields.One2many(
        'construction.task.progress', 'plan_line_id', string='Avances')
    qty_executed = fields.Float(
        string='Ejecutado', compute='_compute_progress_qty', digits='Product Unit',
        compute_sudo=True,
        help='Contrata: avances validados. Personal propio por horas: horas de la hoja de '
             'horas del nivel y sus descendientes con empleados del rol. Material: consumido.')
    qty_settled = fields.Float(
        string='Liquidado', compute='_compute_progress_qty', digits='Product Unit',
        compute_sudo=True, help='Avances que entraron a una liquidación aprobada.')
    progress_pct = fields.Float(
        string='Avance', compute='_compute_progress_qty', compute_sudo=True,
        help='Ejecutado entre planificado, hasta 100 %.')
    line_state = fields.Selection(
        [('planned', 'Planificada'), ('partial', 'Parcial'), ('purchasing', 'En compra'),
         ('done', 'Completa'), ('exceeded', 'Excedida'), ('cancel', 'Cancelada')],
        string='Estado', default='planned', required=True, readonly=True, copy=False,
        index=True,
        help='En este orden: Excedida (pedido sobre lo planificado más la tolerancia), '
             'Completa, En compra, Parcial y Planificada. Se actualiza con cada documento '
             'del plan.')

    @api.depends('task_id', 'task_id.construction_level', 'task_id.construction_floor_task_id',
                 'task_id.construction_apartment_task_id', 'task_id.construction_space_task_id',
                 'task_id.construction_furniture_task_id')
    def _compute_ancestors(self):
        for line in self:
            task = line.task_id
            line.floor_task_id = task.construction_floor_task_id
            line.apartment_task_id = task.construction_apartment_task_id
            line.space_task_id = task.construction_space_task_id
            line.furniture_task_id = task.construction_furniture_task_id
            line.module_task_id = task if task.construction_level == 'module' else False

    @api.depends('activity_id.driver_source', 'resource_type')
    def _compute_uses_level_driver(self):
        for line in self:
            line.uses_level_driver = line.resource_type in DRIVER_TYPES \
                and line.activity_id.driver_source == 'level'

    @api.depends('stage')
    def _compute_stage_parent(self):
        stages = {stage.code: stage for stage in self.env['construction.stage'].with_context(
            active_test=False).search([('code', 'in', list(set(self.mapped('stage'))))])}
        for line in self:
            stage = stages.get(line.stage)
            line.stage_parent = stage._root().code if stage else False

    @api.depends('qty_planned', 'price_unit_planned')
    def _compute_amount_planned(self):
        for line in self:
            line.amount_planned = line.currency_id.round(line.qty_planned * line.price_unit_planned) \
                if line.currency_id else line.qty_planned * line.price_unit_planned

    def _get_line_execution(self):
        """{línea: (comprometido, real)}.

        Material, servicio, equipo y producción, al costo del plan: comprometido es lo
        pedido o comprado aún no consumido; real, lo consumido. Contratas: lo
        asignado a la OC de servicio no recibido y lo recibido, a la tarifa de
        la OC. Personal propio: además, horas registradas por el costo hora
        del empleado (real) y horas de turnos aún sin registrar (comprometido)."""
        result = {}
        for line in self:
            committed = actual = 0.0
            if line.resource_type in ('material', 'service', 'equipment', 'production'):
                price = line.price_unit_planned
                covered = max(line.qty_requested, line.qty_purchased)
                committed = max(covered - line.qty_consumed, 0.0) * price
                actual = line.qty_consumed * price
            else:
                committed, actual = line._get_driver_amounts()
            currency = line.currency_id
            result[line] = (currency.round(committed) if currency else committed,
                            currency.round(actual) if currency else actual)
        return result

    @api.depends('qty_planned', 'allocation_ids.qty_allocated', 'allocation_ids.state',
                 'allocation_ids.qty_purchased', 'allocation_ids.qty_dispatched',
                 'allocation_ids.qty_consumed')
    def _compute_execution_qty(self):
        for line in self:
            allocations = line.allocation_ids
            line.qty_requested = sum(a._get_requested_qty() for a in allocations)
            line.qty_purchased = sum(allocations.mapped('qty_purchased'))
            line.qty_dispatched = sum(allocations.mapped('qty_dispatched'))
            line.qty_consumed = sum(allocations.mapped('qty_consumed'))
            line.qty_remaining = line.qty_planned - line.qty_requested

    def _is_hour_based(self):
        """Personal propio medido en horas: su ejecutado sale de la hoja de horas."""
        self.ensure_one()
        hour = self.env.ref('uom.product_uom_hour', raise_if_not_found=False)
        return bool(self.resource_type == 'labor' and hour and self.product_uom_id
                    and self.product_uom_id._has_common_reference(hour))

    def _get_driver_amounts(self):
        """(comprometido, real) de una línea de contrata o de personal propio:
        el personal propio por sus horas; las OC de servicio las suma el puente
        de contratas."""
        self.ensure_one()
        return self._get_labor_amounts() if self.resource_type == 'labor' else (0.0, 0.0)

    def _get_timesheet_by_employee(self):
        """{empleado: horas} registradas en la línea: las da el puente de
        cuadrillas propias (hoja de horas)."""
        self.ensure_one()
        return {}

    def _get_timesheet_hours(self):
        """Horas registradas de la línea, en su unidad."""
        self.ensure_one()
        hours = sum(self._get_timesheet_by_employee().values())
        hour = self.env.ref('uom.product_uom_hour')
        return hour._compute_quantity(hours, self.product_uom_id) if self.product_uom_id else hours

    def _get_labor_amounts(self):
        """(comprometido, real) del personal propio: lo calcula el puente de
        cuadrillas propias con los turnos y el costo hora."""
        self.ensure_one()
        return 0.0, 0.0

    def _get_labor_actual(self, day):
        """Real del personal propio por horas hasta ``day`` (horas por costo
        hora): lo calcula el puente de cuadrillas propias."""
        self.ensure_one()
        return 0.0

    @api.depends('activity_id', 'product_id')
    def _compute_resource_name(self):
        for line in self:
            line.resource_name = line._get_resource_record().display_name

    @api.model
    def _weekly_load_groupby(self):
        """Campos de la línea, después de la contrata, que dicen quién ejecuta
        en la carga semanal del cronograma."""
        return []

    def _get_resource_record(self):
        self.ensure_one()
        return self.activity_id or self.product_id

    @api.depends('qty_planned', 'resource_type', 'qty_consumed', 'progress_ids.state',
                 'progress_ids.qty_weighted', 'progress_ids.settled', 'progress_ids.is_rework',
                 'is_client_supply', 'qty_client_received')
    def _compute_progress_qty(self):
        Progress = self.env['construction.task.progress']
        executed = defaultdict(float)
        settled = defaultdict(float)
        real = self.filtered(lambda l: l.id and l.resource_type in DRIVER_TYPES)
        if real:
            # El re-trabajo se paga aparte y no suma al ejecutado (M18-21).
            for line, is_settled, qty in Progress._read_group(
                    [('plan_line_id', 'in', real.ids), ('state', '=', 'validated'),
                     ('is_rework', '=', False)],
                    ['plan_line_id', 'settled'], ['qty_weighted:sum']):
                executed[line.id] += qty or 0.0
                if is_settled:
                    settled[line.id] += qty or 0.0
        for line in self:
            if line.is_client_supply:
                # Lo entrega el cliente: su ejecutado es lo recibido en obra.
                qty = line.qty_client_received
            elif line.resource_type not in DRIVER_TYPES:
                qty = line.qty_consumed
            elif line.id and line._is_hour_based():
                qty = line._get_timesheet_hours()
            else:
                qty = executed.get(line.id, 0.0)
            line.qty_executed = qty
            line.qty_settled = settled.get(line.id, 0.0)
            line.progress_pct = min(qty / line.qty_planned, 1.0) if line.qty_planned else 0.0

    def _construction_valued_execution(self, day):
        """Ejecutado valorizado de las líneas hasta ``day`` (inclusive), por
        tipo: {línea: {'contract', 'labor', 'material'}}. Es el numerador del
        avance de la partida (especificación, «Avance de la partida»):
        contratas y personal propio por driver = avances validados con fecha
        hasta el corte × tarifa del plan; personal propio por horas = horas
        registradas × costo hora del empleado; material, servicio y
        producción = consumido hasta el corte × costo del plan."""
        result = {line: {'contract': 0.0, 'labor': 0.0, 'material': 0.0} for line in self}
        if not self:
            return result
        day = fields.Date.to_date(day)
        drivers = self.filtered(lambda l: l.resource_type in DRIVER_TYPES)
        hour_based = drivers.filtered(lambda l: l._is_hour_based())
        by_driver = drivers - hour_based
        if by_driver:
            # sudo: se valoriza lo validado de todas las contratas aunque quien
            # prepara la entrega no vea sus avances.
            progress_sudo = self.env['construction.task.progress'].sudo()
            for line, qty in progress_sudo._read_group(
                    [('plan_line_id', 'in', by_driver.ids), ('state', '=', 'validated'),
                     ('is_rework', '=', False), ('date', '<=', day)],
                    ['plan_line_id'], ['qty_weighted:sum']):
                line = self.browse(line.id)
                result[line][line.resource_type] += (qty or 0.0) * line.price_unit_planned
        for line in hour_based:
            result[line]['labor'] += line._get_labor_actual(day)
        materials = self - drivers
        allocations = materials.allocation_ids
        if allocations:
            Allocation = self.env['construction.resource.plan.allocation']
            for allocation, qty in Allocation._construction_consumed_at(
                    allocations, day).items():
                line = allocation.plan_line_id
                result[line]['material'] += qty * line.price_unit_planned
        return result

    def _construction_extra_analytic_accounts(self):
        """Cuentas que una vertical suma a la distribución de la línea
        (gancho; mobiliario suma la cuenta Rubro de la tipología)."""
        self.ensure_one()
        return self.env['account.analytic.account']

    def _apply_analytic_rules(self):
        """Distribución de la línea con la cuenta de la obra más las cuentas de
        la regla analítica que le toca (etapa, partida, área: M15-12). Sin
        regla queda solo la cuenta de la obra."""
        Rule = self.env['construction.analytic.rule']
        cache = {}
        for line in self:
            project_account = line.project_id.account_id
            if not project_account:
                continue
            categ = line.product_id.categ_id
            key = (line.company_id.id, line.resource_type, line.stage, categ.id)
            if key not in cache:
                cache[key] = Rule._accounts_for(line.company_id, line.resource_type, line.stage, categ)
            # Paquete 1.16, M116-05: las cuentas de los niveles de la ruta y
            # las que agregue una vertical (el rubro de mobiliario).
            path_task = line.task_id or line.space_task_id
            accounts = project_account | cache[key] | path_task._construction_path_accounts() \
                | line._construction_extra_analytic_accounts()
            distribution = {','.join(str(a) for a in sorted(accounts.ids)): 100.0}
            if line.analytic_distribution != distribution:
                line.analytic_distribution = distribution

    def _get_reported_qty(self, tranche=None):
        """Avance reportado y aún no validado de la línea (de un tramo, si se
        indica: en unidades del tramo; si no, en unidades equivalentes)."""
        self.ensure_one()
        domain = [('plan_line_id', '=', self.id), ('state', '=', 'draft'),
                  ('is_rework', '=', False)]
        if tranche:
            return self.env['construction.task.progress']._read_group(
                domain + [('tranche_id', '=', tranche.id)], [], ['qty:sum'])[0][0]
        return self.env['construction.task.progress']._read_group(
            domain, [], ['qty_weighted:sum'])[0][0]

    def _get_tranche_executed(self, tranche):
        """Unidades del tramo ya validadas en la línea."""
        self.ensure_one()
        return self.env['construction.task.progress']._read_group(
            [('plan_line_id', '=', self.id), ('state', '=', 'validated'),
             ('is_rework', '=', False), ('tranche_id', '=', tranche.id)], [], ['qty:sum'])[0][0]

    def _get_tolerance_qty(self):
        self.ensure_one()
        return self.qty_planned * (self.plan_id.exceed_tolerance or 0.0) / 100.0

    def _get_line_state(self):
        self.ensure_one()
        if self.plan_id.state == 'cancel':
            return 'cancel'
        uom = self.product_uom_id
        if not uom:
            return 'planned'
        planned = self.qty_planned
        allocations = self.allocation_ids
        if uom.compare(self.qty_requested, planned + self._get_tolerance_qty()) > 0:
            return 'exceeded'
        if self.resource_type in DRIVER_TYPES:
            # Contrata y personal propio: el driver acumulado (avances
            # validados u horas) sobre lo planificado más la tolerancia es
            # «Excedida»; si llega a lo planificado, o todo se asignó y se
            # recibió en la OC, «Completa».
            executed = self.qty_executed
            if uom.compare(executed, planned + self._get_tolerance_qty()) > 0:
                return 'exceeded'
            if not uom.is_zero(planned) and uom.compare(executed, planned) >= 0:
                return 'done'
            if not uom.is_zero(planned) and uom.compare(self.qty_requested, planned) >= 0 \
                    and not allocations.filtered(lambda a: a.state == 'open'):
                return 'done'
        elif not uom.is_zero(planned) and uom.compare(self.qty_dispatched, planned) >= 0:
            return 'done'
        purchasing = allocations.filtered(lambda a: a.state == 'open' and a._is_purchasing())
        if purchasing:
            return 'purchasing'
        if any(not uom.is_zero(qty) for qty in (
                self.qty_requested, self.qty_purchased, self.qty_dispatched)):
            return 'partial'
        return 'planned'

    def _get_execution_amounts(self):
        """Comprometido y real acumulados por etapa: {etapa: (comp., real)}."""
        result = defaultdict(lambda: (0.0, 0.0))
        for line, (committed, actual) in self._get_line_execution().items():
            if committed or actual:
                prev_committed, prev_actual = result[line.stage]
                result[line.stage] = (prev_committed + committed, prev_actual + actual)
        return result

    # Campos no almacenados de los que salen el estado y los montos de
    # control: se descartan de la caché antes de recalcular, porque cambian
    # con documentos de otros modelos sin dependencia declarada.
    _CONTROL_SOURCE_FIELDS = (
        'qty_requested', 'qty_purchased', 'qty_dispatched', 'qty_consumed', 'qty_remaining',
        'qty_executed', 'qty_settled', 'progress_pct')
    # Campos de la línea que cambian su control.
    _CONTROL_TRIGGERS = {
        'qty_planned', 'price_unit_planned', 'product_uom_id', 'resource_type',
        'activity_id', 'task_id', 'plan_id'}

    def _refresh_control(self):
        """Recalcula y guarda el estado de la línea y sus montos de control
        (comprometido, real, saldo, % ejecutado). Lo llaman los eventos de
        los documentos del plan (asignaciones, compras, requerimientos, OF,
        movimientos, avances, turnos y hojas de horas), el cambio de estado
        del plan y la acción programada de control."""
        # sudo: el control mira compras, inventario, fabricación, turnos y
        # horas que quien dispara el evento puede no ver; solo se guardan el
        # estado y los montos de la propia línea.
        lines_sudo = self.sudo().exists()
        if not lines_sudo:
            return
        self.env['construction.resource.plan.allocation'].invalidate_model(
            ['state', 'qty_done', 'qty_purchased', 'qty_dispatched', 'qty_consumed'])
        lines_sudo.invalidate_recordset(list(self._CONTROL_SOURCE_FIELDS))
        execution = lines_sudo._get_line_execution()
        updates = defaultdict(list)
        for line in lines_sudo:
            committed, actual = execution.get(line, (0.0, 0.0))
            currency = line.currency_id
            remaining = line.amount_planned - committed - actual
            pct = actual / line.amount_planned if line.amount_planned else 0.0
            vals = {
                'line_state': line._get_line_state(),
                'amount_committed': committed,
                'amount_actual': actual,
                'amount_remaining': currency.round(remaining) if currency else remaining,
                'executed_pct': round(pct, 6),
            }
            if any(line[key] != value for key, value in vals.items()):
                # Ids y un solo browse por grupo: unir de una en una (``|=``)
                # es cuadrático y al generar miles de líneas caen en el mismo.
                updates[tuple(sorted(vals.items()))].append(line.id)
        for vals, line_ids in updates.items():
            lines_sudo.browse(line_ids).with_context(construction_plan_force=PLAN_FORCE).write(dict(vals))

    @api.model
    def _cron_refresh_control(self):
        """Red de seguridad del control: los turnos que terminan con el paso
        del tiempo y cualquier evento que no pase por el ORM."""
        lines = self.search([('plan_id.state', 'in', OPEN_STATES)])
        for ids in split_every(1000, lines.ids):
            self.browse(ids)._refresh_control()

    def _construction_root_source(self):
        """Origen de la primera línea de la cadena de versiones: una línea
        «Replanificación» recorre ``previous_line_id`` hasta la línea que no
        es copia (paquete 1.16, CR-23)."""
        self.ensure_one()
        line, seen = self, set()
        while line.source == 'replan' and line.previous_line_id and line.id not in seen:
            seen.add(line.id)
            line = line.previous_line_id
        return line.source

    def _construction_recipe_generated(self):
        """Líneas que «Reemplazar lo generado» puede borrar: las de la receta y
        las copias de una versión anterior que vienen de una receta. Las
        manuales y sus copias se conservan (CR-23)."""
        return self.filtered(lambda l: l.source == 'recipe' or (
            l.source == 'replan' and l._construction_root_source() == 'recipe'))

    def _construction_successor_key(self):
        """Clave con la que la línea regenerada hereda la línea anterior de la
        que reemplaza, para que las asignaciones y los avances pasen a ella
        al aprobar la versión (``_transfer_to_new_version``)."""
        self.ensure_one()
        return (self.task_id.id, self.resource_type, self.product_id.id or False,
                self.activity_id.id or False, self.stage or False)

    def _get_consumed_qty(self):
        """Cantidad ya pedida o ejecutada de la línea que se queda en esta
        versión: la base de «copiar solo saldos» al replanificar. Son las
        asignaciones cerradas; las abiertas pasan a la versión nueva al
        aprobarla (``_transfer_to_new_version``) y siguen contando allí."""
        self.ensure_one()
        return sum(a._get_requested_qty()
                   for a in self.allocation_ids.filtered(lambda a: a.state != 'open'))

    @api.depends('task_id', 'product_id', 'activity_id', 'resource_type')
    def _compute_display_name(self):
        """Paquete 4 de CREVAL, CR-37: la línea por su nombre (nivel y
        recurso), no por su número interno."""
        types = dict(self._fields['resource_type']._description_selection(self.env))
        for line in self:
            resource = (line.product_id or line.activity_id).display_name or \
                types.get(line.resource_type, '')
            line.display_name = ' · '.join(filter(None, [line.task_id.name, resource])) or \
                self.env._('Línea del plan')

    def _get_issue_summary(self, limit=10, places=6):
        """Resumen de las líneas con un problema: cada producto o actividad
        una sola vez, con cuántas líneas y en qué departamentos (antes salía
        una fila por cocina, sin el departamento)."""
        groups = defaultdict(lambda: self.browse())
        for line in self:
            groups[line.product_id or line.activity_id or line.task_id] |= line
        rows = []
        for resource, lines in sorted(groups.items(), key=lambda item: -len(item[1]))[:limit]:
            names = sorted({(l.apartment_task_id or l.floor_task_id or l.task_id).name or '—'
                            for l in lines})
            where = ', '.join(names[:places])
            if len(names) > places:
                where += self.env._(' y %s más', len(names) - places)
            rows.append(self.env._('   · %(resource)s: %(count)s líneas (%(where)s)',
                                   resource=resource.display_name or '—', count=len(lines),
                                   where=where))
        more = len(groups) - limit
        if more > 0:
            rows.append(self.env._('   · y %s productos o actividades más', more))
        return '\n'.join(rows)

    def _get_issue_label(self):
        """Texto corto de cada línea para los avisos de aprobación."""
        return [' · '.join(filter(None, [
            line.task_id.display_name or line.project_id.display_name,
            (line.product_id or line.activity_id).display_name,
        ])) for line in self]

    @api.depends('task_id', 'resource_type', 'plan_id.date_start', 'plan_id.lead_days_material',
                 'plan_id.lead_days_contract', 'plan_id.lead_days_production')
    def _compute_date_needed(self):
        for line, date_needed in self._get_default_date_needed().items():
            line.date_needed = date_needed

    def _get_default_date_needed(self):
        """{línea: inicio de su tarea (o del plan) menos la anticipación de su
        tipo de recurso}. Base de la fecha de necesidad y de «Cambiar fechas»."""
        start_field = self.env['al.gantt.field.map'].get_map().get('date_start')
        result = {}
        for line in self:
            plan = line.plan_id
            start = line.task_id[start_field] if line.task_id and start_field else False
            # CR-67: el día de la obra en su zona horaria.
            start = (plan.company_id or self.env.company)._construction_site_date(start) \
                if start else plan.date_start
            lead = {
                'material': plan.lead_days_material, 'service': plan.lead_days_material,
                'contract': plan.lead_days_contract, 'labor': plan.lead_days_contract,
                'production': plan.lead_days_production,
            }.get(line.resource_type, 0)
            result[line] = start - timedelta(days=lead or 0) if start else False
        return result

    @api.onchange('product_id')
    def _onchange_product_id(self):
        if self.product_id and not self.product_uom_id:
            self.product_uom_id = self.product_id.uom_id

    @api.onchange('activity_id')
    def _onchange_activity_id(self):
        activity = self.activity_id
        if activity:
            self.product_uom_id = activity.uom_id
            self.stage = self.stage or activity.stage
            self.product_id = self.product_id or activity.product_id
            if not self.price_unit_planned:
                self.price_unit_planned = activity._get_rate(
                    self.plan_id.project_id, self.partner_id)[0]

    @api.depends('task_path')
    def _compute_level_ids(self):
        Task = self.env['project.task']
        for line in self:
            ids = [int(i) for i in (line.task_path or '').split('/') if i]
            ids += [False] * (6 - len(ids))
            for depth, task_id in enumerate(ids[:6], start=1):
                line['level_%s_id' % depth] = Task.browse(task_id) if task_id else Task

    @api.depends('amount_budgeted', 'previous_line_id.amount_budgeted', 'amount_planned',
                 'plan_id.date_approved')
    def _compute_baseline(self):
        for line in self:
            baseline = line.amount_budgeted if line.plan_id.date_approved \
                else line.previous_line_id.amount_budgeted
            line.amount_baseline = baseline
            line.amount_version_diff = line.amount_planned - baseline

    @api.depends('amount_baseline', 'amount_committed', 'amount_actual')
    def _compute_deviation(self):
        for line in self:
            line.amount_deviation = line.amount_committed + line.amount_actual \
                - line.amount_baseline

    @api.constrains('stage')
    def _check_stage_code(self):
        self.env['construction.stage']._check_codes(self)

    @api.constrains('resource_type', 'activity_id')
    def _check_activity(self):
        for line in self:
            if line.resource_type in ('contract', 'labor') and not line.activity_id:
                raise ValidationError(self.env._(
                    'Las líneas de contrata y de personal propio necesitan su actividad (driver): '
                    '%(task)s, %(resource)s%(recipe)s.', task=line.task_id.display_name or '-',
                    resource=line.product_id.display_name or line.resource_type,
                    recipe=self.env._(', receta %s', line.source_ref) if line.source_ref
                    else ''))

    @api.constrains('task_id', 'plan_id')
    def _check_task_project(self):
        for line in self:
            if line.task_id and line.task_id.project_id != line.plan_id.project_id:
                raise ValidationError(self.env._(
                    'El nivel %s no pertenece a la obra del plan.', line.task_id.display_name))

    # Líneas editables solo con el plan en borrador (especificación).
    _LOCKED_ALLOWED = {'date_needed', 'line_state', 'amount_committed', 'amount_actual',
                       'amount_remaining', 'executed_pct', 'stage_parent'}

    def _check_plan_editable(self, vals=None):
        if self.env.context.get('construction_plan_force') is PLAN_FORCE:
            return
        if vals is not None and set(vals) <= self._LOCKED_ALLOWED:
            return
        # Las líneas de un plan en borrador las edita quien planifica (CREVAL
        # v1.0, capítulo 5); Ejecución solo escribe con el contexto de sus
        # asistentes sobre planes aprobados.
        if not self.env.su and not self.env.user.has_group(PLAN_PLANNER_GROUP):
            self.check_access('write')
            raise UserError(self.env._(
                'Edita las líneas del plan quien planifica (grupo Plan: planificador).'))
        locked = self.plan_id.filtered(lambda p: p.state != 'draft')
        if locked:
            raise UserError(self.env._(
                'Las líneas de %s no se pueden cambiar: el plan ya no está en borrador.',
                ', '.join(locked.mapped('name'))))

    @api.model_create_multi
    def create(self, vals_list):
        lines = super().create(vals_list)
        lines._check_plan_editable()
        lines._refresh_control()
        return lines

    def _check_company(self, fnames=None):
        """Al generar el plan se crean miles de líneas cuyas relaciones
        salen del mismo plan y de la misma obra: la validación de Odoo evalúa
        el dominio de cada relación línea por línea (19 s en una obra de
        7.800 líneas). Con ``construction_plan_generating`` se valida igual,
        pero por lotes: cada registro relacionado debe ser compartido o de la
        compañía de la línea o de una superior."""
        if not self.env.context.get('construction_plan_generating'):
            return super()._check_company(fnames)
        names = [name for name in (fnames or self._fields)
                 if self._fields[name].relational and self._fields[name].check_company]
        for company, lines in self.grouped('company_id').items():
            allowed = company.parent_ids | company
            for name in names:
                records = lines[name]
                if 'company_id' not in records._fields:
                    continue
                wrong = records.filtered(lambda r: r.company_id and r.company_id not in allowed)
                if wrong:
                    raise UserError(self.env._(
                        'Las líneas del plan son de %(company)s y %(field)s es de otra compañía: '
                        '%(records)s.', company=company.display_name,
                        field=self._fields[name].string,
                        records=', '.join(wrong[:5].mapped('display_name'))))
        return None

    def write(self, vals):
        self._check_plan_editable(vals)
        res = super().write(vals)
        if self._CONTROL_TRIGGERS & set(vals):
            self._refresh_control()
        return res

    def unlink(self):
        self._check_plan_editable()
        return super().unlink()


class ConstructionResourcePlanLineStageOffer(models.Model):
    """Etapas que se ofrecen: las del perfil de la obra (paquete 1.16, M116-01)."""
    _name = 'construction.resource.plan.line'
    _inherit = ['construction.resource.plan.line', 'construction.stage.offer.mixin']
    _construction_stage_project_path = 'plan_id.project_id'
