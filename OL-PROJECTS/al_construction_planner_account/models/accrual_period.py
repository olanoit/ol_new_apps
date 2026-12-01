# -*- coding: utf-8 -*-
"""Periodo de cierre del devengado (paquete 9, CR-85).

Uno por compañía y mes. Va del día siguiente al corte anterior hasta la fecha
de corte. El contador sigue sus ocho pasos en orden; cada paso dice si está
listo y cuántas obras tiene con cifras aprobadas o calculadas por el sistema.
La pestaña «Estado por obra» dice de dónde sale cada cifra de cada obra.

Las personas solo leen el periodo: los cambios de estado y de fecha pasan por
sus acciones, que comprueban el alcance del puesto y escriben con ``sudo``
(regla de la suite del 16-nov-2026)."""
from dateutil.relativedelta import relativedelta

from odoo import api, fields, models
from odoo.exceptions import AccessError, UserError
from odoo.tools.misc import format_date

MONTHS = ('ene', 'feb', 'mar', 'abr', 'may', 'jun', 'jul', 'ago', 'sep', 'oct', 'nov', 'dic')
PERIOD_STATES = [('open', 'Abierto'), ('closing', 'En cierre'), ('closed', 'Cerrado')]
#: Pasos del cierre: (código, nombre, texto del botón). El código es un
#: comportamiento de este módulo, no un registro de un catálogo.
STEPS = [
    ('progress', 'Avance al corte', 'Calcular'),
    ('labor', 'Costo de personal', 'Abrir'),
    ('consumption', 'Consumo de materiales', 'Abrir'),
    ('contracts', 'Contratas', 'Abrir'),
    ('cost_closing', 'Cierre de costos del mes', 'Abrir'),
    ('destinations', 'Destinos del periodo', 'Generar'),
    ('income', 'Cierre de ingresos por obra', 'Abrir'),
    ('close', 'Cerrar el periodo', 'Cerrar'),
]
STEP_STATES = [('done', 'Listo'), ('running', 'En curso'), ('pending', 'Pendiente')]
SOURCE_STATES = [('approved', 'Aprobado'), ('calculated', 'Calculado por el sistema'),
                 ('none', 'Sin datos')]
#: Fuentes de la pestaña «Estado por obra», en su orden.
SOURCES = ('tareo', 'consumption', 'contracts', 'progress')


class ConstructionAccrualPeriod(models.Model):
    _name = 'construction.accrual.period'
    _description = 'Periodo de cierre del devengado'
    _inherit = ['mail.thread', 'mail.activity.mixin']
    _order = 'company_id, month desc'
    _check_company_auto = True

    name = fields.Char(string='Periodo', compute='_compute_name', store=True)
    company_id = fields.Many2one(
        'res.company', string='Compañía', required=True, index=True, readonly=True,
        default=lambda self: self.env.company)
    month = fields.Date(string='Mes', required=True, readonly=True)
    cutoff_date = fields.Date(string='Fecha de corte', required=True, readonly=True,
                              tracking=True)
    previous_id = fields.Many2one(
        'construction.accrual.period', string='Periodo anterior', readonly=True,
        check_company=True)
    date_from = fields.Date(string='Desde', compute='_compute_date_from', store=True,
                            help='El día siguiente al corte del periodo anterior.')
    state = fields.Selection(PERIOD_STATES, string='Estado', default='open', required=True,
                             readonly=True, tracking=True)
    step_ids = fields.One2many('construction.accrual.period.step', 'period_id', string='Pasos',
                               readonly=True)
    site_status_ids = fields.One2many(
        'construction.accrual.site.status', 'period_id', string='Estado por obra', readonly=True)
    progress_ids = fields.One2many('construction.accrual.progress', 'period_id',
                                   string='Avance al corte', readonly=True)
    progress_count = fields.Integer(compute='_compute_progress_count')
    closed_by_id = fields.Many2one('res.users', string='Cerrado por', readonly=True)
    closed_date = fields.Datetime(string='Cerrado el', readonly=True)
    reopen_count = fields.Integer(string='Reaperturas', readonly=True)
    step_done_count = fields.Integer(string='Pasos listos', compute='_compute_step_summary')
    next_step_id = fields.Many2one('construction.accrual.period.step', string='Paso siguiente',
                                   compute='_compute_step_summary')

    _company_month_unique = models.Constraint(
        'unique(company_id, month)', 'La compañía ya tiene un periodo de cierre para ese mes.')

    @api.depends('month')
    def _compute_name(self):
        for period in self:
            period.name = '%s-%s' % (MONTHS[period.month.month - 1], period.month.year) \
                if period.month else '/'

    @api.depends('previous_id.cutoff_date', 'month', 'company_id')
    def _compute_date_from(self):
        for period in self:
            if not period.month:
                period.date_from = False
                continue
            previous = period.previous_id.cutoff_date or period.company_id\
                ._construction_accrual_cutoff(period.month - relativedelta(months=1))
            period.date_from = previous + relativedelta(days=1)

    def _compute_progress_count(self):
        for period in self:
            period.progress_count = len(period.progress_ids)

    @api.depends('step_ids.state')
    def _compute_step_summary(self):
        for period in self:
            steps = period.step_ids.sorted('sequence')
            period.step_done_count = len(steps.filtered(lambda s: s.state == 'done'))
            period.next_step_id = steps.filtered(lambda s: s.state != 'done')[:1]

    @api.model_create_multi
    def create(self, vals_list):
        periods = super().create(vals_list)
        periods._accrual_create_steps()
        return periods

    def _accrual_create_steps(self):
        Step_sudo = self.env['construction.accrual.period.step'].sudo()
        for period in self:
            Step_sudo.create([{'period_id': period.id, 'sequence': index, 'code': code}
                              for index, (code, _name, _button) in enumerate(STEPS, 1)])

    # ------------------------------------------------------------------
    # Periodo en curso
    # ------------------------------------------------------------------
    @api.model
    def _accrual_current(self, company=None):
        """El periodo abierto o en cierre de la compañía; si no hay, lo crea:
        el mes siguiente al último cerrado o, sin ninguno, el mes de hoy."""
        company = company or self.env.company
        domain = [('company_id', '=', company.id)]
        period = self.search(domain + [('state', '!=', 'closed')], order='month', limit=1)
        if period:
            return period
        last = self.search(domain, order='month desc', limit=1)
        today = fields.Date.context_today(self)
        month = (last.month + relativedelta(months=1)) if last else today.replace(day=1)
        # sudo: el periodo lo crea el sistema la primera vez que alguien abre
        # el módulo; las personas no crean periodos.
        return self.sudo()._accrual_new(company, month, last).sudo(False)

    @api.model
    def _accrual_new(self, company, month, previous=None):
        month = month.replace(day=1)
        return self.create({
            'company_id': company.id, 'month': month,
            'cutoff_date': company._construction_accrual_cutoff(month),
            'previous_id': previous.id if previous else False,
        })

    # ------------------------------------------------------------------
    # Obras del periodo
    # ------------------------------------------------------------------
    def _accrual_sites(self):
        """Obras en ejecución de la compañía, con orden de venta del contrato
        y con la función encendida en su perfil (o en el de la compañía). Las
        de otra vertical no entran; una obra sin contrato no tiene ingreso que
        devengar."""
        self.ensure_one()
        Project_sudo = self.env['project.project'].sudo()
        projects = Project_sudo.search([
            ('is_construction_site', '=', True), ('is_template', '=', False),
            ('construction_sale_order_id', '!=', False),
            ('company_id', 'in', (self.company_id.id, False))])
        company_profile = self.company_id.construction_profile_id
        result = Project_sudo.browse()
        for project in projects:
            # En Odoo 19 la compañía del proyecto es opcional: sin ella, la
            # obra es de la compañía de su orden de venta del contrato.
            company = project.company_id or project.construction_sale_order_id.company_id
            if company != self.company_id:
                continue
            profile = project.construction_profile_id or company_profile
            if profile and not profile.feature_accrual:
                continue
            plan = project._construction_portfolio_plan()
            if plan and project._construction_portfolio_stage(plan) == 'execution':
                result |= project
        return result.sudo(False)

    # ------------------------------------------------------------------
    # Controles
    # ------------------------------------------------------------------
    def _accrual_check(self, flag='approve_closing'):
        flags = self.env['construction.accrual.scope']._accrual_flags(company=self.company_id)
        if not flags or not flags.get(flag):
            raise AccessError(self.env._('Su puesto no hace el cierre del devengado.'))
        return flags

    def _accrual_check_editable(self):
        for period in self:
            if period.state == 'closed':
                raise UserError(self.env._('El periodo %s está cerrado.', period.name))

    # ------------------------------------------------------------------
    # Acciones
    # ------------------------------------------------------------------
    def action_start_closing(self):
        """«Iniciar el cierre»: pasa a «En cierre» y calcula lo que el sistema
        propone (en esta entrega, el avance al corte)."""
        self.ensure_one()
        self._accrual_check()
        if self.state != 'open':
            raise UserError(self.env._('El periodo ya está en cierre o cerrado.'))
        self.sudo().state = 'closing'
        self._accrual_on_start()
        return True

    def _accrual_on_start(self):
        """Gancho de las entregas siguientes: arman sus documentos y crean las
        actividades de aprobación al iniciar el cierre."""
        self.ensure_one()
        self._accrual_compute_progress()

    def action_compute_progress(self):
        """Paso 1, «Calcular»: avance al corte de cada obra del periodo."""
        self.ensure_one()
        self._accrual_check()
        self._accrual_check_editable()
        self._accrual_compute_progress()
        return True

    def _accrual_compute_progress(self):
        self.ensure_one()
        Progress = self.env['construction.accrual.progress']
        for project in self._accrual_sites():
            Progress._accrual_compute(self, project)
        self._accrual_refresh_status()

    def _accrual_close_blockers(self):
        """[(obra, qué le falta)] para cerrar. Las entregas siguientes suman
        los suyos con ``super()`` (el cierre de ingresos, CR-77)."""
        self.ensure_one()
        computed = self.progress_ids.project_id
        return [(project, self.env._('sin avance al corte calculado'))
                for project in self._accrual_sites() if project not in computed]

    def action_close(self):
        """Paso 8, «Cerrar el periodo»: deja fijos los cálculos y abre el
        periodo siguiente."""
        self.ensure_one()
        self._accrual_check()
        if self.state == 'closed':
            raise UserError(self.env._('El periodo ya está cerrado.'))
        blockers = self._accrual_close_blockers()
        if blockers:
            raise UserError(self.env._(
                'No se puede cerrar el periodo %(period)s. Falta:\n%(list)s',
                period=self.name,
                list='\n'.join('• %s: %s' % (project.display_name, reason)
                               for project, reason in blockers)))
        period_sudo = self.sudo()
        period_sudo.progress_ids.write({'state': 'fixed'})
        period_sudo.write({'state': 'closed', 'closed_by_id': self.env.uid,
                           'closed_date': fields.Datetime.now()})
        nxt = self.search([('company_id', '=', self.company_id.id),
                           ('month', '=', self.month + relativedelta(months=1))], limit=1)
        if not nxt:
            nxt = period_sudo._accrual_new(self.company_id, self.month + relativedelta(months=1),
                                           self)
        # sudo: las personas solo leen el periodo; el mensaje lo deja el
        # sistema a nombre de quien hizo la acción.
        self.sudo().message_post(body=self.env._('Periodo cerrado. Se abrió %s.', nxt.name))
        return {
            'type': 'ir.actions.act_window', 'res_model': self._name, 'res_id': nxt.id,
            'view_mode': 'form', 'views': [(False, 'form')], 'target': 'current',
        }

    def action_reopen(self):
        return self._accrual_reason_wizard('reopen')

    def action_change_cutoff(self):
        return self._accrual_reason_wizard('cutoff')

    def _accrual_reason_wizard(self, kind):
        self.ensure_one()
        self._accrual_check()
        wizard = self.env['construction.accrual.reason.wizard'].create({
            'period_id': self.id, 'kind': kind,
            'cutoff_date': self.cutoff_date if kind == 'cutoff' else False})
        return {
            'type': 'ir.actions.act_window',
            'name': self.env._('Reabrir el periodo') if kind == 'reopen'
            else self.env._('Cambiar la fecha de corte'),
            'res_model': wizard._name, 'res_id': wizard.id, 'view_mode': 'form', 'views': [(False, 'form')],
            'target': 'new',
        }

    def _accrual_reopen(self, reason):
        self.ensure_one()
        self._accrual_check()
        if not self.env.user.has_group('account.group_account_invoice'):
            raise AccessError(self.env._('Reabre el periodo el personal de contabilidad.'))
        if self.state != 'closed':
            raise UserError(self.env._('Solo se reabre un periodo cerrado.'))
        later = self.search([('company_id', '=', self.company_id.id),
                             ('month', '>', self.month), ('state', '=', 'closed')], limit=1)
        if later:
            raise UserError(self.env._('Primero se reabre %s, que es posterior.', later.name))
        period_sudo = self.sudo()
        period_sudo.progress_ids.write({'state': 'draft'})
        period_sudo.write({'state': 'closing', 'reopen_count': self.reopen_count + 1,
                           'closed_by_id': False, 'closed_date': False})
        # sudo: las personas solo leen el periodo; el mensaje lo deja el
        # sistema a nombre de quien hizo la acción.
        self.sudo().message_post(body=self.env._('Periodo reabierto. Motivo: %s', reason))

    def _accrual_set_cutoff(self, cutoff, reason):
        self.ensure_one()
        self._accrual_check()
        self._accrual_check_editable()
        if cutoff.replace(day=1) != self.month:
            raise UserError(self.env._('La fecha de corte va dentro del mes del periodo.'))
        if cutoff < self.date_from:
            raise UserError(self.env._('La fecha de corte no puede ser anterior al %s.',
                                       format_date(self.env, self.date_from)))
        old = self.cutoff_date
        self.sudo().cutoff_date = cutoff
        # sudo: las personas solo leen el periodo; el mensaje lo deja el
        # sistema a nombre de quien hizo la acción.
        self.sudo().message_post(body=self.env._(
            'Fecha de corte cambiada del %(old)s al %(new)s. Motivo: %(reason)s',
            old=format_date(self.env, old), new=format_date(self.env, cutoff), reason=reason))

    def action_open_progress(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window', 'name': self.env._('Avance al corte · %s', self.name),
            'res_model': 'construction.accrual.progress', 'view_mode': 'list,form', 'views': [(False, 'list'), (False, 'form')],
            'domain': [('period_id', '=', self.id)], 'context': {'create': False},
        }

    # Lo que hace el botón de cada paso (``_accrual_step_<código>``).
    def _accrual_step_progress(self):
        self.action_compute_progress()
        return self.action_open_progress()

    def _accrual_step_close(self):
        return self.action_close()

    # ------------------------------------------------------------------
    # Estado por obra
    # ------------------------------------------------------------------
    def _accrual_refresh_status(self):
        """Rehace la pestaña «Estado por obra»."""
        Status_sudo = self.env['construction.accrual.site.status'].sudo()
        for period in self:
            period.sudo().site_status_ids.unlink()
            progress_by_project = {p.project_id: p for p in period.progress_ids}
            rows = []
            for project in period._accrual_sites():
                values = {'period_id': period.id, 'project_id': project.id}
                values.update(period._accrual_status_values(project, progress_by_project))
                rows.append(values)
            Status_sudo.create(rows)

    def _accrual_status_values(self, project, progress_by_project):
        """Valores de la fila de una obra. Las entregas siguientes llenan
        tareo, consumo y contratas con ``super()``."""
        progress = progress_by_project.get(project)
        if not progress:
            return {'progress_state': 'none', 'progress_label': self.env._('Sin datos')}
        if progress.pending_count:
            return {'progress_state': 'calculated', 'progress_label': self.env._(
                '%s por validar', progress.pending_count), 'progress_id': progress.id}
        return {'progress_state': 'approved', 'progress_label': self.env._('Validado'),
                'progress_id': progress.id}


class ConstructionAccrualPeriodStep(models.Model):
    _name = 'construction.accrual.period.step'
    _description = 'Paso del cierre del devengado'
    _order = 'period_id, sequence'

    period_id = fields.Many2one('construction.accrual.period', required=True,
                                ondelete='cascade', index=True)
    company_id = fields.Many2one(related='period_id.company_id', store=True)
    sequence = fields.Integer(string='N.º')
    code = fields.Selection([(code, name) for code, name, _button in STEPS], string='Paso',
                            required=True)
    button_label = fields.Char(compute='_compute_button_label')
    available = fields.Boolean(compute='_compute_state',
                               help='El paso ya tiene su pantalla en esta versión del módulo.')
    state = fields.Selection(STEP_STATES, string='Estado', compute='_compute_state')
    approved_count = fields.Integer(string='Aprobado', compute='_compute_state')
    calculated_count = fields.Integer(string='Calculado por el sistema', compute='_compute_state')

    def _compute_button_label(self):
        labels = {'progress': self.env._('Calcular'), 'destinations': self.env._('Generar'),
                  'close': self.env._('Cerrar')}
        for step in self:
            step.button_label = labels.get(step.code, self.env._('Abrir'))

    def _accrual_available_codes(self):
        """Pasos con pantalla. Cada entrega suma los suyos con ``super()``."""
        return {'progress', 'close'}

    @api.depends('period_id.state', 'period_id.progress_ids.pending_count')
    def _compute_state(self):
        available = self._accrual_available_codes()
        for step in self:
            period = step.period_id
            step.available = step.code in available
            step.approved_count = step.calculated_count = 0
            values = step._accrual_step_values(period)
            step.state = values.get('state', 'pending')
            step.approved_count = values.get('approved', 0)
            step.calculated_count = values.get('calculated', 0)

    def _accrual_step_values(self, period):
        """{'state', 'approved', 'calculated'} del paso."""
        self.ensure_one()
        if self.code == 'close':
            return {'state': 'done' if period.state == 'closed' else 'pending'}
        if self.code == 'progress':
            sites = period._accrual_sites()
            computed = period.progress_ids.filtered(lambda p: p.project_id in sites)
            if not computed:
                return {'state': 'pending'}
            return {
                'state': 'done' if len(computed) >= len(sites) else 'running',
                'approved': len(computed.filtered(lambda p: not p.pending_count)),
                'calculated': len(computed.filtered('pending_count')),
            }
        return {'state': 'pending'}

    def action_run(self):
        self.ensure_one()
        method = getattr(self.period_id, '_accrual_step_%s' % self.code, None)
        if not self.available or not method:
            raise UserError(self.env._('Este paso llega en una entrega siguiente del módulo.'))
        return method()


class ConstructionAccrualSiteStatus(models.Model):
    _name = 'construction.accrual.site.status'
    _description = 'Estado por obra en el cierre del devengado'
    _order = 'period_id, project_id'

    period_id = fields.Many2one('construction.accrual.period', required=True,
                                ondelete='cascade', index=True)
    company_id = fields.Many2one(related='period_id.company_id', store=True)
    project_id = fields.Many2one('project.project', string='Obra', required=True,
                                 ondelete='cascade')
    tareo_state = fields.Selection(SOURCE_STATES, string='Tareo', default='none')
    tareo_label = fields.Char(string='Tareo (detalle)', default=lambda self: self.env._('Sin datos'))
    consumption_state = fields.Selection(SOURCE_STATES, string='Consumo', default='none')
    consumption_label = fields.Char(string='Consumo (detalle)',
                                    default=lambda self: self.env._('Sin datos'))
    contracts_state = fields.Selection(SOURCE_STATES, string='Contratas', default='none')
    contracts_label = fields.Char(string='Contratas (detalle)',
                                  default=lambda self: self.env._('Sin datos'))
    progress_state = fields.Selection(SOURCE_STATES, string='Avance', default='none')
    progress_label = fields.Char(string='Avance (detalle)')
    progress_id = fields.Many2one('construction.accrual.progress', string='Avance al corte')
    income_state = fields.Selection(
        [('posted', 'Contabilizado'), ('excluded', 'Excluido'), ('none', 'Sin cierre')],
        string='Cierre de ingresos', default='none')

    def _accrual_status_action(self, kind):
        """Acción que abre el paso ``kind`` (tareo, consumption, contracts,
        income) de la obra de la fila. Cada puente da la suya con
        ``super()`` (paquete 10, CR-95, d)."""
        self.ensure_one()
        return False

    def _accrual_status_open(self, kind):
        self.ensure_one()
        action = self._accrual_status_action(kind)
        if not action:
            raise UserError(self.env._('La obra todavía no tiene ese paso en el periodo.'))
        return action

    def action_open_tareo(self):
        return self._accrual_status_open('tareo')

    def action_open_consumption(self):
        return self._accrual_status_open('consumption')

    def action_open_contracts(self):
        return self._accrual_status_open('contracts')

    def action_open_income(self):
        return self._accrual_status_open('income')

    def action_open_progress(self):
        self.ensure_one()
        if not self.progress_id:
            raise UserError(self.env._('La obra todavía no tiene su avance al corte.'))
        return {'type': 'ir.actions.act_window', 'res_model': 'construction.accrual.progress',
                'res_id': self.progress_id.id, 'view_mode': 'form', 'views': [(False, 'form')], 'target': 'current'}
