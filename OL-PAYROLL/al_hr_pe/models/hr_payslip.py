# -*- coding: utf-8 -*-
import calendar
from calendar import monthrange
from collections import defaultdict
from datetime import timedelta
from types import SimpleNamespace

from odoo import api, fields, models

from odoo.addons.al_hr_pe.tools import round_half_up


class _L10nPeWorkedDaysTotal:
    """Líneas de días de un mismo código vistas como una sola.

    Con dos versiones en el periodo (p. ej. un aumento desde el 16), el
    motor nativo genera una línea por versión y ``worked_days['DLAB']`` es
    un recordset de dos: ``.number_of_days`` lanzaría «Expected singleton».
    Las reglas nativas lo resuelven con ``sum(...mapped(...))``; las PE (y
    las de beneficios y construcción) leen el atributo directamente, así
    que aquí se suman días, horas e importe. El resto de atributos
    (``name``, ``code``, ``rate``…) es el de la primera línea.
    """
    _SUMMED = ('number_of_days', 'number_of_hours', 'amount')

    def __init__(self, lines):
        self._lines = lines

    def __getattr__(self, name):
        if name in self._SUMMED:
            return sum(self._lines.mapped(name))
        return getattr(self._lines[:1], name)

    def __bool__(self):
        return bool(self._lines)

    def __len__(self):
        return len(self._lines)

    def __iter__(self):
        return iter(self._lines)

    def mapped(self, func):
        return self._lines.mapped(func)

    def filtered(self, func):
        return self._lines.filtered(func)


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

    @api.depends('date_from', 'company_id')
    def _compute_periodo_id(self):
        # Un solo search por compañía para todo el lote (antes, uno por
        # boleta); la elección del periodo se hace en memoria.
        # Se recalcula si no hay periodo o si el que tiene ya no contiene
        # las fechas (boleta pasada de octubre a noviembre); un ajuste
        # manual coherente con las fechas se respeta.
        todo = self.filtered(lambda s: s.date_from and not (
            s.periodo_id
            and s.periodo_id.date_start <= s.date_from
            and s.periodo_id.date_end >= (s.date_to or s.date_from)))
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
            if slip not in todo:
                slip.periodo_id = slip.periodo_id
                continue
            # El más ajustado que contenga la boleta entera: con semanas
            # y meses conviviendo, una boleta semanal cabe en ambos.
            date_to = slip.date_to or slip.date_from
            periods = candidates.get(slip.company_id, self.env['hr.period'])
            periods = periods.filtered(
                lambda p, d_from=slip.date_from, d_to=date_to:
                p.date_start <= d_from and p.date_end >= d_to)
            slip.periodo_id = min(periods, key=lambda p: p.duration_days) \
                if periods else False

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
                 'employee_id.birthday',
                 # Las tasas de la SBS (cron) refrescan las boletas en
                 # borrador; la RMV, ``hr.rule.parameter.value`` (hr_uit.py).
                 'version_id.membership_id.retirement_fund',
                 'version_id.membership_id.prima_insurance',
                 'version_id.membership_id.insurable_remuneration',
                 'version_id.membership_id.fixed_commision',
                 'version_id.membership_id.mixed_commision')
    def _compute_l10n_pe_snapshot(self):
        # Snapshot: corregir la versión, la fecha de nacimiento o las tasas
        # no reescribe las boletas cerradas (sin asignar, el campo
        # almacenado conserva su valor), igual que la asignación familiar.
        slips = self.filtered(lambda s: not (
            s.id and s.state in ('validated', 'paid', 'cancel')))
        # Parámetros de todas las compañías del lote en un solo search.
        params = {
            param.company_id: param
            for param in self.env['hr.main.parameter'].search(
                [('company_id', 'in', slips.company_id.ids)])
        } if slips else {}
        for slip in slips:
            param = params.get(slip.company_id)
            # RMV vigente al cierre del periodo de la boleta (tabla por
            # fecha); el parámetro de la compañía solo como respaldo.
            rmv = self.env['hr.rule.parameter']._l10n_pe_get_rmv(slip.date_to or slip.date_from) \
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

    # Códigos PE de los totales nativos (``basic_wage``/``gross_wage``/
    # ``net_wage``): las reglas peruanas se llaman BAS, TINGR y NETO, no
    # BASIC/GROSS/NET. Sin ellos, el neto de la boleta, el total del lote,
    # el reparto en cuentas bancarias y el aviso de neto negativo valían 0.
    _L10N_PE_BASIC_CODES = {'BAS'}
    _L10N_PE_GROSS_CODES = {'TINGR'}
    _L10N_PE_NET_CODES = {'NETO'}

    def _l10n_pe_is_pe_structure(self):
        """Todas las boletas de ``self`` son de una estructura peruana (un
        recordset vacío no lo es: los llamadores nativos que piden los
        códigos con ``env['hr.payslip']`` reciben los de siempre)."""
        return bool(self) and all(
            slip.struct_id.country_id.code == 'PE' for slip in self)

    def _get_basic_wage_line_codes(self):
        codes = super()._get_basic_wage_line_codes()
        if self._l10n_pe_is_pe_structure():
            codes = codes | self._L10N_PE_BASIC_CODES
        return codes

    def _get_gross_wage_line_codes(self):
        codes = super()._get_gross_wage_line_codes()
        if self._l10n_pe_is_pe_structure():
            codes = codes | self._L10N_PE_GROSS_CODES
        return codes

    def _get_net_wage_line_codes(self):
        codes = super()._get_net_wage_line_codes()
        if self._l10n_pe_is_pe_structure():
            codes = codes | self._L10N_PE_NET_CODES
        return codes

    def _compute_basic_net(self):
        # El nativo pide los códigos una vez para todo el recordset: se
        # separan las boletas PE para que una estructura de otro país con
        # una regla que casualmente se llame NETO no la sume.
        pe_slips = self.filtered(lambda s: s.struct_id.country_id.code == 'PE')
        if pe_slips and pe_slips != self:
            super(HrPayslip, self - pe_slips)._compute_basic_net()
            super(HrPayslip, pe_slips)._compute_basic_net()
        else:
            super()._compute_basic_net()

    def _l10n_pe_store_wage_totals(self):
        """Guarda básico, bruto, neto y coste del empleador de las boletas
        PE en cualquier estado. El nativo solo los calcula en borrador: las
        boletas cerradas antes de que se sumaran BAS/TINGR/NETO quedaron en
        0 (lo usa la migración 20.0.40)."""
        slips = self.filtered(lambda s: s.struct_id.country_id.code == 'PE')
        if not slips:
            return
        basic_codes = slips._get_basic_wage_line_codes()
        gross_codes = slips._get_gross_wage_line_codes()
        net_codes = slips._get_net_wage_line_codes()
        values = slips._get_line_values([*basic_codes, *gross_codes, *net_codes])
        employer_codes = {
            structure: structure.rule_ids.filtered(
                'appears_on_employee_cost_dashboard').mapped('code')
            for structure in slips.struct_id
        }
        all_employer_codes = list({code for codes in employer_codes.values() for code in codes})
        employer_values = slips._get_line_values(all_employer_codes) if all_employer_codes else {}
        for slip in slips:
            total = lambda codes, vals=values: sum(vals[code][slip.id]['total'] for code in codes)
            # SQL directo: las boletas cerradas no admiten escritura.
            self.env.cr.execute("""
                UPDATE hr_payslip
                   SET basic_wage = %s, gross_wage = %s, net_wage = %s, employer_cost = %s
                 WHERE id = %s
            """, [total(basic_codes), total(gross_codes), total(net_codes),
                  total(employer_codes.get(slip.struct_id, []), employer_values), slip.id])
        slips.invalidate_recordset(['basic_wage', 'gross_wage', 'net_wage', 'employer_cost'])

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

    def _get_localdict(self, work_entries=None):
        """Las fórmulas PE leen ``inputs['CODIGO'].amount`` para conceptos
        opcionales (bonos, adelantos…): un input ausente vale 0 (semántica
        v18, donde todas las líneas se generaban aunque fueran cero)."""
        localdict = super()._get_localdict(work_entries)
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
            # Con varias versiones en el periodo hay una línea por versión:
            # las de un mismo código se suman (``_L10nPeWorkedDaysTotal``).
            # El sueldo (``version.wage``) es el de la versión principal de
            # la boleta, que manda en todo el mes: no se prorratea.
            localdict['worked_days'] = defaultdict(
                lambda: SimpleNamespace(number_of_days=0.0, number_of_hours=0.0,
                                        amount=0.0, name=''),
                {code: lines if len(lines) <= 1 else _L10nPeWorkedDaysTotal(lines)
                 for code, lines in localdict['worked_days'].items()})
        return localdict

    # Categorías de IMPORTE: su total se redondea al céntimo al calcular.
    # Los subtotales (SUB) y porcentajes (POR) no, porque algunos son
    # factores (VACAFE, REMAFE) que otras reglas multiplican.
    _L10N_PE_ROUNDED_CATEGORIES = frozenset((
        'ING', 'DES_AFE', 'APOR_TRA', 'DES_NET', 'APOR_EMP'))

    def _get_payslip_line_total(self, amount, quantity, rate, rule):
        """En la boleta PE el total de cada concepto de importe va
        redondeado (HALF_UP) también en el localdict: así TINGR, TDES y
        NETO suman exactamente las líneas que se ven en la boleta (antes
        arrastraban los decimales de ``sueldo * días / 30`` y el neto podía
        diferir en un céntimo)."""
        total = super()._get_payslip_line_total(amount, quantity, rate, rule)
        if self.struct_id.country_id.code == 'PE' and any(
                code in self._L10N_PE_ROUNDED_CATEGORIES
                for code in rule.category_ids.mapped('code')):
            return round_half_up(total, 2)
        return total

    def _round_days(self, work_entry_type, days):
        """La boleta PE no redondea los días: Odoo 20 redondea hacia abajo
        los tipos por días (``request_unit``) y en 19 el valor por defecto
        era «sin redondeo», que es lo que esperan las fórmulas."""
        if self.struct_id.country_id.code == 'PE':
            return days
        return super()._round_days(work_entry_type, days)

    def _get_worked_day_lines_values(self, version, work_entries_vals):
        res = super()._get_worked_day_lines_values(version, work_entries_vals)
        if self.struct_id.country_id.code == 'PE':
            self._l10n_pe_count_whole_days(res, version, work_entries_vals)
        return res

    def _l10n_pe_count_whole_days(self, lines, version, work_entries_vals):
        """Días por fecha y no por horas: el nativo divide las horas entre
        la jornada media, así que el sábado de cinco horas contaba medio día.
        Cada fecha vale un día, repartido entre sus conceptos según las horas
        (media jornada de permiso = medio día). Si un concepto tiene varias
        líneas (opciones de categoría), sus días se reparten por horas."""
        by_date = defaultdict(lambda: defaultdict(float))
        for vals in work_entries_vals:
            day = vals.get('date')
            entry_type = vals.get('work_entry_type_id')
            hours = vals.get('duration') or 0.0
            vals_version = vals.get('version_id')
            vals_version = getattr(vals_version, 'id', vals_version)
            if not day or not entry_type or hours <= 0 or entry_type.is_extra_hours:
                continue
            if vals_version and vals_version != version.id:
                continue
            if not self.date_from <= day <= self.date_to:
                continue
            by_date[day][entry_type.id] += hours
        self._l10n_pe_fill_suspension_rest_days(by_date)
        days = defaultdict(float)
        for entries in by_date.values():
            total = sum(entries.values())
            for type_id, hours in entries.items():
                days[type_id] += hours / total
        hours_by_type = defaultdict(float)
        for vals in lines:
            hours_by_type[vals.get('work_entry_type_id')] += vals.get('number_of_hours') or 0.0
        for vals in lines:
            type_id = vals.get('work_entry_type_id')
            if type_id not in days:
                continue
            share = (vals.get('number_of_hours') or 0.0) / hours_by_type[type_id] \
                if hours_by_type[type_id] else 1.0
            vals['number_of_days'] = round(days[type_id] * share, 2)

    def _l10n_pe_fill_suspension_rest_days(self, by_date):
        """La suspensión (vacaciones, descanso médico…) corre en días
        calendario: el descanso semanal o feriado que cae dentro es un día de
        la ausencia, no un descanso pagado aparte. ``by_date``: fecha ->
        {tipo: horas}."""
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
                for type_id, hours in by_date.get(day, {}).items():
                    if type_id != dom_id and WorkEntryType.browse(type_id).is_leave:
                        hours_by_type[type_id] += hours
            if not hours_by_type:
                # Sin entradas de ausencia no se sabe a qué concepto va.
                continue
            leave_type_id = max(hours_by_type, key=hours_by_type.get)
            for day in dates:
                if all(type_id == dom_id for type_id in by_date.get(day, {})):
                    by_date[day] = {leave_type_id: 1.0}

    def _l10n_pe_set_out_of_contract_days(self, lines, versions):
        """Días calendario fuera del contrato. El nativo los cuenta con la
        jornada media y solo los laborables, así que el resto pasaba a
        descanso pagado y el básico del ingreso o cese salía de más."""
        if not (self.date_from and self.date_to):
            return
        out_type = self.env['hr.work.entry.type'].search([
            ('code', '=', '000.00'),
            ('country_id', '=', self.struct_id.country_id.id),
        ], limit=1) or self.env.ref(
            'hr_work_entry.generic_hr_work_entry_type_out_of_contract',
            raise_if_not_found=False)
        if not out_type:
            return
        period_days = (self.date_to - self.date_from).days + 1
        contracted = versions.filtered('contract_date_start').sorted('date_version')
        if not contracted:
            out_days = period_days
        else:
            start = max(contracted[0].date_start or self.date_from, self.date_from)
            stop = min(contracted[-1].date_end or self.date_to, self.date_to)
            out_days = period_days - max(0, (stop - start).days + 1)
        out_lines = [vals for vals in lines if vals.get('work_entry_type_id') == out_type.id]
        if out_lines:
            out_lines[0]['number_of_days'] = out_days
            for vals in out_lines[1:]:
                vals['number_of_days'] = 0.0
        elif out_days:
            lines.append({
                'version_id': (contracted or versions)[-1:].id,
                'sequence': out_type.sequence,
                'work_entry_type_id': out_type.id,
                'number_of_days': out_days,
                'number_of_hours': 0.0,
            })

    def _get_worked_day_lines(self, versions, work_entries_vals, check_out_of_version=True):
        """Las fórmulas PE acceden por código (``worked_days['FAL']``…)
        y esperan que TODOS los conceptos peruanos tengan línea aunque
        valgan cero (patrón is_automatic del v18): se completan las que
        el motor nativo no generó."""
        res = super()._get_worked_day_lines(
            versions, work_entries_vals, check_out_of_version=check_out_of_version)
        if self.struct_id.country_id.code != 'PE':
            return res
        if check_out_of_version:
            self._l10n_pe_set_out_of_contract_days(res, versions)
        # La asistencia nativa (calendario) se remapea al concepto PE
        # DLAB: v18 pisaba el código del tipo nativo, aquí se sustituye
        # solo en la boleta peruana sin tocar datos de otros países.
        # Odoo 20: la asistencia llega con el tipo del calendario (hay uno
        # «002.00» por país) o el tipo por defecto de la estructura.
        attendance = self.env['hr.work.entry.type'].search([('code', '=', '002.00')]) \
            | self.struct_id.type_id.default_work_entry_type_id
        dlab = self.env.ref('al_hr_pe.wd_DLAB', raise_if_not_found=False)
        if attendance and dlab:
            for vals in res:
                if vals.get('work_entry_type_id') in attendance.ids:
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
                # Odoo 20: version_id es obligatorio en la línea de días.
                'version_id': versions[:1].id or self.version_id.id,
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
        # Ingreso o cese a mitad de mes: el periodo se acota al contrato y
        # los días «fuera de contrato» (000.00) no cuentan. El motor nativo
        # solo marca así los días laborables, de modo que sin acotar los
        # fines de semana posteriores al cese terminarían como DOM.
        dom = self.env.ref('al_hr_pe.wd_DOM', raise_if_not_found=False)
        if dom and self.date_from and self.date_to:
            date_from, date_to = self._l10n_pe_contract_period(versions)
            period_days = max(0, (date_to - date_from).days + 1)
            # Las ausencias corren en días naturales: los sábados, domingos
            # y feriados que caen dentro son de la ausencia, no de descanso.
            self._l10n_pe_add_natural_absence_days(
                res, versions, work_entries_vals, date_from, date_to)
            other_days = sum(
                vals.get('number_of_days', 0.0) for vals in res
                if self._l10n_pe_takes_rest_days(self.env['hr.work.entry.type'].browse(
                    vals.get('work_entry_type_id'))))
            # Con varias versiones puede haber una línea DOM por versión: el
            # complemento es del periodo entero y va una sola vez.
            dom_days = max(0.0, period_days - other_days)
            for vals in res:
                if vals.get('work_entry_type_id') == dom.id:
                    vals['number_of_days'] = dom_days
                    dom_days = 0.0
        return res

    def _l10n_pe_month_days(self):
        """Días del mes calendario de la boleta (el de su fecha final). La
        regla BAS paga el sueldo completo solo si la boleta va del día 1 a
        este día."""
        self.ensure_one()
        if not self.date_to:
            return 0
        return calendar.monthrange(self.date_to.year, self.date_to.month)[1]

    def _l10n_pe_contract_period(self, versions):
        """Periodo de la boleta acotado al contrato (ingreso o cese a mitad
        de mes)."""
        self.ensure_one()
        date_from, date_to = self.date_from, self.date_to
        contracts = versions or self.version_id
        starts = [d for d in contracts.mapped('contract_date_start') if d]
        if starts and len(starts) == len(contracts):
            date_from = max(date_from, min(starts))
        ends = contracts.mapped('contract_date_end')
        if ends and all(ends):
            date_to = min(date_to, max(ends))
        return date_from, date_to

    # Ausencias que se cuentan en días NATURALES: el descanso médico, los
    # subsidios (D.S. 009-97-SA, art. 15), las licencias y las vacaciones
    # (D.Leg. 713, art. 10) corren también en los sábados, domingos y
    # feriados que caen dentro. El motor nativo solo genera los días
    # laborables del calendario; sin completarlos, el complemento DOM se
    # quedaba con el fin de semana y BAS lo pagaba como sueldo (maternidad
    # todo el mes: básico de 9 días, con su ONP y su EsSalud).
    _L10N_PE_NATURAL_DAY_CODES = frozenset((
        'DVAC', 'DMED', 'DPAT', 'LCGH', 'LSGH', 'SMAR', 'SENF'))

    def _l10n_pe_natural_absence_days_apply(self):
        """El conteo en días naturales es de la boleta mensual con sueldo.

        La de pago por hora paga las horas de cada día, y la de
        construcción civil (``al_hr_pe_construction``) paga jornales por
        día laborable con su dominical aparte: ambas conservan el conteo
        del calendario.
        """
        self.ensure_one()
        version = self.version_id
        if version.wage_type == 'hourly':
            return False
        return not ('l10n_pe_is_construction' in version._fields
                    and version.l10n_pe_is_construction)

    def _l10n_pe_add_natural_absence_days(self, res, versions, work_entries_vals,
                                          date_from, date_to):
        """Lleva a las líneas de ausencia los días de las ausencias
        aprobadas (``hr.leave``) del periodo.

        * **Días naturales**: los días laborables los sigue contando el
          motor nativo (también las medias jornadas); aquí se añaden los
          días de la ausencia en los que no hay ninguna entrada de su tipo:
          fines de semana y feriados.
        * **Enfermedad (SENF) con días a cargo del empleador**: los días
          que la ausencia declara con la suspensión T21 «20» (los 20
          primeros del año, Ley 26790 art. 12; la parte la hace
          ``al_hr_pe_benefits``) son descanso médico remunerado (DMED) y
          solo los de «21» son subsidio.

        Cada día va a la línea de la versión vigente ese día.
        """
        self.ensure_one()
        if not self.employee_id:
            return
        natural = self._l10n_pe_natural_absence_days_apply()
        leaves = self.env['hr.leave'].sudo().search([
            ('employee_id', '=', self.employee_id.id),
            ('state', '=', 'validate'),
            ('work_entry_type_id.code', 'in', list(self._L10N_PE_NATURAL_DAY_CODES)),
            ('request_date_from', '<=', date_to),
            ('request_date_to', '>=', date_from),
        ])
        if not leaves:
            return
        dmed = self.env.ref('al_hr_pe.wd_DMED', raise_if_not_found=False)
        versions = (versions or self.version_id).sorted('date_version')
        hours_per_day = {
            version.id: self._get_worked_day_lines_hours_per_day(version)
            for version in versions}
        # Horas nativas de cada (tipo, día).
        entry_hours = defaultdict(float)
        for vals in work_entries_vals or []:
            work_entry_type = vals.get('work_entry_type_id')
            if isinstance(work_entry_type, models.BaseModel):
                work_entry_type = work_entry_type.id
            if vals.get('date'):
                entry_hours[work_entry_type, vals['date']] += \
                    vals.get('duration', 0.0) or 0.0

        def version_of(day):
            version = versions[:1]
            for candidate in versions:
                if candidate.date_version and candidate.date_version <= day:
                    version = candidate
            return version

        def line_of(work_entry_type_id, version):
            lines = [vals for vals in res
                     if vals.get('work_entry_type_id') == work_entry_type_id]
            line = next((vals for vals in lines
                         if vals.get('version_id') == version.id),
                        lines[0] if lines else None)
            if line is None:
                line = {
                    'version_id': version.id or self.version_id.id,
                    'sequence': 100,
                    'work_entry_type_id': work_entry_type_id,
                    'number_of_days': 0.0,
                    'number_of_hours': 0.0,
                }
                res.append(line)
            return line

        for leave in leaves:
            work_entry_type = leave.work_entry_type_id
            employer_days = set()
            if work_entry_type.code == 'SENF' and dmed:
                employer_days = self._l10n_pe_leave_employer_days(leave)
            day = max(leave.request_date_from, date_from)
            last = min(leave.request_date_to, date_to)
            while day <= last:
                target = dmed.id if day in employer_days else work_entry_type.id
                version = version_of(day)
                key = (work_entry_type.id, day)
                if key in entry_hours:
                    # Día laborable: ya contado por el motor nativo en el
                    # tipo de la ausencia; solo se mueve si va a DMED.
                    if target != work_entry_type.id:
                        hours = entry_hours[key]
                        days = hours / hours_per_day[version.id] \
                            if hours_per_day.get(version.id) else 1.0
                        source = line_of(work_entry_type.id, version)
                        source['number_of_days'] -= days
                        source['number_of_hours'] -= hours
                        line = line_of(target, version)
                        line['number_of_days'] += days
                        line['number_of_hours'] += hours
                elif natural:
                    line_of(target, version)['number_of_days'] += 1.0
                day += timedelta(days=1)

    def _l10n_pe_leave_employer_days(self, leave):
        """Días de ``leave`` declarados con la suspensión T21 «20» (a cargo
        del empleador). Las suspensiones las enlaza a su ausencia
        ``al_hr_pe_benefits`` (``leave_id``); sin ese módulo no hay."""
        Suspension = self.env['hr.work.suspension'].sudo()
        if 'leave_id' not in Suspension._fields:
            return set()
        days = set()
        for suspension in Suspension.search([
                ('leave_id', '=', leave.id),
                ('suspension_type_id.code', '=', '20')]):
            if not suspension.date_from or not suspension.date_to:
                continue
            day = suspension.date_from
            while day <= suspension.date_to:
                days.add(day)
                day += timedelta(days=1)
        return days

    # Conceptos PE que OCUPAN días del mes (los que BAS y las reglas de
    # ausencias pagan o descuentan por día) y los ADICIONALES a la jornada
    # (FER, TAR, HTN): si estos restaran días de descanso, el básico se
    # recortaría por un día que ninguna regla paga.
    _L10N_PE_DAY_CODES = frozenset((
        'DLAB', 'FAL', 'DVAC', 'DMED', 'DPAT', 'LCGH', 'LSGH', 'SMAR', 'SENF'))
    _L10N_PE_ADDITIONAL_CODES = frozenset(('FER', 'TAR', 'HTN'))

    @api.model
    def _l10n_pe_takes_rest_days(self, work_entry_type):
        """La línea de ese tipo se descuenta del complemento DOM.

        Un tipo sin regla PE (feriado o ausencia nativa no remapeados, o
        uno creado a mano) no lo paga ninguna regla: si es pagado
        (``amount_rate``) el día va como descanso remunerado dentro del
        básico; si no lo es, se descuenta.
        """
        code = work_entry_type.code
        if not work_entry_type or code in ('DOM', '000.00') \
                or code in self._L10N_PE_ADDITIONAL_CODES \
                or work_entry_type.is_extra_hours:
            return False
        if code in self._L10N_PE_DAY_CODES:
            return True
        return not work_entry_type.amount_rate

    @api.depends('line_ids.total', 'line_ids.category_ids')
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
            # Odoo 20: una regla puede tener varias categorías.
            for line in slip.line_ids:
                for category in line.category_ids:
                    by_cat[category] = by_cat.get(category, 0.0) + line.total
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

    def _l10n_pe_plame_slips(self, trainees=False):
        """Boletas que entran en la PLAME de este lote.

        La declaración es del **mes entero**: se toman las boletas
        validadas o pagadas de la compañía en ese mes (y en sus semanas),
        no solo las del lote. Un lote semanal o un segundo lote del mes
        (off-cycle, gratificación, liquidación) generarían si no un archivo
        parcial, y SUNAT espera un único envío por periodo: importar el
        segundo pisaría al primero. Una boleta cancelada (y rehecha) o en
        borrador no se declara.

        Los practicantes (modalidades formativas, Ley 28518) no son
        trabajadores: el PLAME los declara aparte, por monto pagado (.for).
        Sin ``trainees`` se devuelven las boletas de los trabajadores; con
        ``trainees``, solo las de los practicantes.
        """
        self.ensure_one()
        month = self.l10n_pe_plame_period_id
        if not month:
            slips = self.slip_ids.filtered(
                lambda s: s.state in ('validated', 'paid'))
        else:
            periods = month | month.child_ids
            slips = self.env['hr.payslip'].search([
                ('periodo_id', 'in', periods.ids),
                ('company_id', '=', self.company_id.id),
                ('state', 'in', ('validated', 'paid')),
            ])
        return slips.filtered(
            lambda s: (s.version_id.l10n_pe_labor_regime == 'practicante')
            == trainees)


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
