# -*- coding: utf-8 -*-
"""RVIE 14.4 — Registro de Ventas e Ingresos.

Estructura del Anexo N.º 2 de la RS N.° 000112-2021/SUNAT: 33 campos, ya que
la nota 7 excluye del archivo los campos 34 a 40.
"""
from datetime import date

from odoo.exceptions import UserError
from odoo.tests import tagged
from odoo.addons.account.tests.common import AccountTestInvoicingCommon

RUC_COMPANY = '20512528458'
RUC_CUSTOMER = '20601034809'


@tagged('post_install', '-at_install')
class TestRvie144(AccountTestInvoicingCommon):

    @classmethod
    @AccountTestInvoicingCommon.setup_country('pe')
    def setUpClass(cls):
        super().setUpClass()
        cls.company = cls.company_data['company']
        cls.company.vat = RUC_COMPANY
        cls.handler = cls.env['l10n_pe.tax.ple.14.1.report.handler']
        cls.report = cls.env['account.report'].search(
            [('custom_handler_model_name', '=',
              'l10n_pe.tax.ple.14.1.report.handler')], limit=1)
        cls.customer = cls.env['res.partner'].create({
            'name': 'CLIENTE DEMO S.A.C.',
            'vat': RUC_CUSTOMER,
            'country_id': cls.env.ref('base.pe').id,
        })
        cls.product = cls.env['product.product'].create({'name': 'Producto'})
        cls.sale_journal = cls.env['account.journal'].search([
            ('company_id', '=', cls.company.id),
            ('type', '=', 'sale'),
            ('l10n_latam_use_documents', '=', True),
        ], limit=1)
        cls.sale_tax = cls.env['account.tax'].search([
            ('company_id', '=', cls.company.id),
            ('type_tax_use', '=', 'sale'),
            ('amount', '=', 18),
        ], limit=1)

    # ------------------------------------------------------------------
    # Utilidades
    # ------------------------------------------------------------------
    def _create_invoice(self, invoice_date=None, price=1000.0, doc_code='01',
                        post=True):
        doc_type = self.env['l10n_latam.document.type'].search(
            [('code', '=', doc_code),
             ('country_id', '=', self.env.ref('base.pe').id)], limit=1)
        invoice = self.env['account.move'].with_company(self.company).create({
            'move_type': 'out_invoice',
            'partner_id': self.customer.id,
            'journal_id': self.sale_journal.id,
            'invoice_date': invoice_date or date(2026, 3, 15),
            'date': invoice_date or date(2026, 3, 15),
            'l10n_latam_document_type_id': doc_type.id if doc_type else False,
            'invoice_line_ids': [(0, 0, {
                'product_id': self.product.id,
                'quantity': 1,
                'price_unit': price,
                'tax_ids': [(6, 0, self.sale_tax.ids)] if self.sale_tax else False,
            })],
        })
        if post:
            invoice.action_post()
        return invoice

    def _create_credit_note(self, origin, refund_date):
        """Nota de crédito (tipo 07) que rectifica ``origin``."""
        doc_07 = self.env['l10n_latam.document.type'].search(
            [('code', '=', '07'),
             ('country_id', '=', self.env.ref('base.pe').id)], limit=1)
        # sudo: la reversión toca modelos de otros módulos de la localización.
        wizard = self.env['account.move.reversal'].sudo().with_company(
            self.company).with_context(
            active_model='account.move', active_ids=origin.ids).create({
                'journal_id': origin.journal_id.id,
                'date': refund_date,
                'reason': 'Anulación parcial',
            })
        refund = self.env['account.move'].sudo().browse(
            wizard.reverse_moves()['res_id'])
        refund.write({
            'invoice_date': refund_date,
            'date': refund_date,
            'l10n_latam_document_type_id': doc_07.id,
        })
        refund.action_post()
        return refund

    def _export(self, year=2026, month=3):
        options = self.report.get_options({
            'date': {
                'date_from': date(year, month, 1).strftime('%Y-%m-%d'),
                'date_to': date(year, month, 28).strftime('%Y-%m-%d'),
                'filter': 'custom',
                'mode': 'range',
            },
            'selected_variant_id': self.report.id,
        })
        return self.handler.with_company(self.company).export_to_txt(options)

    def _lines(self, result):
        return [line for line in result['file_content'].decode().split('\r\n')
                if line.strip()]

    # ------------------------------------------------------------------
    # Estructura
    # ------------------------------------------------------------------
    def test_export_produces_33_fields(self):
        """La nota 7 del anexo 2 excluye los campos 34 a 40 del archivo."""
        self._create_invoice()
        lines = self._lines(self._export())
        self.assertTrue(lines, 'la factura debería aparecer en el RVIE')
        for line in lines:
            self.assertEqual(line.count('|'), 33,
                             'el RVIE 14.4 lleva 33 campos:\n%s' % line)

    def test_wrong_field_count_is_rejected(self):
        for size in (32, 34, 35):
            with self.assertRaises(UserError,
                                   msg='%d campos debería fallar' % size):
                self.handler._l10n_pe_rvie_serialize([['x'] * size])

    def test_filename_is_official(self):
        self._create_invoice()
        name = self._export()['file_name']
        self.assertEqual(len(name), 33)
        self.assertEqual(name[:2], 'LE')
        self.assertEqual(name[2:13], RUC_COMPANY)
        self.assertEqual(name[13:19], '202603')
        self.assertEqual(name[19:21], '00')
        self.assertEqual(name[21:27], '140400')
        self.assertEqual(name[32], '2', 'generado por el SIRE')

    # ------------------------------------------------------------------
    # Importes
    # ------------------------------------------------------------------
    def test_sale_amounts_are_positive(self):
        """En ventas el ingreso va al haber; el registro los informa positivos."""
        self._create_invoice(price=1000.0)
        fields_ = self._lines(self._export())[0].split('|')
        self.assertEqual(fields_[14], '1000.00', 'campo 15: base gravada')
        self.assertEqual(fields_[16], '180.00', 'campo 17: IGV')
        self.assertEqual(fields_[25], '1180.00', 'campo 26: total')

    def test_header_fields(self):
        self._create_invoice()
        fields_ = self._lines(self._export())[0].split('|')
        self.assertEqual(fields_[0], RUC_COMPANY, 'campo 1: RUC del generador')
        self.assertEqual(fields_[2], '202603', 'campo 3: periodo')
        self.assertEqual(fields_[3], '', 'campo 4: el CAR lo asigna SUNAT')
        self.assertEqual(fields_[4], '15/03/2026', 'campo 5: fecha de emisión')
        self.assertEqual(fields_[11], RUC_CUSTOMER, 'campo 12: RUC del cliente')

    def _reject_cdr(self, move, code='2800'):
        """Deja el CPE como lo deja l10n_pe_edi 20 con un CDR de rechazo."""
        move.write({'l10n_pe_edi_status': 'to_send', 'l10n_pe_edi_warnings': move._l10n_pe_edi_transform_error({
            'message': 'Error del OSE.<br/><br/><b>Original message:</b><br/>%s|Rechazo' % code,
            'level': 'danger'})})

    def test_rejected_cdr_is_reported_with_zero(self):
        """CDR rechazado (2000-3999): en cero, aunque siga publicado."""
        invoice = self._create_invoice()
        self._reject_cdr(invoice)
        self.assertTrue(invoice._l10n_pe_cdr_rejected())
        fields_ = self._lines(self._export())[0].split('|')
        self.assertEqual(fields_[14], '0.00', 'campo 15 en cero')
        self.assertEqual(fields_[25], '0.00', 'campo 26 en cero')

    def test_cdr_exception_is_not_a_rejection(self):
        """Excepción 0100-1999 (no recibido): se reenvía, va con importes."""
        invoice = self._create_invoice()
        self._reject_cdr(invoice, code='0109')
        self.assertFalse(invoice._l10n_pe_cdr_rejected())
        fields_ = self._lines(self._export())[0].split('|')
        self.assertEqual(fields_[25], '1180.00')

    def test_orphan_sales_credit_note_blocks_txt(self):
        """Una NC de venta sin comprobante de origen bloquea el TXT (campos
        29-32 obligatorios) con su nombre en el aviso."""
        doc_07 = self.env['l10n_latam.document.type'].search(
            [('code', '=', '07'), ('country_id', '=', self.env.ref('base.pe').id)], limit=1)
        note = self.env['account.move'].with_company(self.company).create({
            'move_type': 'out_refund',
            'partner_id': self.customer.id,
            'journal_id': self.sale_journal.id,
            'invoice_date': date(2026, 3, 16),
            'date': date(2026, 3, 16),
            'l10n_latam_document_type_id': doc_07.id,
            'invoice_line_ids': [(0, 0, {
                'product_id': self.product.id, 'quantity': 1, 'price_unit': 100.0,
                'tax_ids': [(6, 0, self.sale_tax.ids)] if self.sale_tax else False})],
        })
        note.action_post()
        with self.assertRaisesRegex(UserError, '14.4'):
            self._export()
        # Anulada va en cero y ya no bloquea.
        note.button_draft()
        note.button_cancel()
        self.assertTrue(self._export())

    def test_cancelled_invoice_is_reported_with_zero(self):
        """Nota 4 del anexo: los anulados se anotan en cero, no se excluyen."""
        invoice = self._create_invoice()
        invoice.button_draft()
        invoice.button_cancel()
        lines = self._lines(self._export())
        self.assertTrue(lines, 'el comprobante anulado sigue en el registro')
        fields_ = lines[0].split('|')
        self.assertEqual(fields_[14], '0.00', 'campo 15 en cero')
        self.assertEqual(fields_[16], '0.00', 'campo 17 en cero')
        self.assertEqual(fields_[25], '0.00', 'campo 26 en cero')

    # ------------------------------------------------------------------
    # Notas de crédito
    # ------------------------------------------------------------------
    def test_credit_note_same_period_is_negative(self):
        """Si rectifica un comprobante del mismo periodo, va en negativo."""
        origin = self._create_invoice(invoice_date=date(2026, 3, 5))
        self._create_credit_note(origin, date(2026, 3, 20))
        line = [l for l in self._lines(self._export())
                if l.split('|')[6] == '07'][0]
        fields_ = line.split('|')
        self.assertTrue(fields_[14].startswith('-'),
                        'campo 15: base gravada en negativo')
        self.assertEqual(fields_[15], '0.00', 'campo 16: sin descuento')
        self.assertTrue(fields_[25].startswith('-'),
                        'campo 26: total en negativo')

    def test_credit_note_previous_period_goes_to_discount(self):
        """Si rectifica un periodo anterior, se informa como descuento."""
        origin = self._create_invoice(invoice_date=date(2026, 1, 20))
        self._create_credit_note(origin, date(2026, 3, 20))
        line = [l for l in self._lines(self._export())
                if l.split('|')[6] == '07'][0]
        fields_ = line.split('|')
        self.assertEqual(fields_[14], '0.00',
                         'campo 15: la base va al campo de descuento')
        self.assertNotEqual(fields_[15], '0.00', 'campo 16: descuento de base')
        self.assertEqual(fields_[16], '0.00',
                         'campo 17: el IGV va al campo de descuento')
        self.assertNotEqual(fields_[17], '0.00', 'campo 18: descuento de IGV')

    def test_credit_note_references_origin(self):
        origin = self._create_invoice(invoice_date=date(2026, 3, 5))
        self._create_credit_note(origin, date(2026, 3, 20))
        line = [l for l in self._lines(self._export())
                if l.split('|')[6] == '07'][0]
        fields_ = line.split('|')
        self.assertEqual(fields_[28], '05/03/2026',
                         'campo 29: fecha del documento modificado')
        self.assertEqual(fields_[29], '01', 'campo 30: tipo del modificado')
        self.assertTrue(fields_[31], 'campo 32: número del modificado')

    # ------------------------------------------------------------------
    # Periodo
    # ------------------------------------------------------------------
    def test_period_filter(self):
        self._create_invoice(invoice_date=date(2026, 3, 15))
        self._create_invoice(invoice_date=date(2026, 5, 15))
        for line in self._lines(self._export(year=2026, month=3)):
            self.assertEqual(line.split('|')[2], '202603')

    def test_no_data_marks_filename(self):
        result = self._export(year=2026, month=7)
        self.assertEqual(result['file_content'], b'')
        self.assertEqual(result['file_name'][30], '0')

    # ------------------------------------------------------------------
    # Revisión del 07/10/2026
    # ------------------------------------------------------------------
    def _tax(self, xmlid):
        tax = self.env.ref('account.%s_%s' % (self.company.id, xmlid),
                           raise_if_not_found=False)
        if not tax:
            self.skipTest('sin el impuesto %s en la localización' % xmlid)
        return tax

    def _fields_of(self, invoice):
        prefix = invoice.l10n_latam_document_number.replace(' ', '')
        number = prefix.partition('-')[2].lstrip('0')
        return next(line.split('|') for line in self._lines(self._export())
                    if line.split('|')[8] == number)

    def test_free_line_is_not_taxed_base(self):
        """Una línea gratuita (impuesto de grupo) no infla la base gravada."""
        free = self._tax('tax_free_group')
        invoice = self._create_invoice(post=False)
        invoice.write({'invoice_line_ids': [(0, 0, {
            'product_id': self.product.id, 'quantity': 1, 'price_unit': 50.0,
            'tax_ids': [(6, 0, free.ids)]})]})
        invoice.action_post()
        fields_ = self._fields_of(invoice)
        self.assertEqual(fields_[14], '1000.00', 'campo 15: solo lo pagado')
        self.assertEqual(fields_[16], '180.00', 'campo 17: su IGV')

    def test_withholding_does_not_reduce_total(self):
        """La retención del 3 % no reduce el total del comprobante (26)."""
        withholding = self._tax('sale_tax_withholding_3')
        invoice = self._create_invoice(post=False)
        invoice.invoice_line_ids.tax_ids |= withholding
        invoice.action_post()
        fields_ = self._fields_of(invoice)
        self.assertEqual(fields_[25], '1180.00')

    def test_foreign_currency_amounts_in_soles(self):
        """Importes en soles con la moneda y el T.C. aparte, como la
        contabilidad de referencia (13 223,10 USD → 46 214,73, T.C. 3,495)."""
        usd = self.env.ref('base.USD')
        usd.active = True
        invoice = self._create_invoice(post=False)
        invoice.currency_id = usd
        invoice.invoice_currency_rate = 1 / 3.5
        invoice.action_post()
        fields_ = self._fields_of(invoice)
        self.assertEqual(fields_[14], '3500.00', 'base en soles')
        self.assertEqual(fields_[16], '630.00', 'IGV en soles')
        self.assertEqual(fields_[25], '4130.00', 'total en soles')
        self.assertEqual(fields_[26], 'USD')
        self.assertEqual(fields_[27], '3.500')

    # ------------------------------------------------------------------
    # Notas sobre comprobantes que no están en Odoo (R5)
    # ------------------------------------------------------------------
    def _orphan_credit_note(self, **origin):
        doc_07 = self.env['l10n_latam.document.type'].search(
            [('code', '=', '07'), ('country_id', '=', self.env.ref('base.pe').id)], limit=1)
        note = self.env['account.move'].with_company(self.company).create(dict({
            'move_type': 'out_refund',
            'partner_id': self.customer.id,
            'journal_id': self.sale_journal.id,
            'invoice_date': date(2026, 3, 16),
            'date': date(2026, 3, 16),
            'l10n_latam_document_type_id': doc_07.id,
            'invoice_line_ids': [(0, 0, {
                'product_id': self.product.id, 'quantity': 1, 'price_unit': 100.0,
                'tax_ids': [(6, 0, self.sale_tax.ids)] if self.sale_tax else False})],
        }, **origin))
        note.action_post()
        return note

    def test_credit_note_with_manual_origin(self):
        """Una NC sobre una factura de 2024 que no está en Odoo sale con los
        datos escritos del comprobante modificado (campos 29 a 32) y, por ser
        de un periodo anterior, como descuento."""
        doc_01 = self.env['l10n_latam.document.type'].search(
            [('code', '=', '01'), ('country_id', '=', self.env.ref('base.pe').id)], limit=1)
        note = self._orphan_credit_note(
            l10n_pe_origin_document_type_id=doc_01.id, l10n_pe_origin_serie='f001',
            l10n_pe_origin_number='00000815', l10n_pe_origin_date=date(2024, 11, 20))
        self.assertTrue(note.l10n_pe_is_note)
        self.assertFalse(note.l10n_pe_origin_linked)
        fields_ = self._fields_of(note)
        self.assertEqual(fields_[28], '20/11/2024', 'campo 29: fecha del modificado')
        self.assertEqual(fields_[29], '01', 'campo 30: tipo')
        self.assertEqual(fields_[30], 'F001', 'campo 31: serie')
        self.assertEqual(fields_[31], '815', 'campo 32: número')
        self.assertEqual(fields_[14], '0.00', 'periodo anterior: sin base negativa')
        self.assertTrue(fields_[15].startswith('-'), 'campo 16: descuento')

    def test_linked_origin_wins_over_manual(self):
        origin = self._create_invoice(invoice_date=date(2026, 3, 5))
        refund = self._create_credit_note(origin, date(2026, 3, 20))
        data = refund._l10n_pe_modified_document()
        self.assertEqual(data['move'], origin)
        self.assertEqual(data['type'], '01')

    def test_rejected_cdr_is_cancelled_in_official_report_columns(self):
        """Los informes PLE de l10n_pe_reports reciben el rechazado como
        anulado (importe cero, estado 2), no como error."""
        invoice = self._create_invoice()
        self._reject_cdr(invoice)
        handler = self.env['l10n_pe.tax.ple.report.handler']
        columns = handler._l10n_pe_ple_columns(invoice, {})
        self.assertEqual(columns['status'], 'cancel')
        self.assertEqual(columns['edi_state'], 'cancelled')

    def test_report_unfolds_one_line_per_move_on_screen(self):
        """En pantalla, la línea «RVIE 14.4» se despliega en un renglón por
        comprobante (Odoo 20 lo decide con ``has_sublines``)."""
        invoice = self._create_invoice()
        options = self.report.with_company(self.company).get_options({
            'date': {'date_from': '2026-03-01', 'date_to': '2026-03-31',
                     'filter': 'custom', 'mode': 'range'},
            'selected_variant_id': self.report.id,
            'unfold_all': True,
        })
        lines = self.report.with_company(self.company)._get_lines(options)
        self.assertTrue(lines[0].unfolded)
        self.assertTrue(any(invoice.name in (line.name or '') for line in lines[1:]),
                        [line.name for line in lines])

    def test_screen_id_number_is_the_dni(self):
        """La columna «Num. ID» muestra el DNI del cliente (en Odoo 20 está en
        los identificadores adicionales, no en vat)."""
        person = self.env['res.partner'].create({
            'name': 'CLIENTE CON DNI',
            'country_id': self.env.ref('base.pe').id,
            'additional_identifiers': {'PE_DNI': '40000005'},
        })
        invoice = self._create_invoice(doc_code='03', post=False)
        invoice.partner_id = person
        invoice.action_post()
        columns = self.handler._l10n_pe_ple_columns(invoice, {})
        self.assertEqual(columns['customer_vat'], '40000005')

