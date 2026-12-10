# -*- coding: utf-8 -*-
from datetime import date

from odoo.exceptions import ValidationError
from odoo.tests import TransactionCase, tagged


@tagged('post_install', '-at_install')
class TestShiftCycle(TransactionCase):

    def _cycle(self, name, work, rest, hours):
        return self.env['l10n_pe.hr.shift.cycle'].create({
            'name': name, 'days_work': work, 'days_rest': rest, 'hours_per_day': hours})

    def test_weekly_average_limit(self):
        self.assertEqual(round(self._cycle('A', 14, 7, 10).avg_weekly_hours, 2), 46.67)
        self.assertEqual(self._cycle('B', 4, 3, 12).avg_weekly_hours, 48.0)
        with self.assertRaises(ValidationError):
            self._cycle('C', 14, 7, 12)

    def test_display_name(self):
        self.assertEqual(self._cycle('Atípico 14×7 — 10 horas', 14, 7, 10).display_name,
                         'Atípico 14×7 — 10 horas')
        self.assertEqual(self._cycle('Mina', 14, 7, 10).display_name, 'Mina (14×7)')
        new = self.env['l10n_pe.hr.shift.cycle'].new({})
        self.assertNotIn('False', new.display_name)

    def test_generated_slots_keep_the_shift_hours(self):
        """Las horas del turno son las de la plantilla, no las del horario
        habitual del trabajador."""
        calendar = self.env['resource.calendar'].create({
            'name': 'Tarde 14-22', 'tz': 'America/Lima',
            'attendance_ids': [(0, 0, {'name': 'L', 'dayofweek': str(d), 'hour_from': 14,
                                       'hour_to': 22, 'day_period': 'afternoon'})
                               for d in range(7)]})
        employee = self.env['hr.employee'].create({
            'name': 'Operario ciclo', 'resource_calendar_id': calendar.id, 'tz': 'America/Lima'})
        template = self.env['planning.slot.template'].create({'start_time': 7.0, 'end_time': 19.0})
        assignment = self.env['l10n_pe.hr.shift.cycle.assignment'].create({
            'employee_id': employee.id, 'cycle_id': self._cycle('4x3', 4, 3, 12).id,
            'template_id': template.id, 'date_start': date(2045, 1, 2)})
        assignment.action_generate_slots()
        self.assertEqual(len(assignment.slot_ids), 4)
        self.assertEqual(set(assignment.slot_ids.mapped('allocated_hours')), {12.0})
