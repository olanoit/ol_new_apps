# -*- coding: utf-8 -*-
"""Paquete 27 de CREVAL, CR-209: la forma y el concepto de la factura se eligen
al facturar. Datos ficticios."""
from lxml import etree

from odoo.exceptions import UserError
from odoo.tests import Form, tagged

from . import test_creval_package_22_sale as package_22
from . import test_package_117_invoice as package_117
from .test_income import IncomeCommon

CONCEPT = ('Servicio de implementación de oficina, piso 17. Segunda valorización según O.S. '
           '4500012345, año «ñandú».')


@tagged('post_install', '-at_install')
class TestCrevalPackage27Invoice(IncomeCommon):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.company.construction_invoice_product_id = cls.env['product.product'].create(
            {'name': 'SERVICIO POR VALORIZACION (test 27)', 'type': 'service'})
        cls.company.construction_invoice_text = 'Valorización N° {numero} de {obra}'
        cls.tax = cls.partida.tax_ids or cls.env['account.tax'].create({
            'name': 'IGV 18% (test 27)', 'amount': 18.0, 'amount_type': 'percent',
            'type_tax_use': 'sale', 'company_id': cls.company.id})
        cls.partida.tax_ids = cls.tax

    _valuation = package_117.TestPackage117Invoice._valuation
    _terms = package_22.TestCrevalPackage22Sale._terms
    _contract = package_22.TestCrevalPackage22Sale._contract
    _closed = package_22.TestCrevalPackage22Sale._closed

    def _confirmed(self, form='by_partida', **contract):
        return self._valuation(form, collection_days=15, guarantee_return_days=180, **contract)

    def _wizard(self, valuation):
        self.assertFalse(self.finance.has_group('base.group_system'))
        action = valuation.with_user(self.finance).action_open_invoice_preview()
        return self.env[action['res_model']].with_user(self.finance).browse(action['res_id'])

    def _bill(self, valuation, form, concept=None):
        wizard = self._wizard(valuation)
        wizard.invoice_form = form
        if concept is not None:
            wizard.concept = concept
        wizard.action_create()
        return valuation.invoice_id

    def _product_line(self, invoice):
        return invoice.invoice_line_ids.filtered(
            lambda l: l.product_id == self.company.construction_invoice_product_id)

    def test_cr209_opens_with_the_contract_form(self):
        valuation = self._confirmed()
        wizard = self._wizard(valuation)
        self.assertEqual(wizard.invoice_form, 'by_partida')
        self.assertEqual(wizard.concept, 'Valorización N° %s de %s' % (
            valuation.sequence_number, self.project.name), 'plantilla sin el fondo agregado')
        with Form(wizard) as form:
            form.invoice_form = 'manual'
            form.concept = CONCEPT
            self.assertIn(CONCEPT, form.preview_html)
            self.assertIn('%s de 500' % len(CONCEPT), form.concept_count)
            form.concept = 'x' * 501
            self.assertIn('501 caracteres', form.missing)
            form.concept = '  '
            self.assertIn('Escriba el concepto', form.missing)
            form.concept = CONCEPT
            self.assertFalse(form.missing)
            self.assertTrue(form.review_ok)

    def test_cr209_same_amounts_in_the_three_forms(self):
        valuation = self._confirmed()
        results = []
        for form in ('by_partida', 'single', 'manual'):
            invoice = self._bill(valuation, form, CONCEPT)
            self.assertEqual(valuation.invoice_form_used, form)
            self.assertEqual(valuation.invoice_concept, CONCEPT if form == 'manual' else False)
            self.assertEqual(valuation.contract_id.invoice_form, 'by_partida')
            results.append((invoice.amount_untaxed, invoice.amount_tax, invoice.amount_total,
                            [(t.date_maturity, t.amount_currency) for t in self._terms(invoice)]))
            rows = self.env['construction.valuation.invoiced'].search(
                [('invoice_id', '=', invoice.id)])
            self.assertEqual(rows.sale_line_id, valuation.line_ids.sale_line_id)
            self.assertAlmostEqual(sum(rows.mapped('amount')), valuation.amount_confirmed, 2)
            self.assertTrue(self.env['ir.attachment'].search_count([
                ('res_model', '=', 'account.move'), ('res_id', '=', invoice.id),
                ('name', 'like', 'Anexo_%')]))
            if form == 'manual':
                self.assertEqual(self._product_line(invoice).name, CONCEPT)
                self.assertTrue(any(CONCEPT in (m.body or '') and self.finance.name in m.body
                                    for m in valuation.message_ids))
            invoice.button_cancel()
        self.assertEqual(results[0], results[1])
        self.assertEqual(results[0], results[2])
        # Factura anulada: abre con lo de la anulada.
        wizard = self._wizard(valuation)
        self.assertEqual((wizard.invoice_form, wizard.concept), ('manual', CONCEPT))

    def test_cr209_empty_or_long_concept_stops(self):
        valuation = self._confirmed()
        for concept, message in (('', 'Escriba el concepto'), ('x' * 501, '501 caracteres')):
            with self.assertRaisesRegex(UserError, message):
                self._bill(valuation, 'manual', concept)
        self.assertFalse(valuation.invoice_id)

    def test_cr209_last_concept(self):
        valuation = self._confirmed()
        self.assertFalse(self._wizard(valuation).has_last_concept)
        self._bill(valuation, 'manual', CONCEPT).button_cancel()
        wizard = self._wizard(valuation)
        wizard.concept = 'Otro'
        self.assertTrue(wizard.has_last_concept)
        self.assertEqual(wizard.action_use_last_concept()['res_id'], wizard.id)
        self.assertEqual(wizard.concept, CONCEPT)

    def test_cr209_detraction_needs_the_product_type(self):
        if 'l10n_pe_detraction_type_id' not in self.env['product.product']._fields:
            self.skipTest('Sin detracciones en la base.')
        valuation = self._confirmed()
        valuation.contract_id.detraction_pct = 4.0
        product = self.company.construction_invoice_product_id
        for form in ('single', 'manual'):
            wizard = self._wizard(valuation)
            wizard.write({'invoice_form': form, 'concept': CONCEPT})
            self.assertTrue(wizard.detraction_missing)
            self.assertFalse(wizard.review_ok)
            with self.assertRaisesRegex(UserError, product.name[:15]):
                wizard.action_create()
        wizard.invoice_form = 'by_partida'
        self.assertFalse(wizard.detraction_message)
        self.assertTrue(wizard.review_ok)
        dtype = self.env['l10n_pe.detraction.type'].search([('code', '=', '030')], limit=1)
        product.l10n_pe_detraction_type_id = dtype
        self.partida_product.l10n_pe_detraction_type_id = dtype
        by_partida = self._bill(valuation, 'by_partida')
        amount = by_partida.l10n_pe_detraction_amount
        by_partida.button_cancel()
        manual = self._bill(valuation, 'manual', CONCEPT)
        self.assertEqual(manual.l10n_pe_detraction_amount, amount)

    def test_cr209_refund_returns_each_partida(self):
        valuation = self._confirmed()
        invoice = self._bill(valuation, 'manual', CONCEPT)
        invoice.with_user(self.finance).action_post()
        line = valuation.line_ids[:1]
        self.assertAlmostEqual(line.amount_invoiced, line.amount_confirmed, 2)
        refund = invoice._reverse_moves([{'invoice_date': invoice.invoice_date}])
        refund.action_post()
        self.env.invalidate_all()
        self.assertAlmostEqual(line.amount_invoiced, 0.0, 2)

    def test_cr209_template_reads_the_works_contract(self):
        """{os} en una valorización por partidas, sin contrato por hitos."""
        contract = self._contract(client_order_ref='4500012345', invoice_form='by_partida')
        valuation = self._closed(1000.0, 0.0, package_22.date(2026, 12, 31), contract)
        self.assertFalse(valuation.contract_id)
        self.company.construction_invoice_text = 'Según O.S. {os}'
        self.assertEqual(self._wizard(valuation).concept, 'Según O.S. 4500012345')

    def test_cr209_only_who_bills_opens_it(self):
        valuation = self._confirmed()
        with self.assertRaises(UserError):
            valuation.with_user(self.projects_user).action_open_invoice_preview()

    def test_cr209_concept_in_the_electronic_document(self):
        if 'account.edi.xml.ubl_pe' not in self.env or self.company.country_code != 'PE':
            self.skipTest('Sin facturación electrónica peruana en la compañía.')
        valuation = self._confirmed()
        for concept in (CONCEPT, 'ñ' * 249 + '\n' + 'á' * 250):
            invoice = self._bill(valuation, 'manual', concept)
            invoice.with_user(self.finance).action_post()
            xml, errors = self.env['account.edi.xml.ubl_pe']._export_invoice(invoice)
            self.assertFalse(errors)
            texts = etree.fromstring(xml).xpath(
                "//*[local-name()='Item']/*[local-name()='Description']/text()")
            self.assertIn(concept.replace('\n', ' '), texts)
            invoice.button_draft()
            invoice.button_cancel()

