# -*- coding: utf-8 -*-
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
