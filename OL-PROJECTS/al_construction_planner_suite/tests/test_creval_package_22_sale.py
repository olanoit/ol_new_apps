# -*- coding: utf-8 -*-
"""Paquete 22 de CREVAL, puente de venta: avance y corte en el texto de la
factura (CR-173) y vencimiento del fondo de garantía en el borrador (CR-203).
Datos ficticios."""
from datetime import date, timedelta

from lxml import etree

from odoo import Command, fields
from odoo.exceptions import UserError
from odoo.tests import Form, tagged

from .test_income import PHOTO, IncomeCommon
from . import test_package_117_invoice as package_117


@tagged('post_install', '-at_install')
class TestCrevalPackage22Sale(IncomeCommon):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.company.construction_invoice_product_id = cls.env['product.product'].create(
            {'name': 'SERVICIO POR VALORIZACION (test 22)', 'type': 'service'})
        cls.company.construction_invoice_text = 'Valorización N° {numero} de {obra}'
        if not cls.tax:
            cls.tax = cls.env['account.tax'].create({
                'name': 'IGV 18% (test 22)', 'amount': 18.0, 'amount_type': 'percent',
                'type_tax_use': 'sale', 'company_id': cls.company.id})
            cls.partida.tax_ids = cls.tax

    _valuation = package_117.TestPackage117Invoice._valuation

    def _terms(self, invoice):
        return invoice.line_ids.filtered(lambda l: l.display_type == 'payment_term').sorted(
            'date_maturity')

    def _invoice(self, guarantee_pct=5.0):
        """Factura en borrador: cobro a 15 días y fondo devuelto a los 180."""
        valuation = self._valuation('by_partida', collection_days=15, guarantee_return_days=180)
        valuation.sudo().write({'guarantee_pct': guarantee_pct})
        valuation.with_user(self.finance).action_create_invoice()
        return valuation.invoice_id

    def _check_terms(self, invoice, day):
        self.env.invalidate_all()
        self.assertEqual(self._terms(invoice).mapped('date_maturity'),
                         [day + timedelta(days=15), day + timedelta(days=180)])
        self.assertEqual(invoice.construction_guarantee_date, day + timedelta(days=180))

    # CR-203 -------------------------------------------------------------
    def test_cr203_form_saves_the_fund_date(self):
        invoice = self._invoice()
        for day in (date(2026, 12, 16), date(2026, 12, 20)):
            with Form(invoice.with_user(self.finance)) as form:
                form.invoice_date = day
                self.assertEqual(form.construction_guarantee_date, day + timedelta(days=180))
            self._check_terms(invoice, day)
        self.assertAlmostEqual(abs(self._terms(invoice)[-1].amount_currency),
                               invoice.construction_guarantee_amount, places=2)

    def test_cr203_import_saves_the_fund_date(self):
        invoice = self._invoice()
        result = self.env['account.move'].with_user(self.finance).load(
            ['.id', 'invoice_date'], [[str(invoice.id), '2026-12-20']])
        self.assertFalse([m for m in result['messages'] if m['type'] == 'error'])
        self._check_terms(invoice, date(2026, 12, 20))

    def test_cr203_without_date_uses_today(self):
        invoice = self._invoice().with_user(self.finance)
        invoice.invoice_date = date(2026, 12, 16)
        invoice.invoice_date = False
        self.assertEqual(invoice.construction_guarantee_date,
                         fields.Date.context_today(invoice) + timedelta(days=180))

    def test_cr203_posting_keeps_the_draft_terms(self):
        invoice = self._invoice().with_user(self.finance)
        invoice.invoice_date = date(2026, 12, 16)
        before = [(t.date_maturity, t.amount_currency) for t in self._terms(invoice)]
        invoice.action_post()
        self.assertEqual(invoice.construction_guarantee_date, date(2027, 6, 14))
        self.assertEqual(max(self._terms(invoice).mapped('date_maturity')), before[-1][0])
        self.assertAlmostEqual(sum(self._terms(invoice).mapped('amount_currency')),
                               sum(b[1] for b in before), places=2)

    def test_cr203_invoice_without_fund_is_unchanged(self):
        invoice = self._invoice(guarantee_pct=0.0).with_user(self.finance)
        invoice.invoice_date = date(2026, 12, 16)
        self.assertFalse(invoice.construction_guarantee_date)
        self.assertEqual(self._terms(invoice).mapped('date_maturity'), [date(2026, 12, 31)])
