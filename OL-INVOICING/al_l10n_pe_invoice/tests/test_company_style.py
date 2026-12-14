# -*- coding: utf-8 -*-
"""Paquete 14 de CREVAL, CR-122: el comprobante A4 con el diseño de la compañía."""
import base64

from lxml import html

from odoo.addons.account.tests.common import AccountTestInvoicingCommon
from odoo.tests import new_test_user, tagged


@tagged('post_install', 'post_install_l10n', '-at_install')
class TestCpeCompanyStyle(AccountTestInvoicingCommon):

    @classmethod
    @AccountTestInvoicingCommon.setup_country('pe')
    def setUpClass(cls):
        super().setUpClass()
        cls.company = cls.env.company
        cls.company.vat = '20512528458'
        cls.company_data['default_journal_sale'].l10n_latam_use_documents = True
        ruc = cls.env.ref('l10n_pe.it_RUC').id
        cls.partner_a.write({'vat': '20557912879', 'l10n_latam_identification_type_id': ruc})
        cls.billing = new_test_user(
            cls.env, 'cpe_style', groups='account.group_account_invoice',
            company_id=cls.company.id, company_ids=[(6, 0, cls.company.ids)])
        cls.invoice = cls.init_invoice('out_invoice', products=cls.product_a)
        cls.ticket = cls.init_invoice('out_invoice', products=cls.product_a)
        cls.ticket.l10n_latam_document_type_id = cls.env.ref('l10n_pe.document_type02')
        cls.refund = cls.init_invoice('out_refund', products=cls.product_a)

    def _style(self):
        """Las reglas del comprobante de la compañía en la hoja de estilos."""
        text = base64.b64decode(self.company._get_asset_style_b64()).decode()
        mark = '.cpe-a4.cpe-company-%s {' % self.company.id
        return text.partition(mark)[2].partition('.o_company_')[0]

    def _classes(self, move, report='report_cpe_invoice_a4_main'):
        content = self.env['ir.actions.report'].with_user(self.billing)._render_qweb_html(
            'al_l10n_pe_invoice.%s' % report, move.ids)[0]
        return [node.get('class') for node in html.fromstring(content).xpath(
            "//div[contains(@class, 'cpe-')]")]

    def test_with_design(self):
        self.company.write({'font': 'Montserrat', 'primary_color': '#003865'})
        style = self._style()
        self.assertIn('font-family: Montserrat', style)
        self.assertIn('background-color: #003865', style)
        for move in self.invoice + self.ticket + self.refund:
            self.assertIn('article cpe-a4 cpe-company-%s' % self.company.id, self._classes(move))

    def test_without_design(self):
        self.company.primary_color = False
        self.assertFalse(self._style())

    def test_ticket_does_not_change(self):
        self.company.write({'font': 'Montserrat', 'primary_color': '#003865'})
        classes = self._classes(self.invoice, 'report_cpe_ticket_main')
        self.assertTrue(classes)
        self.assertFalse([name for name in classes if 'cpe-company' in name])

    def test_assets_compile(self):
        """La hoja de estilos de los reportes se compila con las reglas."""
        self.company.write({'font': 'Montserrat', 'primary_color': '#003865'})
        bundle = self.env['ir.qweb']._get_asset_bundle('web.report_assets_common', css=True, js=False)
        css = bundle.css().raw.decode()
        self.assertIn('.cpe-a4.cpe-company-%s' % self.company.id, css)
        self.assertFalse(bundle.css_errors)

    def test_style_is_written_when_the_module_is_updated(self):
        """Al cargar el módulo la hoja guardada ya lleva las reglas, aunque nadie
        haya vuelto a guardar el diseño."""
        self.company.write({'font': 'Montserrat', 'primary_color': '#003865'})
        attachment = self.env.ref('web.asset_styles_company_report').sudo()
        attachment.datas = base64.b64encode(b'/* anterior */')
        self.env['res.company']._register_hook()
        self.assertIn('.cpe-company-%s' % self.company.id,
                      base64.b64decode(attachment.datas).decode())
