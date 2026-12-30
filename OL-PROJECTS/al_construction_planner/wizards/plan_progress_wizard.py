# -*- coding: utf-8 -*-
"""W-07 «Registrar avance» (P-06): unidades de driver de una actividad en los
módulos o ambientes de la selección (donde cuelgan sus líneas), con fotos.
Por defecto propone el saldo; no acepta más que el saldo más la tolerancia
del plan. Si la obra opera con solo su alcance (paquete 1.36, M136-06), se
registra el % de los ambientes elegidos en una sub etapa de instalación."""
from odoo import Command, api, fields, models
from odoo.exceptions import UserError

from ..models.common import DRIVER_TYPES
from ..models.construction_resource_plan import OPEN_STATES


class ConstructionPlanProgressWizard(models.TransientModel):
    _name = 'construction.plan.progress.wizard'
    _inherit = 'construction.plan.supply.mixin'
    _description = 'Registrar avance desde el plan'

    # M136-06: se elige la obra; su plan vigente, si lo tiene, sale de ella.
    available_project_ids = fields.Many2many(
        'project.project', string='Obras donde se reporta',
        compute='_compute_available_project_ids')
    project_id = fields.Many2one(
        'project.project', string='Obra', related=None, required=True, check_company=True,
        domain="[('id', 'in', available_project_ids)]")
    plan_id = fields.Many2one(
        required=False, compute='_compute_plan_id', store=True, readonly=False, precompute=True)
    base = fields.Selection(
        [('plan', 'Plan'), ('scope', 'Alcance')], string='Base', compute='_compute_base')
    install_stage_ids = fields.Many2many(
        'construction.stage', 'construction_plan_progress_wizard_install_stage_rel', 'wizard_id',
        'stage_id', string='Sub etapas de instalación', compute='_compute_install_stage_ids')
    stage_id = fields.Many2one(
        'construction.stage', string='Sub etapa', compute='_compute_stage_id', store=True,
        readonly=False, domain="[('id', 'in', install_stage_ids)]")
    scope_pct = fields.Float(
        string='Avance de cada ambiente', default=100.0, digits=(5, 2),
        help='Avance acumulado del ambiente en la sub etapa: 100 % es terminado.')
    scope_count_text = fields.Char(compute='_compute_scope_count_text')
    # Paquete 1.20, M120-03: las funciones de nivel de la plantilla de la obra.
    construction_level_functions = fields.Char(compute='_compute_construction_level_functions')
    available_activity_ids = fields.Many2many(
        'construction.labor.activity', string='Actividades de la selección',
        compute='_compute_available_activity_ids', check_company=True)
    activity_id = fields.Many2one(
        'construction.labor.activity', string='Actividad', check_company=True,
        domain="[('id', 'in', available_activity_ids)]")
    partner_id = fields.Many2one(
        'res.partner', string='Contrata', check_company=True,
        help='Vacía: todas las líneas de la actividad, tengan o no contrata.')
    date = fields.Date(string='Fecha de ejecución', required=True,
                       default=fields.Date.context_today)
    attachment_ids = fields.Many2many(
        'ir.attachment', 'construction_plan_progress_wizard_attachment_rel', 'wizard_id',
        'attachment_id', string='Fotos', check_company=True)
    line_ids = fields.One2many(
        'construction.plan.progress.wizard.line', 'wizard_id', string='Avance',
        compute='_compute_line_ids', store=True, readonly=False)
    qty_total = fields.Float(
        string='Unidades a reportar', compute='_compute_qty_total', digits='Product Unit')
    uom_id = fields.Many2one(related='activity_id.uom_id', string='Unidad')
    has_tranches = fields.Boolean(compute='_compute_has_tranches')
    tranche_id = fields.Many2one(
        'construction.activity.tranche', string='Tramo',
        domain="[('activity_id', '=', activity_id)]",
        help='Pase o tramo que se reporta: el saldo es el de ese tramo.')

    @api.model
    def default_get(self, fields_list):
        res = super().default_get(fields_list)
        if 'project_id' in fields_list and not res.get('project_id') and res.get('plan_id'):
            res['project_id'] = self.env['construction.resource.plan'].browse(
                res['plan_id']).project_id.id
        return res

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('plan_id') and not vals.get('project_id'):
                vals['project_id'] = self.env['construction.resource.plan'].browse(
                    vals['plan_id']).project_id.id
        return super().create(vals_list)

    @api.depends_context('uid', 'allowed_company_ids')
    def _compute_available_project_ids(self):
        """Obras con plan vigente o que operan con solo su alcance."""
        projects = self.env['project.project'].search([('is_construction_site', '=', True)])
        # sudo: quien reporta puede no leer todos los planes.
        planned = self.env['construction.resource.plan'].sudo().search([
            ('project_id', 'in', projects.ids), ('state', 'in', OPEN_STATES)]).project_id
        self.available_project_ids = projects.filtered(
            lambda p: p in planned or p._construction_operates_without_plan())

    @api.depends('project_id')
    def _compute_plan_id(self):
        for wizard in self:
            if not wizard.plan_id or wizard.plan_id.project_id != wizard.project_id:
                wizard.plan_id = wizard.project_id._construction_current_plan() \
                    if wizard.project_id else False

    @api.depends('project_id', 'plan_id')
    def _compute_base(self):
        for wizard in self:
            wizard.base = 'scope' if wizard.project_id and not wizard.plan_id else 'plan'

    @api.depends('project_id')
    def _compute_install_stage_ids(self):
        for wizard in self:
            wizard.install_stage_ids = self.env['construction.stage']._install_stages(
                wizard.project_id) if wizard.project_id else False

    @api.depends('install_stage_ids')
    def _compute_stage_id(self):
        for wizard in self:
            if wizard.stage_id not in wizard.install_stage_ids:
                wizard.stage_id = wizard.install_stage_ids[:1]

    def _get_scope_units(self):
        """Los ambientes de la selección (los niveles con etapas)."""
        self.ensure_one()
        if not self.task_ids or not self.project_id:
            return self.env['project.task']
        return self.env['project.task'].search([
            ('id', 'child_of', self.task_ids.ids), ('project_id', '=', self.project_id.id),
            ('construction_space_task_id', '!=', False)],
        ).filtered(lambda t: t.construction_space_task_id == t).sorted(
            lambda t: (t.construction_path or '', t.id))

    @api.depends('task_ids', 'project_id', 'base')
    def _compute_scope_count_text(self):
        for wizard in self:
            count = len(wizard._get_scope_units()) if wizard.base == 'scope' else 0
            wizard.scope_count_text = self.env._('1 ambiente') if count == 1 \
                else self.env._('%s ambientes', count) if count else False

    @api.onchange('project_id')
    def _onchange_project_id_selection(self):
        """Otra obra: su selección empieza de nuevo."""
        if self.task_ids.project_id - self.project_id:
            self.task_ids = [Command.clear()]
        if self.activity_id not in self.available_activity_ids:
            self.activity_id = False

    @api.depends('activity_id')
    def _compute_has_tranches(self):
        for wizard in self:
            wizard.has_tranches = bool(wizard.activity_id.tranche_ids)

    def _get_driver_lines(self, activity=None):
        self.ensure_one()
        domain = [('resource_type', 'in', DRIVER_TYPES), ('activity_id', '!=', False),
                  ('task_id', '!=', False)]
        if activity:
            domain.append(('activity_id', '=', activity.id))
        if self.partner_id:
            domain.append(('partner_id', '=', self.partner_id.id))
        return self._get_selected_lines(domain)

    @api.depends('plan_id')
    def _compute_construction_level_functions(self):
        Labels = self.env['construction.level.labels.mixin']
        for wizard in self:
            project = wizard.project_id
            template = project.construction_level_template_id \
                or (project.company_id or self.env.company).construction_level_template_id
            wizard.construction_level_functions = Labels._construction_level_functions(template)

    @api.depends('plan_id', 'task_ids', 'whole_project', 'partner_id')
    def _compute_available_activity_ids(self):
        for wizard in self:
            wizard.available_activity_ids = wizard._get_driver_lines().activity_id \
                if wizard.plan_id else False

    @api.depends('plan_id', 'task_ids', 'whole_project', 'activity_id', 'partner_id', 'tranche_id')
    def _compute_line_ids(self):
        for wizard in self:
            commands = [Command.clear()]
            if wizard.plan_id and wizard.activity_id:
                for line in wizard._get_driver_lines(wizard.activity_id).sorted(
                        lambda l: (l.floor_task_id.sequence, l.apartment_task_id.name or '',
                                   l.task_id.sequence, l.task_id.name or '', l.id)):
                    balance = wizard._get_balance(line)
                    tranche = wizard.tranche_id
                    commands.append(Command.create({
                        'plan_line_id': line.id,
                        'qty_planned': line.qty_planned,
                        'qty_executed': line._get_tranche_executed(tranche) if tranche
                        else line.qty_executed,
                        'qty_pending': line._get_reported_qty(tranche),
                        'qty_balance': balance,
                        'qty_report': max(balance, 0.0),
                    }))
            wizard.line_ids = commands

    def _get_balance(self, line):
        """Presupuestado menos lo reportado o validado (lo rechazado no
        cuenta); con tramo, lo del tramo."""
        tranche = self.tranche_id if self else False
        if tranche:
            return line.qty_planned - line._get_tranche_executed(tranche) \
                - line._get_reported_qty(tranche)
        return line.qty_planned - line.qty_executed - line._get_reported_qty()

    @api.depends('line_ids.qty_report')
    def _compute_qty_total(self):
        for wizard in self:
            wizard.qty_total = sum(wizard.line_ids.mapped('qty_report'))

    def web_read(self, specification):
        """M136-06: el contexto de «Selección» depende de la base, y el cliente no lo
        envía al volver a leer. Sin esto, tras un aviso los ambientes pierden su ruta."""
        if self[:1].base == 'scope' and specification.get('task_ids'):
            specification = dict(specification, task_ids=dict(
                specification['task_ids'],
                context=dict(specification['task_ids'].get('context') or {}, construction_short_route=True)))
        return super().web_read(specification)

    def action_register(self):
        self.ensure_one()
        if self.base == 'scope':
            return self._register_scope()
        if self.plan_id.state not in ('approved', 'in_progress'):
            raise UserError(self.env._('El avance se reporta sobre el plan vigente.'))
        if not self.attachment_ids:
            raise UserError(self.env._('Adjunte al menos una foto del avance.'))
        if not self.activity_id:
            raise UserError(self.env._('Elija la actividad.'))
        if self.has_tranches and not self.tranche_id:
            raise UserError(self.env._(
                'La actividad %s se paga por tramos: elija el tramo que se reporta.',
                self.activity_id.display_name))
        rows = self.line_ids.filtered(
            lambda r: r.plan_line_id.product_uom_id.compare(r.qty_report, 0.0) > 0)
        if not rows:
            raise UserError(self.env._('No hay unidades que reportar.'))
        for row in rows:
            line = row.plan_line_id
            limit = self._get_balance(line) + line._get_tolerance_qty()
            if line.product_uom_id.compare(row.qty_report, limit) > 0:
                raise UserError(self.env._(
                    '%(task)s: se reportan %(qty)s %(uom)s y el saldo (con la tolerancia del '
                    'plan) es %(limit)s.', task=line.task_id.display_name,
                    qty=round(row.qty_report, 2), uom=line.product_uom_id.name,
                    limit=round(max(limit, 0.0), 2)))
        Progress = self.env['construction.task.progress']
        progresses = Progress
        for row in rows:
            line = row.plan_line_id
            photos = self._copy_photos()
            progress = Progress.create({
                'task_id': line.task_id.id,
                'activity_id': line.activity_id.id,
                'plan_line_id': line.id,
                'date': self.date,
                'qty': row.qty_report,
                'tranche_id': self.tranche_id.id or False,
                'attachment_ids': [Command.set(photos.ids)],
            })
            photos.write({'res_id': progress.id})
            progresses |= progress
        return self._action_registered(progresses)

    def _register_scope(self):
        """Un avance por ambiente de la selección; el que ya llegó a ese % no
        registra nada."""
        Progress = self.env['construction.task.progress']
        Progress.check_access('create')
        if not self.task_ids:
            raise UserError(self.env._('Elija los ambientes.'))
        if not self.stage_id:
            raise UserError(self.env._('Elija la sub etapa.'))
        if not self.attachment_ids:
            raise UserError(self.env._('Adjunte al menos una foto del avance.'))
        units = self._get_scope_units()
        if not units:
            raise UserError(self.env._('La selección no tiene ambientes.'))
        done = Progress._construction_scope_done(units)
        units = units.filtered(
            lambda t: done.get((t.id, self.stage_id.code), (0.0, 0.0))[1] < self.scope_pct)
        if not units:
            raise UserError(self.env._('Esos ambientes ya tienen registrado ese avance.'))
        progresses = Progress
        for unit in units:
            photos = self._copy_photos()
            progress = Progress.create({
                'task_id': unit.id, 'stage': self.stage_id.code, 'scope_pct': self.scope_pct,
                'date': self.date, 'attachment_ids': [Command.set(photos.ids)]})
            photos.write({'res_id': progress.id})
            progresses |= progress
        return self._action_registered(progresses)

    def _action_registered(self, progresses):
        return {
            'type': 'ir.actions.act_window',
            'name': self.env._('Avances registrados'),
            'res_model': 'construction.task.progress',
            'view_mode': 'list,form',
            'domain': [('id', 'in', progresses.ids)],
            'context': {'create': False},
        }

    def _copy_photos(self):
        """Copia de las fotos para cada avance (cada uno es dueño de las suyas;
        el archivo se guarda una sola vez en el almacén de adjuntos)."""
        return self.attachment_ids.copy({'res_model': 'construction.task.progress', 'res_id': 0})


class ConstructionPlanProgressWizardLine(models.TransientModel):
    _name = 'construction.plan.progress.wizard.line'
    _inherit = ['construction.level.labels.mixin']
    _description = 'Fila del registro de avance'

    wizard_id = fields.Many2one(
        'construction.plan.progress.wizard', string='Asistente', required=True,
        ondelete='cascade')
    plan_line_id = fields.Many2one(
        'construction.resource.plan.line', string='Línea del plan', required=True)
    # M120-03: «Nivel», sin nombres de mobiliario.
    task_id = fields.Many2one(related='plan_line_id.task_id', string='Nivel')
    apartment_task_id = fields.Many2one(
        related='plan_line_id.apartment_task_id', string='Departamento')
    typology_id = fields.Many2one(related='plan_line_id.typology_id', string='Tipología')
    partner_id = fields.Many2one(related='plan_line_id.partner_id', string='Contrata')
    uom_id = fields.Many2one(related='plan_line_id.product_uom_id', string='Unidad')
    qty_planned = fields.Float(string='Presupuestado', digits='Product Unit')
    qty_executed = fields.Float(string='Acumulado', digits='Product Unit')
    qty_pending = fields.Float(
        string='Por validar', digits='Product Unit', help='Reportado y aún no validado.')
    qty_balance = fields.Float(string='Saldo', digits='Product Unit')
    qty_report = fields.Float(string='Reportar hoy', digits='Product Unit')
    progress_pct = fields.Float(string='Avance resultante', compute='_compute_progress_pct')

    @api.depends('qty_report', 'qty_executed', 'qty_pending', 'qty_planned')
    def _compute_progress_pct(self):
        for row in self:
            done = row.qty_executed + row.qty_pending + row.qty_report
            row.progress_pct = min(done / row.qty_planned, 1.0) if row.qty_planned else 0.0

    @api.model
    def _construction_level_label_fields(self):
        return {'apartment_task_id': 'apartment'}
