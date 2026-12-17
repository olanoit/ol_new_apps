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
