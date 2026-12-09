# -*- coding: utf-8 -*-
"""Importación de comprobantes de proveedor desde el XML UBL 2.1 de SUNAT."""
import io
import zipfile

from odoo.tests import tagged
from odoo.tests.common import TransactionCase
from odoo.tools import file_open

SUPPLIER_RUC = '20600000021'
BUYER_RUC = '20600000013'
OTHER_RUC = '20600000030'


@tagged('post_install', '-at_install')
class TestPurchaseImport(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        company = cls.env.company
        if company.account_fiscal_country_id.code != 'PE':
            company = cls.env['res.company'].search([
                ('account_fiscal_country_id.code', '=', 'PE'), ('chart_template', '=', 'pe')],
                limit=1)
        if not company:
            cls.skipTest(cls, 'No hay una compañía peruana')
        cls.env.user.company_ids |= company
        cls.env = cls.env(context=dict(cls.env.context, allowed_company_ids=[company.id]))
        cls.company = cls.env.company
        if not cls.company.vat:
            cls.company.vat = BUYER_RUC
        cls.company_vat = cls.company.vat
        # Sin credenciales de API no se consulta SUNAT al importar.
        cls.company.root_id.sudo().write({
            'l10n_pe_cpe_client_id': False, 'l10n_pe_cpe_client_secret': False})
        if 'l10n_pe_sire_client_id' in cls.company._fields:
            cls.company.root_id.sudo().write({
                'l10n_pe_sire_client_id': False, 'l10n_pe_sire_client_secret': False})
        cls.journal = cls.env['account.journal'].search([
            ('type', '=', 'purchase'), ('company_id', '=', cls.company.id)], limit=1)
        cls.Tax = cls.env['account.tax']

    # ------------------------------------------------------------------
    def _xml(self, name, receiver=None):
        with file_open(f'al_l10n_pe_edi_purchase_import/tests/data/{name}', 'rb') as f:
            content = f.read()
        return content.replace(b'RECEIVER_RUC', (receiver or self.company_vat).encode())

    def _attachment(self, name, raw, mimetype='application/xml'):
        return self.env['ir.attachment'].create({
            'name': name, 'raw': raw, 'mimetype': mimetype})

    def _import(self, name, receiver=None):
        attachment = self._attachment(name, self._xml(name, receiver))
        return self._import_attachments(attachment)

    def _import_attachments(self, attachments):
        return self.journal.with_context(default_move_type='in_invoice') \
            ._create_document_from_attachment(attachments.ids)

    def _tax(self, code):
        return self.Tax.search([
            *self.Tax._check_company_domain(self.company),
            ('type_tax_use', '=', 'purchase'), ('l10n_pe_edi_tax_code', '=', code)],
            order='sequence, id', limit=1)

    def _chatter(self, move):
        return ' '.join(move.message_ids.mapped('body'))

    # ------------------------------------------------------------------
    def test_invoice_lines_and_taxes(self):
        move = self._import('factura_gravada.xml')
        self.assertEqual(move.move_type, 'in_invoice')
        self.assertEqual(move.commercial_partner_id.vat, SUPPLIER_RUC)
        self.assertEqual(move.commercial_partner_id.l10n_latam_identification_type_id,
                         self.env.ref('l10n_pe.it_RUC'))
        self.assertEqual(str(move.invoice_date), '2026-11-20')
        self.assertEqual(str(move.invoice_date_due), '2026-12-20')
        self.assertAlmostEqual(move.amount_total, 288.18, places=2)
        self.assertAlmostEqual(move.amount_tax, 36.18, places=2)
        if move.l10n_latam_use_documents:
            self.assertEqual(move.l10n_latam_document_type_id, self.env.ref('l10n_pe.document_type01'))
            self.assertEqual(move.l10n_latam_document_number, 'F001-00000123')

        lines = {line.name: line for line in move.invoice_line_ids}
        self.assertEqual(lines['CAJA DE TORNILLOS 100 UND'].tax_ids.l10n_pe_edi_tax_code, '1000')
        self.assertAlmostEqual(lines['CAJA DE TORNILLOS 100 UND'].price_subtotal, 200.0)
        # Exonerado con Percent 18 en el XML: manda el código de tributo.
        self.assertEqual(lines['LIBRO TECNICO'].tax_ids, self._tax('9997'))
        # Gratuita: a valor cero, con el impuesto de gratuitas.
        free = lines['MUESTRA GRATUITA']
        self.assertEqual(free.price_unit, 0.0)
        self.assertEqual(free.price_subtotal, 0.0)
        self.assertEqual(free.tax_ids, self._tax('9996'))
        # ICBPER como gasto, sin impuesto.
        self.assertAlmostEqual(lines['ICBPER'].price_subtotal, 1.0)
        self.assertFalse(lines['ICBPER'].tax_ids)
        self.assertNotIn('no coincide', self._chatter(move))

    def test_duplicate_is_not_imported(self):
        first = self._import('factura_gravada.xml')
        self.assertTrue(first.invoice_line_ids)
        second = self._import('factura_gravada.xml')
        self.assertFalse(second.invoice_line_ids)
        self.assertIn('ya está registrado', self._chatter(second))

    def test_other_receiver_is_refused(self):
        move = self._import('factura_gravada.xml', receiver=OTHER_RUC)
        self.assertFalse(move.invoice_line_ids)
        self.assertIn(OTHER_RUC, self._chatter(move))

    def test_detraction_discount_and_bank(self):
        move = self._import('factura_detraccion.xml')
        self.assertAlmostEqual(move.amount_untaxed, 900.0, places=2)
        self.assertAlmostEqual(move.amount_total, 1062.0, places=2)
        # Al contado y sin DueDate: vence el día de emisión, no el de la importación.
        self.assertEqual(str(move.invoice_date_due), '2026-11-21')
        discount = move.invoice_line_ids.filtered(lambda l: l.price_subtotal < 0)
        self.assertAlmostEqual(discount.price_subtotal, -100.0, places=2)
        self.assertEqual(discount.tax_ids.l10n_pe_edi_tax_code, '1000')
        # La cuenta del Banco de la Nación no es cuenta del proveedor.
        self.assertNotIn('00-000-999999', move.commercial_partner_id.bank_ids.mapped('acc_number'))
        if 'l10n_pe_detraction_type_id' in move._fields:
            detraction_type = self.env['l10n_pe.detraction.type'].search([('code', '=', '037')], limit=1)
            if detraction_type:
                self.assertEqual(move.l10n_pe_detraction_type_id, detraction_type)
            self.assertEqual(move.l10n_pe_detraction_percent, 12.0)
            self.assertTrue(move.l10n_pe_detraction_applies)

    def test_credit_note_linked_to_invoice(self):
        invoice = self._import('factura_gravada.xml')
        refund = self._import('nota_credito.xml')
        self.assertEqual(refund.move_type, 'in_refund')
        self.assertAlmostEqual(refund.amount_total, 59.0, places=2)
        self.assertEqual(refund.reversed_entry_id, invoice)
        if refund.l10n_latam_use_documents:
            self.assertEqual(refund.l10n_latam_document_type_id.code, '07')
            self.assertEqual(refund.l10n_latam_document_type_id.doc_code_prefix, 'F')

    def test_debit_note(self):
        invoice = self._import('factura_gravada.xml')
        debit = self._import('nota_debito.xml')
        self.assertEqual(debit.move_type, 'in_invoice')
        self.assertAlmostEqual(debit.amount_total, 11.8, places=2)
        self.assertEqual(debit.invoice_line_ids.name, 'INTERESES MORATORIOS')
        self.assertEqual(debit.debit_origin_id, invoice)
        if debit.l10n_latam_use_documents:
            self.assertEqual(debit.l10n_latam_document_type_id.code, '08')

    def test_zip_with_cdr(self):
        buffer = io.BytesIO()
        with zipfile.ZipFile(buffer, 'w') as archive:
            archive.writestr('20600000021-01-F001-123.xml', self._xml('factura_gravada.xml'))
            archive.writestr('R-20600000021-01-F001-123.xml', self._xml('cdr.xml'))
        attachment = self._attachment('20600000021-01-F001-123.zip', buffer.getvalue(),
                                      'application/zip')
        moves = self._import_attachments(attachment)
        self.assertEqual(len(moves), 1)
        self.assertAlmostEqual(moves.amount_total, 288.18, places=2)

    def test_cdr_alone_creates_no_lines(self):
        moves = self._import('cdr.xml')
        self.assertFalse(moves.invoice_line_ids)

    def test_existing_partner_is_reused(self):
        partner = self.env['res.partner'].create({
            'name': 'DISTRIBUIDORA (ya registrada)', 'vat': SUPPLIER_RUC,
            'country_id': self.env.ref('base.pe').id,
            'l10n_latam_identification_type_id': self.env.ref('l10n_pe.it_RUC').id,
        })
        move = self._import('factura_gravada.xml')
        self.assertEqual(move.partner_id, partner)

    def test_generic_ubl_is_not_hijacked(self):
        """Un UBL que no es de SUNAT sigue con el lector genérico."""
        xml = self._xml('factura_gravada.xml').replace(
            b'<cbc:CustomizationID>2.0</cbc:CustomizationID>',
            b'<cbc:CustomizationID>urn:cen.eu:en16931:2017</cbc:CustomizationID>')
        attachment = self._attachment('generic.xml', xml)
        files = self.env['account.move']._to_files_data(attachment)
        self.assertNotEqual(files[0]['import_file_type'], 'account.edi.xml.ubl_pe_import')

    # --- Correcciones de la revisión ------------------------------------
    def test_credit_note_may_repeat_invoice_number(self):
        """La serie es propia de cada tipo: la NC 07 F001-123 no es la factura F001-123."""
        self._import('factura_gravada.xml')
        xml = self._xml('nota_credito.xml').replace(b'<cbc:ID>FC01-5</cbc:ID>',
                                                    b'<cbc:ID>F001-123</cbc:ID>')
        refund = self._import_attachments(self._attachment('nc.xml', xml))
        self.assertEqual(refund.move_type, 'in_refund')
        self.assertAlmostEqual(refund.amount_total, 59.0, places=2)

    def test_corrupt_zip_member_is_skipped(self):
        buffer = io.BytesIO()
        with zipfile.ZipFile(buffer, 'w', zipfile.ZIP_STORED) as archive:
            archive.writestr('20600000021-01-F001-123.xml', self._xml('factura_gravada.xml'))
        raw = bytearray(buffer.getvalue())
        position = raw.find(b'F001-123</cbc:ID>')
        raw[position] = ord('X')  # contenido alterado: el CRC ya no cuadra
        attachment = self._attachment('dañado.zip', bytes(raw), 'application/zip')
        moves = self._import_attachments(attachment)
        self.assertFalse(moves.invoice_line_ids)

    def test_mail_pdf_and_zip_make_one_group(self):
        """PDF + ZIP en el mismo correo: un solo comprobante (como el alias)."""
        buffer = io.BytesIO()
        with zipfile.ZipFile(buffer, 'w') as archive:
            archive.writestr('20600000021-01-F001-123.xml', self._xml('factura_gravada.xml'))
            archive.writestr('R-20600000021-01-F001-123.xml', self._xml('cdr.xml'))
        attachments = self._attachment('20600000021-01-F001-123.pdf', b'%PDF-1.4 fake',
                                       'application/pdf') \
            | self._attachment('20600000021-01-F001-123.zip', buffer.getvalue(), 'application/zip')
        Move = self.env['account.move']
        files_data = Move._to_files_data(attachments)
        files_data.extend(Move._unwrap_attachments(files_data))
        move = Move.new({'journal_id': self.journal.id})
        valid = [f for f in files_data
                 if move._should_attach_to_record(f['attachment']) or f['xml_tree'] is not None]
        groups = move._group_files_data_into_groups_of_mixed_types(valid)
        self.assertEqual(len(groups), 1)

    def _product(self, name, **vals):
        return self.env['product.product'].create({
            'name': name, 'company_id': self.company.id, **vals})

    def test_supplier_code_is_not_our_reference(self):
        """TOR-100 es el código del proveedor: no elige nuestro producto con
        esa referencia interna."""
        self._product('Otro producto propio', default_code='TOR-100')
        move = self._import('factura_gravada.xml')
        line = move.invoice_line_ids.filtered(lambda l: l.name == 'CAJA DE TORNILLOS 100 UND')
        self.assertFalse(line.product_id)
        self.assertEqual(line.l10n_pe_supplier_product_code, 'TOR-100')

    def test_supplier_code_is_learned_on_post(self):
        """Al publicar se guarda el código del proveedor y el siguiente XML
        elige el mismo producto."""
        screws = self._product('Tornillo autorroscante x100')
        move = self._import('factura_gravada.xml')
        line = move.invoice_line_ids.filtered(lambda l: l.name == 'CAJA DE TORNILLOS 100 UND')
        line.product_id = screws
        line.tax_ids = self._tax('1000')
        move.action_post()
        seller = screws.seller_ids.filtered(lambda s: s.product_code == 'TOR-100')
        self.assertEqual(seller.partner_id, move.commercial_partner_id)
        self.assertEqual(seller.company_id, self.company)

        xml = self._xml('factura_gravada.xml').replace(b'<cbc:ID>F001-123</cbc:ID>',
                                                        b'<cbc:ID>F001-124</cbc:ID>')
        second = self._import_attachments(self._attachment('f124.xml', xml))
        line2 = second.invoice_line_ids.filtered(lambda l: l.name == 'CAJA DE TORNILLOS 100 UND')
        self.assertEqual(line2.product_id, screws)

    def test_supplier_code_conflict_is_reported(self):
        """Si el código ya apunta a otro producto, no se cambia: queda el aviso."""
        screws = self._product('Tornillo autorroscante x100')
        other = self._product('Tornillo de madera x100')
        move = self._import('factura_gravada.xml')
        self.env['product.supplierinfo'].create({
            'partner_id': move.commercial_partner_id.id, 'product_tmpl_id': other.product_tmpl_id.id,
            'product_code': 'TOR-100', 'company_id': self.company.id})
        line = move.invoice_line_ids.filtered(lambda l: l.name == 'CAJA DE TORNILLOS 100 UND')
        line.product_id = screws
        line.tax_ids = self._tax('1000')
        move.action_post()
        self.assertFalse(screws.seller_ids)
        self.assertIn('ya está asociado', self._chatter(move))

    def test_wrong_tax_is_not_hidden(self):
        """Una diferencia de IGV que no es redondeo no se corrige: queda el aviso."""
        xml = self._xml('factura_detraccion.xml').replace(
            b'<cbc:TaxAmount currencyID="PEN">162.00</cbc:TaxAmount>',
            b'<cbc:TaxAmount currencyID="PEN">200.00</cbc:TaxAmount>')
        move = self._import_attachments(self._attachment('igv.xml', xml))
        self.assertAlmostEqual(move.amount_tax, 162.0, places=2)
        self.assertIn('no coincide', self._chatter(move))
