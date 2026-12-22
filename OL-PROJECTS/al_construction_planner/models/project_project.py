# -*- coding: utf-8 -*-
from datetime import timedelta

from odoo import api, fields, models
from odoo.exceptions import UserError, ValidationError
from odoo.tools import SQL

from .common import PURCHASE_DESTINATIONS, WEEKDAYS
from .construction_resource_plan import DRAFT_STATES, OPEN_STATES

ASSIGN_MANAGER_GROUP = 'al_construction_planner.group_planner_assign_manager'


class ProjectProject(models.Model):
    _inherit = 'project.project'

    # También lo define al_construction_material_request (con la ubicación de
    # la obra); el núcleo lo necesita sin depender de él.
    # Lo que se revisa de la obra (paquete 14, CR-125): quien tiene algo por
    # aprobar de una obra ajena la ve mientras le toca.
    construction_review_ids = fields.One2many(
        'tier.review', 'construction_project_id', string='Revisiones por niveles')
    is_construction_site = fields.Boolean(
        string='Es obra', help='Habilita el planificador y, con compras, los requerimientos de '
                               'materiales y la ubicación de obra.')
    # Paquete 1.20, M120-05: los tipos de recurso del perfil de la obra.
    construction_resource_type_codes = fields.Char(
        compute='_compute_construction_resource_type_codes')
    construction_can_assign_manager = fields.Boolean(
        string='Puede cambiar el gerente de proyecto',
        compute='_compute_construction_can_assign_manager')
    construction_profile_id = fields.Many2one(
        'construction.vertical.profile', string='Perfil de vertical',
        help='El rubro de la obra (v1.7, M17-05). Por defecto, el de la compañía; una obra de '
             'otro perfil toma al crearla la plantilla de niveles de ese perfil.')
    construction_level_template_id = fields.Many2one(
        'construction.level.template', string='Plantilla de niveles',
        compute='_compute_construction_level_template_id', store=True, readonly=False,
        help='Niveles del árbol de la obra y su nombre (Torre › Piso › Departamento › '
             'Ambiente › Mueble › Módulo). Vacía: Piso › Departamento › Ambiente › Módulo. '
             'No se cambia con un plan aprobado.')
    construction_purchase_destination = fields.Selection(
        PURCHASE_DESTINATIONS, string='Destino de la compra masiva',
        compute='_compute_construction_purchase_destination', store=True, readonly=False,
        help='El de la plantilla de niveles; se puede cambiar en cada obra (v1.7, M17-14).')
    construction_plan_ids = fields.One2many(
        'construction.resource.plan', 'project_id', string='Planes de recursos')
    construction_plan_count = fields.Integer(
        string='Nº de planes de recursos', compute='_compute_construction_plan_count')
    construction_typology_ids = fields.One2many(
        'construction.typology', 'project_id', string='Tipologías')
    construction_typology_count = fields.Integer(
        string='Nº de tipologías', compute='_compute_construction_plan_count')

    construction_number_count = fields.Integer(
        string='Números de documentos dados', copy=False, readonly=True,
        groups='base.group_system',
        help='Se escribe al numerar un documento de la obra, para que dos personas a la vez no '
             'reciban el mismo número.')

    def _construction_own_code(self):
        """El código de la obra, o vacío si no tiene (paquete 21 de CREVAL)."""
        self.ensure_one()
        return (self['construction_code'] or '').strip() \
            if 'construction_code' in self._fields else ''

    def _construction_name_without_code(self):
        """El nombre de la obra sin el código con el que empieza."""
        self.ensure_one()
        name, code = (self.name or '').strip(), self._construction_own_code()
        return name[len(code):].strip() or name if code and name.startswith(code) else name

    def _construction_numbers_documents(self):
        """¿Los documentos nuevos de esta obra llevan su código (paquete 21)?
        Una obra sin código sigue con las secuencias."""
        self.ensure_one()
        company = self.company_id or self.env.company
        return bool(company.construction_document_code and self._construction_own_code())

    def _construction_document_prefix(self, kind):
        """«<código de la obra>-<kind>-»: el código de la obra o, sin él, el
        primer término de su nombre (paquete 18 de CREVAL, CR-144)."""
        self.ensure_one()
        code = 'construction_code' in self._fields and self['construction_code'] \
            or (self.name or '').split(' ')[0]
        return '%s-%s-' % (code or kind, kind)

    def _construction_document_name(self, model_name, kind, taken=0, digits=4,
                                    project_field='project_id'):
        """Número por obra de un documento: «<código>-<kind>-0001», después
        del mayor número de la obra con ese prefijo (no del conteo, que repite
        números al borrar uno). ``taken``: los números ya dados en la misma
        creación. Lo usan el avance, la valorización, la liquidación y el
        deductivo. Paquete 21, CR-166: ``digits``, las cifras del correlativo;
        ``project_field``, el campo de la obra en el documento."""
        self.ensure_one()
        self._construction_lock_numbers()
        prefix = self._construction_document_prefix(kind)
        # sudo: el número sigue a los documentos de toda la obra, también los
        # que el usuario no ve.
        names = self.env[model_name].sudo().with_context(active_test=False).search(
            [(project_field, '=', self.id), ('name', '=like', prefix + '%')]).mapped('name')
        last = max((int(name[len(prefix):]) for name in names
                    if name[len(prefix):].isdigit()), default=0)
        return '%s%0*d' % (prefix, digits, last + taken + 1)

    def _construction_lock_numbers(self):
        """El número se calcula de a uno por obra (CR-166, punto 6). Se escribe
        la fila de la obra, y no solo se bloquea: quien esperaba lee con una
        foto anterior y, al chocar con la escritura, Odoo repite su operación
        y ve el número que ya se dio."""
        self.env.cr.execute(SQL(
            'UPDATE project_project SET construction_number_count = '
            'COALESCE(construction_number_count, 0) + 1 WHERE id = %s', self.id))
        self.invalidate_recordset(['construction_number_count'], flush=False)

    @api.model
    def _construction_number_vals(self, vals_list, model_name, kind, digits=4,
                                  project_field='project_id', blank='/'):
        """Pone el número por obra a los documentos que nacen sin él, si la
        compañía de la obra lo usa (CR-166). Los demás quedan para la
        secuencia de su modelo."""
        taken = {}
        for vals in vals_list:
            if (vals.get('name') or blank) != blank or not vals.get(project_field):
                continue
            # sudo: solo el código de la obra y el ajuste de su compañía.
            project_sudo = self.sudo().browse(vals[project_field])
            if not project_sudo._construction_numbers_documents():
                continue
            vals['name'] = project_sudo._construction_document_name(
                model_name, kind, taken.get(project_sudo.id, 0), digits, project_field)
            taken[project_sudo.id] = taken.get(project_sudo.id, 0) + 1

    @api.model_create_multi
    def create(self, vals_list):
        # Por defecto, el perfil de la compañía (no como default del campo: la
        # columna de la compañía aún no existe al instalar).
        for vals in vals_list:
            company = self.env['res.company'].browse(vals.get('company_id')) \
                if vals.get('company_id') else self.env.company
            if 'construction_profile_id' not in vals:
                vals['construction_profile_id'] = company.construction_profile_id.id
            if vals.get('is_construction_site', self.env.context.get(
                    'default_is_construction_site')) and not vals.get('is_template'):
                self._construction_set_default_manager(vals, company)
        projects = super().create(vals_list)
        projects._construction_ensure_account()
        return projects

    @api.model
    def default_get(self, fields_list):
        # El alta de una obra propone el gerente de la compañía, no a quien la
        # escribe (paquete 15, CR-126).
        values = super().default_get(fields_list)
        if 'user_id' in fields_list and self.env.context.get('default_is_construction_site') \
                and 'default_user_id' not in self.env.context:
            manager = self.env.company.construction_default_manager_id
            if manager:
                values['user_id'] = manager.id
        return values

    @api.model
    def _construction_set_default_manager(self, vals, company):
        """Paquete 15, CR-126: la obra que se guarda sin gerente de proyecto
        toma el de la compañía. Sin parámetro, el dato vacío se pide; si el
        campo no viene, queda el valor por defecto de Odoo (quien la crea)."""
        if vals.get('user_id'):
            return
        manager = company.construction_default_manager_id
        if manager:
            vals['user_id'] = manager.id
        elif 'user_id' in vals:
            raise UserError(self.env._(
                'Indique el gerente de proyecto de la obra o configure el «Gerente de proyecto '
                'por defecto» en Ajustes › Planificación de obra.'))

    def _construction_check_manager_change(self, vals):
        """Paquete 15, CR-126: en una obra, el gerente de proyecto lo cambia
        quien tiene el grupo, y no queda vacío."""
        changed = self.filtered(
            lambda p: p.is_construction_site and not p.is_template
            and p.user_id.id != (vals['user_id'] or False))
        if not changed:
            return
        if not vals['user_id']:
            raise UserError(self.env._(
                'La obra %s necesita un gerente de proyecto.', changed[0].display_name))
        if not self.env.su and not self.env.user.has_group(ASSIGN_MANAGER_GROUP):
            raise UserError(self.env._(
                'El gerente de proyecto de una obra lo cambia la jefatura de proyectos o la '
                'gerencia.'))

    def _construction_check_manager(self):
        """Paquete 15, CR-126: una obra sin gerente de proyecto no pide
        aprobaciones ni procesa sus requerimientos."""
        # sudo: quien pide puede no leer la obra; solo se mira su gerente.
        for site in self.sudo():
            if site.is_construction_site and not site.is_template and not site.user_id:
                code = site['construction_code'] if 'construction_code' in site._fields else False
                raise UserError(self.env._(
                    'La obra %s no tiene gerente de proyecto. Asígnelo en la obra para continuar.',
                    code or site.display_name))

    @api.depends_context('uid')
    def _compute_construction_can_assign_manager(self):
        allowed = self.env.su or self.env.user.has_group(ASSIGN_MANAGER_GROUP)
        for project in self:
            project.construction_can_assign_manager = allowed

    def write(self, vals):
        if 'user_id' in vals:
            self._construction_check_manager_change(vals)
        if vals.get('is_construction_site') and not vals.get('user_id'):
            for project in self.filtered(lambda p: not p.is_construction_site and not p.is_template
                                         and ('user_id' in vals or not p.user_id)):
                manager_vals = {'user_id': False}
                self._construction_set_default_manager(
                    manager_vals, project.company_id or self.env.company)
                super(ProjectProject, project).write(manager_vals)
                vals = {key: value for key, value in vals.items() if key != 'user_id'}
        res = super().write(vals)
        if vals.get('is_construction_site'):
            self._construction_ensure_account()
        return res

    def _construction_ensure_account(self):
        """Cuenta analítica de la obra: el control del plan (comprometido y
        real) va por ella. Sin Hojas de horas ni el requerimiento de obra,
        nadie más la crea."""
        self.filtered(lambda p: p.is_construction_site and not p.account_id
                      and not p.is_template)._create_analytic_account()

    @api.depends('construction_profile_id')
    def _compute_construction_level_template_id(self):
        # La de la compañía (aplicar un perfil la deja con la suya); una obra
        # de otro perfil, la de ese perfil. Una compañía que recibió su perfil
        # al actualizar a la v1.7 sin plantilla sigue con el árbol clásico.
        for project in self:
            if not project.construction_level_template_id:
                company = project.company_id or self.env.company
                profile = project.construction_profile_id
                if profile and profile != company.construction_profile_id:
                    template = profile.level_template_id
                else:
                    template = company.construction_level_template_id
                project.construction_level_template_id = template

    @api.depends('construction_level_template_id.purchase_destination')
    def _compute_construction_purchase_destination(self):
        for project in self:
            project.construction_purchase_destination = \
                project.construction_level_template_id.purchase_destination or \
                project.construction_purchase_destination or 'general'

    # Semana de la obra (especificación: jueves a miércoles, liquidación el
    # jueves y pago el sábado; configurable por obra con valor por defecto de
    # la compañía).
    construction_week_start_day = fields.Selection(
        WEEKDAYS, string='Inicio de semana', compute='_compute_construction_week_days',
        store=True, readonly=False,
        help='Primer día de las semanas de liquidación de la obra; el cierre es el día '
             'anterior.')
    construction_settlement_day = fields.Selection(
        WEEKDAYS, string='Día de liquidación', compute='_compute_construction_week_days',
        store=True, readonly=False,
        help='Primer día con este nombre después del cierre de la semana. Si es feriado, se '
             'corre al día hábil anterior.')
    construction_payment_day = fields.Selection(
        WEEKDAYS, string='Día de pago', compute='_compute_construction_week_days',
        store=True, readonly=False,
        help='Primer día con este nombre desde la liquidación: es el vencimiento de la '
             'factura de la contrata. Si es feriado, se corre al día hábil anterior.')
    construction_current_plan_id = fields.Many2one(
        'construction.resource.plan', string='Plan vigente',
        compute='_compute_construction_current_plan_id')
    construction_supervisor_ids = fields.Many2many(
        'res.users', 'project_construction_supervisor_rel', 'project_id', 'user_id',
        string='Supervisores de obra', domain=[('share', '=', False)],
        help='Con el responsable del proyecto, son «sus obras» en el inicio de la '
             'aplicación: el supervisor ve ahí solo los avances por validar de ellas.')

    @api.depends('company_id')
    def _compute_construction_week_days(self):
        for project in self:
            company = project.company_id or self.env.company
            project.construction_week_start_day = (
                project.construction_week_start_day or company.construction_week_start_day or '3')
            project.construction_settlement_day = (
                project.construction_settlement_day or company.construction_settlement_day or '3')
            project.construction_payment_day = (
                project.construction_payment_day or company.construction_payment_day or '5')

    def _construction_period(self, day):
        """Semana de liquidación que contiene ``day``: (inicio, fin)."""
        self.ensure_one()
        start_day = int(self.construction_week_start_day or '3')
        start = day - timedelta(days=(day.weekday() - start_day) % 7)
        return start, start + timedelta(days=6)

    def _construction_settlement_dates(self, period_start):
        """Fechas de liquidación y de pago de la semana que empieza en
        ``period_start``: el primer día de liquidación después del cierre y el
        primer día de pago desde ese día, corridos al día hábil anterior si
        caen en feriado del calendario de la compañía."""
        self.ensure_one()
        company = self.company_id or self.env.company
        after_close = period_start + timedelta(days=7)
        settlement_day = int(self.construction_settlement_day or '3')
        payment_day = int(self.construction_payment_day or '5')
        settlement = after_close + timedelta(days=(settlement_day - after_close.weekday()) % 7)
        payment = settlement + timedelta(days=(payment_day - settlement.weekday()) % 7)
        return (company._construction_previous_working_day(settlement),
                company._construction_previous_working_day(payment))

    def _compute_construction_plan_count(self):
        plans = dict(self.env['construction.resource.plan']._read_group(
            [('project_id', 'in', self.ids)], ['project_id'], ['__count']))
        typologies = dict(self.env['construction.typology']._read_group(
            [('project_id', 'in', self.ids)], ['project_id'], ['__count']))
        for project in self:
            project.construction_plan_count = plans.get(project, 0)
            project.construction_typology_count = typologies.get(project, 0)

    @api.constrains('construction_level_template_id')
    def _check_construction_level_template(self):
        """La plantilla de niveles no cambia con un plan aprobado: el árbol ya
        está costeado con esos niveles."""
        for project in self:
            approved = project.construction_plan_ids.filtered(
                lambda p: p.state in ('approved', 'in_progress', 'closed'))
            levels = self.env['project.task'].search_count([
                ('project_id', '=', project.id), ('construction_level_line_id', '!=', False),
                ('construction_level_line_id.template_id', '!=', project.construction_level_template_id.id)])
            if approved and levels:
                raise ValidationError(self.env._(
                    'La obra %s ya tiene un plan aprobado: no se le cambia la plantilla de niveles.',
                    project.display_name))

    def _construction_distance_m(self, latitude, longitude):
        """Distancia en metros de un punto a la sede de la obra (fase 17); 0
        si la obra no tiene sede con ubicación."""
        self.ensure_one()
        site = self._construction_site() if hasattr(self, '_construction_site') else False
        if not site or not (site.latitude or site.longitude):
            return 0.0
        return site._distance_to(latitude, longitude)

    def _construction_level_lines(self):
        """Niveles de la plantilla de la obra por función del planificador:
        ``{'group': [líneas de arriba abajo], 'floor': línea, 'apartment': …,
        'space': …, 'furniture': …, 'module': …}``. Vacío sin plantilla."""
        self.ensure_one()
        template = self.construction_level_template_id
        if not template:
            return {}
        result = {'group': []}
        for line in template.line_ids.sorted(lambda l: (l.sequence, l.id)):
            if line.level == 'group':
                result['group'].append(line)
            else:
                result[line.level] = line
        return result

    def _construction_level_vals(self, level, depth=0):
        """Valores del nivel para crear una tarea de la obra: la línea de la
        plantilla (``depth``: posición entre los agrupadores superiores)."""
        self.ensure_one()
        lines = self._construction_level_lines()
        line = lines.get('group', [])[depth] if level == 'group' and \
            depth < len(lines.get('group', [])) else lines.get(level) if level != 'group' else False
        vals = {'construction_level': level}
        if line:
            vals['construction_level_line_id'] = line.id
        return vals

    def _construction_home_extra(self):
        """Lo que muestra Inicio de una obra sin plan: cada puente completa la
        venta, el estado de la hoja y las acciones (métodos de la obra sin
        argumentos), porque el núcleo no depende de ellos (M117-09)."""
        self.ensure_one()
        return {'sale': '', 'sheet_state': '', 'actions': []}

    def _construction_current_plan(self):
        """Plan vigente de la obra o, si aún no se aprobó ninguno, el que está
        en preparación."""
        self.ensure_one()
        Plan = self.env['construction.resource.plan']
        return (Plan.search([('project_id', '=', self.id), ('state', 'in', OPEN_STATES)], limit=1)
                or Plan.search([('project_id', '=', self.id), ('state', 'in', DRAFT_STATES)],
                               limit=1))

    def _construction_portfolio_plan(self):
        """Plan de la obra en la cartera (CR-59): el vigente, el que está en
        preparación o, con la obra terminada, el último cerrado."""
        self.ensure_one()
        return self._construction_current_plan() or self.env['construction.resource.plan'].search(
            [('project_id', '=', self.id), ('state', '=', 'closed')], order='id desc', limit=1)

    def _construction_portfolio_stage(self, plan):
        """Etapa de la obra en la cartera del Inicio (paquete 7 de CREVAL,
        CR-59): «planning» (sin plan o plan en borrador o por aprobar),
        «execution» (aprobado o en ejecución) o «postsale» (plan cerrado o lo
        que agreguen los puentes con ``_construction_in_postsale``)."""
        self.ensure_one()
        if not plan or plan.state in ('draft', 'to_approve'):
            return 'planning'
        if plan.state == 'closed' or self._construction_in_postsale():
            return 'postsale'
        return 'execution'

    def _construction_in_postsale(self):
        """Gancho de los puentes: obra entregada con postventa abierta."""
        return False

    def _construction_supervised_domain(self, user=None):
        """Obras del supervisor: las que tiene como responsable o como
        supervisor de obra."""
        user = user or self.env.user
        return ['|', ('user_id', '=', user.id), ('construction_supervisor_ids', 'in', user.ids)]

    def action_view_construction_plans(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': self.env._('Planes de recursos'),
            'res_model': 'construction.resource.plan',
            'view_mode': 'list,form',
            'domain': [('project_id', '=', self.id)],
            'context': {'default_project_id': self.id},
        }

    def action_view_construction_typologies(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': self.env._('Tipologías'),
            'res_model': 'construction.typology',
            'view_mode': 'list,form',
            'domain': [('project_id', '=', self.id)],
            'context': {'default_project_id': self.id},
        }

    def _compute_construction_current_plan_id(self):
        Plan = self.env['construction.resource.plan']
        for project in self:
            project.construction_current_plan_id = project._construction_current_plan() \
                if project.is_construction_site and project.id else Plan

    def _construction_plan_or_raise(self):
        self.ensure_one()
        plan = self._construction_current_plan()
        if not plan:
            raise UserError(self.env._('La obra %s aún no tiene plan de recursos.',
                                       self.display_name))
        return plan

    def action_construction_open_tree(self):
        self.ensure_one()
        # Paquete 1.30, M130-03: la obra que opera sin plan abre su árbol sin plan.
        if not self._construction_current_plan() and self._construction_without_plan():
            return {
                'type': 'ir.actions.client',
                'tag': 'al_construction_planner.plan_tree',
                'name': self.env._('Árbol de recursos · %s', self.display_name),
                'context': {'construction_tree_project_id': self.id},
            }
        return self._construction_plan_or_raise().action_open_tree()

    def action_construction_open_schedule(self):
        self.ensure_one()
        return self._construction_schedule_action()

    def _construction_schedule_action(self):
        """«Cronograma de la obra» con su plan o, sin plan de recursos, con las
        tareas de la obra (paquete 20, CR-160)."""
        self.ensure_one()
        plan = self._construction_current_plan()
        action = plan.action_open_schedule() if plan else \
            self.env['construction.resource.plan'].action_open_schedule_for(self)
        action['context'] = dict(action.get('context') or {},
                                 construction_schedule_project_id=self.id)
        if self._construction_schedule_load():
            # Con un cronograma de Project, se abre donde se ve.
            action['context']['construction_rows'] = 'tasks'
        return action

    def action_construction_load_schedule(self):
        """«Cargar cronograma de Project»."""
        self.ensure_one()
        self.check_access('read')
        Wizard = self.env['construction.project.schedule.wizard']
        Wizard._construction_check_planner()
        return Wizard._construction_open({'project_id': self.id})

    @api.depends('construction_profile_id', 'company_id.construction_profile_id')
    def _compute_construction_resource_type_codes(self):
        from .construction_vertical_profile import profile_resource_type_codes
        for project in self:
            profile = project.construction_profile_id or project.company_id.construction_profile_id
            project.construction_resource_type_codes = profile_resource_type_codes(
                self.env, profile)
