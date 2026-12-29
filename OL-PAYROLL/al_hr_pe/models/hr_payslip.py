# -*- coding: utf-8 -*-
from calendar import monthrange
from collections import defaultdict
from datetime import timedelta
from types import SimpleNamespace

from odoo import api, fields, models

from odoo.addons.al_hr_pe.tools import round_half_up


class HrPayslip(models.Model):
    """Extensión peruana de la boleta.

    Snapshot: los valores que las reglas leen (RMV, asignación familiar,
    tasas AFP) se fotografían al calcular la boleta — patrón v18
    conservado a propósito (plan §6.1): una boleta de marzo debe seguir
    mostrando las tasas de marzo aunque la SBS las cambie en abril.
    ``compute='...'`` + ``store=True`` + ``readonly=False`` permite además
    el ajuste manual puntual.
    """
    _inherit = 'hr.payslip'

    periodo_id = fields.Many2one(
        'hr.period', string='Periodo', check_company=True, index=True,
        compute='_compute_periodo_id', store=True, readonly=False)
    l10n_pe_wage = fields.Float(
        string='Remuneración básica pactada', readonly=True, copy=False,
        help='Sueldo de la versión del contrato al calcular la boleta. La '
             'boleta impresa lo usa para no cambiar si después se edita la '
             'ficha del trabajador.')
    l10n_pe_is_older = fields.Boolean(
        string='Mayor de 65 años', compute='_compute_l10n_pe_snapshot', store=True,
        help='Edad a la fecha de cierre del periodo: los mayores de 65 no '
             'pagan la prima de seguro AFP.')
    rmv = fields.Float(
        string='R.M.V.', compute='_compute_l10n_pe_snapshot', store=True,
        readonly=False,
        help='RMV vigente al calcular la boleta (snapshot de los '
             'Parámetros Principales).')
    family_allowance = fields.Float(
        string='Asignación familiar', compute='_compute_l10n_pe_snapshot',
        store=True, readonly=False)
    l10n_pe_vacation_allowance = fields.Float(
        string='Asignación familiar en vacaciones', copy=False, readonly=True,
        help='Parte de la asignación familiar del mes que ya va dentro de la '
             'remuneración vacacional liquidada (concepto VAC): se descuenta '
             'de la asignación familiar de la boleta para no pagarla dos '
             'veces.')
    membership_id = fields.Many2one(
        related='version_id.membership_id', string='Afiliación', store=True)
    l10n_pe_retirement_fund = fields.Float(
        string='% Fondo de pensiones', compute='_compute_l10n_pe_snapshot',
        store=True, readonly=False)
    l10n_pe_commission = fields.Float(
        string='% Comisión AFP', compute='_compute_l10n_pe_snapshot',
        store=True, readonly=False,
        help='Comisión según el tipo del afiliado (flujo o mixta).')
    l10n_pe_prima_insurance = fields.Float(
        string='% Prima de seguro', compute='_compute_l10n_pe_snapshot',
        store=True, readonly=False)
    l10n_pe_insurable_remuneration = fields.Float(
        string='Tope asegurable', compute='_compute_l10n_pe_snapshot',
        store=True, readonly=False)
    l10n_pe_family_allowance_ok = fields.Boolean(
        string='Tiene derecho a asignación familiar',
        compute='_compute_l10n_pe_family_allowance_ok', store=True,
        readonly=False,
        help='Se deriva de los derechohabientes del trabajador a la fecha '
             'de fin del periodo: hijos menores de 18 años, o de hasta 24 '
             'que cursen estudios superiores (Ley 25129). Snapshot: se '
             'puede ajustar a mano en un caso puntual.')

    @api.depends('employee_id', 'date_to',
                 'employee_id.l10n_pe_dependent_ids.date_end',
                 'employee_id.l10n_pe_dependent_ids.birthday',
                 'employee_id.l10n_pe_dependent_ids.is_studying')
    def _compute_l10n_pe_family_allowance_ok(self):
        for payslip in self:
            # Snapshot: al tocar los derechohabientes no se reescriben las
            # boletas ya cerradas ni el ajuste manual que se hizo en ellas
            # (sin asignar, el campo almacenado conserva su valor).
            if payslip.id and payslip.state in ('validated', 'paid', 'cancel'):
                continue
            employee = payslip.employee_id
            payslip.l10n_pe_family_allowance_ok = bool(
                employee and employee._l10n_pe_has_family_allowance(
                    payslip.date_to))

    # Totales PLAME de la boleta (por categorías configuradas en data)
    worker_contributions = fields.Float(
        string='Aportes del trabajador',
        compute='_compute_l10n_pe_totals', store=True)
    net_discounts = fields.Float(
        string='Descuentos al neto',
        compute='_compute_l10n_pe_totals', store=True)
    employer_contributions = fields.Float(
        string='Aportes del empleador',
        compute='_compute_l10n_pe_totals', store=True)

    @api.depends('date_from', 'date_to', 'company_id')
    def _compute_periodo_id(self):
        """Periodo más ajustado que contiene las fechas de la boleta.

        Se vuelve a elegir al cambiar las fechas: al crear una boleta a mano,
        el mes propuesto al abrir el formulario se quedaba aunque después se
        pusieran las fechas de una semana. Se conserva el que tenga la boleta
        si ya no está en borrador o si ningún periodo contiene sus fechas.
        """
        todo = self.filtered(lambda s: s.date_from and (
            s.state == 'draft' or not s.periodo_id))
        # Un solo search por compañía para todo el lote (antes, uno por
        # boleta); la elección del periodo se hace en memoria.
        candidates = {}
        for company in todo.company_id:
            slips = todo.filtered(lambda s, c=company: s.company_id == c)
            candidates[company] = self.env['hr.period'].search([
                ('company_id', '=', company.id),
                ('date_start', '<=', max(slips.mapped('date_from'))),
                ('date_end', '>=', min(
                    s.date_to or s.date_from for s in slips)),
            ])
        for slip in self:
            periods = self.env['hr.period']
            if slip in todo:
                # Con semanas y meses conviviendo, una boleta semanal cabe
                # en ambos: gana el más corto.
                date_to = slip.date_to or slip.date_from
                periods = candidates.get(slip.company_id, periods).filtered(
                    lambda p, d_from=slip.date_from, d_to=date_to:
                    p.date_start <= d_from and p.date_end >= d_to)
            slip.periodo_id = min(periods, key=lambda p: p.duration_days) \
                if periods else slip.periodo_id

    def compute_sheet(self):
        # Se fotografía el sueldo pactado junto con el cálculo, como la RMV
        # y las tasas AFP.
        for slip in self.filtered(lambda s: s.state == 'draft'):
            slip.l10n_pe_wage = slip.version_id.wage
        return super().compute_sheet()

    def _l10n_pe_health_min_base(self):
        """Base mínima de EsSalud: la RMV en proporción a los días no
        subsidiados del mes (D.S. 009-97-SA, art. 33)."""
        self.ensure_one()
        subsidized = sum(self.worked_days_line_ids.filtered(
            lambda line: line.code in ('SENF', 'SMAR')
        ).mapped('number_of_days'))
        if not subsidized or not self.date_to:
            return self.rmv
        month_days = monthrange(self.date_to.year, self.date_to.month)[1]
        # El mes comercial se puede registrar con 30 días subsidiados.
        if subsidized >= min(month_days, 30):
            return 0.0
        return self.rmv * (month_days - subsidized) / month_days

    @api.depends('version_id', 'company_id', 'date_from', 'date_to',
                 'version_id.membership_id', 'version_id.l10n_pe_commission_type',
                 'employee_id.birthday')
    def _compute_l10n_pe_snapshot(self):
        # Parámetros de todas las compañías del lote en un solo search.
        params = {
            param.company_id: param
            for param in self.env['hr.main.parameter'].search(
                [('company_id', 'in', self.company_id.ids)])
        }
        for slip in self:
            param = params.get(slip.company_id)
            # RMV vigente al cierre del periodo de la boleta (tabla por
            # fecha); el parámetro de la compañía solo como respaldo.
            rmv = self.env['l10n_pe.hr.rmv'].get_rmv(slip.date_to or slip.date_from) \
                if (slip.date_to or slip.date_from) else 0.0
            slip.rmv = rmv or (param.rmv if param else 0.0)
            # Ley 25129: 10 % de la RMV vigente
            slip.family_allowance = round(slip.rmv * 0.10, 2)
            # Edad al cierre del periodo (antes se medía a la fecha de la
            # versión del contrato, que puede ser de años atrás).
            birthday = slip.employee_id.birthday
            ref = slip.date_to or slip.date_from
            slip.l10n_pe_is_older = bool(
                birthday and ref and (ref.year - birthday.year
                                      - ((ref.month, ref.day) < (birthday.month, birthday.day))) >= 65)
            membership = slip.version_id.membership_id
            slip.l10n_pe_retirement_fund = membership.retirement_fund
            slip.l10n_pe_prima_insurance = membership.prima_insurance
            slip.l10n_pe_insurable_remuneration = \
                membership.insurable_remuneration
            if slip.version_id.l10n_pe_commission_type == 'mixed':
                slip.l10n_pe_commission = membership.mixed_commision
            else:
                slip.l10n_pe_commission = membership.fixed_commision

    def _l10n_pe_sctr(self, coverage, base):
        """Aporte SCTR (D.S. 003-98-SA) de ``coverage`` ('health' o
        'pension') sobre ``base``: solo para quien tiene esa cobertura
        marcada; es un seguro por actividad de riesgo, no un aporte de
        toda la planilla."""
        self.ensure_one()
        version = self.version_id
        covered = (version.l10n_pe_sctr_pension if coverage == 'pension'
                   else version.l10n_pe_sctr_health)
        rate = self.company_id['l10n_pe_sctr_%s_rate' % coverage]
        if not covered or not rate or not base:
            return 0.0
        return round_half_up(base * rate / 100.0, 2)

    def _get_localdict(self):
        """Las fórmulas PE leen ``inputs['CODIGO'].amount`` para conceptos
        opcionales (bonos, adelantos…): un input ausente vale 0 (semántica
        v18, donde todas las líneas se generaban aunque fueran cero)."""
        localdict = super()._get_localdict()
        if self.struct_id.country_id.code == 'PE':
            # Las fórmulas redondean con ``round(x, 2)``: en la boleta PE
            # es el HALF_UP de SUNAT, no el redondeo al par de Python.
            localdict['round'] = round_half_up
            localdict['inputs'] = defaultdict(
                lambda: SimpleNamespace(amount=0.0, name=''),
                localdict['inputs'])
            # Igual con los días: una boleta generada antes de que existiera
            # un concepto (p. ej. HTN) no tiene su línea y «Calcular» no
            # regenera los días; el concepto ausente vale cero.
            localdict['worked_days'] = defaultdict(
                lambda: SimpleNamespace(number_of_days=0.0, number_of_hours=0.0,
                                        amount=0.0, name=''),
                localdict['worked_days'])
        return localdict

    # Códigos de los totales peruanos que alimentan los importes nativos
    # (lista de recibos, lotes, análisis); el primero con línea manda.
    _L10N_PE_WAGE_CODES = {
        'basic_wage': ('BAS', 'BAS_AQ'),
        'gross_wage': ('TINGR', 'TINGR_AQ'),
        'net_wage': ('NETO', 'NETO_AQ'),
    }

    @api.depends('line_ids.total', 'line_ids.category_id', 'struct_id.country_id')
    def _compute_basic_net(self):
        """El nativo busca BASIC, GROSS y NET; las estructuras peruanas usan
        sus propios códigos y los importes quedaban en cero."""
        super()._compute_basic_net()
        self.filtered(
            lambda slip: slip.state in ('draft', 'validated'))._l10n_pe_set_wages()

    def _l10n_pe_set_wages(self):
        employer = self.env.ref('al_hr_pe.APOR_EMP', raise_if_not_found=False)
        for slip in self.filtered(
                lambda slip: slip.struct_id.country_id.code == 'PE'):
            totals = defaultdict(float)
            for line in slip.line_ids:
                totals[line.code] += line.total
            vals = {}
            for field, codes in self._L10N_PE_WAGE_CODES.items():
                code = next((code for code in codes if code in totals), None)
                if code:
                    vals[field] = totals[code]
            if not slip.struct_id.rule_ids.filtered(
                    'appears_on_employee_cost_dashboard') and 'gross_wage' in vals:
                vals['employer_cost'] = vals['gross_wage'] + sum(
                    line.total for line in slip.line_ids
                    if employer and line.category_id == employer)
            if vals:
                slip.write(vals)

    def _get_worked_day_lines_values(self, domain=None):
        res = super()._get_worked_day_lines_values(domain=domain)
        if self.struct_id.country_id.code == 'PE':
            self._l10n_pe_count_whole_days(res, domain=domain)
        return res

    def _l10n_pe_count_whole_days(self, lines, domain=None):
        """Días por fecha y no por horas: el nativo divide las horas entre
        la jornada media, así que el sábado de cinco horas contaba medio día.
        Cada fecha vale un día, repartido entre sus conceptos según las horas
        (media jornada de permiso = medio día)."""
        groups = self.env['hr.work.entry']._read_group(
            self.version_id._get_work_hours_domain(
                self.date_from, self.date_to, domain=domain),
            ['date:day', 'work_entry_type_id'], ['duration:sum'])
        by_date = defaultdict(list)
        for day, entry_type, hours in groups:
            if entry_type and hours and not entry_type.is_extra_hours:
                by_date[day].append((entry_type.id, hours))
        self._l10n_pe_fill_suspension_rest_days(by_date)
        days = defaultdict(float)
        for entries in by_date.values():
            total = sum(hours for _type, hours in entries)
            for type_id, hours in entries:
                days[type_id] += hours / total
        for vals in lines:
            if vals.get('work_entry_type_id') in days:
                vals['number_of_days'] = round(days[vals['work_entry_type_id']], 2)

    def _l10n_pe_fill_suspension_rest_days(self, by_date):
        """La suspensión (vacaciones, descanso médico…) corre en días
        calendario: el descanso semanal o feriado que cae dentro es un día de
        la ausencia, no un descanso pagado aparte."""
        if not (self.date_from and self.date_to):
            return
        WorkEntryType = self.env['hr.work.entry.type']
        dom = self.env.ref('al_hr_pe.wd_DOM', raise_if_not_found=False)
        dom_id = dom.id if dom else False
        suspensions = self.env['hr.work.suspension'].search([
            ('employee_id', '=', self.employee_id.id),
            ('company_id', '=', self.company_id.id),
            ('date_from', '<=', self.date_to),
            ('date_to', '>=', self.date_from),
        ])
        for suspension in suspensions:
            start = max(suspension.date_from, self.date_from)
            stop = min(suspension.date_to, self.date_to)
            dates = [start + timedelta(days=n)
                     for n in range((stop - start).days + 1)]
            hours_by_type = defaultdict(float)
            for day in dates:
                for type_id, hours in by_date.get(day, []):
                    if type_id != dom_id and WorkEntryType.browse(type_id).is_leave:
                        hours_by_type[type_id] += hours
            if not hours_by_type:
                # Sin entradas de ausencia no se sabe a qué concepto va.
                continue
            leave_type_id = max(hours_by_type, key=hours_by_type.get)
            for day in dates:
                if all(type_id == dom_id for type_id, _hours in by_date.get(day, [])):
                    by_date[day] = [(leave_type_id, 1.0)]

    def _l10n_pe_set_out_of_contract_days(self, lines):
        """Días calendario fuera del contrato. El nativo los cuenta con la
        jornada media y solo los laborables, así que el resto pasaba a
        descanso pagado y el básico del ingreso o cese salía de más."""
        out_type = self.env.ref(
            'hr_work_entry.hr_work_entry_type_out_of_contract',
            raise_if_not_found=False)
        if not out_type or not (self.date_from and self.date_to):
            return
        version = self.version_id
        period_days = (self.date_to - self.date_from).days + 1
        if not version.contract_date_start:
            out_days = period_days
        else:
            start = max(version.date_start or self.date_from, self.date_from)
            stop = min(version.date_end or self.date_to, self.date_to)
            out_days = period_days - max(0, (stop - start).days + 1)
        for vals in lines:
            if vals.get('work_entry_type_id') == out_type.id:
                vals['number_of_days'] = out_days
                return
        if out_days:
            lines.append({
                'sequence': out_type.sequence,
                'work_entry_type_id': out_type.id,
                'number_of_days': out_days,
                'number_of_hours': 0.0,
            })

    def _get_worked_day_lines(self, domain=None, check_out_of_version=True):
        """Las fórmulas PE acceden por código (``worked_days['FAL']``…)
        y esperan que TODOS los conceptos peruanos tengan línea aunque
        valgan cero (patrón is_automatic del v18): se completan las que
        el motor nativo no generó."""
        res = super()._get_worked_day_lines(
            domain=domain, check_out_of_version=check_out_of_version)
        if self.struct_id.country_id.code != 'PE':
            return res
        if check_out_of_version:
            self._l10n_pe_set_out_of_contract_days(res)
        # La asistencia nativa (calendario) se remapea al concepto PE
        # DLAB: v18 pisaba el código del tipo nativo, aquí se sustituye
        # solo en la boleta peruana sin tocar datos de otros países.
        attendance = self.env.ref(
            'hr_work_entry.work_entry_type_attendance',
            raise_if_not_found=False)
        dlab = self.env.ref('al_hr_pe.wd_DLAB', raise_if_not_found=False)
        if attendance and dlab:
            for vals in res:
                if vals.get('work_entry_type_id') == attendance.id:
                    vals['work_entry_type_id'] = dlab.id
        present = {
            self.env['hr.work.entry.type'].browse(
                vals['work_entry_type_id']).code
            for vals in res if vals.get('work_entry_type_id')}
        missing = self.env['hr.work.entry.type'].search([
            ('country_id.code', '=', 'PE'), ('code', 'not in', list(present)),
        ])
        for wet in missing:
            res.append({
                'sequence': 100,
                'work_entry_type_id': wet.id,
                'number_of_days': 0.0,
                'number_of_hours': 0.0,
            })
        # DOM (días de descanso): complemento hasta los días calendario
        # del periodo. La convención peruana trabaja el mes completo
        # (DLAB + DOM + ausencias = días del mes); el motor nativo solo
        # cuenta días laborables del calendario.
        # Las horas extra (tipos «is_extra_hours», como el OVERTIME nativo
        # y HE25/HE35/HE100) son tiempo AÑADIDO a la jornada: el motor
        # nativo también las excluye de las horas de asistencia. Si
        # contaran aquí, cada 8 h extra restarían un día de descanso y el
        # básico se prorratearía a la baja.
        dom = self.env.ref('al_hr_pe.wd_DOM', raise_if_not_found=False)
        if dom and self.date_from and self.date_to:
            period_days = (self.date_to - self.date_from).days + 1
            WorkEntryType = self.env['hr.work.entry.type']
            other_days = sum(
                vals.get('number_of_days', 0.0) for vals in res
                if vals.get('work_entry_type_id') != dom.id
                and not WorkEntryType.browse(
                    vals.get('work_entry_type_id')).is_extra_hours)
            for vals in res:
                if vals.get('work_entry_type_id') == dom.id:
                    vals['number_of_days'] = max(
                        0.0, period_days - other_days)
        return res

    @api.depends('line_ids.total', 'line_ids.category_id')
    def _compute_l10n_pe_totals(self):
        """Totales PLAME sumando por categoría (sin códigos de regla
        hardcodeados — plan §5.2)."""
        categ = {
            'worker': self.env.ref(
                'al_hr_pe.APOR_TRA', raise_if_not_found=False),
            'net': self.env.ref(
                'al_hr_pe.DES_NET', raise_if_not_found=False),
            'employer': self.env.ref(
                'al_hr_pe.APOR_EMP', raise_if_not_found=False),
        }
        for slip in self:
            by_cat = {}
            for line in slip.line_ids:
                by_cat.setdefault(line.category_id, 0.0)
                by_cat[line.category_id] += line.total
            slip.worker_contributions = abs(by_cat.get(categ['worker'], 0.0))
            slip.net_discounts = abs(by_cat.get(categ['net'], 0.0))
            slip.employer_contributions = abs(
                by_cat.get(categ['employer'], 0.0))


class HrPayslipWorkedDays(models.Model):
    _inherit = 'hr.payslip.worked_days'

    rate = fields.Float(
        string='Sobretasa (%)',
        compute='_compute_rate',
        help='Sobretasa del concepto en porcentaje: 25 para las horas '
             'extra al 25 %, 100 para el trabajo en día de descanso. '
             'Se deriva del factor nativo del tipo de entrada de '
             'trabajo (``amount_rate``: 1.25 → 25 %). Las reglas '
             'salariales de la v18 leen este campo directamente.')

    @api.depends('work_entry_type_id.amount_rate')
    def _compute_rate(self):
        for line in self:
            factor = line.work_entry_type_id.amount_rate or 1.0
            line.rate = (factor - 1.0) * 100.0


class HrPayslipRun(models.Model):
    _inherit = 'hr.payslip.run'

    periodo_id = fields.Many2one(
        'hr.period', string='Periodo', check_company=True, index=True)
    l10n_pe_plame_period_id = fields.Many2one(
        'hr.period', string='Periodo PLAME',
        compute='_compute_l10n_pe_plame_period_id', store=True,
        help='Mes con el que se declara. La PLAME va por mes; los lotes '
             'semanales de construcción civil se declaran en el mes del '
             'que cuelga su periodo.')

    @api.depends('periodo_id', 'periodo_id.parent_id')
    def _compute_l10n_pe_plame_period_id(self):
        for run in self:
            run.l10n_pe_plame_period_id = (
                run.periodo_id._l10n_pe_plame_period()
                if run.periodo_id else False)

    def get_period(self):
        self.ensure_one()
        if not self.periodo_id:
            from odoo.exceptions import UserError
            raise UserError(self.env._(
                'El lote no tiene periodo asignado.'))
        return self.periodo_id

    def _l10n_pe_plame_slips(self):
        """Boletas que entran en la PLAME de este lote.

        Si el lote es semanal, la declaración es del **mes entero**: se
        toman las boletas de todas las semanas de ese mes, no solo las
        del lote. Declarar una semana suelta dejaría fuera el resto del
        periodo que SUNAT espera en un único envío.
        """
        self.ensure_one()
        month = self.l10n_pe_plame_period_id
        if not month or month == self.periodo_id:
            return self.slip_ids
        periods = month | month.child_ids
        return self.env['hr.payslip'].search([
            ('periodo_id', 'in', periods.ids),
            ('company_id', '=', self.company_id.id),
            ('state', 'in', ('validated', 'paid')),
        ])


class HrPayslipCostDistribution(models.Model):
    _inherit = 'hr.payslip'

    def _l10n_pe_tareaje_distribution(self):
        """Distribución analítica de la boleta según dónde trabajó cada día.

        Punto de extensión: aquí no hay tareaje y devuelve ``False`` (la
        contabilidad usa la distribución de la regla o de la ficha).
        ``al_hr_pe_attendance`` la calcula con los días u horas del tareaje
        por centro de costo, y ``al_hr_pe_account`` la escribe en el
        asiento del lote.
        """
        self.ensure_one()
        return False
