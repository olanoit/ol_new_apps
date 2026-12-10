# -*- coding: utf-8 -*-
"""Monitor de asistencia con horario fijo (sin turnos publicados)."""
from datetime import datetime, time, timedelta

import pytz

from odoo import fields
from odoo.tests import TransactionCase, tagged

LIMA = pytz.timezone('America/Lima')


def utc(day, hour):
    local = LIMA.localize(datetime.combine(day, time(hour)))
    return local.astimezone(pytz.utc).replace(tzinfo=None)


@tagged('post_install', '-at_install')
class TestMonitorFixedCalendar(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        Calendar = cls.env['resource.calendar']
        cls.day_cal = Calendar.create({
            'name': 'Mañana fija', 'tz': 'America/Lima',
            'attendance_ids': [(0, 0, {'name': 'M', 'dayofweek': str(d), 'hour_from': 6,
                                       'hour_to': 14, 'day_period': 'morning'})
                               for d in range(7)]})
        cls.night_cal = Calendar.create({
            'name': 'Noche fija', 'tz': 'America/Lima',
            'attendance_ids': [(0, 0, {'name': 'N1', 'dayofweek': str(d), 'hour_from': 0,
                                       'hour_to': 6, 'day_period': 'morning'})
                               for d in range(7)] + [
                              (0, 0, {'name': 'N2', 'dayofweek': str(d), 'hour_from': 22,
                                      'hour_to': 24, 'day_period': 'afternoon'})
                              for d in range(7)]})
        Employee = cls.env['hr.employee']
        cls.day_emp = Employee.create({'name': 'Operario mañana',
                                       'resource_calendar_id': cls.day_cal.id,
                                       'tz': 'America/Lima'})
        cls.night_emp = Employee.create({'name': 'Operario noche',
                                         'resource_calendar_id': cls.night_cal.id,
                                         'tz': 'America/Lima'})
        cls.today = fields.Date.context_today(cls.env['hr.employee'])

    def _rows(self, employee, day):
        self.env.flush_all()
        return self.env['l10n_pe.hr.attendance.monitor'].search([
            ('employee_id', '=', employee.id), ('fecha', '=', day)])

    def test_fixed_calendar_days_are_monitored(self):
        worked, missed = self.today - timedelta(days=3), self.today - timedelta(days=2)
        self.env['hr.attendance'].create({
            'employee_id': self.day_emp.id,
            'check_in': utc(worked, 6), 'check_out': utc(worked, 14)})
        row = self._rows(self.day_emp, worked)
        self.assertEqual(len(row), 1)
        self.assertEqual((row.hora_ing, row.hora_sal, row.duration_asis), (6.0, 14.0, 8.0))
        self.assertEqual(row.state, 'ok')
        self.assertEqual(self._rows(self.day_emp, missed).state, 'no_ok')
        self.assertFalse(self._rows(self.day_emp, self.today + timedelta(days=1)))

    def test_night_shift_reads_as_one_shift(self):
        row = self._rows(self.night_emp, self.today - timedelta(days=4))
        self.assertEqual((row.hora_ing, row.hora_sal, row.duration_asis), (22.0, 6.0, 8.0))

    def test_holiday_of_the_calendar_is_shown(self):
        day = self.today - timedelta(days=5)
        self.env['resource.calendar.leaves'].create({
            'name': 'Feriado de prueba', 'calendar_id': self.day_cal.id,
            'date_from': utc(day, 0), 'date_to': utc(day, 23)})
        self.assertEqual(self._rows(self.day_emp, day).state, 'feriado')
