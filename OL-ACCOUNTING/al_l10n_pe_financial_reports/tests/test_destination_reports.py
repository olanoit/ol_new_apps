# -*- coding: utf-8 -*-
"""Balance y Estado de resultados peruanos con asientos de destino (9x / 79).

Escenario (soles):

* 2025: aporte de capital 10.000; ingresos 3.000; gastos 1.200 con su
  destino 94 / 791 por 1.200.
* 2026: ingresos 1.500; gastos 500 con su destino 94 / 791 por 500.

El destino es analítico: no cambia el resultado (2025: 1.800; 2026: 1.000)
ni el balance (activo 13.800 = patrimonio 13.800).
"""
from odoo import Command
from odoo.tests import tagged
from odoo.addons.account.tests.common import AccountTestInvoicingCommon


@tagged('post_install', '-at_install')
class TestDestinationReports(AccountTestInvoicingCommon):

    @classmethod
    @AccountTestInvoicingCommon.setup_country('pe')
    def setUpClass(cls):
        super().setUpClass()
        cls.company = cls.company_data['company']
        cls.journal = cls.company_data['default_journal_misc']
        cls.pnl = cls.env.ref('l10n_pe_reports.account_financial_report_pnl')
        cls.bs = cls.env.ref('l10n_pe_reports.account_financial_report_bs')
        cls.bank = cls._account('104', 'asset_cash')
        cls.capital = cls._account('50', 'equity')
        cls.income = cls._account('70', 'income')
        cls.expense = cls._account('63', 'expense')
        cls.destination = cls._account('94', 'expense')
        cls.load = cls._account('791', 'income')

    @classmethod
    def _account(cls, prefix, account_type):
        Account = cls.env['account.account'].with_company(cls.company)
        account = Account.search([
            ('company_ids', 'in', cls.company.id),
            ('code', '=like', prefix + '%'),
            ('account_type', '=', account_type),
        ], limit=1)
        return account or Account.create({
            'code': prefix + '9999', 'name': 'Test %s' % prefix,
            'account_type': account_type,
            'company_ids': [Command.set(cls.company.ids)]})

    def _entry(self, date, lines):
        """``lines``: [(cuenta, importe)], positivo al debe."""
        move = self.env['account.move'].with_company(self.company).create({
            'move_type': 'entry',
            'date': date,
            'journal_id': self.journal.id,
            'line_ids': [Command.create({
                'name': 'Test', 'account_id': account.id,
                'debit': max(amount, 0.0), 'credit': max(-amount, 0.0),
            }) for account, amount in lines],
        })
        move.action_post()

    def _scenario(self):
        e = self._entry
        e('2025-01-15', [(self.bank, 10000), (self.capital, -10000)])
        e('2025-06-30', [(self.bank, 3000), (self.income, -3000)])
        e('2025-07-31', [(self.expense, 1200), (self.bank, -1200)])
        e('2025-07-31', [(self.destination, 1200), (self.load, -1200)])
        e('2026-05-31', [(self.bank, 1500), (self.income, -1500)])
        e('2026-06-30', [(self.expense, 500), (self.bank, -500)])
        e('2026-06-30', [(self.destination, 500), (self.load, -500)])

    def _values(self, report, date_from, date_to):
        """``{código de línea: saldo}``."""
        report = report.with_company(self.company)
        options = report.get_options({
            'selected_variant_id': report.id,
            'date': {'date_from': date_from, 'date_to': date_to,
                     'mode': 'range', 'filter': 'custom'},
        })
        codes = {line.id: line.code for line in report.line_ids}
        result = {}
        for line in report._get_lines(options):
            line_id = report._get_res_id_from_line_id(line['id'], 'account.report.line')
            if line_id in codes and not report._get_res_id_from_line_id(line['id'], 'account.account'):
                result[codes[line_id]] = line['columns'][0].get('no_format') or 0.0
        return result

    def test_load_account_is_not_income(self):
        self._scenario()
        values = self._values(self.pnl, '2026-01-01', '2026-12-31')
        self.assertAlmostEqual(values.get('PE_PNL_A_5', 0.0), 0.0,
                               msg='la 79 no es «Otro ingreso operativo»')
        self.assertAlmostEqual(values['PE_PNL_F'], 1000.0)

    def test_balance_sheet_balances(self):
        self._scenario()
        for date_to, previous, current in (('2025-12-31', 0.0, 1800.0),
                                           ('2026-12-31', 1800.0, 1000.0)):
            with self.subTest(fecha=date_to):
                values = self._values(self.bs, date_to[:4] + '-01-01', date_to)
                self.assertAlmostEqual(values.get('PE_BS_E_U_PY', 0.0), previous,
                                       msg='la 79 no es resultado de años anteriores')
                self.assertAlmostEqual(values['PE_BS_E_U_CY'], current)
                self.assertAlmostEqual(values['PE_BS_A_TOTAL'], values['PE_BS_EL_TOTAL'])
                self.assertAlmostEqual(values['PE_BS_A_TOTAL'], 10000.0 + previous + current)

    def test_income_tax_is_88_and_taxes_64_are_operating(self):
        """La 88 es el impuesto a la renta; la 64 (tributos) es gasto de
        administración."""
        self._scenario()
        taxes = self._account('64', 'expense')
        income_tax = self._account('88', 'expense')
        self._entry('2026-12-31', [(taxes, 100), (self.bank, -100)])
        self._entry('2026-12-31', [(income_tax, 300), (self.bank, -300)])
        values = self._values(self.pnl, '2026-01-01', '2026-12-31')
        self.assertAlmostEqual(values['PE_PNL_D'], 300.0)
        self.assertAlmostEqual(values['PE_PNL_B_4'], 100.0)
        self.assertFalse(values.get('PE_PNL_B_5'))
        self.assertAlmostEqual(values['PE_PNL_F'], 1000.0 - 100.0 - 300.0)
        balance = self._values(self.bs, '2026-01-01', '2026-12-31')
        self.assertAlmostEqual(balance['PE_BS_E_U_CY'], values['PE_PNL_F'])

    def test_stored_production_is_not_gross_profit(self):
        """La 71 va a los gastos de operación en negativo, no al margen bruto."""
        self._scenario()
        consumption = self._account('61', 'expense')
        production = self._account('71', 'income')
        cost_of_sales = self._account('69', 'expense_direct_cost')
        materials = self._account('24', 'asset_current')
        finished = self._account('21', 'asset_current')
        self._entry('2026-12-31', [(consumption, 400), (materials, -400)])
        self._entry('2026-12-31', [(finished, 400), (production, -400)])
        self._entry('2026-12-31', [(cost_of_sales, 300), (finished, -300)])
        values = self._values(self.pnl, '2026-01-01', '2026-12-31')
        self.assertAlmostEqual(values.get('PE_PNL_A_5', 0.0), 0.0,
                               msg='la 71 no es «Otro ingreso operativo»')
        self.assertAlmostEqual(values['PE_PNL_A_4'], 1500.0 - 300.0,
                               msg='margen bruto = ventas - costo de ventas')
        self.assertAlmostEqual(values['PE_PNL_B_8'], -400.0)
        self.assertAlmostEqual(values['PE_PNL_E'], 500.0 + 400.0 - 400.0)
        self.assertAlmostEqual(values['PE_PNL_F'], 1000.0 - 300.0)
        codes = [line.code for line in self.pnl.line_ids.sorted(lambda l: (l.sequence, l.id))]
        self.assertEqual(codes.index('PE_PNL_B_8'), codes.index('PE_PNL_B_5') + 1)
        self.assertEqual(codes[-1], 'PE_PNL_F')
