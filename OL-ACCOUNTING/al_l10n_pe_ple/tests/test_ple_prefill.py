# -*- coding: utf-8 -*-
"""Propuesta del libro 10 y del 3.19 desde la contabilidad.

Compañía propia (sin otros datos), ejercicio 2031 con 2030 de anterior:

* 2030: aporte de capital 10 000, venta 3 000 y producción terminada 400.
* 2031: consumo de materia prima 800 y suministros 200 (enero), mano de obra
  921 de 500 y otros costos 922 de 100 (febrero), producción terminada
  1 600, productos en proceso 150, costo de ventas 1 000, reserva legal 300
  y dividendos 1 000.
"""
from datetime import date

from odoo import Command
from odoo.exceptions import UserError
from odoo.tests import tagged
from odoo.tests.common import TransactionCase


@tagged('post_install', '-at_install')
class TestPlePrefill(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        company = cls.env['res.company'].create({
            'name': 'Propuesta PLE (pruebas)',
            'country_id': cls.env.ref('base.pe').id,
            'currency_id': cls.env.ref('base.PEN').id,
        })
        cls.env['account.chart.template'].try_loading('pe', company=company, install_demo=False)
        cls.env.user.write({'company_ids': [Command.link(company.id)], 'company_id': company.id})
        for cached in ('company', 'companies'):
            cls.env.__dict__.pop(cached, None)
        cls.company = company
        cls.journal = cls.env['account.journal'].search([
            ('company_id', '=', company.id), ('type', '=', 'general')], limit=1)
        Account = cls.env['account.account'].with_company(company)

        def account(code, account_type):
            return Account.create({'code': code, 'name': 'Prueba %s' % code,
                                   'account_type': account_type, 'reconcile': False})
        cls.cash = account('1049901', 'asset_cash')
        cls.finished = account('2119901', 'asset_current')
        cls.wip = account('2319901', 'asset_current')
        cls.raw = account('2419901', 'asset_current')
        cls.supplies = account('2519901', 'asset_current')
        cls.payable = account('4119901', 'liability_current')
        cls.dividends = account('4419901', 'liability_current')
        cls.capital = account('5019901', 'equity')
        cls.legal = account('5819901', 'equity')
        cls.retained = account('5919901', 'equity')
        cls.raw_use = account('6129901', 'expense')
        cls.supplies_use = account('6139901', 'expense')
        cls.cost_of_sales = account('6929901', 'expense_direct_cost')
        cls.sales = account('7019901', 'income')
        cls.fg_variation = account('7119901', 'income')
        cls.wip_variation = account('7139901', 'income')
        cls.labor = account('9219901', 'expense')
        cls.other_cost = account('9229901', 'expense')

        entries = [
            ('2030-03-01', cls.cash, cls.capital, 10000),
            ('2030-06-30', cls.cash, cls.sales, 3000),
            ('2030-07-31', cls.finished, cls.fg_variation, 400),
            ('2031-01-31', cls.raw_use, cls.raw, 800),
            ('2031-01-31', cls.supplies_use, cls.supplies, 200),
            ('2031-02-28', cls.labor, cls.payable, 500),
            ('2031-02-28', cls.other_cost, cls.payable, 100),
            ('2031-02-28', cls.finished, cls.fg_variation, 1600),
            ('2031-02-28', cls.wip, cls.wip_variation, 150),
            ('2031-03-31', cls.cost_of_sales, cls.finished, 1000),
            ('2031-04-30', cls.retained, cls.legal, 300),
            ('2031-04-30', cls.retained, cls.dividends, 1000),
        ]
        moves = cls.env['account.move'].create([{
            'move_type': 'entry', 'journal_id': cls.journal.id, 'date': day,
            'line_ids': [Command.create({'account_id': debit.id, 'debit': amount}),
                         Command.create({'account_id': credit.id, 'credit': amount})],
        } for day, debit, credit, amount in entries])
        moves.action_post()

    def _prefill(self, **values):
        wizard = self.env['l10n_pe.ple.prefill.wizard'].create({'year': 2031, **values})
        wizard.action_prefill()
        return wizard

    def test_cost_book(self):
        wizard = self.env['l10n_pe.ple.prefill.wizard'].create({'year': 2031, 'do_equity': False})
        self.assertTrue(wizard.needs_grouping, 'sin fila del 10.3 pide el código T21')
        self.assertEqual(wizard.grouping_code, '1', 'propone «proceso productivo» (tabla 21)')
        wizard.grouping_code = False
        with self.assertRaises(UserError):
            wizard.action_prefill()
        self._prefill(do_equity=False)
        domain = [('company_id', '=', self.company.id), ('year', '=', 2031)]

        sales = self.env['l10n_pe.ple.cost.sales'].search(domain)
        self.assertRecordValues(sales, [{
            'initial_finished': 400.0, 'production_cost': 1600.0,
            'final_finished': 1000.0, 'adjustments': 0.0}])

        elements = self.env['l10n_pe.ple.cost.element'].search(domain)
        self.assertRecordValues(elements.sorted('month'), [
            {'month': '01', 'direct_materials': 800.0, 'gif_materials': 200.0,
             'direct_labor': 0.0, 'other_gif': 0.0},
            {'month': '02', 'direct_materials': 0.0, 'gif_materials': 0.0,
             'direct_labor': 500.0, 'other_gif': 100.0},
        ])

        production = self.env['l10n_pe.ple.cost.production'].search(domain)
        self.assertRecordValues(production, [{
            'process_code': '01', 'grouping_code': '1',
            'direct_materials': 800.0, 'direct_labor': 500.0, 'gif_materials': 200.0,
            'other_gif': 100.0, 'initial_wip': 0.0, 'final_wip': 150.0}])

        # Repetir actualiza las mismas filas y conserva el código T21.
        production.grouping_code = '2'
        self.company.l10n_pe_ple_cost_direct_labor = False  # la 921 pasa a «otros GIF» (92)
        self._prefill(do_equity=False)
        self.assertEqual(self.env['l10n_pe.ple.cost.production'].search_count(domain), 1)
        self.assertRecordValues(production, [{'grouping_code': '2', 'direct_labor': 0.0, 'other_gif': 600.0}])

    def _equity_rows(self):
        rows = self.env['l10n_pe.ple.equity'].search([
            ('company_id', '=', self.company.id), ('date', '=', date(2031, 12, 31))])
        return {row.rubric_id.name: row for row in rows}

    def test_equity_changes(self):
        self.env['l10n_pe.ple.equity'].create({
            'date': date(2031, 12, 31), 'capital': 1.0,
            'rubric_id': self.env['l10n_pe_reports_lib.financial.rubric'].search(
                [('name', '=', '4D0205'), ('sector', '=', '01')]).id})
        self._prefill(do_cost=False)
        rows = self._equity_rows()

        # 2030 (bloque 01): aporte y resultado del año.
        self.assertEqual(rows['4D0105'].capital, 10000.0)
        self.assertEqual(rows['4D0129'].net_result, 3400.0)
        self.assertRecordValues(rows['4D01ST'], [{'capital': 10000.0, 'net_result': 3400.0}])

        # 2031 (bloque 02): el resultado de 2030 se transfiere a acumulados.
        self.assertRecordValues(rows['4D0201'], [{'capital': 10000.0, 'net_result': 3400.0,
                                                  'retained_earnings': 0.0}])
        self.assertRecordValues(rows['4D0212'], [{'net_result': -3400.0, 'retained_earnings': 3100.0,
                                                  'legal_reserves': 300.0}])
        self.assertEqual(rows['4D0204'].retained_earnings, -1000.0)
        self.assertEqual(rows['4D0229'].net_result, 1750.0 - 2600.0)
        self.assertNotIn('4D0205', rows, 'la fila capturada a mano se reemplaza y sin movimiento no se crea')
        closing = rows['4D02ST']
        self.assertRecordValues(closing, [{
            'capital': 10000.0, 'legal_reserves': 300.0, 'retained_earnings': 2100.0,
            'net_result': -850.0}])
        columns = self.env['l10n_pe.ple.equity'].EQUITY_COLUMNS
        self.assertAlmostEqual(sum(closing[c] for c in columns), 11550.0, msg='patrimonio del balance')
        self.assertAlmostEqual(sum(rows['4D01ST'][c] for c in columns),
                               sum(rows['4D0201'][c] for c in columns))
