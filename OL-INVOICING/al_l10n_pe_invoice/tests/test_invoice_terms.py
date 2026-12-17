# -*- coding: utf-8 -*-
from odoo.addons.account.tests.common import AccountTestInvoicingCommon
from odoo.tests import tagged


@tagged('post_install', 'post_install_l10n', '-at_install')
class TestCpeInvoiceTerms(AccountTestInvoicingCommon):
    """El comprobante A4 imprime los términos y condiciones en su sección."""

    @classmethod
    @AccountTestInvoicingCommon.setup_country('pe')
    def setUpClass(cls):
        super().setUpClass()
        cls.env.company.vat = '20512528458'
        cls.company_data['default_journal_sale'].l10n_latam_use_documents = True
        cls.partner_a.write({
            'vat': '20557912879',
            'l10n_latam_identification_type_id': cls.env.ref('l10n_pe.it_RUC').id,
        })
        cls.invoice = cls.init_invoice('out_invoice', products=cls.product_a)

    def _html(self):
        return self.env['ir.actions.report']._render_qweb_html(
            'al_l10n_pe_invoice.report_cpe_invoice_a4_main', self.invoice.ids)[0].decode()

    def test_terms_section_printed(self):
        self.invoice.narration = '<p>Garantía de 12 meses.</p><p>No se aceptan devoluciones.</p>'
        html = self._html()
        self.assertIn('cpe-terms', html)
        self.assertIn('Términos y condiciones', html)
        self.assertIn('Garantía de 12 meses.', html)
        self.assertIn('No se aceptan devoluciones.', html)

    def test_no_section_without_terms(self):
        self.invoice.narration = '<p><br></p>'
        self.assertNotIn('cpe-terms', self._html())
        self.invoice.narration = False
        self.assertNotIn('cpe-terms', self._html())

    def test_company_default_terms(self):
        """Con los términos por defecto activos, la factura nueva los trae."""
        self.env['ir.config_parameter'].sudo().set_param('account.use_invoice_terms', True)
        self.env.company.write({'terms_type': 'plain', 'invoice_terms': '<p>Pago a 30 días.</p>'})
        invoice = self.init_invoice('out_invoice', products=self.product_a)
        html = self.env['ir.actions.report']._render_qweb_html(
            'al_l10n_pe_invoice.report_cpe_invoice_a4_main', invoice.ids)[0].decode()
        self.assertIn('Pago a 30 días.', html)


@tagged('post_install', 'post_install_l10n', '-at_install')
class TestCpePrintOptions(AccountTestInvoicingCommon):
    """Ajustes ▸ Perú ▸ Comprobantes electrónicos ▸ Datos que se imprimen."""

    @classmethod
    @AccountTestInvoicingCommon.setup_country('pe')
    def setUpClass(cls):
        super().setUpClass()
        cls.env.company.vat = '20512528458'
        cls.company_data['default_journal_sale'].l10n_latam_use_documents = True
        cls.partner_a.write({
            'vat': '20557912879',
            'l10n_latam_identification_type_id': cls.env.ref('l10n_pe.it_RUC').id,
        })
        cls.product_a.default_code = 'COD-TERMS-01'
        cls.env.company.partner_id.bank_ids = [(0, 0, {'acc_number': '191-7777777-0-01'})]
        cls.invoice = cls.init_invoice('out_invoice', products=cls.product_a)
        cls.invoice.write({
            'narration': '<p>Garantía de 12 meses.</p>',
            'l10n_pe_gloss': 'Servicio de mantenimiento de diciembre',
            'invoice_user_id': cls.env.user.id,
            'invoice_payment_term_id': cls.env.ref('account.account_payment_term_30days').id,
        })

    def _html(self, name='al_l10n_pe_invoice.report_cpe_invoice_a4_main'):
        return self.env['ir.actions.report']._render_qweb_html(name, self.invoice.ids)[0].decode()

    def test_all_enabled_by_default(self):
        company = self.env.company
        for field in ('cpe_print_terms', 'cpe_print_gloss', 'cpe_print_bank_accounts',
                      'cpe_print_product_code', 'cpe_print_sale_order', 'cpe_print_customer_po',
                      'cpe_print_salesperson', 'cpe_print_payment_term'):
            self.assertTrue(company[field], field)
        html = self._html()
        for text in ('Garantía de 12 meses.', 'Servicio de mantenimiento de diciembre',
                     '191-7777777-0-01', '>Código<', 'Vendedor', 'Condición'):
            self.assertIn(text, html)

    def test_disable_each_option(self):
        cases = {
            'cpe_print_terms': 'Garantía de 12 meses.',
            'cpe_print_gloss': 'Servicio de mantenimiento de diciembre',
            'cpe_print_bank_accounts': '191-7777777-0-01',
            'cpe_print_product_code': '>Código<',
            'cpe_print_salesperson': 'Vendedor',
            'cpe_print_payment_term': 'Condición',
        }
        for field, text in cases.items():
            with self.subTest(field=field):
                self.env.company[field] = False
                self.assertNotIn(text, self._html())
                self.env.company[field] = True

    def test_detail_columns_without_code(self):
        self.env.company.cpe_print_product_code = False
        html = self._html()
        self.assertNotIn('>Código<', html)
        # Las filas en blanco y la fila de totales usan el nuevo número de columnas.
        self.assertIn('colspan="6"', html)

    def test_ticket_gloss_and_terms(self):
        name = 'al_l10n_pe_invoice.report_cpe_ticket_main'
        html = self._html(name)
        self.assertIn('Servicio de mantenimiento de diciembre', html)
        self.assertIn('Garantía de 12 meses.', html)
        self.env.company.write({'cpe_print_gloss': False, 'cpe_print_terms': False})
        html = self._html(name)
        self.assertNotIn('Servicio de mantenimiento de diciembre', html)
        self.assertNotIn('Garantía de 12 meses.', html)

    def test_settings(self):
        self.env['res.config.settings'].create({'cpe_print_terms': False, 'cpe_print_gloss': False}).execute()
        self.assertFalse(self.env.company.cpe_print_terms)
        self.assertFalse(self.env.company.cpe_print_gloss)

    def test_native_invoice_report(self):
        """«PDF de la factura» (nativo): glosa y términos según sus casillas."""
        name = 'account.report_invoice_with_payments'
        html = self._html(name)
        self.assertIn('Servicio de mantenimiento de diciembre', html)
        self.assertIn('Garantía de 12 meses.', html)
        self.env.company.write({'cpe_print_gloss': False, 'cpe_print_terms': False})
        html = self._html(name)
        self.assertNotIn('Servicio de mantenimiento de diciembre', html)
        self.assertNotIn('Garantía de 12 meses.', html)
