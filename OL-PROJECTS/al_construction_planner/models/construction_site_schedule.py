# -*- coding: utf-8 -*-
"""Horario de obra (paquete 1.19, M119-03).

Un parámetro de la compañía apunta a un horario de trabajo nativo
(``resource.calendar``) que el planificador solo lee: no lo asigna a contratos
ni a la compañía, y la nómina no cambia. De él salen las horas de cada día, la
jornada completa (el día más largo), las horas y los jornales por semana y los
días equivalentes de un plazo (un sábado de 5 h con jornada de 8 h vale 0.625).

Con el campo vacío, todo se calcula como antes: «Horas de la jornada», los
días hábiles del horario de la compañía y los parámetros de cada puente.
"""
from collections import defaultdict
from datetime import datetime, time, timedelta

import pytz

from odoo import api, fields, models
from odoo.tools.float_utils import float_compare, float_round

# Precisión de los jornales y de los días equivalentes.
DAY_DIGITS = 4
# CREVAL 8, CR-67: entrada y salida de un día sin horario de obra.
DEFAULT_SITE_HOURS = (8.0, 17.0)


class ResCompany(models.Model):
    _inherit = 'res.company'

    construction_site_calendar_id = fields.Many2one(
        'resource.calendar', string='Horario de obra',
        domain="[('company_id', 'in', (False, id))]",
        help='Horario de trabajo (Empleados › Configuración › Horarios de trabajo) con los días, '
             'las horas y los feriados de la obra. El planificador solo lo lee: no se asigna a '
             'contratos ni a la compañía. Vacío: las horas de la jornada y los días hábiles del '
             'horario de la compañía.')
    construction_site_week_hours = fields.Float(
        string='Horas por semana', compute='_compute_construction_site_figures', digits=(16, 2))
    construction_site_full_day_hours = fields.Float(
        string='Jornada completa', compute='_compute_construction_site_figures', digits=(16, 2),
        help='Horas del día más largo del horario de obra: una persona-día.')
    construction_site_week_days = fields.Float(
        string='Jornales por persona y semana', compute='_compute_construction_site_figures',
        digits=(16, 3), help='Horas por semana ÷ jornada completa.')
    construction_site_work_days = fields.Integer(
        string='Días con horario por semana', compute='_compute_construction_site_figures')

    @api.depends('construction_site_calendar_id.attendance_ids.hour_from',
                 'construction_site_calendar_id.attendance_ids.hour_to',
                 'construction_site_calendar_id.attendance_ids.day_period',
                 'construction_site_calendar_id.attendance_ids.dayofweek',
                 'construction_workday_hours', 'resource_calendar_id')
    def _compute_construction_site_figures(self):
        for company in self:
            hours = company._construction_weekday_hours()
            full = company._construction_full_day_hours()
            week = sum(hours.values())
            company.construction_site_week_hours = week
            company.construction_site_full_day_hours = full
            company.construction_site_week_days = float_round(
                week / full, precision_digits=3) if full else 0.0
            company.construction_site_work_days = len([h for h in hours.values() if h > 0])

    # ------------------------------------------------------------------
    # Lectura del horario
    # ------------------------------------------------------------------
    def _construction_calendar_attendances(self, day=None):
        """Franjas de trabajo del horario de obra (el refrigerio es el hueco
        entre franjas). Con ``day``, las de ese día: Odoo 20 resuelve con
        ``_filter_by_date`` los horarios variables y las rotaciones de varias
        semanas (antes, ``two_weeks_calendar``). Sin ``day``, la semana tipo:
        las franjas por día de la semana o, en un horario variable, todas."""
        self.ensure_one()
        # sudo: con hr_work_entry, _is_work_period() lee el tipo de entrada de
        # trabajo de la franja, campo reservado a RR. HH.; el planificador solo
        # necesita saber qué franjas son de trabajo.
        calendar_sudo = self.construction_site_calendar_id.sudo()
        attendances = calendar_sudo.attendance_ids.filtered(lambda a: a._is_work_period())
        if day:
            attendances = attendances._filter_by_date(day)
        else:
            attendances = attendances.filtered(lambda a: not a.date) or attendances
        return attendances.sudo(False)

    def _construction_weekday_hours(self):
        """{día de la semana (0 = lunes): horas} de la semana tipo. Sin
        horario de obra, la jornada completa en los días hábiles del horario
        de la compañía."""
        self.ensure_one()
        if not self.construction_site_calendar_id:
            full = self.construction_workday_hours or 8.0
            return {weekday: full for weekday in self._construction_site_weekdays()}
        hours = defaultdict(float)
        for attendance in self._construction_calendar_attendances():
            hours[int(attendance.dayofweek)] += attendance.hour_to - attendance.hour_from
        return {weekday: value for weekday, value in hours.items() if value > 0}

    def _construction_day_hours(self, day):
        """Horas del horario de obra en ``day`` (sin mirar feriados)."""
        self.ensure_one()
        if not self.construction_site_calendar_id:
            return self._construction_weekday_hours().get(day.weekday(), 0.0)
        return sum(attendance.hour_to - attendance.hour_from
                   for attendance in self._construction_calendar_attendances(day))

    def _construction_full_day_hours(self):
        """Horas de una persona-día: el día más largo del horario de obra o,
        sin horario, «Horas de la jornada»."""
        self.ensure_one()
        if self.construction_site_calendar_id:
            hours = self._construction_weekday_hours()
            if hours:
                return max(hours.values())
        return self.construction_workday_hours or 8.0

    def _construction_site_hours(self, day):
        """Horas de trabajo del horario de obra en ``day``: 0 en un feriado o
        en un día sin horario."""
        self.ensure_one()
        if self._construction_is_holiday(day):
            return 0.0
        return self._construction_day_hours(day)

    def _construction_day_factor(self, day):
        """Días equivalentes de ``day``: sus horas ÷ la jornada completa (lunes
        a viernes 1, un sábado de 5 h 0.625, domingo y feriado 0)."""
        self.ensure_one()
        full = self._construction_full_day_hours()
        if not full:
            return 0.0
        return float_round(self._construction_site_hours(day) / full,
                           precision_digits=DAY_DIGITS)

    def _construction_equivalent_days(self, start, end):
        """Días equivalentes entre ``start`` y ``end``, ambos incluidos."""
        self.ensure_one()
        total, day = 0.0, start
        while start and end and day <= end:
            total += self._construction_day_factor(day)
            day += timedelta(days=1)
        return float_round(total, precision_digits=DAY_DIGITS)

    def _construction_is_short_day(self, day):
        """Día con horario y con menos horas que la jornada completa (el
        sábado de 5 h): sus jornales no se redondean (decisión del 09-nov)."""
        self.ensure_one()
        if not self.construction_site_calendar_id:
            return False
        hours = self._construction_day_hours(day)
        return hours > 0 and float_compare(
            hours, self._construction_full_day_hours(), precision_digits=2) < 0

    def _construction_day_window(self, day):
        """(hora de inicio, hora de fin, horas) del horario de obra en ``day``
        en hora local, de la primera entrada a la última salida; ``None`` sin
        horario, en un feriado o en un día sin horario."""
        self.ensure_one()
        if not self.construction_site_calendar_id or self._construction_is_holiday(day):
            return None
        attendances = self._construction_calendar_attendances(day)
        if not attendances:
            return None
        hours = sum(a.hour_to - a.hour_from for a in attendances)
        return min(attendances.mapped('hour_from')), max(attendances.mapped('hour_to')), hours

    # ------------------------------------------------------------------
    # Día de obra ↔ fecha y hora de la tarea (CREVAL 8, CR-67)
    # ------------------------------------------------------------------
    def _construction_site_tz(self):
        """Zona horaria de la obra: la del contacto de la compañía; sin ella,
        la de la compañía (Odoo 20 la guarda en la compañía, no en el horario)
        y, al final, la del usuario. La compañía va antes que el usuario
        porque las fechas también las escribe quien no tiene zona horaria (o
        el sistema)."""
        self.ensure_one()
        # sudo: solo se lee la zona horaria del contacto y de la compañía.
        company_sudo = self.sudo()
        name = company_sudo.partner_id.tz or company_sudo.tz or self.env.user.tz or 'UTC'
        try:
            return pytz.timezone(name)
        except pytz.UnknownTimeZoneError:
            return pytz.utc

    def _construction_site_datetime(self, day, end=False):
        """Fecha y hora (UTC, sin zona) de un día de obra en una tarea: la
        hora de entrada del horario de obra o, con ``end``, la de salida. Un
        día sin horario usa 08:00 y 17:00. Así la tarea muestra el mismo día
        que el cronograma en la zona horaria de la obra."""
        self.ensure_one()
        if not day:
            return False
        window = self._construction_day_window(day)
        hour = (window[1] if end else window[0]) if window else DEFAULT_SITE_HOURS[bool(end)]
        minutes = min(int(round(hour * 60)), 24 * 60 - 1)
        local = self._construction_site_tz().localize(
            datetime.combine(day, time(minutes // 60, minutes % 60)))
        return local.astimezone(pytz.utc).replace(tzinfo=None)

    def _construction_site_date(self, moment):
        """Día de obra de una fecha y hora de tarea (o de una fecha)."""
        self.ensure_one()
        if not moment:
            return False
        if not isinstance(moment, datetime):
            return fields.Date.to_date(moment)
        return pytz.utc.localize(moment).astimezone(self._construction_site_tz()).date()

    def _construction_site_day_bounds(self, day):
        """(inicio, fin) en UTC del día de obra ``day``, para buscar tareas."""
        self.ensure_one()
        start = self._construction_site_tz().localize(datetime.combine(day, time.min))
        start = start.astimezone(pytz.utc).replace(tzinfo=None)
        return start, start + timedelta(days=1)

    # ------------------------------------------------------------------
    # Días hábiles de la obra: con horario de obra, sus días
    # ------------------------------------------------------------------
    def _construction_site_weekdays(self):
        self.ensure_one()
        if self.construction_site_calendar_id:
            weekdays = {int(a.dayofweek) for a in self._construction_calendar_attendances()}
            if weekdays:
                return weekdays
        return super()._construction_site_weekdays()

    def _construction_holidays(self, year):
        """Con horario de obra, también sus feriados (ausencias globales del
        horario, aunque sea de otra compañía o de ninguna)."""
        days = super()._construction_holidays(year)
        calendar = self.construction_site_calendar_id
        if not calendar:
            return days
        cache = self.env.cr.cache.setdefault('al_construction_site_holidays', {})
        key = (self.id, calendar.id, year)
        if key not in cache:
            extra = set()
            # sudo: los feriados del horario son de RR. HH.; solo se leen.
            tz = self._construction_site_tz().zone
            for leave in calendar.sudo().global_leave_ids:
                day = fields.Datetime.context_timestamp(
                    self.with_context(tz=tz), leave.date_from).date()
                stop = fields.Datetime.context_timestamp(
                    self.with_context(tz=tz), leave.date_to).date()
                while day <= stop:
                    if day.year == year:
                        extra.add(day)
                    day += timedelta(days=1)
            cache[key] = extra
        return days | cache[key]
