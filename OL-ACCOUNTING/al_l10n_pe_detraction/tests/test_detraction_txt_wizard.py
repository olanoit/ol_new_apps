# -*- coding: utf-8 -*-
"""Asistente de depósito masivo de detracciones."""
import base64
from datetime import date

from odoo.exceptions import UserError
from odoo.tests import tagged
from odoo.addons.account.tests.common import AccountTestInvoicingCommon

from odoo.addons.al_l10n_pe_detraction.services import bn_txt

RUC_COMPANY = '20512528458'
RUC_SUPPLIER = '20601034809'
RUC_CUSTOMER = '20131312955'
BN_ACCOUNT = '00071234567'


@tagged('post_install', '-at_install')
class TestDetractionTxtWizard(AccountTestInvoicingCommon):

    @classmethod
    @AccountTestInvoicingCommon.setup_country('pe')
    def setUpClass(cls):
        super().setUpClass()
        cls.company = cls.company_data['company']
        cls.company.vat = RUC_COMPANY
        cls.company.partner_id.name = 'SERVICIOS ANDINOS DEL SUR S.A.C.'
        cls.company.partner_id.l10n_pe_detraction_account = BN_ACCOUNT
        cls.detraction_type = cls.env['l10n_pe.detraction.type'].search(
            [], limit=1)
        cls.supplier = cls.env['res.partner'].create({
            'name': 'PROVEEDOR SPOT S.A.C.',
            'vat': RUC_SUPPLIER,
            'country_id': cls.env.ref('base.pe').id,
            'l10n_latam_identification_type_id': cls.env.ref('l10n_pe.it_RUC').id,
            'l10n_pe_detraction_account': BN_ACCOUNT,
        })
        cls.product = cls.env['product.product'].create({'name': 'Servicio SPOT'})
        cls.product.product_tmpl_id.l10n_pe_detraction_type_id = \
            cls.detraction_type.id
        cls.purchase_tax = cls.env['account.tax'].search([
            ('company_id', '=', cls.company.id),
            ('type_tax_use', '=', 'purchase'),
            ('amount', '=', 18),
        ], limit=1)

    _sequence = 0

    def _create_bill(self, price=5000.0, post=True):
        doc_type = self.env['l10n_latam.document.type'].search(
            [('code', '=', '01'),
             ('country_id', '=', self.env.ref('base.pe').id)], limit=1)
        type(self)._sequence += 1
        bill = self.env['account.move'].with_company(self.company).create({
            'move_type': 'in_invoice',
            'partner_id': self.supplier.id,
            'invoice_date': date(2026, 3, 9),
            'date': date(2026, 3, 9),
            'l10n_latam_document_type_id': doc_type.id,
            'l10n_latam_document_number': 'F001-%08d' % self._sequence,
            'invoice_line_ids': [(0, 0, {
                'product_id': self.product.id,
                'quantity': 1,
                'price_unit': price,
                'tax_ids': [(6, 0, self.purchase_tax.ids)]
                if self.purchase_tax else False,
            })],
        })
        if post:
            bill.action_post()
        return bill

    def _wizard(self, **kwargs):
        values = {
            'company_id': self.company.id,
            'mode': 'acquirer',
            'batch_number': '260001',
            'date_from': date(2026, 3, 1),
            'date_to': date(2026, 3, 31),
        }
        values.update(kwargs)
        return self.env['l10n_pe.detraction.txt.wizard'].with_company(
            self.company).create(values)

    def _content(self, wizard):
        return base64.b64decode(wizard.file_data).decode('latin-1')

    # ------------------------------------------------------------------
    # Generación
    # ------------------------------------------------------------------
    def test_generates_valid_file(self):
        self._create_bill()
        wizard = self._wizard()
        wizard.action_generate()
        content = self._content(wizard)
        self.assertEqual(bn_txt.check_structure(content), [],
                         'el archivo debe cumplir la estructura del banco')
        lines = [line for line in content.split('\r\n') if line]
        self.assertEqual(len(lines), 2, 'cabecera más un detalle')
        self.assertEqual(len(lines[0]), 68)
        self.assertEqual(len(lines[1]), 107)

    def test_header_totals_the_deposits(self):
        bill_a = self._create_bill()
        bill_b = self._create_bill()
        wizard = self._wizard()
        wizard.action_generate()
        header = self._content(wizard).split('\r\n')[0]
        total = (bill_a.l10n_pe_detraction_amount
                 + bill_b.l10n_pe_detraction_amount)
        self.assertEqual(header[53:68], bn_txt.amount(total),
                         'la cabecera totaliza los depósitos del lote')

    def test_acquirer_and_supplier_modes(self):
        self._create_bill()
        acquirer = self._wizard(mode='acquirer')
        acquirer.action_generate()
        self.assertEqual(self._content(acquirer)[0], '*')

        supplier = self._wizard(mode='supplier', batch_number='260002')
        # En modalidad proveedor se depositan las ventas propias; sin ventas
        # con detracción el asistente avisa en vez de generar un archivo vacío.
        with self.assertRaises(UserError):
            supplier.action_generate()

    def _create_invoice(self, price=5000.0):
        """Factura de venta con detracción al cliente ``self.customer``.

        La factura electrónica exige que la compañía tenga su cuenta en el
        Banco de la Nación para publicar una venta con detracción."""
        national_bank = self.env.ref('l10n_pe.peruvian_national_bank')
        if not self.company.bank_ids.filtered(
                lambda b: b.bank_id == national_bank):
            self.env['res.partner.bank'].create({
                'partner_id': self.company.partner_id.id,
                'bank_id': national_bank.id,
                'acc_number': BN_ACCOUNT,
                # En v19 la factura rechaza una cuenta propia «no de confianza».
                'allow_out_payment': True,
            })
        doc_type = self.env['l10n_latam.document.type'].search(
            [('code', '=', '01'),
             ('country_id', '=', self.env.ref('base.pe').id)], limit=1)
        sale_tax = self.env['account.tax'].search([
            ('company_id', '=', self.company.id),
            ('type_tax_use', '=', 'sale'),
            ('amount', '=', 18),
        ], limit=1)
        invoice = self.env['account.move'].with_company(self.company).create({
            'move_type': 'out_invoice',
            'partner_id': self.customer.id,
            'invoice_date': date(2026, 3, 12),
            'date': date(2026, 3, 12),
            'l10n_latam_document_type_id': doc_type.id,
            'invoice_line_ids': [(0, 0, {
                'product_id': self.product.id,
                'quantity': 1,
                'price_unit': price,
                'tax_ids': [(6, 0, sale_tax.ids)] if sale_tax else False,
            })],
        })
        invoice.action_post()
        return invoice

    def test_supplier_mode_identifies_each_customer(self):
        """Modalidad proveedor: cabecera con la empresa, detalle con el cliente
        adquiriente y depósito en la cuenta propia."""
        self.customer = self.env['res.partner'].create({
            'name': 'CLIENTE ADQUIRIENTE S.A.C.',
            'vat': RUC_CUSTOMER,
            'country_id': self.env.ref('base.pe').id,
            'l10n_latam_identification_type_id': self.env.ref('l10n_pe.it_RUC').id,
        })
        invoice = self._create_invoice()
        self.assertTrue(invoice.l10n_pe_detraction_applies)
        wizard = self._wizard(mode='supplier', batch_number='260003')
        wizard.action_generate()
        lines = [line for line in self._content(wizard).split('\r\n') if line]
        header, detail = lines[0], lines[1]
        self.assertEqual(header[0], 'P')
        self.assertEqual(header[1:12], RUC_COMPANY)
        self.assertEqual(detail[0], '6')
        self.assertEqual(detail[1:12], RUC_CUSTOMER,
                         'cada línea identifica al cliente, no a la empresa')
        self.assertEqual(detail[59:70], BN_ACCOUNT,
                         'el depósito va a la cuenta de la propia empresa')

    def test_supplier_mode_without_own_account_is_excluded(self):
        self.customer = self.env['res.partner'].create({
            'name': 'CLIENTE SIN CUENTA S.A.C.',
            'vat': RUC_CUSTOMER,
            'country_id': self.env.ref('base.pe').id,
            'l10n_latam_identification_type_id': self.env.ref('l10n_pe.it_RUC').id,
        })
        self._create_invoice()
        self.company.partner_id.l10n_pe_detraction_account = False
        wizard = self._wizard(mode='supplier', batch_number='260004')
        with self.assertRaises(UserError):
            wizard.action_generate()

    def test_filename_includes_ruc_and_batch(self):
        self._create_bill()
        wizard = self._wizard()
        wizard.action_generate()
        self.assertEqual(wizard.file_name, 'D%s260001.txt' % RUC_COMPANY)

    # ------------------------------------------------------------------
    # Validaciones
    # ------------------------------------------------------------------
    def test_batch_number_must_be_six_digits(self):
        for wrong in ('26001', 'ABCDEF', '2600011'):
            with self.assertRaises(UserError,
                                   msg='«%s» no es un lote válido' % wrong):
                self._wizard(batch_number=wrong)

    def test_dates_must_be_ordered(self):
        with self.assertRaises(UserError):
            self._wizard(date_from=date(2026, 3, 31), date_to=date(2026, 3, 1))

    def test_supplier_without_bank_account_is_excluded(self):
        self._create_bill()
        self.supplier.l10n_pe_detraction_account = False
        wizard = self._wizard()
        with self.assertRaises(UserError) as error:
            wizard.action_generate()
        # Sin ningún comprobante incluido el error deshace el asistente: el
        # motivo de cada exclusión tiene que ir en el mensaje.
        self.assertIn('cuenta de detracciones del Banco de la Nación',
                      str(error.exception))

    def test_excluded_moves_are_reported(self):
        """Los comprobantes que no pueden incluirse se listan, no se ocultan."""
        self._create_bill()
        other = self.env['res.partner'].create({
            'name': 'PROVEEDOR SIN CUENTA S.A.C.',
            'vat': '20100070970',
            'country_id': self.env.ref('base.pe').id,
            'l10n_latam_identification_type_id': self.env.ref('l10n_pe.it_RUC').id,
        })
        bill = self._create_bill()
        bill.button_draft()
        bill.partner_id = other
        bill.action_post()

        wizard = self._wizard()
        wizard.action_generate()
        self.assertTrue(wizard.excluded_html,
                        'debe informarse por qué se excluyó el comprobante')
        self.assertIn('cuenta de detracciones', wizard.excluded_html)

    def test_no_moves_raises(self):
        wizard = self._wizard(date_from=date(2026, 7, 1),
                              date_to=date(2026, 7, 31))
        with self.assertRaises(UserError):
            wizard.action_generate()

    # ------------------------------------------------------------------
    # Correcciones de la auditoría (19.0.12)
    # ------------------------------------------------------------------
    def test_deposited_moves_are_skipped(self):
        """Un comprobante con constancia no se deposita dos veces."""
        bill = self._create_bill()
        bill.write({'l10n_pe_detraction_number': '2026-000001',
                    'l10n_pe_detraction_date': date(2026, 3, 15)})
        wizard = self._wizard()
        with self.assertRaises(UserError):
            wizard.action_generate()

    def test_manual_moves_are_validated(self):
        """Los comprobantes elegidos a mano pasan las mismas validaciones."""
        posted = self._create_bill()
        draft = self._create_bill(post=False)
        wizard = self._wizard(move_ids=[(6, 0, (posted | draft).ids)])
        wizard.action_generate()
        lines = [line for line in self._content(wizard).split('\r\n') if line]
        self.assertEqual(len(lines), 2, 'solo entra el publicado')
        self.assertIn('no está publicado', wizard.excluded_html)

    def test_batch_number_proposes_the_next_one(self):
        from odoo import fields
        year = fields.Date.context_today(self.env.user).strftime('%y')
        self.company.l10n_pe_detraction_last_batch = '%s0007' % year
        wizard = self.env['l10n_pe.detraction.txt.wizard'].with_company(
            self.company).create({
                'company_id': self.company.id,
                'date_from': date(2026, 3, 1), 'date_to': date(2026, 3, 31)})
        self.assertEqual(wizard.batch_number, '%s0008' % year)
        self._create_bill()
        wizard.batch_number = '%s0009' % year
        wizard.action_generate()
        self.assertEqual(self.company.l10n_pe_detraction_last_batch,
                         '%s0009' % year)

    def test_branch_deposits_with_the_ruc(self):
        """Desde una sucursal (sin RUC propio) el lote sale a nombre del
        RUC y el correlativo es el de la raíz, compartido por todo el RUC."""
        from odoo import fields
        year = fields.Date.context_today(self.env.user).strftime('%y')
        branch = self.env['res.company'].create({
            'name': 'Sucursal SPOT', 'parent_id': self.company.id,
            'country_id': self.company.country_id.id})
        self.env.user.company_ids |= branch
        self.company.l10n_pe_detraction_last_batch = '%s0011' % year
        wizard = self.env['l10n_pe.detraction.txt.wizard'].with_company(branch).create({
            'company_id': branch.id, 'mode': 'acquirer',
            'date_from': date(2026, 3, 1), 'date_to': date(2026, 3, 31)})
        self.assertEqual(wizard.batch_number, '%s0012' % year)
        wizard.mode = 'supplier'
        self.assertEqual(wizard._account_holder(self.env['account.move']),
                         self.company.partner_id)
