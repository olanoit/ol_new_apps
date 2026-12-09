# -*- coding: utf-8 -*-
from odoo import Command, api, fields, models
from odoo.exceptions import UserError


class L10nLatamPaymentMassTransfer(models.TransientModel):
    _inherit = 'l10n_latam.payment.mass.transfer'

    l10n_pe_warning = fields.Text(
        string='Avisos', compute='_compute_l10n_pe_warning',
        help='Cheques diferidos que aún no se pueden cobrar o con el plazo de presentación '
             'vencido, si se depositan en un banco.')

    @api.depends('check_ids', 'payment_date', 'destination_journal_id')
    def _compute_l10n_pe_warning(self):
        for wizard in self:
            messages = []
            if wizard.destination_journal_id.type == 'bank' and wizard.payment_date:
                messages = wizard.check_ids._origin._l10n_pe_presentation_warnings(wizard.payment_date)
            wizard.l10n_pe_warning = '\n'.join(messages) or False

    def _create_payments(self):
        # Un cheque depositado que el banco rechaza está en el diario del banco,
        # que no tiene métodos de cheques: el nativo no puede sacarlo de ahí.
        self.ensure_one()
        # Un diario de cheques recibe cheques de terceros; el del banco, no.
        check_journal = self.journal_id.inbound_payment_method_line_ids.filtered(
            lambda l: l.code == 'in_third_party_checks')
        if check_journal or self.journal_id.type != 'bank':
            return super()._create_payments()
        return self._l10n_pe_create_rejection_payments()

    def _l10n_pe_create_rejection_payments(self):
        """El banco devuelve el cheque: sale del banco con su método manual (el
        extracto con el cargo del rechazo se concilia contra este pago) y entra
        al diario de cheques de destino, normalmente Cheques rechazados."""
        in_line = self.destination_journal_id.inbound_payment_method_line_ids.filtered(
            lambda l: l.code == 'in_third_party_checks')[:1]
        if not in_line:
            raise UserError(self.env._(
                'Un cheque que está en el banco solo puede pasar a un diario de cheques '
                '(por ejemplo, Cheques rechazados).'))
        out_line = self.journal_id._get_available_payment_method_lines('outbound').filtered(
            lambda l: l.code == 'manual')[:1] \
            or self.journal_id._get_available_payment_method_lines('outbound')[:1]
        checks = self.check_ids.filtered(lambda c: c.payment_method_line_id.code == 'new_third_party_checks'
                                         and c.currency_id == self.check_ids[0].currency_id)
        common = {
            'date': self.payment_date,
            'amount': sum(checks.mapped('amount')),
            'partner_id': self.env.company.partner_id.id,
            'memo': self.communication,
            'currency_id': checks[:1].currency_id.id,
            'l10n_latam_move_check_ids': [Command.link(c.id) for c in checks],
        }
        Payment = self.env['account.payment']
        outbound = Payment.create(dict(common, payment_type='outbound', journal_id=self.journal_id.id,
                                       payment_method_line_id=out_line.id))
        # Sin el contexto, publicar con un método que no es de cheques los desvincula.
        outbound.with_context(l10n_ar_skip_remove_check=True).action_post()
        inbound = Payment.create(dict(common, payment_type='inbound',
                                      journal_id=self.destination_journal_id.id,
                                      payment_method_line_id=in_line.id))
        inbound.action_post()
        inbound.message_post(body=self.env._('Este pago se creó desde: ') + outbound._get_html_link())
        outbound.message_post(body=self.env._('Se creó un segundo pago: ') + inbound._get_html_link())
        (outbound.move_id.line_ids + inbound.move_id.line_ids).filtered(
            lambda l: l.account_id == outbound.destination_account_id and not l.reconciled).reconcile()
        return outbound
