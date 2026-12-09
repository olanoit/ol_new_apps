# -*- coding: utf-8 -*-
"""Controles y proceso del canje (revisión de la experiencia de uso, 12/2026).

- Entrega 1: no se crean registros desde los campos de selección, la cuenta
  sale del documento, número de letra único, vencimientos posteriores al
  canje y refinanciación posterior al protesto.
"""
from datetime import date

from odoo.exceptions import UserError, ValidationError
from odoo.tests import tagged

from .test_letter_v9_bank_operations import TestLetterV9BankOperations


@tagged('post_install', '-at_install')
class TestLetterUx(TestLetterV9BankOperations):

    def _draft_letter(self, amount=1000.0, letters=2):
        invoice = self._invoice(amount)
        term_line = invoice.line_ids.filtered(lambda l: l.display_type == 'payment_term')
        letter = self.env['l10n_pe.letter'].create({
            'partner_id': self.partner.id, 'type': 'out_invoice',
            'journal_id': self.letter_journal.id,
            'invoice_line_ids': [(0, 0, {
                'document_type_id': self.doc_type.id, 'move_line_id': term_line.id,
                'imp_div': amount})],
        })
        letter.invoice_date = date(2026, 8, 10)
        letter.action_checked()
        letter.write({'number_letter': letters, 'letter_end_date': date(2026, 9, 10),
                      'range_date': 30})
        letter.action_create_letters()
        return letter, term_line

    # ------------------------------------------------------------------
    # Entrega 1
    # ------------------------------------------------------------------
    def test_cuenta_sale_del_documento(self):
        letter, term_line = self._draft_letter()
        self.assertEqual(letter.invoice_line_ids.account_id, term_line.account_id)

    def test_tipos_de_documento_del_canje(self):
        field = self.env['l10n_pe.letter.invoice.line']._fields['document_type_id']
        self.assertIn("'01'", field.domain)
        self.assertNotIn("'02'", field.domain, 'el recibo por honorarios no se canjea')

    def test_numero_de_letra_unico(self):
        first = self._redeemed_letter(letters=1, amount=500.0)
        second, _term = self._draft_letter(amount=500.0, letters=1)
        with self.assertRaises(ValidationError):
            second.letter_line_ids.nro_letter = first.letter_line_ids.nro_letter

    def test_vencimiento_posterior_al_canje(self):
        letter, _term = self._draft_letter()
        letter.letter_line_ids[0].expiration_date = letter.invoice_date
        for index, line in enumerate(letter.letter_line_ids, start=1):
            line.nro_letter = 'VEN-%d-%d' % (letter.id, index)
        with self.assertRaisesRegex(UserError, 'posterior a la fecha del canje'):
            letter.action_redeemed()

    def test_refinanciacion_no_anterior_al_protesto(self):
        letter = self._sent('discount')
        self._apply(letter, 'settle_discount', interest_amount=30.0, when=date(2026, 8, 21))
        first = letter.letter_line_ids[0]
        self._apply(letter, 'protest', lines=first, when=date(2026, 8, 25))
        with self.assertRaisesRegex(UserError, 'anterior al protesto'):
            self.env['l10n_pe.letter'].create_refinance(letter, date(2026, 8, 24))

    def test_refinanciacion_avisa_letras_en_el_banco(self):
        letter = self._sent('billing')
        wizard = self.env['l10n_pe.letter.refinance.wizard'].create({'letter_id': letter.id})
        self.assertIn(letter.letter_line_ids[0].nro_letter, wizard.bank_warning)
        self.assertEqual(wizard.refinance_date, date.today())

    # ------------------------------------------------------------------
    # Entrega 2
    # ------------------------------------------------------------------
    def test_factura_sin_elegir_tipo(self):
        invoice = self._invoice(700.0)
        term_line = invoice.line_ids.filtered(lambda l: l.display_type == 'payment_term')
        letter = self.env['l10n_pe.letter'].create({
            'partner_id': self.partner.id, 'type': 'out_invoice',
            'journal_id': self.letter_journal.id})
        probe = self.env['l10n_pe.letter.invoice.line'].new({'letter_id': letter.id})
        self.assertIn(term_line, probe.domain_move_line_id._origin,
                      'sin tipo de documento se listan todas las facturas pendientes')

    def test_agregar_documentos(self):
        invoices = self._invoice(300.0) | self._invoice(400.0)
        letter = self.env['l10n_pe.letter'].create({
            'partner_id': self.partner.id, 'type': 'out_invoice',
            'journal_id': self.letter_journal.id})
        Wizard = self.env['l10n_pe.letter.add.invoice.wizard'].with_context(default_letter_id=letter.id)
        wizard = Wizard.create({})
        terms = invoices.line_ids.filtered(lambda l: l.display_type == 'payment_term')
        self.assertTrue(terms <= wizard.line_ids.move_line_id)
        with self.assertRaises(UserError):
            wizard.action_add()
        wizard.line_ids.filtered(lambda l: l.move_line_id in terms).selected = True
        wizard.action_add()
        self.assertEqual(sorted(letter.invoice_line_ids.mapped('imp_div')), [300.0, 400.0])
        self.assertEqual(letter.invoice_line_ids.account_id, terms.account_id)
        again = Wizard.create({})
        self.assertFalse(terms & again.line_ids.move_line_id, 'no se ofrece dos veces el mismo documento')

    def test_fecha_del_canje_por_defecto(self):
        letter = self.env['l10n_pe.letter'].with_context(default_type='out_invoice').create({
            'partner_id': self.partner.id})
        self.assertEqual(letter.invoice_date, date.today())

    def test_numeracion_automatica(self):
        self.letter_journal.l10n_pe_letter_sequence_id = self.env['ir.sequence'].create({
            'name': 'Letras test', 'prefix': 'LT-', 'padding': 5})
        letter, _term = self._draft_letter()
        letter.action_redeemed()
        self.assertTrue(all(n.startswith('LT-') for n in letter.letter_line_ids.mapped('nro_letter')))

    def test_envio_con_cuenta_bancaria_y_sin_planilla(self):
        self.bank_journal.bank_account_id = self.env['res.partner.bank'].create({
            'account_number': '191-0000000-0-01', 'partner_id': self.company.partner_id.id,
            'l10n_pe_bank_id': self.bank.id})
        letter = self._redeemed_letter(letters=1, amount=500.0)
        wizard = self.env['l10n_pe.letter.canje.wizard'].create({
            'letter_id': letter.id, 'letter_type': 'billing', 'canje_type': 'all',
            'bank_journal_id': self.bank_journal.id})
        self.assertEqual(wizard.bank_id, self.bank)
        self.assertEqual(wizard.date_canje, date.today())
        wizard.date_canje = date(2026, 8, 20)
        wizard.action_canje()
        self.assertEqual(letter.state, 'banked', 'sin número de planilla también queda bancarizado')

    def test_botones_del_banco_segun_las_letras(self):
        letter = self._redeemed_letter(letters=1, amount=500.0)
        self.assertFalse(letter.l10n_pe_can_settle_discount or letter.l10n_pe_can_collect
                         or letter.l10n_pe_can_protest, 'en cartera no hay operaciones del banco')
        letter = self._sent('discount')
        self.assertTrue(letter.l10n_pe_can_settle_discount)
        self.assertFalse(letter.l10n_pe_can_collect, 'sin liquidar no hay préstamo que cancelar')
        self.assertTrue(letter.l10n_pe_can_protest)

    def test_liquidacion_trae_las_letras(self):
        letter = self._sent('discount')
        wizard = self.env['l10n_pe.letter.bank.wizard'].with_context(
            **letter._action_bank_operation('settle_discount')['context']).create({
                'bank_journal_id': self.bank_journal.id})
        self.assertEqual(wizard.letter_line_ids, letter.letter_line_ids)
        protest = self.env['l10n_pe.letter.bank.wizard'].with_context(
            **letter._action_bank_operation('protest')['context']).create({
                'bank_journal_id': self.bank_journal.id})
        self.assertFalse(protest.letter_line_ids, 'con varias letras, el protesto se elige a mano')

    # ------------------------------------------------------------------
    # Entrega 3
    # ------------------------------------------------------------------
    def test_resumen_para_la_lista(self):
        letter = self._sent('discount')
        self._apply(letter, 'settle_discount', interest_amount=30.0, when=date(2026, 8, 21))
        first, second = letter.letter_line_ids
        self._apply(letter, 'collected', lines=second)
        self.assertEqual(letter.l10n_pe_amount_total, 1000.0)
        self.assertEqual(letter.l10n_pe_amount_due, 500.0, 'la cobrada ya no suma al saldo')
        self.assertEqual(letter.l10n_pe_next_due_date, first.expiration_date)

    def test_etiquetas(self):
        Letter = self.env['l10n_pe.letter']
        self.assertEqual(dict(Letter._fields['state'].selection)['checked'], 'Confirmado')
        self.assertEqual(Letter._fields['range_date'].string, 'Días entre letras')
        self.assertEqual(self.env['l10n_pe.letter.line']._fields['letter_type'].string, 'Situación')
        self.assertEqual(self.env['l10n_pe.letter.invoice.line']._fields['imp_div'].string,
                         'Importe a canjear')

    def test_cuentas_bancarias_en_la_moneda_de_las_letras(self):
        letter = self._redeemed_letter()
        other = self.env['res.currency'].with_context(active_test=False).search(
            [('id', '!=', letter.currency_id.id), ('name', 'in', ('EUR', 'PEN'))], limit=1)
        other.active = True
        other_journal = self.env['account.journal'].create({
            'name': 'Banco en otra moneda', 'code': 'BOTR', 'type': 'bank', 'currency_id': other.id})
        journals = letter._l10n_pe_bank_journals()
        self.assertNotIn(other_journal, journals)
        self.assertTrue(journals)


# Los tests heredados ya corren en su propia clase.
for _name in dir(TestLetterV9BankOperations):
    if _name.startswith('test_') and _name not in TestLetterUx.__dict__:
        setattr(TestLetterUx, _name, None)
