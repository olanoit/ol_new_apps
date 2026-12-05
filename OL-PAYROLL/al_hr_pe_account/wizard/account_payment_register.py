# -*- coding: utf-8 -*-
from odoo import models


class AccountPaymentRegister(models.TransientModel):
    _inherit = 'account.payment.register'

    def _get_batch_available_partner_banks(self, batch_result, journal):
        """La CTS se deposita en la cuenta CTS del trabajador y el resto de
        la planilla nunca va a esa cuenta (es un depósito intangible).

        Se acota la lista de cuentas candidatas, no la elegida: así la
        preferencia por banco del diario (al_l10n_pe_batch_payment) y la
        elección nativa escogen siempre dentro del tipo de cuenta correcto,
        sin depender del orden de los módulos. Sin una cuenta válida el pago
        queda sin cuenta y el lote lo señala, en vez de abonar donde no
        corresponde."""
        banks = super()._get_batch_available_partner_banks(batch_result, journal)
        if batch_result['payment_values']['payment_type'] != 'outbound' or not banks:
            return banks
        lines = batch_result['lines']
        # sudo: la cuenta CTS es un campo de RR. HH. y el contador que paga
        # no lo lee; solo se usa para filtrar las cuentas del propio pago.
        # Se busca por la cuenta y no por el contacto: los asientos antiguos
        # pueden llevar un contacto anterior del trabajador.
        cts_accounts = self.env['hr.employee'].sudo().with_context(active_test=False).search(
            [('cts_bank_account_id', 'in', banks.ids)]).cts_bank_account_id
        company = lines.company_id[:1]
        # sudo: el parámetro de planilla es de nómina; solo se lee su cuenta
        # de CTS por pagar para reconocer las líneas de CTS.
        cts_payable = company.sudo().l10n_pe_main_parameter_id.with_company(company).cts_payable_account_id
        if cts_payable and lines.account_id == cts_payable:
            return banks & cts_accounts
        return banks - cts_accounts
