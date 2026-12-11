# -*- coding: utf-8 -*-
"""Importes nativos del recibo peruano y días contados por fecha."""
from contextlib import contextmanager
from datetime import date
from unittest.mock import patch

from odoo.tests import tagged

from .test_fase2_engine import TestFase2Engine


@tagged('post_install', '-at_install')
class TestPayslipTotals(TestFase2Engine):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.calendar = cls.env['resource.calendar'].create({
            'name': 'Lunes a sábado', 'company_id': cls.company.id,
            'attendance_ids': [(5, 0, 0)] + [(0, 0, {
                'dayofweek': str(day), 'hour_from': hour_from,
                'hour_to': hour_to, 'day_period': period})
                for day in range(6)
                for hour_from, hour_to, period in (
                    [(8, 13, 'morning'), (14, 17, 'afternoon')] if day < 5
                    else [(8, 13, 'morning')])],
        })

    def _totals(self, slip):
        return {line.code: line.total for line in slip.line_ids}

    def _days(self, slip):
        return {line.code: line.number_of_days for line in slip.worked_days_line_ids}

    def test_native_amounts(self):
        slip = self._compute_slip()
        totals = self._totals(slip)
        self.assertGreater(slip.net_wage, 0)
        self.assertAlmostEqual(slip.basic_wage, totals['BAS'], 2)
        self.assertAlmostEqual(slip.gross_wage, totals['TINGR'], 2)
        self.assertAlmostEqual(slip.net_wage, totals['NETO'], 2)
        # Odoo 20: el coste del empleador suma las reglas marcadas para el
        # tablero de costes (los aportes del empleador), como en test_a2.
        employer = slip.line_ids.filtered(
            lambda line: line.salary_rule_id.appears_on_employee_cost_dashboard)
        self.assertAlmostEqual(slip.employer_cost, sum(employer.mapped('total')), 2)

    def test_native_amounts_follow_the_recompute(self):
        slip = self._compute_slip()
        before = slip.net_wage
        self.employee.version_id.wage = 4000.0
        slip.compute_sheet()
        self.assertGreater(slip.net_wage, before)
        self.assertAlmostEqual(slip.net_wage, self._totals(slip)['NETO'], 2)

    def test_short_saturday_is_a_whole_day(self):
        self.employee.version_id.resource_calendar_id = self.calendar
        slip = self._compute_slip()
        days = self._days(slip)
        # Marzo de 2026: 22 días de lunes a viernes y 4 sábados.
        self.assertEqual(days['DLAB'], 26)
        self.assertEqual(days['DOM'], 5)
        dlab = slip.worked_days_line_ids.filtered(lambda line: line.code == 'DLAB')
        self.assertEqual(dlab.number_of_hours, 22 * 8 + 4 * 5)
        self.assertAlmostEqual(self._totals(slip)['BAS'], 3000.0, 2)

    @contextmanager
    def _work_entries(self, change):
        """Odoo 20 no guarda entradas de trabajo: la boleta las calcula con
        ``hr.version.generate_work_entries``. ``change`` recibe esos valores
        y devuelve los que verá la boleta."""
        Version = type(self.env['hr.version'])
        original = Version.generate_work_entries

        def generate(versions, date_start, date_stop):
            return change(original(versions, date_start, date_stop))

        with patch.object(Version, 'generate_work_entries', generate):
            yield

    def test_half_day_is_split(self):
        self.employee.version_id.resource_calendar_id = self.calendar
        fal = self.env.ref('al_hr_pe.wd_FAL')
        day = date(2026, 3, 10)

        def half_day(values):
            entries = [vals for vals in values if vals['date'] == day]
            self.assertEqual(sum(vals['duration'] for vals in entries), 8)
            rest = [vals for vals in values if vals['date'] != day]
            return rest + [dict(entries[0], duration=4),
                           dict(entries[0], duration=4, work_entry_type_id=fal)]

        with self._work_entries(half_day):
            days = self._days(self._compute_slip())
        self.assertEqual(days['FAL'], 0.5)
        self.assertEqual(days['DLAB'], 25.5)
        self.assertEqual(days['DOM'], 5)

    # Odoo 20: el tipo «fuera de contrato» tiene el código 000.00 (antes OUT).
    def test_cessation_counts_calendar_days(self):
        version = self.employee.version_id
        version.resource_calendar_id = self.calendar
        version.contract_date_end = date(2026, 3, 20)
        slip = self._compute_slip()
        days = self._days(slip)
        # Del 1 al 20 de marzo: 15 días de lunes a viernes, 2 sábados y 3 domingos.
        self.assertEqual((days['DLAB'], days['DOM'], days['000.00']), (17, 3, 11))
        self.assertAlmostEqual(self._totals(slip)['BAS'], 2000.0, 2)

    def test_hiring_counts_calendar_days(self):
        version = self.employee.version_id
        version.resource_calendar_id = self.calendar
        version.contract_date_start = date(2026, 3, 17)
        version.date_version = date(2026, 3, 17)
        slip = self._compute_slip()
        days = self._days(slip)
        # Del 17 al 31: 11 días de lunes a viernes, 2 sábados y 2 domingos.
        self.assertEqual((days['DLAB'], days['DOM'], days['000.00']), (13, 2, 16))
        self.assertAlmostEqual(self._totals(slip)['BAS'], 1500.0, 2)

    def test_cessation_at_month_end(self):
        version = self.employee.version_id
        version.resource_calendar_id = self.calendar
        version.contract_date_end = date(2026, 3, 28)
        slip = self._compute_slip()
        self.assertEqual(self._days(slip)['000.00'], 3)
        self.assertAlmostEqual(self._totals(slip)['BAS'], 2800.0, 2)


# La clase base se importa solo para heredar: sus pruebas ya corren aparte.
for _name in [name for name in dir(TestFase2Engine) if name.startswith('test_')]:
    if _name not in TestPayslipTotals.__dict__:
        setattr(TestPayslipTotals, _name, None)
del TestFase2Engine
