# -*- coding: utf-8 -*-
"""Liquidación de CTS para el trabajador (D.S. 001-97-TR, art. 29)."""
from datetime import date

from odoo.exceptions import UserError
from odoo.tests import TransactionCase, tagged


@tagged('post_install', '-at_install')
class TestCtsStatement(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.company = cls.env['res.company'].create({
            'name': 'PE Liquidación CTS SAC',
            'country_id': cls.env.ref('base.pe').id,
        })
        cls.env.user.company_ids |= cls.company
        cls.env = cls.env(context=dict(
            cls.env.context, allowed_company_ids=cls.company.ids))
        cls.param = cls.env['hr.main.parameter'].get_main_parameter(
            cls.company)
        cls.param.reprentante_legal_id = cls.env['res.partner'].create(
            {'name': 'Representante Prueba'})
        cls.employee = cls.env['hr.employee'].create({
            'name': 'Trabajador CTS', 'company_id': cls.company.id})
        cls.employee.version_id.l10n_pe_labor_regime = 'general'
        cls.lote = cls.env['hr.payslip.run'].create({
            'name': 'Noviembre', 'company_id': cls.company.id,
            'date_start': date(2026, 11, 1), 'date_end': date(2026, 11, 30)})
        cls.cts = cls.env['hr.cts'].create({
            'year': 2026, 'type': '11', 'company_id': cls.company.id,
            'payslip_run_id': cls.lote.id,
            'deposit_date': date(2026, 11, 15),
            'line_ids': [(0, 0, {
                'employee_id': cls.employee.id,
                'version_id': cls.employee.version_id.id,
                'admission_date': date(2025, 1, 1),
                'months': 6, 'wage': 6000.0,
                'sixth_of_gratification': 1000.0,
            })]})
        cls.line = cls.cts.line_ids
        cls.line.action_compute()

    def _payment(self, **vals):
        journal = self.env['account.journal'].create({
            'name': 'Banco CTS', 'type': 'bank', 'code': 'BLCT',
            'company_id': self.company.id})
        return self.env['hr.automate.multipayment'].create({
            'company_id': self.company.id, 'journal_id': journal.id,
            'cts_id': self.cts.id, 'payment_date': date(2026, 11, 13),
            'line_ids': [(0, 0, {
                'employee_id': self.employee.id, 'amount': 3500.0})],
            **vals})

    def test_imprime_solo_exportada(self):
        with self.assertRaisesRegex(UserError, 'Exporte la CTS'):
            self.cts.action_print_cts_statements()
        self.cts.state = 'exported'
        action = self.cts.action_print_cts_statements()
        self.assertEqual(action['report_name'],
                         'al_hr_pe_reports.report_cts_statement')

    def test_exige_representante(self):
        self.cts.state = 'exported'
        self.param.reprentante_legal_id = False
        with self.assertRaisesRegex(UserError, 'representante legal'):
            self.cts.action_print_cts_statements()

    def test_menos_de_un_mes_no_se_imprime(self):
        self.cts.state = 'exported'
        self.line.less_than_one_month = True
        with self.assertRaisesRegex(UserError, 'No hay trabajadores'):
            self.cts.action_print_cts_statements()

    def test_valores(self):
        vals = self.line._get_cts_statement_values()
        self.assertEqual([row[1] for row in vals['remuneration']],
                         [6000.0, 1000.0])
        self.assertEqual([row[1] for row in vals['calculation']], [3500.0])
        self.assertIn('÷ 12 × 6', vals['calculation'][0][0])
        self.assertIn('01 de Mayo', vals['period_start'])
        self.assertIn('31 de Octubre', vals['period_end'])
        # Quien ingresó dentro del semestre lo computa desde su ingreso.
        self.line.admission_date = date(2026, 7, 10)
        self.assertIn('10 de Julio',
                      self.line._get_cts_statement_values()['period_start'])

    def test_suma_del_calculo(self):
        """Las filas impresas suman el total, con faltas y ajustes."""
        self.line.write({'days': 10, 'lacks': 2.5, 'cts_interest': 12.0,
                         'other_discounts': 50.0})
        self.line.action_compute()
        rows = self.line._get_cts_statement_values()['calculation']
        self.assertEqual(len(rows), 5)
        self.assertAlmostEqual(
            sum(row[1] for row in rows), self.line.total_cts, places=1)

    def test_numero_de_operacion(self):
        """El pago en borrador no acredita el depósito; con el número del
        banco (o finalizado) aporta la fecha y la operación."""
        payment = self._payment()
        vals = self.line._get_cts_statement_values()
        self.assertEqual(vals['operation_number'], '')
        self.assertIn('15 de Noviembre', vals['deposit_date'])
        payment.operation_number = 'OP-778899'
        vals = self.line._get_cts_statement_values()
        self.assertEqual(vals['operation_number'], 'OP-778899')
        self.assertIn('13 de Noviembre', vals['deposit_date'])
        # Fuera del TXT: no lo abonó ese pago.
        payment.line_ids.is_txt = False
        self.assertFalse(self.line._l10n_pe_deposit_payment())

    def test_html(self):
        self.cts.state = 'exported'
        self._payment(operation_number='OP-1')
        html = self.env['ir.actions.report']._render_qweb_html(
            'al_hr_pe_reports.report_cts_statement', self.line.ids)[0]
        html = html.decode()
        for text in ('Trabajador CTS', 'Representante Prueba', '7,000.00',
                     '3,500.00', 'OP-1', 'Recibí la liquidación'):
            self.assertIn(text, html)
