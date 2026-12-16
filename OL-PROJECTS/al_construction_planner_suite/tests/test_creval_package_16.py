# -*- coding: utf-8 -*-
"""Paquete 16 de CREVAL: valorización por alcance y cerrada (CR-131), pie
dentro de las partidas (CR-132), cuenta del contrato (CR-133), orden de
facturación (CR-134) y moneda de la venta (CR-143)."""
from datetime import date

from odoo import Command
from odoo.exceptions import UserError, ValidationError
from odoo.tests import new_test_user, tagged

from . import test_package_117_invoice as package_117
from .test_income import IncomeCommon


@tagged('post_install', '-at_install')
class TestCrevalPackage16(IncomeCommon):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.company.construction_invoice_product_id = cls.env['product.product'].create(
            {'name': 'SERVICIO POR VALORIZACION (test 16)', 'type': 'service'})
        cls.company.construction_invoice_text = (
            'Valorización N° {numero} del proyecto {obra} según O.S. {os} F.G S/ {fondo}')
        if not cls.tax:
            cls.tax = cls.env['account.tax'].create({
                'name': 'IGV 18% (test 16)', 'amount': 18.0, 'amount_type': 'percent',
                'type_tax_use': 'sale', 'company_id': cls.company.id})
            cls.partida.tax_ids = cls.tax
        grp = 'al_construction_planner.group_planner_'
        cls.revenue_only = new_test_user(
            cls.env, 'ing_solo_ingresos', name='Solo ingresos (test)',
            groups=f'{grp}revenue,account.group_account_invoice')

    _valuation = package_117.TestPackage117Invoice._valuation

    def _draft_line(self):
        first = self._execute_until_week()
        self._confirm(first)
        valuation = self._prepare_valuation(date(2026, 10, 28))
        return valuation, valuation.line_ids.filtered(lambda l: l.sale_line_id == self.partida)

    # CR-131 -------------------------------------------------------------
    def test_cr131_closed_pct_sets_the_amount(self):
        valuation, line = self._draft_line()
        scope = line.amount_delivered
        line.with_user(self.projects_user).write({'pct_manual': 30.0, 'manual_reason': 'Acta'})
        self.assertAlmostEqual(line.amount_confirmed,
                               round(line.price * 0.30 - line.confirmed_before, 2), places=2)
        self.assertEqual(line.amount_delivered, scope)
        self.assertAlmostEqual(line.amount_difference, line.amount_confirmed - scope, places=2)
        self.assertTrue(line.is_manual)

    def test_cr131_closed_amount_sets_the_pct(self):
        valuation, line = self._draft_line()
        amount = round(line.price * 0.3005, 2)
        line.with_user(self.projects_user).write({'amount_confirmed': amount,
                                                  'manual_reason': 'Acta'})
        self.assertAlmostEqual(line.pct_manual, 30.05, places=2)

    def test_cr131_range_and_reason(self):
        valuation, line = self._draft_line()
        with self.assertRaisesRegex(ValidationError, 'presupuesto de la línea'):
            line.with_user(self.projects_user).write({
                'amount_confirmed': line.price + 1, 'manual_reason': 'Acta'})
        line.manual_reason = False
        with self.assertRaisesRegex(UserError, 'motivo'):
            line.with_user(self.projects_user).write({'pct_manual': 40.0})

    def test_cr131_clearing_returns_to_scope(self):
        valuation, line = self._draft_line()
        line.write({'pct_manual': 30.0, 'manual_reason': 'Acta'})
        line.write({'pct_manual': 0.0})
        self.assertEqual(line.amount_confirmed, line.amount_delivered)
        self.assertFalse(line.is_manual)
        self.assertFalse(line.manual_reason)

    # CR-132 -------------------------------------------------------------
    def test_cr132_footer_inside_is_spread_over_partidas(self):
        valuation, line = self._draft_line()
        utility = self.env['sale.order.line'].create({
            'order_id': self.order.id, 'name': 'Utilidad 12 %', 'product_id':
            self.partida_product.id, 'product_uom_qty': 1, 'price_unit': 1000.0,
            'tax_ids': [Command.set(self.tax.ids)],
            'construction_invoice_presentation': 'inside'})
        self.assertEqual(utility.construction_line_role, 'profit')
        footer = self.env['construction.valuation.line'].create({
            'valuation_id': valuation.id, 'sale_line_id': utility.id, 'price': 1000.0,
            'amount_delivered': 120.0, 'amount_confirmed': 120.0})
        valuation.sudo().contract_id = self.env['construction.contract'].create({
            'name': 'Contrato 16 (test)', 'project_id': self.project.id,
            'partner_id': self.customer.id, 'sale_order_id': self.order.id,
            'invoice_form': 'by_partida'})
        self.assertEqual(valuation._construction_inside_lines(), footer)
        shares = valuation._construction_inside_shares()
        self.assertAlmostEqual(sum(shares.values()), 120.0, places=2)
        self.assertEqual(set(shares), {line})

    # CR-133 -------------------------------------------------------------
    def test_cr133_contract_account(self):
        valuation = self._valuation('by_partida')
        contract = valuation.contract_id
        contract.action_refresh_account()
        row = contract.account_line_ids.filtered(lambda r: r.sale_line_id == self.partida)
        self.assertAlmostEqual(row.amount_closed, valuation.amount_confirmed, places=2)
        self.assertAlmostEqual(row.amount_balance, row.amount_budget - row.amount_closed,
                               places=2)
        self.assertFalse(row.amount_invoiced)

    # CR-134 -------------------------------------------------------------
    def test_cr134_only_the_invoicing_group_invoices(self):
        valuation = self._valuation('by_partida')
        self.assertEqual(valuation.invoicing_status, 'to_invoice')
        with self.assertRaises(UserError):
            valuation.with_user(self.revenue_only).action_create_invoice()
        valuation.with_user(self.finance).action_create_invoice()
        self.assertEqual(valuation.invoice_user_id, self.finance)
        self.assertTrue(valuation.invoice_datetime)

    # CR-143 -------------------------------------------------------------
    def test_cr143_valuation_in_the_sale_currency(self):
        valuation, line = self._draft_line()
        self.assertEqual(valuation.currency_id, self.order.currency_id)
        self.assertAlmostEqual(line.price, self.partida.price_subtotal, places=2)
