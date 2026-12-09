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


# Los tests heredados ya corren en su propia clase.
for _name in dir(TestLetterV9BankOperations):
    if _name.startswith('test_') and _name not in TestLetterUx.__dict__:
        setattr(TestLetterUx, _name, None)
