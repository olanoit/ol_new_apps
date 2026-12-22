# -*- coding: utf-8 -*-
"""Costo de personal del periodo (paquete 9, CR-75).

Uno por periodo de cierre. Por persona y obra:

* horas aprobadas: las de los tareos de obra aprobados (CR-86) con fecha en
  el periodo;
* horas calculadas por el sistema: la marcación en la obra de los días
  posteriores al último tareo aprobado, hasta el corte;
* costo por hora: el costo del trabajador en la planilla y las provisiones
  del mes entre sus horas marcadas; sin planilla, el del periodo anterior;
  sin él, el de la ficha («Costo de la ficha»).

Reparto en la obra: primero el tareo de la cuadrilla por línea del plan; lo
que queda, entre las líneas de personal propio con avance validado en el
periodo por sus horas ganadas; sin avance, en la obra sin partida, con una
actividad al residente. Los puestos «Por distribución» se reparten entre las
obras con la base de la compañía.

«Publicar» crea un asiento de reclasificación con fecha de corte (abona la
distribución con que llegó la planilla y carga la de la obra y la partida,
neto cero por cuenta) y devenga, con reversión, lo calculado y lo aprobado
sin planilla contabilizada. El «Cierre de costo de personal» de la
asistencia de obra no cambia."""
from collections import defaultdict
from datetime import timedelta

from dateutil.relativedelta import relativedelta

from odoo import api, fields, models
from odoo.exceptions import UserError

from .site_timesheet import APPROVED_STATES

COST_SOURCES = [('payroll', 'Planilla del mes'), ('previous', 'Periodo anterior'),
                ('sheet', 'Costo de la ficha')]
PARTIDA_SOURCES = [('crew', 'Tareo de la cuadrilla'), ('earned', 'Horas ganadas'),
                   ('site', 'Obra sin partida')]
PAYSLIP_DONE = ('validated', 'paid', 'done')
HOURS_ORIGINS = [('approved', 'Aprobadas'), ('calculated', 'Calculadas por el sistema'),
                 ('mixed', 'Aprobadas y calculadas')]


class ConstructionAccrualLabor(models.Model):
    _name = 'construction.accrual.labor'
    _description = 'Costo de personal del periodo'
    _inherit = ['mail.thread']
    _order = 'period_id desc'
    _check_company_auto = True

    name = fields.Char(related='period_id.name', string='Periodo')
    period_id = fields.Many2one('construction.accrual.period', string='Periodo de cierre',
                                required=True, ondelete='cascade', readonly=True,
                                check_company=True)
    company_id = fields.Many2one(related='period_id.company_id', store=True)
    currency_id = fields.Many2one(related='company_id.currency_id')
    cutoff_date = fields.Date(related='period_id.cutoff_date')
    state = fields.Selection([('draft', 'Borrador'), ('posted', 'Publicado')], default='draft',
                             required=True, readonly=True, tracking=True)
    line_ids = fields.One2many('construction.accrual.labor.line', 'labor_id',
                               string='Personal por asistencia', readonly=True)
    distribution_ids = fields.One2many('construction.accrual.labor.distribution', 'labor_id',
                                       string='Personal por distribución', readonly=True)
    distribution_base = fields.Selection(
        related='company_id.construction_labor_distribution_base', string='Base de reparto')
    amount_approved = fields.Monetary(string='Aprobado', compute='_compute_amounts', store=True)
    amount_calculated = fields.Monetary(string='Calculado por el sistema',
                                        compute='_compute_amounts', store=True)
    amount_distribution = fields.Monetary(string='Por distribución', compute='_compute_amounts',
                                          store=True)
    move_ids = fields.Many2many('account.move', string='Asientos', readonly=True, copy=False)

    _period_unique = models.Constraint('unique(period_id)',
                                       'El periodo ya tiene su costo de personal.')

    @api.depends('line_ids.amount_approved', 'line_ids.amount_calculated',
                 'distribution_ids.amount')
    def _compute_amounts(self):
        for record in self:
            record.amount_approved = sum(record.line_ids.mapped('amount_approved'))
            record.amount_calculated = sum(record.line_ids.mapped('amount_calculated'))
            record.amount_distribution = sum(record.distribution_ids.mapped('amount'))

    # ------------------------------------------------------------------
    # Lectura de las fuentes
    # ------------------------------------------------------------------
    def _accrual_treatments(self):
        """{puesto: tratamiento} de la compañía."""
        self.ensure_one()
        rows = self.env['construction.accrual.job.treatment'].sudo().search(
            [('company_id', '=', self.company_id.id)])
        return {row.job_id.id: row.treatment for row in rows}

    def _accrual_attendance_hours(self, project, date_from, date_to):
        """{(persona, día): horas} de la marcación en las sedes de la obra."""
        self.ensure_one()
        company = self.company_id
        # sudo: la marcación es de RR. HH.; solo se suman horas.
        sites = project.sudo().construction_hr_site_ids
        result = defaultdict(float)
        if not sites or date_from > date_to:
            return result
        start = company._construction_site_day_bounds(date_from)[0]
        end = company._construction_site_day_bounds(date_to)[1]
        for attendance in self.env['hr.attendance'].sudo().search([
                ('l10n_pe_construction_site_id', 'in', sites.ids),
                ('check_in', '>=', start), ('check_in', '<', end)]):
            day = company._construction_site_date(attendance.check_in)
            result[(attendance.employee_id.id, day)] += attendance.worked_hours
        return result

    def _accrual_approved(self, project):
        """({persona: horas aprobadas}, {persona: último día aprobado}) de los
        tareos de obra aprobados de la obra con fecha en el periodo."""
        self.ensure_one()
        period = self.period_id
        # sudo: lectura de los tareos aprobados para el costo.
        lines = self.env['construction.site.timesheet.line'].sudo().search([
            ('project_id', '=', project.id), ('state', 'in', APPROVED_STATES),
            ('date', '>=', period.date_from), ('date', '<=', period.cutoff_date)])
        hours, until = defaultdict(float), {}
        for line in lines:
            hours[line.employee_id.id] += line.hours + line.he25 + line.he35
        # Paquete 10, CR-96: un tareo aprobado que pasa la fecha de corte (la
        # semana del 23 al 29 con corte el 28) cubre hasta el corte; sin esto,
        # sus días se contaban como aprobados y también como calculados.
        last = self.env['construction.site.timesheet'].sudo().search([
            ('project_id', '=', project.id), ('state', 'in', APPROVED_STATES),
            ('date_from', '<=', period.cutoff_date)], order='date_to desc', limit=1)
        last_date = min(last.date_to, period.cutoff_date) if last else False
        for line in lines:
            until[line.employee_id.id] = last_date or line.date
        return hours, until, last_date

    def _accrual_month_cost(self, employee):
        """(costo del mes, horas del mes) del trabajador en la planilla y las
        provisiones contabilizadas del mes de la fecha de corte."""
        self.ensure_one()
        first = self.cutoff_date.replace(day=1)
        last = first + relativedelta(day=31)
        # sudo: la planilla es de RR. HH.; solo se lee el costo para el reparto.
        slips = self.env['hr.payslip'].sudo().search([
            ('employee_id', '=', employee.id), ('state', 'in', PAYSLIP_DONE),
            ('date_to', '>=', first), ('date_to', '<=', last)])
        cost = sum(self._accrual_slip_expense(slip)[1] for slip in slips)
        for model, fields_ in (('hr.provisiones.cts.line', ('provisiones_cts',)),
                               ('hr.provisiones.grati.line', ('provisiones_grati', 'boni_grati')),
                               ('hr.provisiones.vaca.line', ('provisiones_vaca',))):
            if model not in self.env:
                continue
            for line in self.env[model].sudo().search([
                    ('employee_id', '=', employee.id),
                    ('provision_id.state', '=', 'done'),
                    ('provision_id.payslip_run_id.date_end', '>=', first),
                    ('provision_id.payslip_run_id.date_end', '<=', last)]):
                cost += sum(line[name] for name in fields_ if name in line._fields)
        hours = 0.0
        if cost:
            company = self.company_id
            start = company._construction_site_day_bounds(first)[0]
            end = company._construction_site_day_bounds(last)[1]
            hours = sum(self.env['hr.attendance'].sudo().search([
                ('employee_id', '=', employee.id),
                ('check_in', '>=', start), ('check_in', '<', end)]).mapped('worked_hours'))
        return cost, hours

    def _accrual_slip_expense(self, slip):
        """({cuenta de gasto: importe}, total) de una boleta. Sin cuentas en
        las reglas (sin la contabilidad de la planilla), el bruto."""
        accounts = defaultdict(float)
        company = slip.company_id
        for line in slip.line_ids:
            if not line.total:
                continue
            rule = line.salary_rule_id.with_company(company)
            account = False
            if hasattr(rule, '_l10n_pe_get_accounts'):
                account = rule._l10n_pe_get_accounts(company, slip.version_id, set())[0]
            elif 'account_debit' in rule._fields:
                account = rule.account_debit
            if account and account.internal_group == 'expense':
                accounts[account] += line.total
        if accounts:
            return accounts, sum(accounts.values())
        gross = slip.gross_wage if 'gross_wage' in slip._fields else 0.0
        return {}, gross

    def _accrual_rate(self, employee, previous):
        """(costo por hora, fuente)."""
        cost, hours = self._accrual_month_cost(employee)
        if cost and hours:
            return cost / hours, 'payroll'
        if employee.id in previous:
            return previous[employee.id], 'previous'
        # sudo: el costo por hora de la ficha es de RR. HH.
        return employee.sudo().hourly_cost or 0.0, 'sheet'

    def _accrual_previous_rates(self):
        self.ensure_one()
        previous = self.search([('company_id', '=', self.company_id.id),
                                ('period_id.month', '<', self.period_id.month)],
                               order='id desc', limit=1)
        return {line.employee_id.id: line.cost_hour for line in previous.line_ids
                if line.cost_source == 'payroll'}

    # ------------------------------------------------------------------
    # Horas ganadas
    # ------------------------------------------------------------------
    @api.model
    def _accrual_planned_hours(self, plan_line):
        """Horas planificadas de una línea de personal propio: su cantidad si
        se mide en horas; si no, su valor planificado ÷ un costo hora
        uniforme (solo importa la proporción entre líneas)."""
        if plan_line._is_hour_based():
            hour = self.env.ref('uom.product_uom_hour')
            return plan_line.product_uom_id._compute_quantity(plan_line.qty_planned, hour)
        return plan_line.amount_planned or plan_line.qty_planned

    def _accrual_earned_hours(self, project):
        """{línea de personal propio: horas ganadas en el periodo} =
        cantidad validada × horas planificadas ÷ cantidad planificada."""
        self.ensure_one()
        period = self.period_id
        # sudo: los avances de la obra los valida el coordinador.
        groups = self.env['construction.task.progress'].sudo()._read_group([
            ('project_id', '=', project.id), ('state', '=', 'validated'),
            ('is_rework', '=', False), ('plan_line_id.resource_type', '=', 'labor'),
            ('date', '>=', period.date_from), ('date', '<=', period.cutoff_date)],
            ['plan_line_id'], ['qty_weighted:sum'])
        result = {}
        for line, qty in groups:
            if line.qty_planned and qty:
                result[line] = qty * self._accrual_planned_hours(line) / line.qty_planned
        return result

    # ------------------------------------------------------------------
    # Cálculo
    # ------------------------------------------------------------------
    def action_compute(self):
        self.period_id._accrual_check()
        self.period_id._accrual_check_editable()
        if self.state != 'draft':
            raise UserError(self.env._('Vuelva a borrador antes de recalcular.'))
        self._accrual_compute()
        return True

    def _accrual_compute(self):
        self.ensure_one()
        period = self.period_id
        Line_sudo = self.env['construction.accrual.labor.line'].sudo()
        self.sudo().line_ids.unlink()
        self.sudo().distribution_ids.unlink()
        treatments = self._accrual_treatments()
        previous = self._accrual_previous_rates()
        rates = {}
        distribution_pool = defaultdict(float)
        sites = period._accrual_sites()
        Employee_sudo = self.env['hr.employee'].sudo()
        for project in sites:
            approved, _until, last_approved = self._accrual_approved(project)
            calc_from = (last_approved + timedelta(days=1)) if last_approved else period.date_from
            calc_from = max(calc_from, period.date_from)
            approved_days = set()
            if last_approved:
                approved_days = {(e, d) for (e, d) in self._accrual_attendance_hours(
                    project, period.date_from, last_approved)}
            attendance = self._accrual_attendance_hours(project, calc_from, period.cutoff_date)
            calculated = defaultdict(float)
            for (employee, day), hours in attendance.items():
                if (employee, day) not in approved_days:
                    calculated[employee] += hours
            earned = self._accrual_earned_hours(project)
            crew = self._accrual_crew_hours(project)
            for employee_id in set(approved) | set(calculated):
                employee = Employee_sudo.browse(employee_id)
                treatment = treatments.get(employee.job_id.id, 'attendance')
                if treatment == 'none':
                    continue
                if employee_id not in rates:
                    rates[employee_id] = self._accrual_rate(employee, previous)
                rate, source = rates[employee_id]
                hours_approved = approved.get(employee_id, 0.0)
                hours_calculated = calculated.get(employee_id, 0.0)
                if treatment == 'distribution':
                    distribution_pool[employee_id] += (hours_approved + hours_calculated) * rate
                    continue
                line = Line_sudo.create({
                    'labor_id': self.id, 'employee_id': employee_id, 'project_id': project.id,
                    'job_id': employee.job_id.id, 'hours_approved': hours_approved,
                    'hours_calculated': hours_calculated, 'cost_hour': rate,
                    'cost_source': source,
                })
                line._accrual_split(crew.get(employee_id, {}), earned)
        # Puestos por distribución sin marcación en obra: su costo del mes.
        for job_id, treatment in treatments.items():
            if treatment != 'distribution':
                continue
            for employee in Employee_sudo.search([('job_id', '=', job_id),
                                                  ('company_id', '=', self.company_id.id)]):
                if employee.id in distribution_pool:
                    continue
                cost, _hours = self._accrual_month_cost(employee)
                if cost:
                    distribution_pool[employee.id] += cost
        self._accrual_distribute(sum(distribution_pool.values()), sites)
        self._accrual_activities()

    def _accrual_crew_hours(self, project):
        """{persona: {línea del plan: horas}} del tareo de la cuadrilla en el
        periodo."""
        self.ensure_one()
        period = self.period_id
        result = defaultdict(lambda: defaultdict(float))
        # sudo: el tareo de la cuadrilla lo registra el capataz en el portal.
        for tareo in self.env['construction.portal.tareo'].sudo().search([
                ('project_id', '=', project.id), ('date', '>=', period.date_from),
                ('date', '<=', period.cutoff_date)]):
            result[tareo.employee_id.id][tareo.plan_line_id] += tareo.hours
        return result

    def _accrual_base_values(self, sites):
        """{obra: valor de la base de reparto}."""
        self.ensure_one()
        base = self.company_id.construction_labor_distribution_base
        period = self.period_id
        values = {}
        if base == 'fixed':
            shares = self.env['construction.accrual.fixed.share'].sudo().search(
                [('company_id', '=', self.company_id.id), ('project_id', 'in', sites.ids)])
            return {share.project_id: share.percent for share in shares}
        for project in sites:
            project_sudo = project.sudo()
            if base == 'direct_cost':
                values[project] = project_sudo._construction_accounting_amounts(
                    period.date_from, period.cutoff_date)['cost']
            elif base == 'hours':
                values[project] = sum(self.line_ids.filtered(
                    lambda l, p=project: l.project_id == p).mapped('hours_total'))
            elif base == 'budget':
                plan = project_sudo._construction_current_plan()
                values[project] = sum(line.amount_budgeted or line.amount_planned
                                      for line in plan.line_ids)
            elif base == 'earned_value':
                values[project] = project_sudo._construction_physical_values(
                    period.cutoff_date)['earned_value'] - project_sudo._construction_physical_values(
                    period.date_from - timedelta(days=1))['earned_value']
        return values

    def _accrual_distribute(self, total, sites):
        self.ensure_one()
        if not total or not sites:
            return
        values = {project: value for project, value in self._accrual_base_values(sites).items()
                  if value > 0}
        base_total = sum(values.values())
        if not base_total:
            return
        currency = self.company_id.currency_id
        rows = []
        for project, value in values.items():
            rows.append({'labor_id': self.id, 'project_id': project.id, 'base_value': value,
                         'share': value / base_total,
                         'amount': currency.round(total * value / base_total)})
        self.env['construction.accrual.labor.distribution'].sudo().create(rows)

    def _accrual_activities(self):
        """Actividad al residente (o al coordinador) por las horas que
        quedaron en la obra sin partida."""
        self.ensure_one()
        todo = self.env.ref('mail.mail_activity_data_todo', raise_if_not_found=False)
        for project in self.line_ids.partida_ids.filtered(
                lambda p: p.source == 'site').line_id.project_id:
            hours = sum(self.line_ids.partida_ids.filtered(
                lambda p, pr=project: p.source == 'site' and p.line_id.project_id == pr)
                .mapped('hours'))
            user = project._accrual_resident_user() or project.construction_coordination_id
            if not user or not todo:
                continue
            project.sudo().activity_schedule(
                activity_type_id=todo.id, user_id=user.id,
                summary=self.env._('Horas sin partida en el periodo %s', self.period_id.name),
                note=self.env._('%(hours).2f horas de personal propio quedaron en la obra sin '
                                'partida: registre el tareo de la cuadrilla o el avance validado.',
                                hours=hours))

    # ------------------------------------------------------------------
    # Publicar
    # ------------------------------------------------------------------
    def action_publish(self):
        self.ensure_one()
        self.period_id._accrual_check()
        self.period_id._accrual_check_editable()
        if self.state != 'draft':
            raise UserError(self.env._('El costo de personal ya está publicado.'))
        company = self.company_id
        if not (company.construction_labor_payable_account_id
                and company.construction_labor_expense_account_id):
            raise UserError(self.env._(
                'Configure las cuentas de remuneraciones por pagar y de gasto de personal de '
                'obra en Ajustes › Planificación de obra › Cierre del devengado.'))
        reclass, accrual = self._accrual_move_lines()
        period = self.period_id
        moves = period._accrual_create_move(
            'labor_reclass', reclass, self.env._('Reclasificación de planilla · %s', period.name))
        moves |= period._accrual_create_move(
            'labor', accrual, self.env._('Costo de personal devengado · %s', period.name),
            reverse=True)
        self.sudo().write({'state': 'posted', 'move_ids': [(6, 0, moves.ids)]})
        return True

    def action_draft(self):
        """«Volver a borrador»: anula los asientos y sus reversiones."""
        self.ensure_one()
        self.period_id._accrual_check()
        self.period_id._accrual_check_editable()
        self.period_id._accrual_cancel_moves(self.move_ids)
        self.sudo().write({'state': 'draft', 'move_ids': [(5, 0, 0)]})
        return True

    def _accrual_targets(self):
        """{persona: [(distribución analítica, importe aprobado, importe
        calculado)]}: a dónde va el costo de cada persona."""
        self.ensure_one()
        result = defaultdict(list)
        for line in self.line_ids:
            total_hours = line.hours_total
            for part in line.partida_ids:
                share = part.hours / total_hours if total_hours else 0.0
                result[line.employee_id].append((
                    part._accrual_distribution(), line.amount_approved * share,
                    line.amount_calculated * share))
        return result

    def _accrual_move_lines(self):
        """(líneas de la reclasificación, líneas del devengo)."""
        self.ensure_one()
        company = self.company_id
        currency = company.currency_id
        first = self.cutoff_date.replace(day=1)
        last = first + relativedelta(day=31)
        expense = company.construction_labor_expense_account_id
        payable = company.construction_labor_payable_account_id
        reclass, accrual = [], []
        for employee, targets in self._accrual_targets().items():
            # sudo: la planilla es de RR. HH.
            slips = self.env['hr.payslip'].sudo().search([
                ('employee_id', '=', employee.id), ('state', 'in', PAYSLIP_DONE),
                ('date_to', '>=', first), ('date_to', '<=', last)])
            by_account, old_distribution = defaultdict(float), {}
            for slip in slips:
                accounts, _total = self._accrual_slip_expense(slip)
                for account, amount in accounts.items():
                    by_account[account] += amount
                if hasattr(slip, '_l10n_pe_tareaje_distribution'):
                    old_distribution = slip._l10n_pe_tareaje_distribution() or old_distribution
                if not old_distribution:
                    old_distribution = slip.version_id.analytic_distribution or {}
            payroll_total = sum(by_account.values())
            approved_total = sum(approved for _d, approved, _c in targets)
            to_accrue = [(dist, calc) for dist, _a, calc in targets]
            reclassed = min(approved_total, payroll_total)
            if reclassed:
                for account, amount in by_account.items():
                    part = currency.round(reclassed * amount / payroll_total)
                    if not part:
                        continue
                    reclass.append({'name': self.env._('Planilla: %s', employee.name),
                                    'account_id': account.id, 'credit': part,
                                    'analytic_distribution': old_distribution or False})
                    debits = [(distribution, currency.round(part * approved / approved_total))
                              for distribution, approved, _calc in targets if approved]
                    # Neto cero por cuenta: el redondeo va en la última línea.
                    if debits:
                        diff = currency.round(part - sum(value for _d, value in debits))
                        debits[-1] = (debits[-1][0], debits[-1][1] + diff)
                    for distribution, value in debits:
                        if value:
                            reclass.append({'name': self.env._('Costo de obra: %s', employee.name),
                                            'account_id': account.id, 'debit': value,
                                            'analytic_distribution': distribution})
            # Lo aprobado que la planilla del mes no cubre se devenga.
            if approved_total > reclassed:
                rest = (approved_total - reclassed) / approved_total
                to_accrue += [(dist, approved * rest) for dist, approved, _c in targets]
            for distribution, amount in to_accrue:
                amount = currency.round(amount)
                if amount:
                    accrual.append({'name': self.env._('Personal devengado: %s', employee.name),
                                    'account_id': expense.id, 'debit': amount,
                                    'analytic_distribution': distribution})
        # Personal por distribución: su costo pasa a cada obra.
        for row in self.distribution_ids:
            if row.amount:
                accrual.append({'name': self.env._('Coordinación: %s', row.project_id.name),
                                'account_id': expense.id, 'debit': row.amount,
                                'analytic_distribution': {str(row.project_id.account_id.id): 100}
                                if row.project_id.account_id else False})
        total = sum(line.get('debit', 0.0) for line in accrual)
        if total:
            accrual.append({'name': self.env._('Remuneraciones por pagar (devengo)'),
                            'account_id': payable.id, 'credit': currency.round(total)})
        return reclass, accrual


class ConstructionAccrualLaborLine(models.Model):
    _name = 'construction.accrual.labor.line'
    _description = 'Costo de personal por persona y obra'
    _order = 'labor_id, project_id, employee_id'

    labor_id = fields.Many2one('construction.accrual.labor', required=True, ondelete='cascade',
                               index=True)
    company_id = fields.Many2one(related='labor_id.company_id', store=True)
    currency_id = fields.Many2one(related='labor_id.currency_id')
    employee_id = fields.Many2one('hr.employee', string='Trabajador', required=True)
    job_id = fields.Many2one('hr.job', string='Puesto')
    project_id = fields.Many2one('project.project', string='Obra', required=True)
    hours_approved = fields.Float(string='Horas aprobadas', digits=(16, 2))
    hours_calculated = fields.Float(string='Horas calculadas', digits=(16, 2))
    hours_total = fields.Float(string='Horas', compute='_compute_amounts', store=True)
    cost_hour = fields.Float(string='Costo por hora', digits=(16, 4))
    cost_source = fields.Selection(COST_SOURCES, string='Origen del costo')
    hours_origin = fields.Selection(
        HOURS_ORIGINS, string='Origen de las horas', compute='_compute_amounts', store=True,
        help='Aprobadas: del tareo aprobado. Calculadas por el sistema: de la asistencia sin '
             'tareo aprobado (paquete 10, CR-96).')
    crew_hours = fields.Float(string='Tareo de cuadrilla', compute='_compute_split', store=True)
    earned_hours = fields.Float(string='Horas ganadas', compute='_compute_split', store=True)
    unassigned_hours = fields.Float(string='Sin asignar', compute='_compute_split', store=True)
    amount_approved = fields.Monetary(string='Costo aprobado', compute='_compute_amounts',
                                      store=True)
    amount_calculated = fields.Monetary(string='Costo calculado', compute='_compute_amounts',
                                        store=True)
    amount = fields.Monetary(string='Costo', compute='_compute_amounts', store=True)
    partida_ids = fields.One2many('construction.accrual.labor.partida', 'line_id',
                                  string='Reparto por partida')

    @api.depends('hours_approved', 'hours_calculated', 'cost_hour')
    def _compute_amounts(self):
        for line in self:
            currency = line.currency_id or line.labor_id.company_id.currency_id
            line.hours_total = line.hours_approved + line.hours_calculated
            line.amount_approved = currency.round(line.hours_approved * line.cost_hour)
            line.amount_calculated = currency.round(line.hours_calculated * line.cost_hour)
            line.amount = line.amount_approved + line.amount_calculated
            line.hours_origin = 'mixed' if line.hours_approved and line.hours_calculated else \
                'calculated' if line.hours_calculated else 'approved'

    @api.depends('partida_ids.hours', 'partida_ids.source')
    def _compute_split(self):
        for line in self:
            parts = line.partida_ids
            line.crew_hours = sum(parts.filtered(lambda p: p.source == 'crew').mapped('hours'))
            line.earned_hours = sum(parts.filtered(lambda p: p.source == 'earned').mapped('hours'))
            line.unassigned_hours = sum(parts.filtered(lambda p: p.source == 'site').mapped('hours'))

    def _accrual_split(self, crew, earned):
        """Reparte las horas de la persona en la obra: tareo de la cuadrilla,
        luego horas ganadas, luego la obra sin partida."""
        self.ensure_one()
        Partida_sudo = self.env['construction.accrual.labor.partida'].sudo()
        total = self.hours_total
        crew_total = sum(crew.values())
        factor = min(1.0, total / crew_total) if crew_total else 0.0
        rows = []
        for plan_line, hours in crew.items():
            if hours * factor:
                rows.append({'line_id': self.id, 'plan_line_id': plan_line.id,
                             'hours': hours * factor, 'source': 'crew'})
        rest = total - crew_total * factor
        earned_total = sum(earned.values())
        if rest > 1e-6:
            if earned_total:
                for plan_line, hours in earned.items():
                    rows.append({'line_id': self.id, 'plan_line_id': plan_line.id,
                                 'hours': rest * hours / earned_total, 'source': 'earned'})
            else:
                rows.append({'line_id': self.id, 'hours': rest, 'source': 'site'})
        Partida_sudo.create(rows)
        currency = self.company_id.currency_id
        for part in self.partida_ids:
            part.amount = currency.round(part.hours * self.cost_hour)


class ConstructionAccrualLaborPartida(models.Model):
    _name = 'construction.accrual.labor.partida'
    _description = 'Costo de personal por partida'
    _order = 'line_id, id'

    line_id = fields.Many2one('construction.accrual.labor.line', required=True,
                              ondelete='cascade', index=True)
    company_id = fields.Many2one(related='line_id.company_id', store=True)
    currency_id = fields.Many2one(related='line_id.currency_id')
    project_id = fields.Many2one(related='line_id.project_id', store=True)
    employee_id = fields.Many2one(related='line_id.employee_id', store=True)
    plan_line_id = fields.Many2one('construction.resource.plan.line', string='Línea del plan')
    task_id = fields.Many2one(related='plan_line_id.task_id', string='Partida', store=True)
    hours = fields.Float(string='Horas', digits=(16, 2))
    amount = fields.Monetary(string='Costo')
    source = fields.Selection(PARTIDA_SOURCES, string='Origen del reparto')
    # Paquete 10, CR-96: el reporte «Costo de personal por obra» lee el
    # reparto por partida.
    period_id = fields.Many2one(related='line_id.labor_id.period_id', string='Periodo',
                                store=True)
    hours_origin = fields.Selection(related='line_id.hours_origin', store=True)
    partida_label = fields.Char(string='Nombre de la partida', compute='_compute_partida_label', store=True)

    @api.depends('task_id', 'task_id.name')
    def _compute_partida_label(self):
        for part in self:
            part.partida_label = part.task_id.name or self.env._('Obra sin partida')

    def _accrual_distribution(self):
        """Distribución analítica de la partida (la de su línea del plan) o,
        sin partida, la cuenta de la obra."""
        self.ensure_one()
        if self.plan_line_id.analytic_distribution:
            return self.plan_line_id.analytic_distribution
        account = self.project_id.account_id
        return {str(account.id): 100} if account else False


class ConstructionAccrualLaborDistribution(models.Model):
    _name = 'construction.accrual.labor.distribution'
    _description = 'Reparto del personal por distribución'
    _order = 'labor_id, project_id'

    labor_id = fields.Many2one('construction.accrual.labor', required=True, ondelete='cascade',
                               index=True)
    company_id = fields.Many2one(related='labor_id.company_id', store=True)
    currency_id = fields.Many2one(related='labor_id.currency_id')
    project_id = fields.Many2one('project.project', string='Obra', required=True)
    base_value = fields.Float(string='Base de reparto', digits=(16, 2))
    share = fields.Float(string='Participación', digits=(16, 6))
    amount = fields.Monetary(string='Total a la obra')


class ProjectProject(models.Model):
    _inherit = 'project.project'

    def _accrual_resident_user(self):
        """Usuario del residente de la obra en el portal (o vacío)."""
        self.ensure_one()
        # sudo: los miembros del portal no son legibles para todos.
        member = self.env['construction.portal.member'].sudo().search(
            [('project_id', '=', self.id), ('role', '=', 'resident')], limit=1)
        return member.user_id
