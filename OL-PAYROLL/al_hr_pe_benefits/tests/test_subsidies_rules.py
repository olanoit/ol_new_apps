# -*- coding: utf-8 -*-
"""Subsidios: 20 días del empleador, inicio real, importación y EsSalud."""
from datetime import date

from odoo.tests import tagged

from .test_fase3_benefits import BenefitsCaseBase


@tagged('post_install', '-at_install')
class TestSubsidiesRules(BenefitsCaseBase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        rule = cls.env['hr.salary.rule'].search([('code', '=', 'BAS')], limit=1)
        lack = cls.env['hr.salary.rule'].search([('code', '=', 'FAL')], limit=1)
        # Odoo 20: los inputs de la boleta son reglas salariales.
        cls.input_illness = cls.env.ref('al_hr_pe.salary_rule_SENF')
        cls.param.write({
            'basic_sr_id': rule.id,
            'vacation_sr_id': cls.env.ref('al_hr_pe.salary_rule_VAC').id,
            'lack_sr_ids': [(6, 0, lack.ids)],
            # Odoo 20 exige «R.S. otros ingresos»: una regla que no sale en
            # las boletas de la prueba (no suma al promedio).
            'otros_sr_ids': [(6, 0, cls.env.ref('al_hr_pe.salary_rule_COMI').ids)],
            'maternidad_input_id': cls.env.ref('al_hr_pe.salary_rule_SMAR').id,
            'enfermedad_input_id': cls.input_illness.id,
        })

    def _period(self, month):
        return self.env['hr.period'].search([
            ('code', '=', '2026%02d' % month),
            ('company_id', '=', self.company.id)], limit=1)

    def _rest(self, code, start, end):
        return self.env['hr.work.suspension'].create({
            'employee_id': self.employee.id,
            'version_id': self.employee.version_id.id,
            'company_id': self.company.id,
            'periodo_id': self._period(start.month).id,
            'suspension_type_id': self.env['hr.suspension.type'].search(
                [('code', '=', code)], limit=1).id,
            'date_from': start, 'date_to': end,
            'days': (end - start).days + 1,
        })

    def _subsidy(self, month, start, end, kind='illness'):
        lot = self.env['hr.subsidies.lot'].search([
            ('periodo_id', '=', self._period(month).id)]) \
            or self.env['hr.subsidies.lot'].create({
                'company_id': self.company.id,
                'periodo_id': self._period(month).id})
        subsidy = self.env['hr.subsidies'].create({
            'subsidies_lot_id': lot.id, 'type': kind,
            'employee_id': self.employee.id,
            'date_start': start, 'date_end': end})
        subsidy.action_load_information()
        return subsidy

    def test_split_20_21_same_month(self):
        """Sin «otros ingresos» configurado; 20 días + 8 subsidiados."""
        self._rest('20', date(2026, 6, 1), date(2026, 6, 20))
        self._rest('21', date(2026, 6, 21), date(2026, 6, 28))
        subsidy = self._subsidy(6, date(2026, 6, 21), date(2026, 6, 28))
        subsidy.action_compute()
        self.assertEqual(subsidy.subsidies_total_ids.days, 8)
        self.assertEqual(subsidy.subsidies_total_ids.days_total, 28)

    def test_two_rests_same_month(self):
        """12 + 14 días: 26 − 20 = 6 subsidiados."""
        self._rest('21', date(2026, 6, 1), date(2026, 6, 12))
        self._rest('21', date(2026, 6, 15), date(2026, 6, 28))
        subsidy = self._subsidy(6, date(2026, 6, 15), date(2026, 6, 28))
        subsidy.action_compute()
        self.assertEqual(subsidy.subsidies_total_ids.days, 6)

    def test_average_before_real_start(self):
        """Maternidad del 20/05 al 30/06: el tramo de junio promedia hasta
        abril, no con el propio mayo."""
        self._rest('22', date(2026, 5, 20), date(2026, 5, 31))
        self._rest('22', date(2026, 6, 1), date(2026, 6, 30))
        subsidy = self._subsidy(
            6, date(2026, 6, 1), date(2026, 6, 30), 'maternity')
        periods = subsidy.subsidies_line_ids.periodo_id
        self.assertNotIn(self._period(5), periods)
        self.assertIn(self._period(4), periods)

    def test_second_import_adds_and_warns(self):
        # Abierta aparte: las del caso base ya están cerradas.
        slip = self.env['hr.payslip'].create({
            'name': 'Boleta julio', 'employee_id': self.employee.id,
            'struct_id': self.structure.id,
            'date_from': date(2026, 7, 1), 'date_to': date(2026, 7, 31)})
        for amount in (100.0, 50.0):
            subsidy = self._subsidy(7, date(2026, 7, 1), date(2026, 7, 28))
            self.env['hr.subsidies.periodo'].create({
                'subsidies_id': subsidy.id,
                'periodo_id': self._period(7).id,
                'days': 2, 'total_sub': amount})
            action = slip.import_subsidies()
        self.assertEqual(action['params']['type'], 'warning')
        self.assertAlmostEqual(sum(slip.input_line_ids.filtered(
            lambda line: line.salary_rule_id == self.input_illness
        ).mapped('amount')), 150.0)

    def test_essalud_minimum_base(self):
        slip = self.env['hr.payslip'].create({
            'name': 'Boleta julio', 'employee_id': self.employee.id,
            'struct_id': self.structure.id,
            'date_from': date(2026, 7, 1), 'date_to': date(2026, 7, 31)})
        slip.compute_sheet()
        self.assertAlmostEqual(slip._l10n_pe_health_min_base(), slip.rmv)
        smar = self.env['hr.work.entry.type'].search(
            [('code', '=', 'SMAR')], limit=1)
        slip.worked_days_line_ids.unlink()
        line = self.env['hr.payslip.worked_days'].create({
            'payslip_id': slip.id, 'version_id': slip.version_id.id,
            'work_entry_type_id': smar.id,
            'number_of_days': 31.0, 'number_of_hours': 0.0})
        slip.compute_sheet()
        self.assertAlmostEqual(sum(slip.line_ids.filtered(
            lambda rule: rule.code == 'ESSALUD').mapped('total')), 0.0)
        line.number_of_days = 15.5
        self.assertAlmostEqual(
            slip._l10n_pe_health_min_base(), slip.rmv / 2, places=2)

    def test_maternity_warns_only_when_days_missing(self):
        slip = self.env['hr.payslip'].create({
            'name': 'Boleta julio', 'employee_id': self.employee.id,
            'struct_id': self.structure.id,
            'date_from': date(2026, 7, 1), 'date_to': date(2026, 7, 31)})
        subsidy = self._subsidy(
            7, date(2026, 7, 1), date(2026, 7, 31), 'maternity')
        line = self.env['hr.subsidies.periodo'].create({
            'subsidies_id': subsidy.id, 'periodo_id': self._period(7).id,
            'days': 31, 'total_sub': 3100.0})
        self.assertEqual(slip.import_subsidies()['params']['type'], 'warning')
        smar = self.env['hr.work.entry.type'].search(
            [('code', '=', 'SMAR')], limit=1)
        self.env['hr.payslip.worked_days'].create({
            'payslip_id': slip.id, 'version_id': slip.version_id.id,
            'work_entry_type_id': smar.id,
            'number_of_days': 31.0, 'number_of_hours': 0.0})
        line.action_set_unpaid()
        self.assertEqual(slip.import_subsidies()['params']['type'], 'success')

    def test_eps_minimum_base(self):
        """Mes completo subsidiado: tampoco hay aporte a la EPS."""
        eps = self.env['hr.social.insurance'].search(
            [('name', '=', 'EPS')], limit=1)
        self.assertTrue(eps)
        self.employee.version_id.social_insurance_id = eps
        slip = self.env['hr.payslip'].create({
            'name': 'Boleta julio', 'employee_id': self.employee.id,
            'struct_id': self.structure.id,
            'date_from': date(2026, 7, 1), 'date_to': date(2026, 7, 31)})
        smar = self.env['hr.work.entry.type'].search(
            [('code', '=', 'SMAR')], limit=1)
        slip.worked_days_line_ids.unlink()
        line = self.env['hr.payslip.worked_days'].create({
            'payslip_id': slip.id, 'version_id': slip.version_id.id,
            'work_entry_type_id': smar.id,
            'number_of_days': 31.0, 'number_of_hours': 0.0})
        slip.compute_sheet()
        rules = slip.line_ids.filtered(
            lambda rule: rule.code in ('ESSALUD', 'EPS225'))
        self.assertAlmostEqual(sum(rules.mapped('total')), 0.0)
        line.number_of_days = 15.5
        self.assertAlmostEqual(
            slip._l10n_pe_health_min_base(), slip.rmv / 2, places=2)
        # Odoo 20: sin remuneración en el mes (aquí solo hay días de
        # subsidio) no hay aporte; la base mínima proporcional se aplica
        # cuando hay remuneración afecta.
        slip.compute_sheet()
        self.assertAlmostEqual(sum(slip.line_ids.filtered(
            lambda rule: rule.code in ('ESSALUD', 'EPS225')).mapped('total')), 0.0)
