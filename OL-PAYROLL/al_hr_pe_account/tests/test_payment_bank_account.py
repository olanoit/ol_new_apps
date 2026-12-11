# -*- coding: utf-8 -*-
from odoo.tests import tagged

from .test_fase5_account import AccountCaseBase


@tagged('post_install', '-at_install')
class TestPaymentBankAccount(AccountCaseBase):
    """El pago de la CTS va a la cuenta CTS y el sueldo nunca a ella."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        # Las cuentas por pagar de la planilla, como en el plan peruano
        # (41x), son de tipo por pagar: el asistente de pagos las acepta.
        (cls.acc_neto | cls.acc_cts_payable).write({
            'account_type': 'liability_payable', 'reconcile': True})
        contact = cls.employee.work_contact_id
        Bank = cls.env['res.partner.bank']
        bank_a = cls.env['l10n_pe.bank'].create({'name': 'Banco haberes'})
        bank_b = cls.env['l10n_pe.bank'].create({'name': 'Banco CTS'})
        # La cuenta CTS se crea primero: la elección nativa la tomaría
        # para cualquier pago.
        cls.cts_account = Bank.create({
            'partner_id': contact.id, 'account_number': 'CTS-0001', 'l10n_pe_bank_id': bank_b.id,
            'allow_out_payment': True})
        cls.salary_account = Bank.create({
            'partner_id': contact.id, 'account_number': 'HAB-0001', 'l10n_pe_bank_id': bank_a.id,
            'allow_out_payment': True})
        cls.employee.cts_bank_account_id = cls.cts_account
        cls.bank_journal = cls.env['account.journal'].create({
            'name': 'Banco pagos', 'code': 'BPAG', 'type': 'bank',
            'company_id': cls.company.id})

    def _pay(self, account):
        move = self.env['account.move'].create({
            'move_type': 'entry', 'journal_id': self.journal.id, 'date': '2026-11-15',
            'line_ids': [
                (0, 0, {'account_id': self.acc_gasto.id, 'debit': 500.0}),
                (0, 0, {'account_id': account.id, 'credit': 500.0,
                        'partner_id': self.employee.work_contact_id.id}),
            ]})
        move.action_post()
        line = move.line_ids.filtered(lambda l: l.account_id == account)
        wizard = self.env['account.payment.register'].with_context(
            active_model='account.move.line', active_ids=line.ids).create({
                'journal_id': self.bank_journal.id, 'payment_date': '2026-11-15'})
        return wizard._create_payments()

    def test_cts_goes_to_the_cts_account(self):
        payment = self._pay(self.acc_cts_payable)
        self.assertEqual(payment.partner_bank_id, self.cts_account)

    def test_salary_never_goes_to_the_cts_account(self):
        payment = self._pay(self.acc_neto)
        self.assertEqual(payment.partner_bank_id, self.salary_account)
