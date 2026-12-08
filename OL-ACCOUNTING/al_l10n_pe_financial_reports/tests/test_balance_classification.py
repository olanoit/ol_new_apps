# -*- coding: utf-8 -*-
"""Balance (PE) clasificado según el PCGE 2019.

Escenario (soles, 2026): capital 100.000 en el banco y, contra el banco:

* derecho de uso (323) 12.000 con su depreciación (394) −1.000;
* propiedad de inversión (31) 5.000; inversión mobiliaria (30) 3.000;
* interés diferido (373) 400;
* un pago pendiente de conciliar (cuenta puente 104x) −700;
* IGV a favor (40111) 900 y renta de quinta por pagar (40173) −250.
"""
from odoo import Command
from odoo.tests import tagged
from odoo.addons.account.tests.common import AccountTestInvoicingCommon


@tagged('post_install', '-at_install')
class TestBalanceClassification(AccountTestInvoicingCommon):

    @classmethod
    @AccountTestInvoicingCommon.setup_country('pe')
    def setUpClass(cls):
        super().setUpClass()
        cls.company = cls.company_data['company']
        cls.journal = cls.company_data['default_journal_misc']
        cls.bs = cls.env.ref('l10n_pe_reports.account_financial_report_bs')
        acc = cls._account
        cls.bank = acc('1041001', 'asset_cash')
        cls.outstanding = acc('1041004', 'asset_current')
        cls.capital = acc('5011000', 'equity')
        cls.right_of_use = acc('3231000', 'asset_fixed')
        cls.right_of_use_dep = acc('3941000', 'asset_non_current')
        cls.investment_property = acc('3111000', 'asset_fixed')
        cls.securities = acc('3011000', 'asset_non_current')
        cls.deferred_interest = acc('3731000', 'asset_non_current')
        cls.igv = acc('4011100', 'liability_current')
        cls.income_tax = acc('4017300', 'liability_current')

    @classmethod
    def _account(cls, code, account_type):
        Account = cls.env['account.account'].with_company(cls.company)
        account = Account.search([
            ('company_ids', 'in', cls.company.id), ('code', '=', code)], limit=1)
        return account or Account.create({
            'code': code, 'name': 'Test %s' % code, 'account_type': account_type,
            'company_ids': [Command.set(cls.company.ids)]})

    def _entry(self, lines):
        move = self.env['account.move'].with_company(self.company).create({
            'move_type': 'entry', 'date': '2026-06-30',
            'journal_id': self.journal.id,
            'line_ids': [Command.create({
                'name': 'Test', 'account_id': account.id,
                'debit': max(amount, 0.0), 'credit': max(-amount, 0.0),
            }) for account, amount in lines],
        })
        move.action_post()

    def _values(self):
        report = self.bs.with_company(self.company)
        options = report.get_options({
            'selected_variant_id': report.id,
            'date': {'date_from': '2026-01-01', 'date_to': '2026-12-31',
                     'mode': 'range', 'filter': 'custom'},
        })
        codes = {line.id: line.code for line in report.line_ids}
        result = {}
        for line in report._get_lines(options):
            line_id = report._get_res_id_from_line_id(line['id'], 'account.report.line')
            if line_id in codes and not report._get_res_id_from_line_id(line['id'], 'account.account'):
                result[codes[line_id]] = line['columns'][0].get('no_format') or 0.0
        return result

    def test_lines_follow_the_pcge(self):
        b = self.bank
        self._entry([(b, 100000), (self.capital, -100000)])
        self._entry([(self.right_of_use, 12000), (b, -12000)])
        self._entry([(b, 1000), (self.right_of_use_dep, -1000)])
        self._entry([(self.investment_property, 5000), (b, -5000)])
        self._entry([(self.securities, 3000), (b, -3000)])
        self._entry([(self.deferred_interest, 400), (b, -400)])
        self._entry([(b, 700), (self.outstanding, -700)])
        self._entry([(self.igv, 900), (b, -900)])
        self._entry([(b, 250), (self.income_tax, -250)])
        values = self._values()
        expected = {
            'PE_BS_A_C_CASH': 100000 - 12000 + 1000 - 5000 - 3000 - 400 - 900 + 250,
            'PE_BS_A_C_FI': 0.0,
            'PE_BS_A_C_RE': 900.0,
            'PE_BS_A_NC_PPE': 11000.0,
            'PE_BS_A_NC_INP': 5000.0,
            'PE_BS_A_NC_FIN': 3000.0,
            'PE_BS_A_NC_OTH': 400.0,
            'PE_BS_L_TAX': 250.0,
        }
        for code, amount in expected.items():
            with self.subTest(linea=code):
                self.assertAlmostEqual(values.get(code, 0.0), amount)
        self.assertAlmostEqual(values['PE_BS_A_NC'], 11000 + 5000 + 3000 + 400)
        self.assertAlmostEqual(values['PE_BS_A_TOTAL'], values['PE_BS_EL_TOTAL'])
        self.assertAlmostEqual(values['PE_BS_A_TOTAL'], 100000 + 250)

    def test_other_non_current_assets_under_non_current(self):
        """«Otros activos no corrientes» va con los activos no corrientes,
        no al final del informe."""
        lines = self.bs.line_ids.sorted(lambda l: (l.sequence or 0, l.id))
        codes = lines.mapped('code')
        self.assertEqual(codes.index('PE_BS_A_NC_OTH'), codes.index('PE_BS_A_NC_BIO') + 1)
