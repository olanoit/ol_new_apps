# -*- coding: utf-8 -*-
import base64
from datetime import date

from odoo import Command
from odoo.exceptions import RedirectWarning, UserError, ValidationError
from odoo.tests import tagged
from odoo.tests.common import TransactionCase

from ..models import bank_formats
from odoo.addons.al_account_base.tests.common import use_pe_company


@tagged('post_install', '-at_install')
class TestBatchPayment(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        use_pe_company(cls)
        cls.company = cls.env.company
        cls.pen = cls.env.ref('base.PEN')
        Bank = cls.env['res.bank']
        cls.bcp = Bank.create({'name': 'BCP (test)', 'l10n_pe_batch_format': 'bcp'})
        cls.bbva = Bank.create({'name': 'BBVA (test)', 'l10n_pe_batch_format': 'bbva'})
        cls.ibk = Bank.create({'name': 'Interbank (test)', 'l10n_pe_batch_format': 'interbank'})
        ruc = cls.env.ref('l10n_pe.it_RUC')

        def journal(name, code, bank, account):
            acc = cls.env['res.partner.bank'].create({
                'partner_id': cls.company.partner_id.id, 'bank_id': bank.id,
                'acc_number': account, 'currency_id': cls.pen.id})
            return cls.env['account.journal'].create({
                'name': name, 'code': code, 'type': 'bank', 'currency_id': cls.pen.id,
                'bank_account_id': acc.id})

        cls.j_bcp = journal('BCP soles (test)', 'TBCP', cls.bcp, '191-1234567-0-11')
        cls.j_bbva = journal('BBVA soles (test)', 'TBBV', cls.bbva, '0011-0123-0100012345')

        def supplier(name, vat, bank, account, cci=False):
            partner = cls.env['res.partner'].create({
                'name': name, 'is_company': True, 'vat': vat,
                'l10n_latam_identification_type_id': ruc.id,
                'country_id': cls.env.ref('base.pe').id})
            bank_account = cls.env['res.partner.bank'].create({
                'partner_id': partner.id, 'bank_id': bank.id, 'acc_number': account,
                'l10n_pe_cci': cci, 'allow_out_payment': True})
            return partner, bank_account

        cls.s1 = supplier('Proveedor Uno (test)', '20100070970', cls.bcp, '193-7654321-0-22',
                          '00219300765432102211')
        cls.s2 = supplier('Proveedor Dos (test)', '20131312955', cls.bbva, '0011-0456-0200098765',
                          '01145600020009876512')
        cls.s3 = supplier('Proveedor Tres (test)', '20100047218', cls.ibk, '200-3001234567',
                          '00320000300123456713')

    def _payments(self, journal, amounts=(1000.0, 250.5, 80.0), suppliers=None):
        line = journal.outbound_payment_method_line_ids.filtered(
            lambda l: l.code == 'pe_bank_txt')
        self.assertTrue(line, 'el diario ofrece el pago masivo')
        payments = self.env['account.payment']
        for (partner, bank), value in zip(suppliers or (self.s1, self.s2, self.s3), amounts):
            payments |= self.env['account.payment'].create({
                'payment_type': 'outbound', 'partner_type': 'supplier',
                'partner_id': partner.id, 'partner_bank_id': bank.id, 'amount': value,
                'journal_id': journal.id, 'payment_method_line_id': line.id,
                'date': date(2026, 10, 12)})
        payments.action_post()
        return payments

    def _batch(self, journal, payments):
        return self.env['account.batch.payment'].create({
            'journal_id': journal.id, 'batch_type': 'outbound',
            'payment_method_id': self.env.ref(
                'al_l10n_pe_batch_payment.account_payment_method_pe_bank_txt').id,
            'payment_ids': [(6, 0, payments.ids)]})

    def _export(self, batch):
        batch.validate_batch()
        self.assertTrue(batch.export_file)
        return base64.b64decode(batch.export_file).decode('latin-1').split('\r\n')[:-1]

    def test_bcp_file_with_three_suppliers_in_three_banks(self):
        batch = self._batch(self.j_bcp, self._payments(self.j_bcp))
        rows = self._export(batch)
        self.assertEqual(len(rows), 4)
        self.assertEqual(rows[0][:7], '1000003')
        self.assertIn('00000000001330.50', rows[0], 'total con punto decimal')
        self.assertTrue(rows[1].startswith('2C' + '1937654321022'), 'mismo banco: su cuenta')
        self.assertTrue(rows[2].startswith('2B01145600020009876512'), 'otro banco: CCI')
        self.assertEqual((batch.l10n_pe_export_count, batch.l10n_pe_export_total), (3, 1330.5))
        self.assertTrue(batch.export_filename.startswith('BCP_PEN_TBCP_'))

    def test_one_file_per_bank(self):
        bcp = self._batch(self.j_bcp, self._payments(self.j_bcp))
        bbva = self._batch(self.j_bbva, self._payments(self.j_bbva))
        bcp_rows, bbva_rows = self._export(bcp), self._export(bbva)
        self.assertTrue(bbva_rows[0].startswith('700'))
        self.assertEqual(len(bbva_rows), 4)
        self.assertEqual(bbva_rows[0][3:23], '001101230100012345'.ljust(20), 'cuenta de cargo')
        self.assertTrue(bbva_rows[2].startswith('002R20131312955 P'), 'mismo banco BBVA: su cuenta')
        self.assertTrue(bbva_rows[1].startswith('002R20100070970 I'), 'otro banco: CCI')
        self.assertNotEqual(bcp.export_filename, bbva.export_filename)

    def test_supplier_without_cci_is_rejected(self):
        partner, bank = self.s3
        bank.l10n_pe_cci = False
        batch = self._batch(self.j_bcp, self._payments(self.j_bcp, (100.0,), [self.s3]))
        with self.assertRaises(RedirectWarning):
            batch.validate_batch()

    def test_invalid_cci(self):
        with self.assertRaises(ValidationError):
            self.s2[1].l10n_pe_cci = '0114560002000987651'

    def test_currency_mismatch(self):
        partner, bank = self.s1
        bank.currency_id = self.env.ref('base.USD')
        batch = self._batch(self.j_bcp, self._payments(self.j_bcp, (100.0,), [self.s1]))
        errors = batch.check_payments_for_errors()
        self.assertTrue(any('otra moneda' in error['title'] for error in errors))

    def test_payment_in_other_currency(self):
        payments = self._payments(self.j_bcp, (100.0, 50.0), [self.s1, self.s2])
        usd = self.env.ref('base.USD')
        usd.active = True
        payments[1].action_draft()
        payments[1].currency_id = usd
        payments[1].action_post()
        batch = self._batch(self.j_bcp, payments)
        errors = batch.check_payments_for_errors()
        self.assertTrue(any('otra moneda que el lote' in error['title'] for error in errors))
        with self.assertRaises(RedirectWarning):
            batch.validate_batch()

    def test_bcp_account_length_by_kind(self):
        """BCP: 13 dígitos la corriente y 14 la de ahorros, como exige la
        macro del banco; con el tipo correcto el lote pasa."""
        partner, bank = self.s1
        bank.l10n_pe_account_kind = 'savings'
        batch = self._batch(self.j_bcp, self._payments(self.j_bcp, (100.0,), [self.s1]))
        titles = [error['title'] for error in batch.check_payments_for_errors()]
        self.assertTrue(any('dígitos que no corresponde' in title for title in titles))
        bank.l10n_pe_account_kind = 'checking'
        titles = [error['title'] for error in batch.check_payments_for_errors()]
        self.assertFalse(any('dígitos' in title for title in titles))

    def test_journal_without_format(self):
        self.bcp.l10n_pe_batch_format = False
        batch = self._batch(self.j_bcp, self._payments(self.j_bcp, (100.0,), [self.s1]))
        errors = batch.check_payments_for_errors()
        self.assertTrue(any('formato' in error['title'] for error in errors))

    def test_pure_helpers(self):
        self.assertEqual(bank_formats.clean_text('Ñandú & Cía.'), 'Nandu  Cia')
        self.assertEqual(bank_formats.amount(1234.5, 10), '0000123450')
        self.assertEqual(bank_formats.amount(1234.5, 10, point=True), '0001234.50')
        header = {'currency': 'PEN', 'payment_date': date(2026, 10, 12), 'charge_acc': '123',
                  'company_name': 'X', 'company_vat': '20100070970', 'reference': 'L',
                  'options': {}, 'now': None}
        line = {'doc_type': '6', 'doc_number': '20131312955', 'name': 'Y', 'account': '1' * 20,
                'is_cci': True, 'account_kind': 'checking', 'amount': 10.0, 'reference': 'F1'}
        for key, (builder, _label, _grouped) in bank_formats.FORMATS.items():
            if key == 'interbank':
                continue  # usa la hora local del lote
            text = builder(header, [line])
            self.assertTrue(text.endswith('\r\n'), key)

    # ------------------------------------------------------------------
    # BCP: estructura de proveedores, comprobantes y cuenta preferida
    # ------------------------------------------------------------------
    _bill_number = 0

    def _bill(self, partner, amount, move_type='in_invoice', partner_bank=None):
        TestBatchPayment._bill_number += 1
        bill = self.env['account.move'].create({
            'move_type': move_type, 'partner_id': partner.id,
            'l10n_latam_document_number': 'F001-%06d' % (700000 + TestBatchPayment._bill_number),
            'invoice_date': date(2026, 10, 5),
            'partner_bank_id': partner_bank.id if partner_bank else False,
            'invoice_line_ids': [Command.create({
                'name': 'Servicio', 'quantity': 1, 'price_unit': amount,
                'tax_ids': [Command.clear()]})],
        })
        bill.action_post()
        return bill

    def _pay_bills(self, bills, journal, group=False):
        line = journal.outbound_payment_method_line_ids.filtered(lambda l: l.code == 'pe_bank_txt')
        wizard = self.env['account.payment.register'].with_context(
            active_model='account.move', active_ids=bills.ids).create({
                'journal_id': journal.id, 'payment_method_line_id': line.id,
                'payment_date': date(2026, 10, 12), 'group_payment': group})
        return wizard._create_payments()

    def test_bcp_supplier_layout(self):
        rows = self._export(self._batch(self.j_bcp, self._payments(self.j_bcp, (100.0,), [self.s1])))
        header, detail = rows[0], rows[1]
        self.assertEqual(len(header), 113, 'cabecera de proveedores: sin subtipo, con ITF')
        self.assertEqual(header[15:20], 'C0001', 'cuenta corriente en soles')
        self.assertEqual(header[97], 'N', 'sin exoneración del ITF')
        self.assertEqual(len(detail), 196)
        self.assertEqual(detail[22], '1', 'modalidad: abono en cuenta')
        self.assertEqual(detail[-1], 'S', 'valida el documento del beneficiario')

    def test_bcp_journal_options(self):
        self.j_bcp.write({'l10n_pe_batch_itf_exempt': True, 'l10n_pe_batch_validate_idc': False})
        rows = self._export(self._batch(self.j_bcp, self._payments(self.j_bcp, (100.0,), [self.s1])))
        self.assertEqual(rows[0][97], 'S')
        self.assertEqual(rows[1][-1], 'N')

    def test_bcp_groups_supplier_and_lists_documents(self):
        partner, bank = self.s1
        bills = self._bill(partner, 1000.0, partner_bank=bank) | self._bill(partner, 500.0, partner_bank=bank)
        payments = self._pay_bills(bills, self.j_bcp)
        self.assertEqual(len(payments), 2, 'un pago por factura')
        batch = self._batch(self.j_bcp, payments)
        rows = self._export(batch)
        self.assertEqual(rows[0][1:7], '000001', 'un solo abono al proveedor')
        self.assertEqual([row[0] for row in rows], ['1', '2', '3', '3'])
        self.assertIn('00000000001500.00', rows[1])
        numbers = sorted(row[2:17] for row in rows[2:])
        self.assertEqual(numbers, sorted(b.l10n_latam_document_number.replace('-', '').rjust(15, '0')
                                         for b in bills))
        self.assertEqual(sorted(row[17:] for row in rows[2:]),
                         ['00000000000500.00', '00000000001000.00'])
        self.assertTrue(all(row[1] == 'F' for row in rows[2:]))
        self.assertEqual((batch.l10n_pe_export_count, batch.l10n_pe_export_total), (1, 1500.0))

    def test_bcp_matches_bank_macro(self):
        """El ejemplo de la plantilla del BCP («Archivo Excel Proveedores
        Input»), armado campo por campo como lo hace su macro: cabecera
        con cuenta maestra, abono por RUC y un comprobante."""
        header = {
            'currency': 'PEN', 'payment_date': date(2023, 8, 24),
            'charge_acc': '1919864095021', 'company_name': 'Ref Emp 10106381696',
            'reference': 'Referencia PaP',
            'options': {'itf_exempt': False, 'charge_master': True, 'validate_idc': True},
        }
        line = {
            'doc_type': '6', 'doc_number': '10106381696', 'name': 'AQUINO LLOCLLA EBER ORLANDO',
            'account': '19422496979019', 'is_cci': False, 'account_kind': 'savings',
            'amount': 318.6, 'reference': 'Referencia Beneficiario 10106381696',
            'documents': [{'type': 'F', 'number': 'E001-25', 'amount': 318.6}],
        }
        rows = bank_formats.bcp_txt(header, [line]).split('\r\n')[:-1]
        checksum = str(int('22496979019') + int('9864095021')).rjust(15, '0')
        self.assertEqual(rows, [
            '1' + '000001' + '20230824' + 'M' + '0001' + '1919864095021'.ljust(20)
            + '318.60'.rjust(17, '0') + 'Referencia PaP'.ljust(40) + 'N' + checksum,
            '2' + 'A' + '19422496979019'.ljust(20) + '1' + '6' + '10106381696'.ljust(12)
            + '   ' + 'AQUINO LLOCLLA EBER ORLANDO'.ljust(75)
            + 'Referencia Beneficiario 10106381696'.ljust(40)
            + 'Ref Emp 10106381696'.ljust(20) + '0001' + '318.60'.rjust(17, '0') + 'S',
            '3' + 'F' + 'E00125'.rjust(15, '0') + '318.60'.rjust(17, '0'),
        ])
        self.assertEqual([len(row) for row in rows], [113, 196, 34])

    def test_bcp_document_letters(self):
        """Letras del BCP: la boleta y el recibo por honorarios van como D
        (otros); la B del banco es la nota de débito de la empresa."""
        batch = self.env['account.batch.payment']
        letters = {
            code: batch._l10n_pe_document_code(self.env['account.move'].new({
                'l10n_latam_document_type_id': self.env.ref('l10n_pe.' + xmlid).id}))
            for code, xmlid in [('01', 'document_type01'), ('02', 'document_type03'),
                                ('03', 'document_type02'), ('07', 'document_type07'),
                                ('08', 'document_type08')]}
        self.assertEqual(letters, {'01': 'F', '02': 'D', '03': 'D', '07': 'N', '08': 'C'})

    def test_bcp_without_documents_option(self):
        partner, bank = self.s1
        self.j_bcp.l10n_pe_batch_documents = False
        payments = self._pay_bills(self._bill(partner, 300.0, partner_bank=bank), self.j_bcp)
        rows = self._export(self._batch(self.j_bcp, payments))
        self.assertEqual([row[0] for row in rows], ['1', '2'])

    def test_bcp_credit_note_goes_without_detail(self):
        partner, bank = self.s1
        bills = self._bill(partner, 1000.0, partner_bank=bank) \
            | self._bill(partner, 200.0, 'in_refund', partner_bank=bank)
        payments = self._pay_bills(bills, self.j_bcp, group=True)
        rows = self._export(self._batch(self.j_bcp, payments))
        self.assertEqual([row[0] for row in rows], ['1', '2'], 'sin restas en el detalle')
        self.assertIn('00000000000800.00', rows[1])

    def test_prefers_supplier_account_in_journal_bank(self):
        partner, ibk_account = self.s3
        Bank = self.env['res.partner.bank']
        Bank.create({'partner_id': partner.id, 'bank_id': self.bcp.id, 'acc_number': '191-0000001-1-01',
                     'l10n_pe_account_kind': 'savings', 'allow_out_payment': True})
        checking = Bank.create({'partner_id': partner.id, 'bank_id': self.bcp.id,
                                'acc_number': '191-0000002-0-02', 'allow_out_payment': True})
        Bank.create({'partner_id': partner.id, 'bank_id': self.bcp.id, 'acc_number': '191-0000003-0-03',
                     'allow_out_payment': False})
        # Asistente de pago desde la factura, que trae la cuenta de Interbank.
        payment = self._pay_bills(self._bill(partner, 100.0, partner_bank=ibk_account), self.j_bcp)
        self.assertEqual(payment.partner_bank_id, checking, 'corriente BCP habilitada para pagos')
        # Pago manual: también por defecto.
        manual = self.env['account.payment'].create({
            'payment_type': 'outbound', 'partner_type': 'supplier', 'partner_id': partner.id,
            'journal_id': self.j_bcp.id, 'amount': 10.0})
        self.assertEqual(manual.partner_bank_id, checking)
        # Desde un banco sin formato de pago masivo no se cambia nada.
        self.bcp.l10n_pe_batch_format = False
        payment = self._pay_bills(self._bill(partner, 100.0, partner_bank=ibk_account), self.j_bcp)
        self.assertEqual(payment.partner_bank_id, ibk_account)

    def test_untrusted_first_account_does_not_skip_the_payment(self):
        """Proveedor cuya primera cuenta (otro banco) no está habilitada y
        que tiene una habilitada en el banco del diario: pagando varios
        proveedores a la vez, su pago se crea con la del banco del diario
        (antes Odoo lo omitía sin avisar)."""
        partner = self.env['res.partner'].create({
            'name': 'Proveedor Cuatro (test)', 'is_company': True, 'vat': '20100128056',
            'l10n_latam_identification_type_id': self.env.ref('l10n_pe.it_RUC').id,
            'country_id': self.env.ref('base.pe').id})
        Bank = self.env['res.partner.bank']
        Bank.create({'partner_id': partner.id, 'bank_id': self.bbva.id,
                     'acc_number': '0011-0999-0200000001', 'allow_out_payment': False})
        bcp_account = Bank.create({'partner_id': partner.id, 'bank_id': self.bcp.id,
                                   'acc_number': '191-0000009-0-09', 'allow_out_payment': True})
        bills = self._bill(partner, 100.0) | self._bill(self.s1[0], 50.0)
        payments = self._pay_bills(bills, self.j_bcp)
        self.assertEqual(len(payments), 2)
        self.assertEqual(payments.filtered(lambda p: p.partner_id == partner).partner_bank_id,
                         bcp_account)

    def test_group_by_beneficiary(self):
        base = {'doc_type': '6', 'doc_number': '20100070970', 'name': 'X', 'account': '1' * 13,
                'is_cci': False, 'account_kind': 'checking', 'reference': 'R'}
        lines = [dict(base, amount=100.0, documents=[{'type': 'F', 'number': 'F1', 'amount': 100.0}]),
                 dict(base, amount=50.0, documents=[]),
                 dict(base, account='2' * 13, amount=70.0,
                      documents=[{'type': 'F', 'number': 'F2', 'amount': 60.0}])]
        groups = bank_formats.group_by_beneficiary(lines)
        self.assertEqual([g['amount'] for g in groups], [150.0, 70.0])
        self.assertEqual(groups[0]['documents'], [], 'un pago sin comprobantes: sin detalle')
        self.assertEqual(groups[1]['documents'], [], 'el detalle no suma el abono')

    def test_batch_pdf_common_layout(self):
        """«Imprimir» del lote sale con el formato común de la suite, en A4."""
        batch = self._batch(self.j_bcp, self._payments(self.j_bcp))
        Report = self.env['ir.actions.report']
        html, _type = Report._render_qweb_html(
            'account_batch_payment.print_batch_payment', batch.ids)
        html = html.decode()
        self.assertIn('Lote de pago a proveedores', html)
        self.assertIn('pe-doc-table', html)
        self.assertIn(self.s1[0].name, html)
        self.assertNotIn('-1,330.50', html, 'el total del lote de pagos va sin signo')
        report = Report._get_report('account_batch_payment.print_batch_payment')
        self.assertEqual(report.get_paperformat(), self.env.ref('al_report_base.paperformat_pe_a4'))
