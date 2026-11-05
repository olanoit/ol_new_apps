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

from dateutil.relativedelta import relativedelta
from pytz import UTC, timezone

from odoo import _, api, fields, models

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

    def _voucher_extra_hour_types(self, param, wd_types):
        """La boleta también cuenta como sobretiempo las extras al 60 %.

        Son propias del régimen —el general no las conoce— y sin esto
        la casilla «horas sobretiempo» saldría en cero aunque el importe
        estuviera pagado.
        """
        types = super()._voucher_extra_hour_types(param, wd_types)
        if not param.wd_ext:
            he60 = self.env.ref('al_hr_pe_construction.wd_HE60',
                                raise_if_not_found=False)
            if he60:
                types |= he60
        return types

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
        """Días con derecho a movilidad: los que se acudió a la obra."""
        self.ensure_one()
        lines = self.worked_days_line_ids.filtered(
            lambda wd: wd.work_entry_type_id.code in ATTENDED_DAY_CODES)
        return sum(lines.mapped('number_of_days'))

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
        tz = timezone((calendar.company_id or self.env.company).tz or 'UTC')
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
        # Periodo que cruza el inicio de un convenio: cada tramo con su
        # tabla (redondeo del convenio una vez por tramo).
        return custom_round(sum(
            segment._period_amounts(days * share).get(concept, 0.0)
            for segment, share in self._l10n_pe_construction_wage_segments()))

    def _l10n_pe_construction_wage_segments(self):
        """Filas del convenio del periodo con su peso: ``[(fila, parte)]``.

        Una semana que cruza el inicio de un convenio nuevo (29/12 al 04/01
        con la tabla 2026 desde el 01/01) no se paga entera con el jornal
        nuevo: los días de cada tabla van con la suya. Los días trabajados
        de la boleta no llevan fecha, así que se reparten en proporción a
        los días laborables del horario en cada tramo (los naturales si no
        hay horario), como la gratificación entre sus dos ventanas. Fuera
        de esa transición devuelve la fila del snapshot con peso 1.
        """
        self.ensure_one()
        line = self.l10n_pe_wage_line_id
        version = self.version_id
        single = [(line, 1.0)] if line else []
        if not line or not self.date_from or not self.date_to \
                or self.date_from >= self.date_to \
                or self.state in FROZEN_STATES \
                or (self.l10n_pe_daily_wage
                    and self.l10n_pe_daily_wage != line.daily_wage) \
                or not version.l10n_pe_is_construction:
            return single
        first = version._l10n_pe_get_wage_line(self.date_from)
        if not first or first == line:
            return single
        days = [self.date_from + timedelta(days=offset)
                for offset in range((self.date_to - self.date_from).days + 1)]
        weekdays = set(version.resource_calendar_id
                       .attendance_ids.mapped('dayofweek'))
        if weekdays:
            days = [day for day in days if str(day.weekday()) in weekdays] \
                or days
        counts = {}
        for day in days:
            day_line = version._l10n_pe_get_wage_line(day) or line
            counts[day_line] = counts.get(day_line, 0) + 1
        return [(day_line, count / len(days))
                for day_line, count in counts.items()]

    def _l10n_pe_construction_effective_wage(self):
        """Jornal del periodo para los conceptos que no van por tabla
        (sobretiempo, sobretasa de feriado, indemnización, gratificación,
        asignación escolar, bonificaciones porcentuales): el del snapshot
        o, si el periodo cruza el inicio de un convenio, el promedio de los
        jornales de cada tramo ponderado por sus días."""
        self.ensure_one()
        segments = self._l10n_pe_construction_wage_segments()
        if len(segments) <= 1:
            return self.l10n_pe_daily_wage
        return sum(segment.daily_wage * share for segment, share in segments)

    def _l10n_pe_construction_overtime(self, code, rate):
        """Sobretiempo: horas × valor hora × sobretasa.

        La sobretasa se aplica al valor hora **sin redondear** (jornal ÷ 8):
        con 89.30 la hora es 11.1625 y el 100 % son 22.33, no 22.32.
        """
        self.ensure_one()
        hours = self._l10n_pe_construction_hours(code)
        if not hours or not self.l10n_pe_daily_wage:
            return 0.0
        return custom_round(
            hours * (self._l10n_pe_construction_effective_wage() / 8.0) * rate)

    def _l10n_pe_construction_rest_work_surcharge(self):
        """Sobretasa del 100 % por trabajar en feriado o día de descanso.

        D.Leg. 713, arts. 3-4 y 9: sin descanso sustitutorio, «la labor
        efectuada» se paga con una sobretasa del 100 %. El recargo es
        proporcional a las **horas** trabajadas ese día (``number_of_hours``
        de las líneas FER × valor hora sin redondear, jornal ÷ 8, como el
        sobretiempo): cuatro horas en un feriado son medio jornal de
        recargo, no uno entero. Una línea sin horas (datos antiguos) sigue
        pagándose por días.

        El día trabajado (FER) en sí entra en el jornal (JOR) **por días**:
        ``_l10n_pe_construction_days`` suma su ``number_of_days``, que es lo
        que el tareaje deja en la línea. Aquí solo se añade el recargo.
        """
        self.ensure_one()
        lines = self.worked_days_line_ids.filtered(
            lambda wd: wd.work_entry_type_id.code == 'FER')
        if not lines or not self.l10n_pe_daily_wage:
            return 0.0
        wage = self._l10n_pe_construction_effective_wage()
        total = sum(
            line.number_of_hours * wage / 8.0 if line.number_of_hours
            else line.number_of_days * wage
            for line in lines)
        return custom_round(total)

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
        return hours * (self._l10n_pe_construction_effective_wage() / 8.0)

    def _l10n_pe_construction_cts(self):
        """Indemnización 15 %: la CTS de este régimen, pagada en planilla.

        Base: el jornal del periodo más las horas extras a valor simple.
        """
        self.ensure_one()
        line = self.l10n_pe_wage_line_id
        if not line:
            return 0.0
        base = (self._l10n_pe_construction_effective_wage()
                * self._l10n_pe_construction_days()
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
            self._l10n_pe_construction_effective_wage() * 40.0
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
        """Asignación escolar: 30 jornales al año por cada hijo con derecho.

        Tabla 22, código 0211: «por cada hijo menor de edad y en edad
        escolar». Además del tope (18, o 24 cursando estudios superiores)
        el hijo tiene que haber llegado a la edad escolar (parámetro de la
        compañía, 3 años por defecto: educación inicial); antes contaba
        cualquier hijo menor de 18, incluso un recién nacido.
        """
        self.ensure_one()
        if not self.l10n_pe_daily_wage or not self.date_to:
            return 0.0
        children = self._l10n_pe_construction_school_children()
        if not children:
            return 0.0
        return custom_round(
            self._l10n_pe_construction_effective_wage() * 30.0 / 360.0
            * self._l10n_pe_construction_accrual_days() * children)

    def _l10n_pe_construction_school_children(self):
        """Hijos con derecho a la asignación escolar a la fecha de cierre."""
        self.ensure_one()
        company = self.company_id
        min_age = company.l10n_pe_construction_school_age_min or 0
        return len(self.employee_id.sudo().l10n_pe_dependent_ids.filtered(
            lambda dependent: dependent._is_family_allowance_source(
                self.date_to,
                age_limit=company.l10n_pe_construction_school_age,
                studying_limit=company.l10n_pe_construction_school_age_study)
            and relativedelta(self.date_to, dependent.birthday).years
            >= min_age))

    #: Reglas de bonificación del catálogo (importe fijo o % del jornal).
    CONSTRUCTION_BONUS_CODES = ('BAE', 'BALTI', 'BAGUA', 'BCOTA', 'BALTU')

    def _l10n_pe_construction_fifth_projection(self):
        """Remuneración mensual afecta a 5ta que se proyecta (regla PIAQ).

        El motor de la quinta la multiplica por los meses que faltan del
        año. Es un mes tipo de 30 días calendario del convenio, no la suma
        de la semana (una semana partida por el fin de mes la deformaría):

        * jornal + D.S.O.: 30 jornales (6 trabajados y 1 de descanso por
          cada 7 días);
        * BUC, vacaciones 10 % y bonificaciones del catálogo sobre los
          días trabajados del mes (30 × 6 / 7);
        * gratificación proporcional: la de los 30 días de devengo,
          promediada en los meses que faltan (40 jornales en 210 días hasta
          julio y en 150 desde agosto), con su bonificación de la Ley
          30334, y asignación escolar por los hijos con derecho a la fecha.

        Como la gratificación ya va aquí y en cada planilla, la quinta no
        proyecta gratificaciones aparte. El sobretiempo y la sobretasa de
        feriado no se proyectan (son variables: entran cuando se pagan);
        la movilidad y la indemnización (CTS) son inafectas.
        """
        self.ensure_one()
        wage = self._l10n_pe_construction_effective_wage()
        if not wage or not self.date_to:
            return 0.0
        line = self.l10n_pe_wage_line_id
        worked = 30.0 * 6.0 / 7.0
        buc_rate = line._buc_rate() if line else 0.0
        remaining = range(self.date_to.month + 1, 13) \
            or [self.date_to.month]
        grat_days = sum(30.0 / (210.0 if month <= 7 else 150.0)
                        for month in remaining) / len(remaining)
        gratification = wage * 40.0 * grat_days
        total = (
            wage * 30.0
            + wage * worked * buc_rate / 100.0
            + wage * worked * 0.10
            + sum(self._l10n_pe_construction_bonus(code, days=worked)
                  for code in self.CONSTRUCTION_BONUS_CODES)
            + gratification * (
                1 + self.company_id.l10n_pe_construction_grat_bonus_rate
                / 100.0)
            + wage * 30.0 / 360.0 * 30.0
            * self._l10n_pe_construction_school_children())
        return custom_round(total)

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
                total += round_percent(
                    self._l10n_pe_construction_effective_wage() * days,
                                       bonus.percent or 0.0)
        return custom_round(total)
