# -*- coding: utf-8 -*-
"""Motor de cálculo de la boleta de construcción civil.

Las reglas salariales no calculan a mano: piden los importes a estos
helpers, que aplican el redondeo del convenio —**una sola vez sobre el
importe del periodo**, no multiplicando el diario redondeado por los
días—. Ver §2.7 del análisis: en el oficial, seis céntimos por semana
separan un camino del otro, y en el operario ambos coinciden por
casualidad.

El jornal se fotografía al calcular la boleta, como el resto de
snapshots peruanos (RMV, tasas AFP): una boleta de marzo tiene que seguir
mostrando el jornal de marzo aunque en abril entre un convenio nuevo.
"""
from datetime import datetime, time, timedelta

from pytz import UTC, timezone

from odoo import _, api, fields, models
from odoo.tools import float_round

from odoo.addons.al_hr_pe.tools import custom_round

from .hr_construction_masters import round_percent

#: Códigos de los conceptos de días que cuentan como jornada pagada.
#: El D.S.O. se calcula aparte: no es un día trabajado, es el descanso
#: que genera trabajar seis.
WORKED_DAY_CODES = ('DLAB', 'FER', 'DVAC', 'DMED', 'DPAT', 'LCGH')
#: Días en que el trabajador acudió a la obra. La movilidad es condición de
#: trabajo (6 pasajes urbanos a la semana, ver §2.1 del análisis): solo se
#: paga el día que hay que desplazarse, no en vacaciones, descanso médico,
#: licencias ni feriados no laborados.
ATTENDED_DAY_CODES = ('DLAB', 'FER')
#: Estados en los que la boleta ya no cambia: su snapshot queda congelado.
FROZEN_STATES = ('validated', 'paid', 'cancel')


class HrPayslip(models.Model):
    _inherit = 'hr.payslip'

    l10n_pe_is_construction = fields.Boolean(
        related='version_id.l10n_pe_is_construction', store=True)
    l10n_pe_daily_wage = fields.Float(
        string='Jornal básico', digits='Payroll',
        compute='_compute_l10n_pe_construction_snapshot', store=True,
        readonly=False,
        help='Jornal del convenio vigente a la fecha de la boleta. '
             'Snapshot: se congela al calcular para que una boleta '
             'antigua no cambie cuando entre el convenio siguiente.')
    l10n_pe_wage_line_id = fields.Many2one(
        'l10n_pe.hr.construction.wage.line', string='Línea del convenio',
        compute='_compute_l10n_pe_construction_snapshot', store=True,
        readonly=False)
    l10n_pe_construction_category_id = fields.Many2one(
        'l10n_pe.hr.construction.category', string='Categoría (construcción)',
        compute='_compute_l10n_pe_construction_snapshot', store=True,
        readonly=False,
        help='Categoría con la que se calculó la boleta (snapshot).')

    @api.depends('version_id', 'date_to',
                 'version_id.l10n_pe_construction_category_id')
    def _compute_l10n_pe_construction_snapshot(self):
        for payslip in self:
            if payslip.state in FROZEN_STATES:
                # Boleta confirmada: el jornal, su línea y la categoría se
                # quedan como se pagaron aunque luego cambie la versión (la
                # reimpresión y el resumen CONAFOVICER deben cuadrar).
                payslip.l10n_pe_wage_line_id = payslip.l10n_pe_wage_line_id
                payslip.l10n_pe_daily_wage = payslip.l10n_pe_daily_wage
                payslip.l10n_pe_construction_category_id = \
                    payslip.l10n_pe_construction_category_id
                continue
            version = payslip.version_id
            line = payslip.env['l10n_pe.hr.construction.wage.line']
            if version and version.l10n_pe_is_construction:
                line = version._l10n_pe_get_wage_line(payslip.date_to)
            payslip.l10n_pe_wage_line_id = line
            payslip.l10n_pe_daily_wage = line.daily_wage if line else 0.0
            payslip.l10n_pe_construction_category_id = \
                version.l10n_pe_construction_category_id

    def compute_sheet(self):
        # El jornal sale de la tabla del convenio activa, que no está en las
        # dependencias del cálculo: una boleta creada antes de activar la
        # tabla nueva se quedaba con jornal 0. Se relee al calcular solo
        # donde aún no hay línea del convenio: un jornal corregido a mano se
        # respeta y las confirmadas no cambian (FROZEN_STATES).
        self.filtered(lambda p: p.version_id.l10n_pe_is_construction
                      and not p.l10n_pe_wage_line_id) \
            ._compute_l10n_pe_construction_snapshot()
        result = super().compute_sheet()
        missing = self._l10n_pe_wage_table_missing()
        if missing:
            self.env.user._bus_send('simple_notification', {
                'type': 'warning',
                'sticky': True,
                'title': _('Falta la tabla salarial de construcción civil'),
                'message': _('%s boletas se calcularon sin tabla activa para su fecha: revise '
                             'el jornal antes de confirmarlas.', len(missing)),
            })
        return result

    def _l10n_pe_wage_table_missing(self):
        """Boletas de construcción civil sin tabla activa para su fecha."""
        Table = self.env['l10n_pe.hr.construction.wage.table']
        tables = {}
        missing = self.browse()
        for payslip in self.filtered(lambda p: p.version_id.l10n_pe_is_construction
                                     and p.date_to):
            key = (payslip.date_to, payslip.company_id)
            if key not in tables:
                tables[key] = Table._get_table_for_date(payslip.date_to, payslip.company_id)
            if not tables[key]:
                missing |= payslip
        return missing

    def _issues_dependencies(self):
        return super()._issues_dependencies() + [
            'version_id.l10n_pe_is_construction', 'l10n_pe_wage_line_id']

    def _get_warnings_by_slip(self):
        """El aviso va donde Odoo muestra los demás: en la boleta y en el lote."""
        warnings_by_slip = super()._get_warnings_by_slip()
        missing = self._l10n_pe_wage_table_missing()
        if missing:
            action = self.env['ir.actions.act_window']._for_xml_id(
                'al_hr_pe_construction.action_construction_wage_table')
            for payslip in missing:
                warnings_by_slip[payslip].append({
                    'message': _('No hay tabla salarial activa de construcción civil para el '
                                 '%s: el jornal saldrá en cero.',
                                 payslip.date_to.strftime('%d/%m/%Y')),
                    'action_text': _('Tablas salariales'),
                    'action': action,
                    'level': 'warning',
                })
        return warnings_by_slip

    # ------------------------------------------------------------------
    # Días y horas del periodo
    # ------------------------------------------------------------------
    def _l10n_pe_construction_days(self, include_holidays=True):
        """Días efectivamente pagados en el periodo.

        Incluye los feriados no laborados (D.Leg. 713, arts. 5 y 6: son
        descanso remunerado). Llegan como días de descanso (DOM), igual que
        el domingo, así que se cuentan aparte en
        ``_l10n_pe_construction_holiday_days``. Con ellos, una semana con
        feriado sigue pagando el jornal y el dominical completos.
        """
        self.ensure_one()
        lines = self.worked_days_line_ids.filtered(
            lambda wd: wd.work_entry_type_id.code in WORKED_DAY_CODES)
        days = sum(lines.mapped('number_of_days'))
        if include_holidays:
            days += self._l10n_pe_construction_holiday_days()
        return days

    def _l10n_pe_construction_mobility_days(self):
        """Días con derecho a movilidad: los que se acudió a la obra.

        Paquete 2 de nómina (AC-02): con «Día parcial cuenta como día
        completo» en la compañía, cada fracción de día asistido cuenta
        entera (5.6875 → 6). El jornal, el dominical y la BUC siguen con los
        días exactos: solo la movilidad lee este criterio.
        """
        self.ensure_one()
        lines = self.worked_days_line_ids.filtered(
            lambda wd: wd.work_entry_type_id.code in ATTENDED_DAY_CODES)
        days = sum(lines.mapped('number_of_days'))
        if self.company_id.l10n_pe_construction_mobility_days == 'round_up':
            # Tolerancia de una milésima: el tareaje en horas deja restos
            # de coma flotante (6 días pueden llegar como 6.0000001).
            whole = int(float_round(days, precision_digits=3))
            days = whole + (1 if days - whole > 0.001 else 0)
        return days

    def _l10n_pe_construction_contribution_base(self, result_rules):
        """Remuneración computable (TREM): suma de los conceptos que la
        compañía eligió en «Conceptos de la base de aportes» (AC-01).

        `result_rules` es el diccionario del cálculo de la boleta: un
        concepto que no se calculó (condición falsa) suma cero.
        """
        self.ensure_one()
        codes = self.company_id.l10n_pe_construction_trem_rule_ids.mapped('code')
        return sum(result_rules[code]['total'] for code in set(codes))

    def _l10n_pe_construction_holiday_days(self):
        """Feriados no laborados del periodo que caen en día laborable.

        El feriado se aplica al calendario como descanso global con el
        concepto «días de descanso» (DOM, ver al_hr_pe_public_holidays), de
        modo que en los días trabajados de la boleta se mezcla con el
        domingo. Se reconocen por el calendario: días laborables del
        horario cubiertos por un descanso global DOM. Nunca más que los
        días de descanso de la boleta (si el día no llegó como DOM, no es
        un feriado que haya que pagar aquí).
        """
        self.ensure_one()
        dom = self.env.ref('al_hr_pe.wd_DOM', raise_if_not_found=False)
        calendar = self.version_id.resource_calendar_id
        if not dom or not calendar or not self.date_from or not self.date_to:
            return 0.0
        rest_days = sum(self.worked_days_line_ids.filtered(
            lambda wd: wd.work_entry_type_id == dom).mapped('number_of_days'))
        if not rest_days:
            return 0.0
        working_weekdays = set(calendar.attendance_ids.mapped('dayofweek'))
        if not working_weekdays:
            return 0.0
        tz = timezone(calendar.tz or 'UTC')
        start = tz.localize(datetime.combine(self.date_from, time.min))
        stop = tz.localize(datetime.combine(self.date_to, time.max))
        leaves = self.env['resource.calendar.leaves'].search([
            ('resource_id', '=', False),
            ('work_entry_type_id', '=', dom.id),
            '|', ('calendar_id', '=', calendar.id),
            '&', ('calendar_id', '=', False),
            ('company_id', '=', self.company_id.id),
            ('date_from', '<=', stop.astimezone(UTC).replace(tzinfo=None)),
            ('date_to', '>=', start.astimezone(UTC).replace(tzinfo=None)),
        ])
        holidays = set()
        for leave in leaves:
            day = UTC.localize(leave.date_from).astimezone(tz).date()
            last = UTC.localize(leave.date_to).astimezone(tz).date()
            while day <= last:
                if (self.date_from <= day <= self.date_to
                        and str(day.weekday()) in working_weekdays):
                    holidays.add(day)
                day += timedelta(days=1)
        return float(min(len(holidays), rest_days))

    #: Sobretiempo del régimen general que el tareaje vuelca y que en
    #: construcción se paga con las tasas del convenio: las dos primeras
    #: horas del día al 60 % (en el general, 25 %) y las siguientes al 100 %
    #: (35 %). Sin esta equivalencia el operario no cobraba sus horas extra.
    CONSTRUCTION_OVERTIME_ALIASES = {'HE60': ('HE60', 'HE25'), 'HE100': ('HE100', 'HE35')}
    #: Rótulos de la boleta por tasa pagada en el régimen.
    CONSTRUCTION_OVERTIME_LABELS = (
        ('HE60', 'HORAS EXTRAS 60%'),
        ('HE100', 'HORAS EXTRAS 100%'),
    )

    def _l10n_pe_construction_hours(self, code):
        """Horas de un concepto de sobretiempo (con sus equivalentes del
        régimen general)."""
        self.ensure_one()
        codes = self.CONSTRUCTION_OVERTIME_ALIASES.get(code, (code,))
        lines = self.worked_days_line_ids.filtered(
            lambda wd: wd.work_entry_type_id.code in codes)
        return sum(lines.mapped('number_of_hours'))

    # ------------------------------------------------------------------
    # Importes del convenio
    # ------------------------------------------------------------------
    def _l10n_pe_construction_amount(self, concept, days=None):
        """Importe de un concepto del convenio para el periodo.

        `concept` es una de las claves de ``_period_amounts``: jornal,
        dso, buc, movilidad, indemnizacion o vacaciones.
        """
        self.ensure_one()
        line = self.l10n_pe_wage_line_id
        if not line:
            return 0.0
        if days is None:
            days = (self._l10n_pe_construction_mobility_days()
                    if concept == 'movilidad'
                    else self._l10n_pe_construction_days())
            if concept == 'dso':
                # El feriado trabajado (FER) se paga además del feriado:
                # no genera otro sexto de dominical. Con él, una semana de
                # lunes a sábado sumaba 7 días y el D.S.O. salía inflado.
                days -= sum(self.worked_days_line_ids.filtered(
                    lambda wd: wd.work_entry_type_id.code == 'FER'
                ).mapped('number_of_days'))
        if not days:
            return 0.0
        # El snapshot manda sobre la tabla: si el usuario ajustó el jornal
        # de esta boleta a mano, el cálculo debe seguirlo.
        if self.l10n_pe_daily_wage and self.l10n_pe_daily_wage != line.daily_wage:
            line = line.new({
                'daily_wage': self.l10n_pe_daily_wage,
                'mobility_amount': line.mobility_amount,
                'buc_percent': line.buc_percent,
                'category_id': line.category_id.id,
            })
        return line._period_amounts(days).get(concept, 0.0)

    def _l10n_pe_construction_overtime(self, code, rate):
        """Sobretiempo: horas × valor hora × sobretasa.

        La sobretasa se aplica al valor hora **sin redondear** (jornal ÷ 8):
        con 89.30 la hora es 11.1625 y el 100 % son 22.33, no 22.32.
        """
        self.ensure_one()
        hours = self._l10n_pe_construction_hours(code)
        if not hours or not self.l10n_pe_daily_wage:
            return 0.0
        return custom_round(hours * (self.l10n_pe_daily_wage / 8.0) * rate)

    def _l10n_pe_construction_rest_work_surcharge(self):
        """Sobretasa del 100 % por trabajar en feriado o día de descanso.

        D.Leg. 713, arts. 3-4 y 9: sin descanso sustitutorio, la labor se
        paga con una sobretasa del 100 %. El día trabajado (FER) ya entra
        en el jornal y el feriado se paga como descanso remunerado; aquí
        solo se añade el recargo, sobre el jornal, como las horas extras.
        """
        self.ensure_one()
        lines = self.worked_days_line_ids.filtered(
            lambda wd: wd.work_entry_type_id.code == 'FER')
        days = sum(lines.mapped('number_of_days'))
        if not days or not self.l10n_pe_daily_wage:
            return 0.0
        return custom_round(self.l10n_pe_daily_wage * days)

    # ------------------------------------------------------------------
    # Beneficios que en este régimen se pagan con la planilla
    # ------------------------------------------------------------------
    def _l10n_pe_construction_overtime_simple(self):
        """Horas extras valuadas a hora simple.

        Es la base con la que entran en la indemnización: la tabla da
        1.67 por hora extra en el operario, que es el 15 % de 11.16 —el
        valor hora simple—, no de la hora ya recargada.
        """
        self.ensure_one()
        hours = (self._l10n_pe_construction_hours('HE60')
                 + self._l10n_pe_construction_hours('HE100'))
        if not hours or not self.l10n_pe_daily_wage:
            return 0.0
        return hours * (self.l10n_pe_daily_wage / 8.0)

    def _l10n_pe_construction_cts(self):
        """Indemnización 15 %: la CTS de este régimen, pagada en planilla.

        Base: el jornal del periodo más las horas extras a valor simple.
        """
        self.ensure_one()
        line = self.l10n_pe_wage_line_id
        if not line:
            return 0.0
        base = (self.l10n_pe_daily_wage * self._l10n_pe_construction_days()
                + self._l10n_pe_construction_overtime_simple())
        return round_percent(base, 15)

    def _l10n_pe_construction_accrual_days(self):
        """Días con los que se devengan gratificación y asignación escolar.

        La tabla del convenio los multiplica por **7** cuando el jornal va
        por 6: el devengo corre por días calendario, incluido el descanso
        que genera la semana trabajada. Se mantiene la proporción para
        semanas incompletas, que es lo coherente con un vínculo por obra
        donde se paga lo trabajado.
        """
        self.ensure_one()
        return self._l10n_pe_construction_days() * 7.0 / 6.0

    def _l10n_pe_construction_gratification(self):
        """Gratificación proporcional: 40 jornales al año, por devengo.

        Las dos valen lo mismo pero se devengan en ventanas distintas:
        Fiestas Patrias en 7 meses (enero-julio, 210 días) y Navidad en 5
        (agosto-diciembre, 150). Por eso la diaria de Navidad es mayor
        con el mismo jornal.
        """
        self.ensure_one()
        if not self.l10n_pe_daily_wage or not self.date_to:
            return 0.0
        # Una semana que cruza el 31/07 (o el 31/12) devenga en las dos
        # ventanas: se reparte por los días laborables del horario en cada
        # una (los naturales si no hay horario). Antes toda la semana
        # tomaba el divisor del mes de cierre.
        date_from = self.date_from or self.date_to
        days = [date_from + timedelta(days=offset)
                for offset in range((self.date_to - date_from).days + 1)]
        weekdays = set(self.version_id.resource_calendar_id
                       .attendance_ids.mapped('dayofweek'))
        if weekdays:
            days = [day for day in days if str(day.weekday()) in weekdays] \
                or days
        first_half = sum(1 for day in days if day.month <= 7)
        share = (first_half / 210.0
                 + (len(days) - first_half) / 150.0) / len(days)
        return custom_round(
            self.l10n_pe_daily_wage * 40.0
            * self._l10n_pe_construction_accrual_days() * share)

    def _l10n_pe_construction_extra_bonus(self):
        """Bonificación extraordinaria de la Ley 30334.

        La gratificación no paga ONP/AFP, y el 9 % que el empleador se
        ahorra en EsSalud se entrega al trabajador.
        """
        self.ensure_one()
        return round_percent(
            self._l10n_pe_construction_gratification(),
            self.company_id.l10n_pe_construction_grat_bonus_rate)

    def _l10n_pe_construction_school(self):
        """Asignación escolar: 30 jornales al año por cada hijo con derecho."""
        self.ensure_one()
        if not self.l10n_pe_daily_wage or not self.date_to:
            return 0.0
        company = self.company_id
        children = self.employee_id.sudo().l10n_pe_dependent_ids.filtered(
            lambda dependent: dependent._is_family_allowance_source(
                self.date_to,
                age_limit=company.l10n_pe_construction_school_age,
                studying_limit=company.l10n_pe_construction_school_age_study))
        if not children:
            return 0.0
        return custom_round(
            self.l10n_pe_daily_wage * 30.0 / 360.0
            * self._l10n_pe_construction_accrual_days() * len(children))

    # ------------------------------------------------------------------
    # Redondeo SUNAT para las reglas
    # ------------------------------------------------------------------
    def _l10n_pe_percent(self, base, rate):
        """Porcentaje con el redondeo SUNAT (ROUND_HALF_UP), para las reglas.

        ``round()`` de Python redondea al par y arrastra el error binario
        del producto: las reglas de pensión deben redondear como el resto
        del régimen (``round_percent``, en ``Decimal``).
        """
        return round_percent(base or 0.0, rate or 0.0)

    # ------------------------------------------------------------------
    # CONAFOVICER
    # ------------------------------------------------------------------
    def _l10n_pe_line_totals(self, codes):
        """Totales ya calculados de la boleta por código de regla."""
        self.ensure_one()
        totals = dict.fromkeys(codes, 0.0)
        for line in self.line_ids:
            if line.code in totals:
                totals[line.code] += line.total
        return totals

    def _l10n_pe_construction_conafovicer_base(self):
        """Base del CONAFOVICER: jornal básico **más el dominical**.

        Las fuentes secundarias dicen «2 % del jornal básico», pero la
        tabla del convenio lo desmiente: el operario retiene 12.50 a la
        semana y el 2 % de 535.80 son 10.72. Con el D.S.O. dentro,
        (535.80 + 89.30) × 2 % = 12.50, y cuadra igual en oficial (9.77)
        y peón (8.79).
        """
        self.ensure_one()
        return (self._l10n_pe_construction_amount('jornal')
                + self._l10n_pe_construction_amount('dso'))

    def _l10n_pe_construction_conafovicer(self):
        """Retención para el CONAFOVICER (D.L. 21067)."""
        self.ensure_one()
        return round_percent(
            self._l10n_pe_construction_conafovicer_base(),
            self.company_id.l10n_pe_conafovicer_rate)

    # ------------------------------------------------------------------
    # Aportes del empleador
    # ------------------------------------------------------------------
    def _l10n_pe_construction_employer_rate(self, field_name, base):
        """Aporte del empleador sobre la remuneración computable.

        La base llega por parámetro —desde el `TREM` del localdict— y no
        se lee de ``line_ids``: durante el cálculo las líneas todavía no
        existen, así que buscarlas ahí devolvería siempre cero.

        Que la base sea jornal + D.S.O. + BUC lo confirman los descuentos
        de la tabla: el operario aporta 103.55 de ONP, el 13 % de 796.56.
        """
        self.ensure_one()
        rate = self.company_id[field_name]
        if not rate or not base:
            return 0.0
        return round_percent(base, rate)

    def _l10n_pe_construction_sctr(self, coverage, base):
        """SCTR de obra: el mismo cálculo que la BASE (al_hr_pe)."""
        return self._l10n_pe_sctr(coverage, base)

    def _l10n_pe_construction_bonus(self, code, days=None):
        """Importe de una bonificación del catálogo en el periodo.

        Suma las bonificaciones enlazadas a la regla `code` que le
        corresponden al trabajador: las del puesto, las de la obra y su
        BAE. Así, añadir una bonificación nueva al convenio es crear un
        registro de catálogo y apuntarlo a la regla, sin tocar código.
        """
        self.ensure_one()
        version = self.version_id
        if not version or not self.l10n_pe_daily_wage:
            return 0.0
        # Las bonificaciones por condiciones de trabajo (altitud, agua,
        # altura…) se ganan trabajando: el feriado no laborado no las paga.
        days = (self._l10n_pe_construction_days(include_holidays=False)
                if days is None else days)
        if not days:
            return 0.0
        bonuses = version._l10n_pe_construction_bonuses().filtered(
            lambda b: b.salary_rule_code == code)
        total = 0.0
        for bonus in bonuses:
            if bonus.computation == 'fixed':
                total += (bonus.amount or 0.0) * days
            else:
                # Porcentaje sobre el jornal del periodo, redondeando una
                # sola vez, igual que el BUC.
                total += round_percent(self.l10n_pe_daily_wage * days,
                                       bonus.percent or 0.0)
        return custom_round(total)

    # ------------------------------------------------------------------
    # Boleta impresa
    # ------------------------------------------------------------------
    def _l10n_pe_construction_voucher_overtime(self):
        """Horas extras de la boleta, una columna por tasa pagada.

        El tareaje registra las extras como HE25 y HE35 y la construcción
        las paga al 60 % y al 100 %. Se suman con la equivalencia del
        cálculo para que las horas impresas correspondan al importe.
        """
        self.ensure_one()
        return [{
            'nombre': label,
            'horas': '%02d:%02d' % self._voucher_split_hours(hours),
        } for code, label in self.CONSTRUCTION_OVERTIME_LABELS
            if (hours := self._l10n_pe_construction_hours(code))]

    def _get_voucher_report_data(self):
        """El obrero cobra por jornal: la boleta muestra los días que asistió.

        La del régimen general pone 30 días menos las ausencias al personal
        de sueldo mensual, y una boleta semanal de obra salía con 30 días.
        """
        data = super()._get_voucher_report_data()
        if self.l10n_pe_is_construction:
            data['dias_laborados'] = custom_round(sum(
                self.worked_days_line_ids.filtered(
                    lambda wd: wd.work_entry_type_id.code in ATTENDED_DAY_CODES
                ).mapped('number_of_days')), 4)
        # La tasa pagada depende de la estructura del recibo, no del régimen
        # del trabajador.
        structure = self.env.ref('al_hr_pe_construction.construction_structure',
                                 raise_if_not_found=False)
        if structure and self.struct_id == structure:
            data['horas_extras'] = self._l10n_pe_construction_voucher_overtime()
        return data


class HrMainParameter(models.Model):
    _inherit = 'hr.main.parameter'

    def _l10n_pe_voucher_value(self, field_name):
        """Sin sobretiempo configurado, la boleta y la PLAME (.jor) cuentan
        también las extras al 60 %, propias del régimen: sin esto la casilla
        de sobretiempo salía en cero aunque el importe estuviera pagado."""
        value = super()._l10n_pe_voucher_value(field_name)
        if field_name == 'wd_ext' and not self.wd_ext:
            value |= self.env.ref('al_hr_pe_construction.wd_HE60',
                                  raise_if_not_found=False) or value.browse()
        return value
