# -*- coding: utf-8 -*-
from odoo import models


class AccountPaymentRegister(models.TransientModel):
    _inherit = 'account.payment.register'

    def _create_payments(self):
        self._construction_check_guarantee_return()
        return super()._create_payments()

    def _construction_check_guarantee_return(self):
        """Paquete 14 de CREVAL, CR-121: la cuota del fondo de garantía cuya
        devolución tiene reglas por cumplir no se paga. Solo mira facturas con
        fondo de una contrata."""
        # sudo: quien paga puede no ver las contratas.
        funds_sudo = self.env['construction.guarantee.fund'].sudo().search([
            ('move_line_id', 'in', self.line_ids.ids)])
        waiting_sudo = funds_sudo._construction_tier_waiting()
        if not waiting_sudo:
            return
        fund_lines = self.line_ids & waiting_sudo.move_line_id.sudo(False)
        if self.can_edit_wizard and (len(self.line_ids) == 1 or self.group_payment):
            # El pago cubre primero lo que vence antes: la cuota del fondo se
            # toca solo si el monto supera lo demás.
            rest = self.line_ids - fund_lines
            currency = self.line_ids[:1].currency_id
            paid = self.currency_id._convert(
                self.amount, currency, self.company_id, self.payment_date)
            if currency.compare_amounts(
                    paid, abs(sum(rest.mapped('amount_residual_currency')))) <= 0:
                return
        elif self.installments_mode in ('next', 'overdue', 'before_date') \
                and not self._get_total_amounts_to_pay(self.batches)['lines'] & fund_lines:
            return
        waiting_sudo._construction_check_return()
