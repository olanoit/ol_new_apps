# -*- coding: utf-8 -*-
from datetime import date

from odoo.exceptions import UserError, ValidationError
from odoo.tests import tagged
from odoo.tests.common import TransactionCase
from odoo.addons.al_account_base.tests.common import use_pe_company


@tagged('post_install', '-at_install')
class TestRetentionApplies(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        use_pe_company(cls)
        cls.company = cls.env.company
        if not (cls.company.vat and len(cls.company.vat) == 11):
            cls.company.vat = '20512528458'
        cls.company.write({
            'l10n_pe_retention_agent': True,
            'l10n_pe_retention_rate': 3.0,
            'l10n_pe_retention_min_amount': 700.0,
        })
        Account = cls.env['account.account'].with_company(cls.company)
        cls.account_exp = Account.search(
            [('account_type', '=', 'expense')], limit=1)
        cls.tax_purchase = cls.env['account.tax'].search([
            ('company_id', '=', cls.company.id),
            ('type_tax_use', '=', 'purchase'), ('amount', '=', 18.0)],
            limit=1)
        cls.journal = cls.env['account.journal'].create({
            'name': 'RET Compras Test', 'code': 'RETC', 'type': 'purchase',
            'company_id': cls.company.id, 'l10n_latam_use_documents': False})
        cls.partner = cls.env['res.partner'].create({
            'name': 'Proveedor Retención SAC', 'vat': '20131312955'})
        # En Odoo 19 un pago sin cuenta de pagos pendientes no genera asiento
        # ni concilia la factura. Una compañía nueva no la trae configurada.
        method_lines = cls.env['account.payment.method.line'].search([
            ('journal_id.company_id', '=', cls.company.id),
            ('journal_id.type', 'in', ('bank', 'cash')), ('payment_account_id', '=', False)])
        if method_lines:
            method_lines.payment_account_id = cls.env['account.account'].create({
                'name': 'Pagos pendientes (pruebas)', 'code': '104999',
                'account_type': 'asset_current', 'reconcile': True,
                'company_ids': [(6, 0, cls.company.ids)]})

    def _bill(self, price, partner=None):
        return self.env['account.move'].create({
            'move_type': 'in_invoice',
            'partner_id': (partner or self.partner).id,
            'journal_id': self.journal.id,
            'invoice_date': date(2025, 6, 10), 'date': date(2025, 6, 10),
            'ref': 'F00R-00000001',
            'invoice_line_ids': [(0, 0, {
                'name': 'Servicio', 'quantity': 1.0, 'price_unit': price,
                'account_id': self.account_exp.id,
                'tax_ids': [(6, 0, self.tax_purchase.ids)]})],
        })

    def test_applies_above_minimum(self):
        bill = self._bill(1000.0)  # total 1180 > 700
        self.assertTrue(bill.l10n_pe_retention_applies)
        # 3% de 1180 = 35.40 (estimación informativa)
        self.assertAlmostEqual(bill.l10n_pe_retention_amount, 35.40, 2)

    def test_not_applies_below_minimum(self):
        bill = self._bill(500.0)  # total 590 <= 700
        self.assertFalse(bill.l10n_pe_retention_applies)
        self.assertEqual(bill.l10n_pe_retention_amount, 0.0)

    def test_not_applies_between_agents(self):
        agent = self.env['res.partner'].create({
            'name': 'Proveedor Agente SAC', 'vat': '20512528458',
            'is_retention_agent': True})
        bill = self._bill(1000.0, partner=agent)
        self.assertFalse(bill.l10n_pe_retention_applies)

    def test_not_applies_good_contributor(self):
        self.partner.is_good_taxpayer = True
        bill = self._bill(1000.0)
        self.assertFalse(bill.l10n_pe_retention_applies)
        self.partner.is_good_taxpayer = False

    def test_not_applies_company_not_agent(self):
        self.company.l10n_pe_retention_agent = False
        bill = self._bill(1000.0)
        self.assertFalse(bill.l10n_pe_retention_applies)
        self.company.l10n_pe_retention_agent = True

    def test_not_applies_customer_invoice(self):
        move = self.env['account.move'].create({
            'move_type': 'out_invoice', 'partner_id': self.partner.id,
            'invoice_date': date(2025, 6, 10),
            'invoice_line_ids': [(0, 0, {
                'name': 'x', 'quantity': 1, 'price_unit': 5000.0,
                'account_id': self.account_exp.id})],
        })
        self.assertFalse(move.l10n_pe_retention_applies)

    # ------------------------------------------------------------------
    # Fase 1: retención en el pago (marco nativo)
    # ------------------------------------------------------------------
    def _setup_retention_tax(self):
        Account = self.env['account.account'].with_company(self.company)
        account = Account.search([('code', '=', '401141')], limit=1) or \
            Account.create({'code': '401141',
                            'name': 'IGV Retenciones por pagar Test',
                            'account_type': 'liability_current'})
        sequence = self.env['ir.sequence'].search(
            [('code', '=', 'l10n_pe.cre.test')], limit=1) or \
            self.env['ir.sequence'].create({
                'name': 'CRE Test', 'code': 'l10n_pe.cre.test',
                'prefix': 'R001-', 'padding': 8,
                'company_id': self.company.id})
        tax = self.env['account.tax'].search(
            [('company_id', '=', self.company.id),
             ('name', '=', 'Retención IGV 3% Test')], limit=1)
        if not tax:
            tax = self.env['account.tax'].create({
                'name': 'Retención IGV 3% Test', 'amount': -3.0,
                'amount_type': 'percent', 'type_tax_use': 'purchase',
                'is_withholding_tax': True,
                'withholding_sequence_id': sequence.id,
                'company_id': self.company.id})
            tax.invoice_repartition_line_ids.filtered(
                lambda l: l.repartition_type == 'tax'
            ).account_id = account
            tax.refund_repartition_line_ids.filtered(
                lambda l: l.repartition_type == 'tax'
            ).account_id = account
        self.company.l10n_pe_retention_tax_id = tax
        return tax, account

    def _register_payment(self, bill, amount=None):
        wizard = self.env['account.payment.register'].with_context(
            active_model='account.move', active_ids=bill.ids).create({})
        if amount is not None:
            wizard.amount = amount
        return wizard

    def test_payment_full_retention(self):
        tax, _account = self._setup_retention_tax()
        bill = self._bill(1000.0)  # total 1180
        bill.action_post()
        # el impuesto se inyectó sin alterar el total
        self.assertIn(tax, bill.invoice_line_ids.tax_ids)
        self.assertEqual(bill.amount_total, 1180.0)
        wizard = self._register_payment(bill)
        self.assertEqual(len(wizard.withholding_line_ids), 1)
        # 3% del pago completo
        self.assertAlmostEqual(
            wizard.withholding_line_ids.amount, 35.40, 2)
        payments = wizard._create_payments()
        self.assertAlmostEqual(
            payments._l10n_pe_retention_lines().amount, 35.40, 2)
        self.assertTrue(payments.l10n_pe_edi_retention_number)
        self.assertTrue(
            payments.l10n_pe_edi_retention_number.startswith('R001-'))

    def _action_records(self, xmlid):
        from odoo.tools.safe_eval import safe_eval
        action = self.env.ref(xmlid)
        return self.env[action.res_model].search(safe_eval(action.domain or '[]'))

    def test_retention_menu_actions(self):
        """Perú ▸ Retenciones IGV: cada lista muestra lo suyo y el pago guarda
        el importe retenido para los totales y el análisis."""
        self._setup_retention_tax()
        bill = self._bill(1000.0)
        small = self._bill(100.0)
        (bill | small).action_post()
        bills = self._action_records('al_l10n_pe_retention.action_retention_bills')
        self.assertIn(bill, bills)
        payment = self._register_payment(bill)._create_payments()
        self.assertAlmostEqual(payment.l10n_pe_retention_amount, 35.40, 2)
        self.assertIn(payment, self._action_records('al_l10n_pe_retention.action_retention_payments'))
        self.assertIn(payment, self._action_records('al_l10n_pe_retention.action_retention_analysis'))
        self.assertIn(bill, payment.reconciled_bill_ids)
        # Cada menú en su sección de la app Perú.
        ref = self.env.ref
        expected = {
            'menu_retention_bills': 'al_l10n_pe_vendors_taxes',
            'menu_retention_payments': 'al_l10n_pe_vendors_taxes',
            'menu_retention_documents': 'al_l10n_pe_vendors_taxes',
            'menu_retention_received': 'al_l10n_pe_customers_taxes',
            'menu_retention_received_line': 'al_l10n_pe_customers_taxes',
            'menu_retention_summary': 'al_l10n_pe_sunat_returns',
            'menu_retention_analysis': 'al_l10n_pe_reporting_analysis',
        }
        for menu, section in expected.items():
            self.assertEqual(ref('al_l10n_pe_retention.%s' % menu).parent_id,
                             ref('al_account_base.%s' % section), menu)

    def test_payment_partial_retention(self):
        self._setup_retention_tax()
        bill = self._bill(1000.0)
        bill.action_post()
        wizard = self._register_payment(bill, amount=590.0)  # 50%
        # 3% de cada pago parcial (590 × 3% = 17.70)
        self.assertAlmostEqual(
            wizard.withholding_line_ids.amount, 17.70, 2)

    def test_post_without_tax_raises(self):
        from odoo.exceptions import UserError
        self.company.l10n_pe_retention_tax_id = False
        bill = self._bill(1000.0)
        with self.assertRaises(UserError):
            bill.action_post()

    def test_small_bill_paid_alone_is_not_retained(self):
        """Comprendida en el régimen pero de S/ 590: pagada sola no se retiene."""
        tax, _account = self._setup_retention_tax()
        bill = self._bill(500.0)
        bill.action_post()
        self.assertTrue(bill.l10n_pe_retention_eligible)
        self.assertFalse(bill.l10n_pe_retention_applies)
        self.assertIn(tax, bill.invoice_line_ids.tax_ids)
        wizard = self._register_payment(bill)
        self.assertFalse(wizard.withholding_line_ids.filtered(lambda l: l.tax_id == tax))

    def test_outstanding_account_default(self):
        self._setup_retention_tax()
        Account = self.env['account.account'].with_company(self.company)
        outstanding = Account.search(
            [('code', '=', '104901')], limit=1) or Account.create({
                'code': '104901', 'name': 'Pagos pendientes Test',
                'account_type': 'asset_current', 'reconcile': True})
        self.company.l10n_pe_retention_outstanding_account_id = outstanding
        bill = self._bill(1000.0)
        bill.action_post()
        wizard = self._register_payment(bill)
        if not wizard.withholding_payment_account_id:
            self.assertEqual(
                wizard.withholding_outstanding_account_id, outstanding)

    def test_wizard_amount_edit_recomputes(self):
        self._setup_retention_tax()
        bill = self._bill(1000.0)
        bill.action_post()
        wizard = self._register_payment(bill, amount=295.0)  # 25%
        self.assertAlmostEqual(
            wizard.withholding_line_ids.amount, 8.85, 2)  # 3% de 295
        wizard.amount = 1180.0
        self.assertAlmostEqual(
            wizard.withholding_line_ids.amount, 35.40, 2)

    def test_wizard_line_removable(self):
        self._setup_retention_tax()
        bill = self._bill(1000.0)
        bill.action_post()
        wizard = self._register_payment(bill)
        wizard.withholding_line_ids = [(5, 0, 0)]
        payments = wizard._create_payments()
        self.assertFalse(payments.l10n_pe_edi_retention_number)

    def test_sequence_increments(self):
        self._setup_retention_tax()
        numbers = []
        for _i in range(2):
            bill = self._bill(1000.0)
            bill.action_post()
            payments = self._register_payment(bill)._create_payments()
            numbers.append(payments.l10n_pe_edi_retention_number)
        self.assertTrue(all(n and n.startswith('R001-') for n in numbers))
        self.assertNotEqual(numbers[0], numbers[1])

    def test_applies_recomputes_on_partner_flag(self):
        bill = self._bill(1000.0)
        self.assertTrue(bill.l10n_pe_retention_applies)
        self.partner.is_retention_agent = True
        self.assertFalse(bill.l10n_pe_retention_applies)
        self.partner.is_retention_agent = False
        self.assertTrue(bill.l10n_pe_retention_applies)

    def test_not_applies_boleta(self):
        bill = self._bill(1000.0)
        doc_type = self.env['l10n_latam.document.type'].search(
            [('code', '=', '03'), ('country_id.code', '=', 'PE')], limit=1)
        if not doc_type:
            self.skipTest('sin tipo de documento 03')
        bill.l10n_latam_document_type_id = doc_type
        self.assertFalse(bill.l10n_pe_retention_applies)

    def test_cre_xml_content(self):
        self._setup_retention_tax()
        bill = self._bill(1000.0)
        bill.action_post()
        payments = self._register_payment(bill)._create_payments()
        payments.action_l10n_pe_generate_cre_xml()
        attachment = self.env['ir.attachment'].search(
            [('res_model', '=', 'account.payment'),
             ('res_id', '=', payments.id),
             ('mimetype', '=', 'application/xml')],
            limit=1, order='id desc')
        xml = attachment.raw.decode('iso-8859-1')
        self.assertIn(self.company.vat, xml)
        self.assertIn(self.partner.vat, xml)
        self.assertIn(payments.l10n_pe_edi_retention_number, xml)
        self.assertIn('<sac:SUNATRetentionPercent>3', xml)
        self.assertIn('35.40', xml)

    def test_summary_excludes_other_months(self):
        self._setup_retention_tax()
        bill = self._bill(1000.0)
        bill.action_post()
        wizard = self._register_payment(bill)
        wizard.payment_date = date(2025, 6, 15)
        wizard._create_payments()
        summary = self.env['l10n_pe.retention.summary.wizard'].create({
            'year': 2025, 'month': '07'})
        # Un mes sin retenciones avisa en vez de devolver un archivo vacío
        # que el formulario no llega a mostrar.
        with self.assertRaises(UserError):
            summary.action_export()
        self.assertFalse(summary.file_data)

    def test_summary_requires_retention_tax(self):
        self.company.l10n_pe_retention_tax_id = False
        summary = self.env['l10n_pe.retention.summary.wizard'].create({
            'year': 2025, 'month': '06'})
        with self.assertRaises(UserError):
            summary.action_export()

    def test_summary_defaults_to_previous_month(self):
        from odoo.addons.al_l10n_pe_retention.wizards.retention_summary_wizard \
            import _previous_month
        self.assertEqual(_previous_month(date(2026, 9, 14)), (2026, 8))
        self.assertEqual(_previous_month(date(2026, 1, 5)), (2025, 12))

    def test_retention_received_reset_draft(self):
        self.test_retention_received()
        received = self.env['l10n_pe.retention.received'].search(
            [('name', '=', 'R002-00000077')], limit=1)
        invoice = received.line_ids.move_id
        received.action_draft()
        self.assertEqual(received.state, 'draft')
        self.assertFalse(received.entry_id)
        self.assertAlmostEqual(invoice.amount_residual, 2360.0, 2)

    # ------------------------------------------------------------------
    # Fase 2: retenciones sufridas (ventas)
    # ------------------------------------------------------------------
    def test_retention_received(self):
        Account = self.env['account.account'].with_company(self.company)
        account = Account.search([('code', '=', '401142')], limit=1) or \
            Account.create({'code': '401142',
                            'name': 'IGV Retenciones sufridas Test',
                            'account_type': 'asset_current',
                            'reconcile': False})
        self.company.l10n_pe_retention_received_account_id = account
        acc_inc = Account.search([('account_type', '=', 'income')], limit=1)
        journal_sale = self.env['account.journal'].create({
            'name': 'RET Ventas Test', 'code': 'RETV', 'type': 'sale',
            'company_id': self.company.id,
            'l10n_latam_use_documents': False})
        invoice = self.env['account.move'].create({
            'move_type': 'out_invoice', 'partner_id': self.partner.id,
            'journal_id': journal_sale.id,
            'invoice_date': date(2025, 6, 10),
            'invoice_line_ids': [(0, 0, {
                'name': 'Venta', 'quantity': 1, 'price_unit': 2000.0,
                'account_id': acc_inc.id,
                'tax_ids': [(6, 0, self.env['account.tax'].search(
                    [('company_id', '=', self.company.id),
                     ('type_tax_use', '=', 'sale'),
                     ('amount', '=', 18.0)], limit=1).ids)]})],
        })
        invoice.action_post()
        residual_before = invoice.amount_residual
        received = self.env['l10n_pe.retention.received'].create({
            'name': 'R002-00000077', 'date': date(2025, 6, 20),
            'partner_id': self.partner.id,
            'line_ids': [(0, 0, {'move_id': invoice.id, 'amount': 70.80})]})
        self.assertEqual((received.l10n_pe_series, received.l10n_pe_number),
                         ('R002', '00000077'))
        received.action_post()
        self.assertEqual(received.state, 'posted')
        self.assertTrue(received.entry_id)
        self.assertEqual(received.entry_id.state, 'posted')
        self.assertAlmostEqual(
            invoice.amount_residual, residual_before - 70.80, 2)
        debit_line = received.entry_id.line_ids.filtered(
            lambda l: l.debit > 0)
        self.assertEqual(debit_line.account_id, account)

    # ------------------------------------------------------------------
    # Fase 4: resumen 626
    # ------------------------------------------------------------------
    def test_summary_626(self):
        self._setup_retention_tax()
        bill = self._bill(1000.0)
        bill.action_post()
        wizard = self._register_payment(bill)
        wizard.payment_date = date(2025, 6, 15)
        wizard._create_payments()
        summary = self.env['l10n_pe.retention.summary.wizard'].create({
            'year': 2025, 'month': '06'})
        summary.action_export()
        import base64
        content = summary.file_data.content.decode()
        row = next(l.split('|') for l in content.split('\r\n')
                   if self.partner.vat in l)
        self.assertEqual(len(row), 7)
        self.assertEqual(row[2], 'F00R-00000001')
        self.assertEqual(row[6], '35.40')
        # Con documentos LATAM va la serie y el número, sin el prefijo del
        # tipo que Odoo pone en el nombre («F F002-…»).
        from types import SimpleNamespace
        Wizard = type(self.env['l10n_pe.retention.summary.wizard'])
        fake = SimpleNamespace(_fields={'l10n_latam_use_documents': None}, l10n_latam_use_documents=True,
                               l10n_latam_document_number='F002-00004521', ref='', name='F F002-00004521')
        self.assertEqual(Wizard._l10n_pe_document_number(fake), 'F002-00004521')
        self.assertEqual(summary.retention_count, 1)
        self.assertAlmostEqual(summary.retention_total, 35.40, 2)

    def test_not_applies_with_detraction(self):
        if 'l10n_pe.detraction.type' not in self.env:
            self.skipTest('al_l10n_pe_detraction no instalado')
        dtype = self.env.ref('al_l10n_pe_detraction.detraction_037')
        product = self.env['product.product'].create({
            'name': 'Servicio SPOT Ret Test', 'type': 'service',
            'l10n_pe_detraction_type_id': dtype.id})
        bill = self.env['account.move'].create({
            'move_type': 'in_invoice', 'partner_id': self.partner.id,
            'journal_id': self.journal.id,
            'invoice_date': date(2025, 6, 10), 'date': date(2025, 6, 10),
            'ref': 'F00R-00000002',
            'invoice_line_ids': [(0, 0, {
                'name': product.name, 'product_id': product.id,
                'quantity': 1.0, 'price_unit': 1000.0,
                'account_id': self.account_exp.id,
                'tax_ids': [(6, 0, self.tax_purchase.ids)]})],
        })
        self.assertTrue(bill.l10n_pe_detraction_applies)
        self.assertFalse(bill.l10n_pe_retention_applies)

    # ------------------------------------------------------------------
    # Correcciones de la auditoría (19.0.8)
    # ------------------------------------------------------------------
    def test_not_applies_without_igv(self):
        """Una compra sin IGV (exonerada, inafecta) no sufre retención."""
        bill = self._bill(1000.0)
        bill.invoice_line_ids.tax_ids = False
        self.assertFalse(bill.l10n_pe_retention_applies)

    def test_not_applies_fee_receipt(self):
        """El recibo por honorarios (02) está fuera del régimen."""
        bill = self._bill(1000.0)
        doc_type = self.env['l10n_latam.document.type'].search(
            [('code', '=', '02'), ('country_id.code', '=', 'PE')], limit=1)
        if not doc_type:
            self.skipTest('sin tipo de documento 02')
        bill.l10n_latam_document_type_id = doc_type
        self.assertFalse(bill.l10n_pe_retention_applies)

    def test_posted_bill_keeps_flag_after_partner_update(self):
        """El padrón no reescribe la marca de una factura ya publicada."""
        self._setup_retention_tax()
        bill = self._bill(1000.0)
        bill.action_post()
        self.assertTrue(bill.l10n_pe_retention_applies)
        self.partner.is_good_taxpayer = True
        self.assertTrue(bill.l10n_pe_retention_applies)
        self.partner.is_good_taxpayer = False

    def test_rate_must_match_the_tax(self):
        from odoo.exceptions import ValidationError
        self._setup_retention_tax()
        with self.assertRaises(ValidationError):
            self.company.l10n_pe_retention_rate = 6.0

    def _cre_xml(self, payment):
        payment.action_l10n_pe_generate_cre_xml()
        attachment = self.env['ir.attachment'].search(
            [('res_model', '=', 'account.payment'),
             ('res_id', '=', payment.id),
             ('mimetype', '=', 'application/xml')],
            limit=1, order='id desc')
        return attachment.raw.decode('iso-8859-1')

    def test_cre_xml_one_document_per_invoice(self):
        """Un pago de dos facturas reparte pago y retención entre ellas."""
        self._setup_retention_tax()
        bills = self._bill(1000.0) | self._bill(1000.0)
        bills.action_post()
        wizard = self.env['account.payment.register'].with_context(
            active_model='account.move', active_ids=bills.ids).create(
                {'group_payment': True})
        payment = wizard._create_payments()
        self.assertEqual(len(payment), 1)
        xml = self._cre_xml(payment)
        self.assertEqual(xml.count('<sac:SUNATRetentionDocumentReference>'), 2)
        self.assertEqual(
            xml.count('<cbc:PaidAmount currencyID="PEN">1180.00</cbc:PaidAmount>'), 2)
        self.assertEqual(xml.count(
            '<sac:SUNATRetentionAmount currencyID="PEN">35.40'
            '</sac:SUNATRetentionAmount>'), 2)
        self.assertIn('<cbc:TotalInvoiceAmount currencyID="PEN">70.80'
                      '</cbc:TotalInvoiceAmount>', xml)

    def test_cre_xml_foreign_currency(self):
        """Factura en dólares: importes del documento en USD, retención en
        soles y tipo de cambio en el XML."""
        self._setup_retention_tax()
        usd = self.env.ref('base.USD')
        usd.active = True
        Rate = self.env['res.currency.rate']
        rate_vals = {'currency_id': usd.id, 'name': date(2025, 6, 1),
                     'company_id': self.company.root_id.id}
        rate = Rate.search([(k, '=', v) for k, v in rate_vals.items()])
        if rate:
            rate.rate = 1 / 3.75
        else:
            Rate.create(dict(rate_vals, rate=1 / 3.75))
        bill = self._bill(1000.0)
        bill.currency_id = usd
        bill.action_post()
        wizard = self._register_payment(bill)
        wizard.payment_date = date(2025, 6, 15)
        payment = wizard._create_payments()
        xml = self._cre_xml(payment)
        self.assertIn('<cbc:PaidAmount currencyID="USD">1180.00', xml)
        self.assertIn('<cbc:SourceCurrencyCode>USD</cbc:SourceCurrencyCode>', xml)
        # 35.40 USD × 3.75 = 132.75 soles
        self.assertIn('<sac:SUNATRetentionAmount currencyID="PEN">132.75', xml)

    def test_summary_626_one_row_per_invoice(self):
        self._setup_retention_tax()
        bills = self._bill(1000.0) | self._bill(1000.0)
        bills.action_post()
        wizard = self.env['account.payment.register'].with_context(
            active_model='account.move', active_ids=bills.ids).create(
                {'group_payment': True})
        wizard.payment_date = date(2025, 6, 15)
        wizard._create_payments()
        summary = self.env['l10n_pe.retention.summary.wizard'].create({
            'year': 2025, 'month': '06'})
        summary.action_export()
        self.assertEqual(summary.retention_count, 2)
        self.assertAlmostEqual(summary.retention_total, 70.80, 2)

    # ------------------------------------------------------------------
    # Retenciones sufridas: validaciones
    # ------------------------------------------------------------------
    def _received(self, amount=70.80, name='R002-00000099'):
        Account = self.env['account.account'].with_company(self.company)
        account = Account.search([('code', '=', '401142')], limit=1) or \
            Account.create({'code': '401142',
                            'name': 'IGV Retenciones sufridas Test',
                            'account_type': 'asset_current',
                            'reconcile': False})
        self.company.l10n_pe_retention_received_account_id = account
        acc_inc = Account.search([('account_type', '=', 'income')], limit=1)
        journal_sale = self.env['account.journal'].search(
            [('code', '=', 'RETV'), ('company_id', '=', self.company.id)],
            limit=1) or self.env['account.journal'].create({
                'name': 'RET Ventas Test', 'code': 'RETV', 'type': 'sale',
                'company_id': self.company.id,
                'l10n_latam_use_documents': False})
        invoice = self.env['account.move'].create({
            'move_type': 'out_invoice', 'partner_id': self.partner.id,
            'journal_id': journal_sale.id,
            'invoice_date': date(2025, 6, 10),
            'invoice_line_ids': [(0, 0, {
                'name': 'Venta', 'quantity': 1, 'price_unit': 2000.0,
                'account_id': acc_inc.id})],
        })
        invoice.action_post()
        return self.env['l10n_pe.retention.received'].create({
            'name': name, 'date': date(2025, 6, 20),
            'partner_id': self.partner.id,
            'line_ids': [(0, 0, {'move_id': invoice.id, 'amount': amount})]})

    def test_retention_received_requires_positive_amount(self):
        received = self._received(amount=0.0)
        with self.assertRaises(UserError):
            received.action_post()

    def test_retention_received_requires_sale_invoice(self):
        received = self._received()
        bill = self._bill(1000.0)
        bill.action_post()
        received.line_ids.move_id = bill
        with self.assertRaises(UserError):
            received.action_post()

    def test_retention_received_is_unique(self):
        from psycopg2 import IntegrityError
        from odoo.tools import mute_logger
        received = self._received(name='R002-00000100')
        with mute_logger('odoo.sql_db'), self.assertRaises(IntegrityError):
            received.copy({'name': 'R002-00000100'})
            self.env.flush_all()

    def test_retention_received_posted_cannot_be_deleted(self):
        received = self._received(name='R002-00000101')
        received.action_post()
        with self.assertRaises(UserError):
            received.unlink()

    def test_retention_received_several_invoices(self):
        """Un CRE del cliente que cubre dos facturas: un asiento, un cargo al
        IGV retenido por el total y cada factura rebajada en lo suyo."""
        first = self._received(amount=70.80, name='R002-00000200')
        second = self._received(amount=35.40, name='R002-00000201')
        invoice_2 = second.line_ids.move_id
        second.unlink()
        first.write({'l10n_pe_series': 'E001', 'l10n_pe_number': '00000055',
                     'line_ids': [(0, 0, {'move_id': invoice_2.id, 'amount': 35.40})]})
        self.assertEqual(first.name, 'E001-00000055')
        self.assertAlmostEqual(first.amount, 106.20, 2)
        invoice_1 = first.line_ids.move_id - invoice_2
        before = (invoice_1.amount_residual, invoice_2.amount_residual)
        first.action_post()
        debit = first.entry_id.line_ids.filtered(lambda l: l.debit > 0)
        self.assertAlmostEqual(debit.debit, 106.20, 2)
        self.assertAlmostEqual(invoice_1.amount_residual, before[0] - 70.80, 2)
        self.assertAlmostEqual(invoice_2.amount_residual, before[1] - 35.40, 2)
        self.assertAlmostEqual(invoice_2.l10n_pe_retention_received_amount, 35.40, 2)
        lines = self.env['l10n_pe.retention.received.line'].search(
            [('retention_id', '=', first.id)])
        self.assertEqual(lines.move_id, first.line_ids.move_id)

    def test_retention_received_multicompany_rule(self):
        rule = self.env.ref(
            'al_l10n_pe_retention.rule_retention_received_company')
        self.assertIn('company_ids', rule.domain)  # Odoo 20: ir.access.domain
        self.assertTrue(self.env['l10n_pe.retention.received']
                        ._check_company_auto)

    def test_retention_received_form_saves_series_and_number(self):
        """Desde el formulario: el N.º de comprobante es de solo lectura y se
        arma con serie y número. Sin force_save no llegaba al guardar y el
        registro fallaba por campo obligatorio vacío."""
        from odoo.tests import Form
        invoice = self._received(name='R002-00000300').line_ids.move_id
        form = Form(self.env['l10n_pe.retention.received'])
        form.partner_id = self.partner
        form.l10n_pe_series = 'r001'
        form.l10n_pe_number = '123'
        with form.line_ids.new() as line:
            line.move_id = invoice
            line.amount = 10.0
        received = form.save()
        self.assertEqual(received.name, 'R001-00000123')

    def _branch(self):
        branch = self.env['res.company'].create({
            'name': 'Sucursal retención', 'parent_id': self.company.id,
            'country_id': self.company.country_id.id})
        self.env.user.company_ids |= branch
        return branch

    def test_branch_uses_root_agent(self):
        """El agente es del RUC: la sucursal hereda la configuración y su
        factura retiene sin configurar nada en ella."""
        branch = self._branch()
        self.assertTrue(branch.l10n_pe_retention_agent)
        self.assertEqual(branch.l10n_pe_retention_min_amount, 700.0)
        journal = self.env['account.journal'].create({
            'name': 'RET Compras sucursal', 'code': 'RETS', 'type': 'purchase',
            'company_id': branch.id, 'l10n_latam_use_documents': False})
        # La sucursal de prueba no trae los valores por defecto del plan.
        self.partner.with_company(branch).property_account_payable_id = \
            self.partner.with_company(self.company).property_account_payable_id
        bill =self.env['account.move'].with_company(branch).create({
            'move_type': 'in_invoice', 'partner_id': self.partner.id,
            'journal_id': journal.id,
            'invoice_date': date(2025, 6, 10), 'date': date(2025, 6, 10),
            'ref': 'F00S-00000001',
            'invoice_line_ids': [(0, 0, {
                'name': 'Servicio', 'quantity': 1.0, 'price_unit': 1000.0,
                'account_id': self.account_exp.id,
                'tax_ids': [(6, 0, self.tax_purchase.ids)]})],
        })
        self.assertEqual(bill.company_id, branch)
        self.assertTrue(bill.l10n_pe_retention_applies)
        self.assertAlmostEqual(bill.l10n_pe_retention_amount, 35.40, 2)

    def test_branch_follows_root_changes(self):
        """Un cambio en la raíz llega a la sucursal, y la sucursal no puede
        tener un valor distinto."""
        branch = self._branch()
        self.company.l10n_pe_retention_min_amount = 800.0
        self.assertEqual(branch.l10n_pe_retention_min_amount, 800.0)
        with self.assertRaises(ValidationError):
            branch.l10n_pe_retention_agent = False
        self.company.l10n_pe_retention_min_amount = 700.0


@tagged('post_install', '-at_install')
class TestRetentionSequencePrefix(TransactionCase):
    """El hook pasa la serie nativa RRR1- a R001- solo si no se emitió ningún CRE."""

    def test_native_prefix_replaced_while_unused(self):
        from odoo.addons.al_l10n_pe_retention.hooks import _l10n_pe_retention_set_prefix
        use_pe_company(self)
        ChartTemplate = self.env['account.chart.template'].with_company(self.env.company)
        sequence = ChartTemplate.ref('l10n_pe_edi_withholding_sunat_sequence', raise_if_not_found=False)
        if not sequence:
            self.skipTest('la compañía no tiene la secuencia del CRE')
        sequence.write({'prefix': 'RRR1-', 'number_next_actual': 5})
        _l10n_pe_retention_set_prefix(ChartTemplate)
        self.assertEqual(sequence.prefix, 'RRR1-', 'con CRE emitidos no se cambia la serie')
        sequence.number_next_actual = 1
        _l10n_pe_retention_set_prefix(ChartTemplate)
        self.assertEqual(sequence.prefix, 'R001-')
