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

    # CR-173 -------------------------------------------------------------
    LONG_TEXT = ('Valorización N° {numero} · avance {avance} (acumulado {avance_acumulado}) al '
                 '{corte} · {obra} según O.S. {os}')

    def _contract(self, **vals):
        return self.env['construction.contract'].create(dict({
            'name': 'Contrato de obra 22 (test)', 'project_id': self.project.id,
            'partner_id': self.customer.id, 'sale_order_id': self.order.id,
            'invoice_form': 'single', 'client_order_ref': 'OS-22'}, **vals))

    def _closed(self, amount, before, cutoff, contract):
        return self.env['construction.valuation'].create({
            'project_id': self.project.id, 'sale_order_id': self.order.id,
            'works_contract_id': contract.id, 'cutoff_date': cutoff, 'state': 'confirmed',
            'confirm_date': cutoff, 'confirm_name': 'Rosa Quispe', 'confirm_role': 'Residente',
            'confirm_attachment_ids': [Command.create({'name': 'acta.pdf', 'datas': PHOTO})],
            'line_ids': [Command.create({
                'sale_line_id': self.partida.id, 'price': self.partida.price_subtotal,
                'confirmed_before': before, 'amount_delivered': amount,
                'amount_confirmed': amount})]})

    def _two_valuations(self):
        self.partida.price_unit = 40000.0
        contract = self._contract()
        first = self._closed(18000.0, 0.0, date(2026, 12, 31), contract)
        return first, self._closed(12000.0, 18000.0, date(2027, 1, 31), contract)

    def _text(self, valuation, template):
        self.company.construction_invoice_text = template
        return valuation.with_user(self.finance)._construction_invoice_text().split(' · Fondo')[0]

    def test_cr173_each_variable(self):
        first, second = self._two_valuations()
        self.assertEqual(self._text(second, '{avance}|{avance_acumulado}|{corte}'),
                         '30.00 %|75.00 %|31/01/2027')
        self.assertIn('12,000.00', self._text(second, '{valorizado}'))
        # La anterior no cuenta lo confirmado después.
        self.assertEqual(self._text(first, '{avance}|{avance_acumulado}'), '45.00 %|45.00 %')

    def _sale_line(self, name, price, **vals):
        return self.env['sale.order.line'].create(dict({
            'order_id': self.order.id, 'product_id': self.partida_product.id, 'name': name,
            'product_uom_qty': 1, 'price_unit': price,
            'tax_ids': [Command.set(self.tax.ids)]}, **vals))

    def test_cr173_the_contract_plus_the_changes(self):
        """Lo valorizado con su pie y sus adicionales, antes de amortizar, entre
        el contrato más los adicionales (paquete 27, CR-205, punto 6)."""
        _first, second = self._two_valuations()
        added = self._sale_line('Adicional 1 (test)', 10000.0)
        self.env['construction.change.order'].create({
            'project_id': self.project.id, 'kind': 'additional', 'reason': 'Pedido (test)',
        }).sale_line_id = added
        footer = self._sale_line('Gastos generales 10 %', 4000.0,
                                 construction_line_role='overhead')
        second.sudo().line_ids = [
            Command.create({'sale_line_id': line.id, 'price': line.price_subtotal,
                            'amount_delivered': amount, 'amount_confirmed': amount})
            for line, amount in ((added, 5000.0), (footer, 1200.0))]
        self.assertAlmostEqual(second.amount_confirmed, 18200.0, 2)
        self.assertEqual(self._text(second, '{avance}|{avance_acumulado}'), '33.70 %|67.04 %')
        # Otra partida del contrato sí.
        self._sale_line('Partida 2 (test)', 10000.0)
        self.assertEqual(self._text(second, '{avance}|{avance_acumulado}'), '28.44 %|56.56 %')

    def test_cr173_valuation_by_scope(self):
        valuation = self._valuation()
        pct = '%.2f %%' % (valuation.amount_confirmed / self.partida.price_subtotal * 100.0)
        self.assertEqual(self._text(valuation, '{avance}|{avance_acumulado}|{corte}'),
                         '%s|%s|28/10/2026' % (pct, pct))

    def test_cr173_zero_progress_does_not_stop(self):
        contract = self._contract()
        valuation = self._closed(0.0, 0.0, date(2027, 1, 31), contract)
        self.assertEqual(self._text(valuation, '{avance}'), '0.00 %')

    def test_cr173_unknown_variable_and_current_template(self):
        _first, second = self._two_valuations()
        with self.assertRaisesRegex(UserError, r'usa \{saldo\}, que no existe. Se corrige en Ajustes'):
            self._text(second, 'Saldo {saldo}')
        self.assertEqual(self._text(second, 'Valorización N° {numero} de {obra} según O.S. {os}'),
                         'Valorización N° %s de %s según O.S. OS-22' % (
                             second.sequence_number, self.project.name))
        second.works_contract_id.client_order_ref = False
        with self.assertRaisesRegex(UserError, 'Falta la O.S. del cliente'):
            self._text(second, '{os}')

    def test_cr173_contract_text_wins(self):
        _first, second = self._two_valuations()
        contract = second.works_contract_id
        contract.invoice_text = 'Contrato: {avance}'
        self.assertEqual(self._text(second, 'Compañía: {avance}'), 'Contrato: 30.00 %')
        contract.invoice_text = 'Contrato: {saldo}'
        with self.assertRaisesRegex(UserError, 'corrige en el contrato'):
            self._text(second, 'Compañía')
        contract.invoice_text = False
        self.assertEqual(self._text(second, 'Compañía: {avance}'), 'Compañía: 30.00 %')

    def test_cr173_invoice_line_takes_the_text(self):
        self.company.construction_invoice_text = self.LONG_TEXT
        valuation = self._valuation()
        valuation.with_user(self.finance).action_create_invoice()
        line = valuation.invoice_id.invoice_line_ids.filtered(
            lambda l: l.product_id == self.company.construction_invoice_product_id)
        self.assertIn('al 28/10/2026', line.name)
        self.assertIn(' %)', line.name)

    def test_cr173_xml_with_the_longest_text(self):
        if 'account.edi.xml.ubl_pe' not in self.env or self.company.country_code != 'PE':
            self.skipTest('Sin facturación electrónica peruana en la compañía.')
        self.company.construction_invoice_text = self.LONG_TEXT
        valuation = self._valuation(collection_days=15, guarantee_return_days=180)
        valuation.with_user(self.finance).action_create_invoice()
        invoice = valuation.invoice_id
        invoice.with_user(self.finance).action_post()
        # Solo se arma el XML; no se firma ni se envía.
        xml, errors = self.env['account.edi.xml.ubl_pe']._export_invoice(invoice)
        self.assertFalse(errors)
        descriptions = etree.fromstring(xml).xpath(
            "//*[local-name()='Item']/*[local-name()='Description']/text()")
        self.assertTrue(any('(acumulado' in text for text in descriptions), descriptions)
        # SUNAT admite hasta 500 caracteres en la descripción del ítem.
        self.assertLessEqual(max(map(len, descriptions)), 500)

    def test_cr173_settings_help_and_example(self):
        with Form(self.env['res.config.settings']) as form:
            form.construction_invoice_text = self.LONG_TEXT
            self.assertEqual(
                form.construction_invoice_text_example,
                'Valorización N° 2 · avance 30.00 % (acumulado 75.00 %) al 31/01/2027 · '
                'Edificio Los Álamos según O.S. OS-1045')
            form.construction_invoice_text = '{saldo}'
            self.assertIn('{saldo}, que no existe', form.construction_invoice_text_example)
            form.construction_invoice_text = 'Llave {sin cerrar'
            self.assertIn('Revise las llaves', form.construction_invoice_text_example)
            form.construction_invoice_text = self.LONG_TEXT
