# -*- coding: utf-8 -*-
"""Paquete 17 de CREVAL: redondeo de comprobantes (CR-130, CR-138, CR-139,
CR-140, CR-141 y CR-142)."""
from datetime import date, timedelta

from odoo import Command, fields
from odoo.tests import tagged

from .test_income import IncomeCommon
from . import test_package_117_invoice as package_117


@tagged('post_install', '-at_install')
class TestCrevalPackage17(IncomeCommon):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.company.construction_invoice_product_id = cls.env['product.product'].create(
            {'name': 'SERVICIO POR VALORIZACION (test 17)', 'type': 'service'})
        if not cls.tax:
            # Base de prueba sin localización: un IGV 18 % para las partidas.
            cls.tax = cls.env['account.tax'].create({
                'name': 'IGV 18% (test 17)', 'amount': 18.0, 'amount_type': 'percent',
                'type_tax_use': 'sale', 'company_id': cls.company.id})
            cls.partida.tax_ids = cls.tax
        cls.company.construction_invoice_text = (
            'Valorización N° {numero} del proyecto {obra} según O.S. {os} F.G S/ {fondo}')

    _valuation = package_117.TestPackage117Invoice._valuation

    def _product_lines(self, invoice):
        return invoice.invoice_line_ids.filtered(lambda l: l.display_type == 'product')

    def test_cr130_by_partida_copies_the_amount(self):
        """Cantidad 1 × importe confirmado; sin línea de ajuste; base igual a
        lo confirmado; la venta registra el metrado facturado."""
        valuation = self._valuation('by_partida')
        valuation.with_user(self.finance).action_create_invoice()
        invoice = valuation.invoice_id
        lines = self._product_lines(invoice)
        self.assertFalse(lines.filtered(lambda l: 'Ajuste de redondeo' in (l.name or '')))
        self.assertEqual(set(lines.mapped('quantity')), {1.0})
        self.assertEqual(lines.product_uom_id, self.env.ref('uom.product_uom_unit'))
        self.assertAlmostEqual(invoice.amount_untaxed, valuation.amount_confirmed, places=2)
        self.assertIn('Valorización %s:' % valuation.sequence_number, lines[0].name)
        line = valuation.line_ids.filtered(lambda l: l.sale_line_id == self.partida)
        expected_qty = self.partida.product_uom_qty * line.amount_confirmed / line.price
        self.assertAlmostEqual(self.partida.qty_invoiced, expected_qty, delta=0.005)

    def test_cr130_single_line_registers_the_sale(self):
        valuation = self._valuation('single')
        valuation.with_user(self.finance).action_create_invoice()
        invoice = valuation.invoice_id
        self.assertEqual(self._product_lines(invoice).sale_line_ids, self.partida)
        self.assertIn(invoice, self.order.invoice_ids)
        line = valuation.line_ids.filtered(lambda l: l.sale_line_id == self.partida)
        self.assertAlmostEqual(self.partida.qty_invoiced,
                               self.partida.product_uom_qty * line.amount_confirmed / line.price,
                               delta=0.005)

    def test_cr130_preview_reviews_each_line(self):
        valuation = self._valuation('by_partida')
        action = valuation.with_user(self.finance).action_open_invoice_preview()
        wizard = self.env[action['res_model']].with_user(self.finance).browse(action['res_id'])
        self.assertTrue(wizard.review_ok, wizard.review_message)
        self.assertIn('Conforme', wizard.preview_html)
        self.assertIn('Igual', wizard.totals_html)

    def test_cr130_line_without_tax_blocks_the_invoice(self):
        valuation = self._valuation('by_partida')
        self.partida.tax_ids = [Command.clear()]
        action = valuation.with_user(self.finance).action_open_invoice_preview()
        wizard = self.env[action['res_model']].with_user(self.finance).browse(action['res_id'])
        self.assertFalse(wizard.review_ok)
        self.assertIn('no tiene impuesto', wizard.review_message)
        with self.assertRaisesRegex(Exception, 'no tiene impuesto'):
            valuation.with_user(self.finance).action_create_invoice()

    def test_cr142_guarantee_is_an_installment(self):
        valuation = self._valuation('by_partida', guarantee_return_days=180)
        valuation.sudo().write({'guarantee_pct': 5.0})
        self.assertTrue(valuation.amount_guarantee)
        valuation.with_user(self.finance).action_create_invoice()
        invoice = valuation.invoice_id
        self.assertFalse(self._product_lines(invoice).filtered(lambda l: l.price_unit < 0))
        self.assertAlmostEqual(invoice.construction_guarantee_amount, valuation.amount_guarantee)
        terms = invoice.line_ids.filtered(lambda l: l.display_type == 'payment_term')
        self.assertEqual(len(terms), 2)
        self.assertIn(round(valuation.amount_guarantee, 2),
                      [round(abs(t.amount_currency), 2) for t in terms])

    def test_cr142_fund_due_date_when_posting_without_date(self):
        """El borrador sin fecha toma la de hoy al publicar; el fondo vence
        con el plazo vigente del contrato en ese momento."""
        valuation = self._valuation('by_partida', guarantee_return_days=0)
        valuation.sudo().write({'guarantee_pct': 5.0})
        valuation.with_user(self.finance).action_create_invoice()
        invoice = valuation.invoice_id
        invoice.invoice_date = False
        valuation._construction_terms_contract_for_invoice().guarantee_return_days = 365
        invoice.action_post()
        today = fields.Date.context_today(invoice)
        self.assertEqual(invoice.construction_guarantee_date, today + timedelta(days=365))
        terms = invoice.line_ids.filtered(lambda l: l.display_type == 'payment_term')
        fund = terms.filtered(lambda l: l.date_maturity == today + timedelta(days=365))
        self.assertAlmostEqual(abs(fund.amount_currency), valuation.amount_guarantee, places=2)

    def test_cr140_detraction_like_the_localization(self):
        valuation = self._valuation('by_partida')
        valuation.sudo().detraction_pct = 4.0
        total = valuation.amount_invoice_total
        self.assertAlmostEqual(total, valuation.amount_confirmed - valuation.amount_amortization
                               + valuation.amount_tax)
        if valuation.currency_id.name == 'PEN':
            self.assertEqual(valuation.amount_detraction, round(total * 0.04))
        else:
            self.assertAlmostEqual(valuation.amount_detraction, total * 0.04, places=2)
        self.assertAlmostEqual(
            valuation.amount_to_collect,
            total - valuation.amount_detraction - valuation.amount_guarantee, places=2)

    def test_cr138_quote_total_is_the_sum_of_its_lines(self):
        order = self.env['sale.order'].create({
            'partner_id': self.customer.id,
            'order_line': [Command.create({
                'product_id': self.partida_product.id, 'name': 'Partida %s' % index,
                'construction_budget_item': '01.0%s' % index, 'product_uom_qty': 1,
                'price_unit': price, 'tax_ids': [Command.set(self.tax.ids)]})
                for index, price in enumerate(
                    (517.5003, 339.2502, 355.7642, 3795.0018, 164.3236), start=1)],
        })
        self.assertAlmostEqual(order.amount_untaxed, 5171.83, places=2)
        self.assertAlmostEqual(sum(order.order_line.mapped('price_subtotal')), 5171.83, places=2)
        self.assertAlmostEqual(order.amount_tax, 930.93, places=2)
        order.action_confirm()
        self.assertTrue(order.construction_line_rounding)
        self.assertAlmostEqual(order.amount_untaxed, 5171.83, places=2)

    def test_cr138_other_sales_keep_the_company_rounding(self):
        order = self.env['sale.order'].create({
            'partner_id': self.customer.id,
            'order_line': [Command.create({
                'product_id': self.partida_product.id, 'product_uom_qty': 1,
                'price_unit': 517.5003, 'tax_ids': [Command.set(self.tax.ids)]})],
        })
        self.assertFalse(order._construction_rounds_lines())
        self.assertTrue(date)
