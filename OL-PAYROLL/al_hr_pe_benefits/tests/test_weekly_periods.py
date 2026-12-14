# -*- coding: utf-8 -*-
"""Gratificación y CTS cuando el mes también tiene periodos semanales."""
from datetime import date

from odoo.tests import tagged

from .test_fase3_benefits import BenefitsCaseBase


@tagged('post_install', '-at_install')
class TestWeeklyPeriods(BenefitsCaseBase):

    def setUp(self):
        super().setUp()
        self.weeks = self.env['hr.period']
        for run in (self.batch, self.batch_jun):
            run.periodo_id.period_type = 'monthly'
            self.weeks |= self.env['hr.period.generator'].create({
                'year': 2026, 'company_id': self.company.id,
            })._create_weekly_periods(run.periodo_id)
        self.assertTrue(self.weeks)

    def test_gratification_finds_the_monthly_workers(self):
        """Antes tomaba la última semana de junio y salía vacía."""
        grati = self.env['hr.gratification'].create({
            'company_id': self.company.id, 'year': 2026, 'type': '07',
            'payslip_run_id': self.batch_jun.id,
            'deposit_date': date(2026, 7, 15)})
        grati.action_process()
        self.assertIn(self.employee, grati.line_ids.employee_id)

    def test_cts_finds_the_monthly_workers(self):
        cts = self.env['hr.cts'].create({
            'company_id': self.company.id, 'year': 2026, 'type': '05',
            'payslip_run_id': self.batch.id,
            'deposit_date': date(2026, 5, 15)})
        cts.action_process()
        self.assertIn(self.employee, cts.line_ids.employee_id)

    def test_form_proposes_the_monthly_run(self):
        """Con un lote semanal en el mismo mes, se propone el mensual."""
        july = self.env['hr.period'].search([
            ('company_id', '=', self.company.id),
            ('date_start', '=', date(2026, 7, 1)),
            ('date_end', '=', date(2026, 7, 31))], limit=1) \
            or self.env['hr.period'].create({
                'code': '202607', 'name': 'Julio',
                'date_start': date(2026, 7, 1), 'date_end': date(2026, 7, 31),
                'company_id': self.company.id})
        weeks = self.env['hr.period.generator'].create({
            'year': 2026, 'company_id': self.company.id,
        })._create_weekly_periods(july)
        Run = self.env['hr.payslip.run']
        monthly = Run.create({
            'name': 'Julio', 'company_id': self.company.id,
            'date_start': july.date_start, 'date_end': july.date_end,
            'periodo_id': july.id})
        week = weeks.sorted('date_start')[-1]
        Run.create({
            'name': 'Julio S', 'company_id': self.company.id,
            'date_start': week.date_start, 'date_end': week.date_end,
            'periodo_id': week.id})
        grati = self.env['hr.gratification'].new({
            'company_id': self.company.id, 'year': 2026, 'type': '07'})
        grati._get_period()
        self.assertEqual(grati.payslip_run_id._origin, monthly)
