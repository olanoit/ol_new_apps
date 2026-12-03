# -*- coding: utf-8 -*-
"""Importes nativos del recibo peruano y días contados por fecha."""
import importlib.util
from datetime import date

from odoo.tests import tagged
from odoo.tools import file_path

from .test_fase2_engine import TestFase2Engine


@tagged('post_install', '-at_install')
class TestPayslipTotals(TestFase2Engine):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.calendar = cls.env['resource.calendar'].create({
            'name': 'Lunes a sábado', 'company_id': cls.company.id, 'tz': 'America/Lima',
            'attendance_ids': [(5, 0, 0)] + [(0, 0, {
                'name': 'Turno', 'dayofweek': str(day), 'hour_from': hour_from,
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
        self.assertAlmostEqual(slip.employer_cost, totals['TINGR'] + totals['ESSALUD'], 2)

    def test_native_amounts_follow_the_recompute(self):
        slip = self._compute_slip()
        before = slip.net_wage
        self.employee.version_id.wage = 4000.0
        slip.compute_sheet()
        self.assertGreater(slip.net_wage, before)
        self.assertAlmostEqual(slip.net_wage, self._totals(slip)['NETO'], 2)

    def test_migration_fills_validated_slips(self):
        slip = self._compute_slip()
        slip.action_payslip_done()
        net = slip.net_wage
        self.env.flush_all()
        self.env.cr.execute(
            'UPDATE hr_payslip SET net_wage = 0, gross_wage = 0 WHERE id = %s', [slip.id])
        self.env.invalidate_all()
        path = file_path('al_hr_pe/migrations/19.0.20261203.40/post-migrate.py')
        spec = importlib.util.spec_from_file_location('post_migrate_40', path)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        module.migrate(self.env.cr, '19.0.20261203.39')
        self.env.invalidate_all()
        self.assertAlmostEqual(slip.net_wage, net, 2)
        self.assertEqual(slip.state, 'validated')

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

    def test_half_day_is_split(self):
        self.employee.version_id.resource_calendar_id = self.calendar
        self.employee.generate_work_entries(date(2026, 3, 1), date(2026, 3, 31))
        entry = self.env['hr.work.entry'].search([
            ('employee_id', '=', self.employee.id), ('date', '=', date(2026, 3, 10))])
        self.assertEqual(sum(entry.mapped('duration')), 8)
        entry[:1].duration = 4
        entry[1:].unlink()
        entry[:1].copy({'duration': 4, 'work_entry_type_id': self.env.ref('al_hr_pe.wd_FAL').id})
        days = self._days(self._compute_slip())
        self.assertEqual(days['FAL'], 0.5)
        self.assertEqual(days['DLAB'], 25.5)
        self.assertEqual(days['DOM'], 5)

    def _leave(self, date_from, date_to):
        """Vacaciones: entradas DVAC en los días laborables y su suspensión."""
        self.employee.version_id.resource_calendar_id = self.calendar
        self.employee.generate_work_entries(date(2026, 3, 1), date(2026, 3, 31))
        self.env['hr.work.entry'].search([
            ('employee_id', '=', self.employee.id),
            ('date', '>=', date_from), ('date', '<=', date_to),
        ]).work_entry_type_id = self.env.ref('al_hr_pe.wd_DVAC')
        period = self.env['hr.period'].search([
            ('company_id', '=', self.company.id), ('date_start', '=', date(2026, 3, 1)),
        ], limit=1) or self.env['hr.period'].create({
            'code': '202603', 'name': 'Marzo 2026', 'company_id': self.company.id,
            'date_start': date(2026, 3, 1), 'date_end': date(2026, 3, 31)})
        self.env['hr.work.suspension'].create({
            'employee_id': self.employee.id, 'version_id': self.employee.version_id.id,
            'periodo_id': period.id, 'company_id': self.company.id,
            'suspension_type_id': self.env.ref('al_hr_pe.suspension_23').id,
            'date_from': date_from, 'date_to': date_to,
            'days': (date_to - date_from).days + 1})

    def test_cessation_counts_calendar_days(self):
        version = self.employee.version_id
        version.resource_calendar_id = self.calendar
        version.contract_date_end = date(2026, 3, 20)
        slip = self._compute_slip()
        days = self._days(slip)
        # Del 1 al 20 de marzo: 15 días de lunes a viernes, 2 sábados y 3 domingos.
        self.assertEqual((days['DLAB'], days['DOM'], days['OUT']), (17, 3, 11))
        self.assertAlmostEqual(self._totals(slip)['BAS'], 2000.0, 2)

    def test_hiring_counts_calendar_days(self):
        version = self.employee.version_id
        version.resource_calendar_id = self.calendar
        version.contract_date_start = date(2026, 3, 17)
        version.date_version = date(2026, 3, 17)
        slip = self._compute_slip()
        days = self._days(slip)
        # Del 17 al 31: 11 días de lunes a viernes, 2 sábados y 2 domingos.
        self.assertEqual((days['DLAB'], days['DOM'], days['OUT']), (13, 2, 16))
        self.assertAlmostEqual(self._totals(slip)['BAS'], 1500.0, 2)

    def test_cessation_at_month_end(self):
        version = self.employee.version_id
        version.resource_calendar_id = self.calendar
        version.contract_date_end = date(2026, 3, 28)
        slip = self._compute_slip()
        self.assertEqual(self._days(slip)['OUT'], 3)
        self.assertAlmostEqual(self._totals(slip)['BAS'], 2800.0, 2)

    def test_rest_day_inside_vacation_is_vacation(self):
        self._leave(date(2026, 3, 9), date(2026, 3, 15))
        slip = self._compute_slip()
        days = self._days(slip)
        self.assertEqual((days['DLAB'], days['DVAC'], days['DOM']), (20, 7, 4))
        self.assertAlmostEqual(self._totals(slip)['BAS'], 2300.0, 2)

    def test_rest_day_outside_vacation_stays(self):
        self._leave(date(2026, 3, 9), date(2026, 3, 14))
        days = self._days(self._compute_slip())
        self.assertEqual((days['DLAB'], days['DVAC'], days['DOM']), (20, 6, 5))


# La clase base se importa solo para heredar: sus pruebas ya corren aparte.
for _name in [name for name in dir(TestFase2Engine) if name.startswith('test_')]:
    if _name not in TestPayslipTotals.__dict__:
        setattr(TestPayslipTotals, _name, None)
del TestFase2Engine
