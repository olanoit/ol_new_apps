# -*- coding: utf-8 -*-
from odoo import fields, models


class AccountJournal(models.Model):
    _inherit = 'account.journal'

    l10n_pe_journal_kind = fields.Selection(
        [('movement', 'Movimiento'),
         ('opening', 'Apertura'),
         ('closing', 'Cierre')],
        string='Naturaleza del diario', default='movement',
        help='Distingue los asientos de apertura y de cierre de los de '
             'movimiento. Los libros electrónicos los tratan de forma '
             'distinta: el asiento de apertura abre el ejercicio y el de '
             'cierre lo salda, y ninguno de los dos es una operación del '
             'periodo.')

    l10n_pe_exclude_from_books = fields.Boolean(
        string='Excluir del PLE',
        help='Los asientos de este diario no se incluyen en los libros '
             'electrónicos. Se usa para diarios auxiliares o de conciliación '
             'que no representan operaciones declarables.')

    def _l10n_pe_outstanding_account(self, direction):
        """Cuenta en la que un movimiento de banco registrado fuera de un pago
        (desembolso de factoring, cobro de una letra, apertura de un depósito,
        cuota de un préstamo) espera al extracto, como los pagos de Odoo: la de
        pagos (``outbound``) o cobros (``inbound``) pendientes del primer
        método del diario; sin ella, la cuenta del banco. Así el extracto se
        concilia con el asiento y el saldo del banco no se duplica."""
        self.ensure_one()
        lines = self.outbound_payment_method_line_ids if direction == 'outbound' \
            else self.inbound_payment_method_line_ids
        account = lines.payment_account_id[:1]
        if not account:
            ref = 'account_journal_payment_credit_account_id' if direction == 'outbound' \
                else 'account_journal_payment_debit_account_id'
            account = self.env['account.chart.template'].with_context(
                allowed_company_ids=self.company_id.root_id.ids).ref(ref, raise_if_not_found=False) \
                or self.env['account.account']
        return account or self.default_account_id
