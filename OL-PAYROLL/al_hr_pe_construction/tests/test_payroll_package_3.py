# -*- coding: utf-8 -*-
"""Paquete 3 de nómina (RD-01): recibo completo con los días del tareaje.

Los importes son los de la tabla de aceptación del requerimiento, con la
configuración de la empresa: movilidad con «Día parcial cuenta como día
completo» y base de aportes sin AESC, con BNOC y VAC10.
"""
from datetime import date, timedelta

from odoo.modules.migration import load_script
from odoo.tests import Form, tagged
from odoo.tests.common import TransactionCase, new_test_user

MONDAY = date(2026, 12, 14)
SUNDAY = MONDAY + timedelta(days=6)
FULL_DAY = {'dlab': 1.0, 'htd': 8.0}
CASE_A = {'dlab': 0.6875, 'htd': 5.5}
CASE_B = {'dlab': 0.625, 'dlabn': 0.375, 'htd': 5.0, 'htn': 3.0}


@tagged('post_install', '-at_install')
class TestPayrollPackage3(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.company = cls.env['res.company'].create(
            {'name': 'Obras Paquete 3 S.A.C.', 'vat': '20512528458',
             'country_id': cls.env.ref('base.pe').id})
        cls.env.user.company_ids = [(4, cls.company.id)]
        cls.env = cls.env(context=dict(
            cls.env.context, allowed_company_ids=cls.company.ids))
        cls.structure = cls.env.ref('al_hr_pe_construction.construction_structure')
        if not cls.env['hr.main.parameter'].search(
                [('company_id', '=', cls.company.id)], limit=1):
            cls.env['hr.main.parameter'].create({'company_id': cls.company.id})
        # La bonificación nocturna es una regla propia de la base de la
        # empresa; se reproduce con su misma fórmula.
        bnoc = cls.structure.rule_ids.filtered(lambda r: r.code == 'BNOC') \
            or cls.env['hr.salary.rule'].create({
                'name': 'Bonificación por trabajo nocturno',
                'code': 'BNOC',
                'sequence': 64,
                'struct_id': cls.structure.id,
                'category_id': cls.env.ref('al_hr_pe.ING').id,
                'amount_select': 'code',
                'amount_python_compute':
                    "result = worked_days['HTN'].number_of_hours"
                    " * payslip.l10n_pe_daily_wage / 8 * 0.25",
            })
        rule = 'al_hr_pe_construction.rule_%s'
        cls.company.l10n_pe_construction_mobility_days = 'round_up'
        cls.company.l10n_pe_construction_trem_rule_ids = (
            cls.company.l10n_pe_construction_trem_rule_ids
            - cls.env.ref(rule % 'AESC') | cls.env.ref(rule % 'VAC10') | bnoc)
        cls.payroll_user = new_test_user(
            cls.env, login='nomina_paquete3_obra', company_id=cls.company.id,
            groups='base.group_user,hr_payroll.group_hr_payroll_user')

    def _payslip(self, category, membership, saturday, user=None):
        """Recibo de la semana generado desde un tareaje aplicado."""
        employee = self.env['hr.employee'].create({
            'name': 'Obrero %s' % category, 'company_id': self.company.id})
        employee.version_id.write({
            'contract_date_start': date(2026, 11, 1),
            'l10n_pe_labor_regime': 'construccion',
            'l10n_pe_construction_category_id': self.env.ref(
                'al_hr_pe_construction.category_%s' % category).id,
            'membership_id': self.env.ref('al_hr_pe.membership_%s' % membership).id,
            'l10n_pe_commission_type': 'mixed',
        })
        env = self.env(user=user) if user else self.env
        tareaje = env['hr.tareaje.manager'].create({
            'name': 'Semana del 14 al 20 de diciembre',
            'company_id': self.company.id,
            'date_start': MONDAY, 'date_end': SUNDAY,
        })
        line = env['hr.tareaje.manager.line'].create({
            'tareaje_id': tareaje.id, 'employee_id': employee.id})
        env['hr.tareaje.manager.line.attendance'].create([
            dict(vals, tareaje_line_id=line.id, employee_id=employee.id,
                 fecha=MONDAY + timedelta(days=index), state='ok')
            for index, vals in enumerate([FULL_DAY] * 5 + [saturday, {'dom': 1.0}])])
        tareaje.action_close()
        payslip = env['hr.payslip'].create({
            'name': 'Semana del 14 al 20 de diciembre',
            'employee_id': employee.id,
            'company_id': self.company.id,
            'struct_id': self.structure.id,
            'date_from': MONDAY, 'date_to': SUNDAY,
        })
        payslip.compute_sheet()
        return payslip

    def _assert_payslip(self, payslip, days, hours, **amounts):
        worked = payslip.worked_days_line_ids.filtered(lambda wd: wd.code == 'DLAB')
        # Lo guardado en la base, no lo que quedó en la caché.
        self.env.flush_all()
        self.env.invalidate_all()
        self.assertEqual((worked.number_of_days, worked.number_of_hours), (days, hours))
        lines = {line.code: round(line.total, 2) for line in payslip.line_ids}
        self.assertEqual({code: lines.get(code) for code in amounts}, amounts)

    EXPECTED_A = dict(days=5.6875, hours=45.5, JOR=396.70, MOV=51.60,
                      TINGR=867.14, TDES=90.06, NETO=777.08)
    EXPECTED_B = dict(days=6.0, hours=48.0, JOR=376.80, MOV=51.60,
                      TINGR=832.11, TDES=76.58, NETO=755.53)
    # Seis días diurnos: el recibo que ya se obtenía antes del cambio.
    EXPECTED_WHOLE = dict(days=6.0, hours=48.0, JOR=376.80, MOV=51.60,
                          TINGR=826.22, TDES=75.91, NETO=750.31)

    def test_partial_day_payslip(self):
        payslip = self._payslip('oficial', 'ONP', CASE_A)
        self._assert_payslip(payslip, **self.EXPECTED_A)

    def test_mixed_shift_payslip(self):
        payslip = self._payslip('peon', 'AFP_PROFUTURO', CASE_B)
        self._assert_payslip(payslip, **self.EXPECTED_B)

    def test_whole_days_payslip_does_not_change(self):
        payslip = self._payslip('peon', 'AFP_PROFUTURO', FULL_DAY)
        self._assert_payslip(payslip, **self.EXPECTED_WHOLE)

    def test_exact_mobility_uses_the_exact_days(self):
        self.company.l10n_pe_construction_mobility_days = 'exact'
        payslip = self._payslip('oficial', 'ONP', CASE_A)
        self.assertEqual(payslip._l10n_pe_construction_mobility_days(), 5.6875)
        # 5.6875 × 8.60 = 48.9125
        self._assert_payslip(payslip, 5.6875, 45.5, MOV=48.91)

    def test_payroll_user_generates_and_recomputes(self):
        """Sin permisos de administrador, y con «Recalcular la hoja entera»."""
        self.assertFalse(self.payroll_user.has_group('base.group_system'))
        for category, membership, saturday, expected in (
                ('oficial', 'ONP', CASE_A, self.EXPECTED_A),
                ('peon', 'AFP_PROFUTURO', CASE_B, self.EXPECTED_B)):
            with self.subTest(categoria=category):
                payslip = self._payslip(
                    category, membership, saturday, user=self.payroll_user)
                self._assert_payslip(payslip, **expected)
                payslip.action_refresh_from_work_entries()
                self._assert_payslip(payslip, **expected)

    def test_voucher_shows_the_attended_days(self):
        """La boleta semanal muestra los días del tareaje, no 30."""
        for category, saturday, printed in (
                ('oficial', CASE_A, '5.6875'), ('peon', CASE_B, '6')):
            with self.subTest(categoria=category):
                payslip = self._payslip(category, 'ONP', saturday)
                self.assertEqual(payslip.version_id.wage_type, 'monthly')
                self.assertEqual(
                    payslip._get_voucher_report_data()['dias_laborados'], float(printed))
                html = self.env['ir.actions.report']._render_qweb_html(
                    self.structure.report_id.report_name, payslip.ids)[0].decode()
                self.assertIn('<span>%s</span>' % printed, html)

    def test_general_regime_voucher_keeps_thirty_days(self):
        employee = self.env['hr.employee'].create({
            'name': 'Empleado de oficina', 'company_id': self.company.id})
        employee.version_id.write({
            'contract_date_start': date(2026, 1, 1), 'wage': 3000.0})
        payslip = self.env['hr.payslip'].create({
            'name': 'Diciembre', 'employee_id': employee.id,
            'company_id': self.company.id,
            'struct_id': self.env.ref('al_hr_pe.base_structure').id,
            'date_from': date(2026, 12, 1), 'date_to': date(2026, 12, 31)})
        self.assertFalse(payslip.l10n_pe_is_construction)
        self.assertEqual(payslip._get_voucher_report_data()['dias_laborados'], 30.0)

    # ------------------------------------------------------------------
    # Periodo al crear el recibo a mano y código de la bonificación nocturna
    # ------------------------------------------------------------------
    def _december(self):
        self.env['hr.period.generator'].create({
            'year': 2026, 'company_id': self.company.id,
            'generate_weekly': True}).action_generate()
        periods = self.env['hr.period'].search([
            ('company_id', '=', self.company.id),
            ('date_start', '<=', SUNDAY), ('date_end', '>=', MONDAY)])
        month = periods.filtered(lambda p: p.period_type == 'monthly')
        week = periods.filtered(lambda p: p.date_start == MONDAY and p.date_end == SUNDAY)
        self.assertEqual((len(month), len(week)), (1, 1))
        return month, week

    def test_period_follows_the_dates_in_the_form(self):
        month, week = self._december()
        employee = self.env['hr.employee'].create({
            'name': 'Obrero formulario', 'company_id': self.company.id})
        employee.version_id.contract_date_start = date(2026, 11, 1)
        # El formulario exige el diario de sueldos de la compañía.
        self.structure.with_company(self.company).journal_id = \
            self.env['account.journal'].create({
                'name': 'Planillas', 'code': 'PLA3', 'type': 'general',
                'company_id': self.company.id})
        form = Form(self.env['hr.payslip'].with_user(self.payroll_user))
        form.employee_id = employee
        form.struct_id = self.structure
        form.date_from = date(2026, 12, 1)
        form.date_to = date(2026, 12, 31)
        self.assertEqual(form.periodo_id, month)
        form.date_from = MONDAY
        form.date_to = SUNDAY
        self.assertEqual(form.periodo_id, week)
        payslip = form.save()
        self.assertEqual(payslip.periodo_id, week)
        # Lo elegido a mano se conserva mientras no cambien las fechas.
        payslip.periodo_id = month
        payslip.compute_sheet()
        self.assertEqual(payslip.periodo_id, month)

    def test_period_stays_when_closed_or_without_match(self):
        month, week = self._december()
        payslip = self._payslip('peon', 'ONP', FULL_DAY)
        self.assertEqual(payslip.periodo_id, week)
        payslip.write({'date_from': date(2030, 1, 7), 'date_to': date(2030, 1, 13)})
        self.assertEqual(payslip.periodo_id, week, 'sin periodo que contenga las fechas')
        payslip.write({'date_from': MONDAY, 'date_to': SUNDAY, 'periodo_id': month.id})
        self.assertEqual(payslip.periodo_id, month, 'el elegido junto con las fechas manda')
        payslip.state = 'validated'
        payslip._compute_periodo_id()
        self.assertEqual(payslip.periodo_id, month)

    def test_night_bonus_gets_its_sunat_code(self):
        rule = self.structure.rule_ids.filtered(lambda r: r.code == 'BNOC')
        script = load_script(
            'al_hr_pe_construction/migrations/19.0.20261229.2/post-migrate.py', 'bnoc')
        rule.sunat_code = '0306'
        script.migrate(self.env.cr, '19.0.20261229.1')
        self.env.invalidate_all()
        self.assertEqual(rule.sunat_code, '0306', 'no pisa un código ya puesto')
        rule.sunat_code = False
        self.env.flush_all()
        script.migrate(self.env.cr, '19.0.20261229.1')
        self.env.invalidate_all()
        self.assertEqual(rule.sunat_code, '0309')
        payslip = self._payslip('peon', 'ONP', CASE_B)
        self.assertIn(('0309', 5.89), [
            (item['codigo'], item['importe'])
            for item in payslip._get_voucher_report_data()['ingresos']])
