# -*- coding: utf-8 -*-
from datetime import timedelta

from odoo import api, fields, models
from odoo.tools import frozendict


class AccountMove(models.Model):
    _inherit = 'account.move'

    construction_valuation_id = fields.Many2one(
        'construction.valuation', string='Valorización de obra', readonly=True, copy=False,
        index='btree_not_null', check_company=True,
        help='La valorización confirmada por el cliente de la que nace la factura.')
    # Paquete 17 de CREVAL, CR-142: el fondo de garantía no va como línea
    # negativa sin impuesto (la localización la rechaza); la cuenta por
    # cobrar se divide en lo que se cobra ahora y el fondo retenido, con su
    # vencimiento. Mismos campos que la factura de contrata (puente de
    # contratas), que divide así su cuenta por pagar.
    construction_guarantee_amount = fields.Monetary(
        string='Fondo de garantía', copy=False, readonly=True, currency_field='currency_id')
    construction_guarantee_date = fields.Date(
        string='Vencimiento del fondo', copy=False, readonly=True)

    @api.depends('construction_guarantee_amount', 'construction_guarantee_date')
    def _compute_needed_terms(self):
        super()._compute_needed_terms()
        for invoice in self:
            amount = invoice.construction_guarantee_amount
            due = invoice.construction_guarantee_date
            if not amount or not due or not invoice.is_sale_document(include_receipts=False) \
                    or not invoice.construction_valuation_id or not invoice.needed_terms:
                continue
            # El fondo sale de la última cuota (con o sin plazo de pago).
            key = max(invoice.needed_terms, key=lambda k: k['date_maturity'] or fields.Date.today())
            values = invoice.needed_terms[key]
            fund_key = frozendict(dict(key, date_maturity=due))
            if fund_key in invoice.needed_terms:
                continue
            sign = -1 if values['amount_currency'] < 0 else 1
            fund_currency = sign * invoice.currency_id.round(amount)
            if abs(fund_currency) >= abs(values['amount_currency']):
                continue
            rate = values['balance'] / values['amount_currency'] if values['amount_currency'] \
                else 1.0
            fund_balance = invoice.company_currency_id.round(fund_currency * rate)
            terms = dict(invoice.needed_terms)
            terms[key] = dict(values, balance=values['balance'] - fund_balance,
                              amount_currency=values['amount_currency'] - fund_currency)
            fund_values = dict(values, balance=fund_balance, amount_currency=fund_currency)
            for field in ('discount_balance', 'discount_amount_currency'):
                if field in fund_values:
                    fund_values[field] = 0.0
            terms[fund_key] = fund_values
            invoice.needed_terms = terms

    def _construction_sync_guarantee_date(self):
        """CR-142: el vencimiento del fondo corre desde la fecha de la factura
        (sin fecha, la de hoy, que es la que toma al publicar)."""
        for move in self.filtered(lambda m: m.state == 'draft' and m.construction_valuation_id
                                  and m.construction_guarantee_amount):
            # sudo: lo publica contabilidad, que puede no ver el planificador.
            valuation_sudo = move.sudo().construction_valuation_id
            contract = valuation_sudo._construction_terms_contract_for_invoice()
            invoice_date = move.invoice_date or fields.Date.context_today(move)
            due = invoice_date + timedelta(days=contract.guarantee_return_days or 0)
            if due != move.construction_guarantee_date:
                move.construction_guarantee_date = due

    def action_post(self):
        # Antes de cualquier _post: cambiar el vencimiento recalcula las
        # cuotas y desharía las que otros módulos dividen al publicar (la
        # detracción de la localización).
        self._construction_sync_guarantee_date()
        return super().action_post()

    def _post(self, soft=True):
        # Control de la valorización (gancho de la fase 7, §6.4): la factura
        # no puede superar lo confirmado por el cliente en cada partida.
        # sudo: lo publica contabilidad, que puede no ver el planificador.
        valuations_sudo = self.sudo().construction_valuation_id
        for valuation_sudo in valuations_sudo:
            valuation_sudo._construction_check_invoice_balance()
        # Publicaciones que no pasan por action_post (publicación automática).
        self._construction_sync_guarantee_date()
        posted = super()._post(soft=soft)
        posted.sudo().construction_valuation_id._construction_sync_invoiced()
        return posted

    def button_draft(self):
        res = super().button_draft()
        # sudo: la valorización vuelve a «Confirmada» aunque quien reabre la
        # factura no vea el planificador.
        self.sudo().construction_valuation_id._construction_sync_invoiced()
        return res

    def button_cancel(self):
        res = super().button_cancel()
        # sudo: ídem al anular la factura.
        self.sudo().construction_valuation_id._construction_sync_invoiced()
        return res
