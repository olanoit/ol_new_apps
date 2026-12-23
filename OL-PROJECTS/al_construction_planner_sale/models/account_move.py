# -*- coding: utf-8 -*-
from datetime import timedelta

from odoo import api, fields, models
from odoo.exceptions import UserError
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

    # Paquete 19 de CREVAL, CR-149: la cuota que se cobra vence a «Plazo de
    # cobro (días)» del contrato desde la fecha de la factura.
    construction_collection_days = fields.Integer(
        string='Plazo de cobro (días)', copy=False, readonly=True)

    def _construction_rebuilds_terms(self):
        """Factura de una valorización por partidas: sus cuotas las fija el
        contrato de obra (la valorización por hitos sigue sus condiciones de
        pago)."""
        self.ensure_one()
        # sudo: quien factura puede no ver el planificador; solo se lee si la
        # valorización es por hitos.
        valuation_sudo = self.construction_valuation_id.sudo()
        return bool(valuation_sudo and self.construction_collection_days
                    and self.is_sale_document(include_receipts=False)
                    and not valuation_sudo.milestone_line_ids)

    @api.depends('construction_guarantee_amount', 'construction_guarantee_date',
                 'construction_collection_days')
    def _compute_needed_terms(self):
        super()._compute_needed_terms()
        for invoice in self:
            if not invoice.needed_terms or not invoice._construction_rebuilds_terms():
                if invoice.needed_terms:
                    invoice._construction_split_guarantee()
                continue
            # CR-150: las cuotas salen siempre de los datos de la factura
            # (total, plazo de cobro, importe y fecha del fondo), no de las
            # cuotas del cálculo anterior: el resultado es el mismo cuantas
            # veces se recalcule.
            balance = sum(v['balance'] for v in invoice.needed_terms.values())
            amount_currency = sum(v['amount_currency'] for v in invoice.needed_terms.values())
            invoice_date = invoice.invoice_date or fields.Date.context_today(invoice)
            due = invoice_date + timedelta(days=invoice.construction_collection_days)
            terms = {}

            def add(date, term_balance, term_currency):
                key = frozendict({'move_id': invoice.id, 'date_maturity': date,
                                  'discount_date': False})
                values = terms.setdefault(key, {
                    'balance': 0.0, 'amount_currency': 0.0, 'discount_date': False,
                    'discount_balance': 0.0, 'discount_amount_currency': 0.0})
                values['balance'] += term_balance
                values['amount_currency'] += term_currency

            fund_due = invoice.construction_guarantee_date
            fund = invoice.currency_id.round(invoice.construction_guarantee_amount or 0.0)
            if fund and fund_due and abs(fund) < abs(amount_currency):
                sign = -1 if amount_currency < 0 else 1
                fund_currency = sign * fund
                rate = balance / amount_currency if amount_currency else 1.0
                fund_balance = invoice.company_currency_id.round(fund_currency * rate)
                add(due, balance - fund_balance, amount_currency - fund_currency)
                add(fund_due, fund_balance, fund_currency)
            else:
                add(due, balance, amount_currency)
            invoice.needed_terms = terms

    def _construction_split_guarantee(self):
        """Valorización por hitos: el fondo sale de la última cuota de sus
        condiciones de pago (CR-142)."""
        self.ensure_one()
        amount = self.construction_guarantee_amount
        due = self.construction_guarantee_date
        if not amount or not due or not self.is_sale_document(include_receipts=False) \
                or not self.construction_valuation_id:
            return
        key = max(self.needed_terms, key=lambda k: k['date_maturity'] or fields.Date.today())
        values = self.needed_terms[key]
        fund_key = frozendict(dict(key, date_maturity=due))
        if fund_key in self.needed_terms:
            return
        sign = -1 if values['amount_currency'] < 0 else 1
        fund_currency = sign * self.currency_id.round(amount)
        if abs(fund_currency) >= abs(values['amount_currency']):
            return
        rate = values['balance'] / values['amount_currency'] if values['amount_currency'] else 1.0
        fund_balance = self.company_currency_id.round(fund_currency * rate)
        terms = dict(self.needed_terms)
        terms[key] = dict(values, balance=values['balance'] - fund_balance,
                          amount_currency=values['amount_currency'] - fund_currency)
        fund_values = dict(values, balance=fund_balance, amount_currency=fund_currency)
        for field in ('discount_balance', 'discount_amount_currency'):
            if field in fund_values:
                fund_values[field] = 0.0
        terms[fund_key] = fund_values
        self.needed_terms = terms

    @api.onchange('invoice_date')
    def _onchange_construction_invoice_date(self):
        # CR-149: en el borrador, el fondo sigue a la fecha de la factura (sin
        # fecha, la de hoy). La pantalla lo muestra; al guardar lo escribe
        # «write» (CR-203), porque el campo es de solo lectura.
        if self.construction_valuation_id and self.construction_guarantee_amount:
            # sudo: quien factura puede no ver el planificador; solo se lee el plazo.
            valuation_sudo = self.construction_valuation_id.sudo()
            self.construction_guarantee_date = valuation_sudo._construction_guarantee_due(
                self.invoice_date or fields.Date.context_today(self))

    def write(self, vals):
        res = super().write(vals)
        # Paquete 22 de CREVAL, CR-203: el vencimiento del fondo y sus cuotas
        # siguen a la fecha del borrador, venga de la pantalla, de una
        # importación o de otro proceso. El método filtra las facturas de
        # valorización en borrador; las demás no cambian.
        if 'invoice_date' in vals:
            self._construction_sync_guarantee_date()
        return res

    @api.onchange('invoice_payment_term_id')
    def _onchange_construction_payment_term(self):
        if self.invoice_payment_term_id and self._construction_rebuilds_terms():
            return {'warning': {
                'title': self.env._('Cuotas del contrato'),
                'message': self.env._(
                    'Las cuotas de la factura de una valorización las fija el contrato de obra '
                    '(plazo de cobro y devolución del fondo); las condiciones de pago no las '
                    'cambian.')}}

    def _construction_sync_guarantee_date(self):
        """CR-142 y CR-149: el plazo de cobro y el vencimiento del fondo se
        toman del contrato desde la fecha de la factura (sin fecha, la de hoy,
        que es la que toma al publicar)."""
        for move in self.filtered(lambda m: m.state == 'draft' and m.construction_valuation_id):
            # sudo: lo publica contabilidad, que puede no ver el planificador.
            valuation_sudo = move.sudo().construction_valuation_id
            contract = valuation_sudo._construction_terms_contract_for_invoice()
            vals = {}
            if move.construction_collection_days and contract.collection_days \
                    and contract.collection_days != move.construction_collection_days:
                vals['construction_collection_days'] = contract.collection_days
            if move.construction_guarantee_amount:
                invoice_date = move.invoice_date or fields.Date.context_today(move)
                due = invoice_date + timedelta(days=contract.guarantee_return_days or 0)
                if due != move.construction_guarantee_date:
                    vals['construction_guarantee_date'] = due
            if vals:
                move.write(vals)

    def _construction_check_term_dates(self):
        """CR-149, punto 5: ninguna cuota de la factura de una valorización
        vence el día de emisión o antes."""
        for move in self.filtered(lambda m: m.construction_valuation_id
                                  and m.is_sale_document(include_receipts=False)):
            invoice_date = move.invoice_date or fields.Date.context_today(move)
            for index, line in enumerate(move.line_ids.filtered(
                    lambda l: l.display_type == 'payment_term').sorted('date_maturity'), start=1):
                if line.date_maturity and line.date_maturity <= invoice_date:
                    # sudo: el nombre del contrato, para quien factura sin ver el planificador.
                    contract = move.sudo().construction_valuation_id \
                        ._construction_terms_contract_for_invoice()
                    raise UserError(self.env._(
                        'La cuota %(n)03d de %(move)s vence el %(date)s, el día de emisión o antes: '
                        'SUNAT la rechaza. Revise el plazo de cobro del contrato %(contract)s.',
                        n=index, move=move.display_name,
                        date=line.date_maturity.strftime('%d/%m/%Y'),
                        contract=contract.display_name or ''))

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
        self._construction_check_term_dates()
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
