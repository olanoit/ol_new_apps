# -*- coding: utf-8 -*-
"""Paquete 3 de nómina (RD-01): días del tareaje sin redondeo a 2 decimales."""
from datetime import date, timedelta

from odoo.tests.common import TransactionCase, new_test_user, tagged

MONDAY = date(2026, 12, 14)
SUNDAY = MONDAY + timedelta(days=6)
FULL_DAY = {'dlab': 1.0, 'htd': 8.0}


@tagged('post_install', '-at_install', 'al_hr_pe_attendance')
class TestPayrollPackage3(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.payroll_user = new_test_user(
            cls.env, login='nomina_paquete3',
            groups='base.group_user,hr_payroll.group_hr_payroll_user')

    def _totals(self, days):
        """Totales de una semana con el detalle diario indicado."""
        employee = self.env['hr.employee'].create({'name': 'Trabajador semana'})
        tareaje = self.env['hr.tareaje.manager'].create({
            'name': 'Semana del 14 al 20 de diciembre',
            'date_start': MONDAY, 'date_end': SUNDAY,
        })
        line = self.env['hr.tareaje.manager.line'].create({
            'tareaje_id': tareaje.id, 'employee_id': employee.id})
        self.env['hr.tareaje.manager.line.attendance'].create([
            dict(vals, tareaje_line_id=line.id, employee_id=employee.id,
                 fecha=MONDAY + timedelta(days=index), state='ok')
            for index, vals in enumerate(days)])
        tareaje.action_close()
        return self.env['hr.tareaje.manager'].with_user(
            self.payroll_user)._get_payslip_totals(employee, MONDAY, SUNDAY)

    def _assigned(self, totals):
        return self.env['hr.payslip']._l10n_pe_tareaje_assignments(totals)

    def test_partial_day_keeps_four_decimals(self):
        """Caso A: 5 días y 5.5 h del sábado son 5.6875 días."""
        totals = self._totals(
            [FULL_DAY] * 5 + [{'dlab': 0.6875, 'htd': 5.5}, {'dom': 1.0}])
        self.assertEqual(totals['dlab'], 5.6875)
        self.assertEqual(self._assigned(totals)['dlab'], (5.6875, 45.5))
        self.assertEqual(totals['dom'], 1.0)

    def test_mixed_shift_adds_up_to_six_days(self):
        """Caso B: 5.625 diurnos y 0.375 nocturnos son 6 días, no 6.01."""
        totals = self._totals([FULL_DAY] * 5 + [
            {'dlab': 0.625, 'dlabn': 0.375, 'htd': 5.0, 'htn': 3.0}])
        self.assertEqual((totals['dlab'], totals['dlabn']), (5.625, 0.375))
        self.assertEqual(self._assigned(totals)['dlab'], (6.0, 48.0))

    def test_uneven_mixed_shifts_still_add_up_to_six(self):
        """Repartos sin fracción exacta (1/3, 1/7…), los seis días."""
        for part in (0.3333, 0.1429, 0.0909, 0.5714):
            with self.subTest(parte=part):
                totals = self._totals(
                    [{'dlab': part, 'dlabn': round(1 - part, 4)}] * 6)
                self.assertEqual(self._assigned(totals)['dlab'][0], 6.0)

    def test_all_day_concepts_exact_and_hours_with_two_decimals(self):
        day = dict(dict.fromkeys(('dlab', 'dlabn', 'dom', 'fer', 'fal'), 0.1234),
                   **dict.fromkeys(('htd', 'htn', 'tar', 'he25', 'he35', 'he100'), 1.2345))
        totals = self._totals([day])
        for key in ('dlab', 'dlabn', 'dom', 'fer', 'fal'):
            self.assertEqual(totals[key], 0.1234, key)
        for key in ('htd', 'htn', 'tar', 'he25', 'he35', 'he100'):
            self.assertEqual(totals[key], 1.23, key)

    def test_whole_days_do_not_change(self):
        totals = self._totals([FULL_DAY] * 6 + [{'dom': 1.0}])
        self.assertEqual(self._assigned(totals)['dlab'], (6.0, 48.0))
        self.assertEqual(totals['dom'], 1.0)
