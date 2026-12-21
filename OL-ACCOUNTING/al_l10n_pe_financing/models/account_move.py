import logging

from odoo import Command, _, api, fields, models
from odoo.exceptions import UserError
from odoo.tools import format_date, frozendict

from ..tools import amortization

_logger = logging.getLogger(__name__)

#: Condiciones pactadas: no se tocan con la factura publicada.
LOCKED_FIELDS = {
    'l10n_pe_fin_contract_date', 'l10n_pe_fin_rate', 'l10n_pe_fin_moratory_rate', 'l10n_pe_fin_installments',
    'l10n_pe_fin_down_percent', 'l10n_pe_fin_down_payment', 'l10n_pe_fin_first_due', 'l10n_pe_fin_line_ids',
}


class AccountMove(models.Model):
    _inherit = 'account.move'

    l10n_pe_fin_active = fields.Boolean(
        string='Venta financiada', compute='_compute_l10n_pe_fin_active', store=True)
    l10n_pe_fin_start_type = fields.Selection(related='invoice_payment_term_id.l10n_pe_fin_start')
    l10n_pe_fin_contract_date = fields.Date(string='Fecha del contrato', copy=False)
    # Sin copia: la factura duplicada toma las condiciones de su plan.
    l10n_pe_fin_rate = fields.Float(
        string='Interés compensatorio (TEA %)', digits=(7, 4), compute='_compute_l10n_pe_fin_rate',
        store=True, readonly=False, copy=False)
    l10n_pe_fin_moratory_rate = fields.Float(
        string='Interés moratorio (TEA %)', digits=(7, 4), compute='_compute_l10n_pe_fin_moratory_rate',
        store=True, readonly=False, copy=False)
    l10n_pe_fin_installments = fields.Integer(
        string='Número de cuotas', compute='_compute_l10n_pe_fin_installments', store=True, readonly=False, copy=False)
    l10n_pe_fin_down_percent = fields.Float(
        string='Cuota inicial (%)', digits=(5, 2), compute='_compute_l10n_pe_fin_down_percent', store=True,
        readonly=False, copy=False)
    l10n_pe_fin_down_payment = fields.Monetary(
        string='Cuota inicial', compute='_compute_l10n_pe_fin_down_payment', store=True, readonly=False, copy=False,
        help='Se cobra en la fecha de la factura y no genera intereses. Con porcentaje se calcula sola; '
             'para escribir un importe deje el porcentaje en cero.')
    l10n_pe_fin_first_due = fields.Date(
        string='Primera cuota', compute='_compute_l10n_pe_fin_first_due', store=True, readonly=False, copy=False)
    l10n_pe_fin_line_ids = fields.One2many(
        'l10n_pe.financing.line', 'move_id', string='Cronograma', compute='_compute_l10n_pe_fin_schedule',
        store=True, copy=False)
    l10n_pe_fin_financed = fields.Monetary(
        string='Importe financiado', compute='_compute_l10n_pe_fin_schedule', store=True,
        help='Total de la factura menos la cuota inicial y la detracción.')
    l10n_pe_fin_total_interest = fields.Monetary(
        string='Total de intereses', compute='_compute_l10n_pe_fin_schedule', store=True)
    l10n_pe_fin_total_tax = fields.Monetary(
        string='IGV de los intereses', compute='_compute_l10n_pe_fin_schedule', store=True)
    l10n_pe_fin_total_payable = fields.Monetary(
        string='Total por pagar', compute='_compute_l10n_pe_fin_schedule', store=True,
        help='Total de la factura más los intereses y su IGV.')
    l10n_pe_fin_tcea = fields.Float(
        string='TCEA (%)', digits=(7, 2), compute='_compute_l10n_pe_fin_schedule', store=True,
        help='Tasa de costo efectivo anual del importe financiado, con los intereses y su IGV.')
    l10n_pe_fin_balance = fields.Monetary(
        string='Capital pendiente', compute='_compute_l10n_pe_fin_status')
    l10n_pe_fin_billed_to = fields.Date(
        string='Intereses documentados hasta', compute='_compute_l10n_pe_fin_status')
    # En la nota de débito de intereses.
    l10n_pe_fin_interest_from = fields.Date(string='Intereses compensatorios desde', readonly=True, copy=False)
    l10n_pe_fin_interest_to = fields.Date(string='Intereses compensatorios hasta', readonly=True, copy=False)

    # ------------------------------------------------------------------
    # Condiciones
    # ------------------------------------------------------------------

    @api.depends('invoice_payment_term_id', 'move_type', 'debit_origin_id')
    def _compute_l10n_pe_fin_active(self):
        # No depende de los campos del plazo: cambiar un plan no reescribe facturas.
        for move in self:
            if move.state in (False, 'draft'):
                move.l10n_pe_fin_active = bool(
                    move.move_type == 'out_invoice' and move.invoice_payment_term_id.l10n_pe_is_financing
                    and not move.debit_origin_id)

    # Un método por condición: si compartieran uno, dar una al crear la factura dejaría
    # las demás sin calcular.
    def _l10n_pe_fin_from_term(self, name):
        for move in self:
            if move.state in (False, 'draft'):
                move[name] = move.l10n_pe_fin_active and move.invoice_payment_term_id[name]

    @api.depends('l10n_pe_fin_active', 'invoice_payment_term_id')
    def _compute_l10n_pe_fin_rate(self):
        self._l10n_pe_fin_from_term('l10n_pe_fin_rate')

    @api.depends('l10n_pe_fin_active', 'invoice_payment_term_id')
    def _compute_l10n_pe_fin_moratory_rate(self):
        self._l10n_pe_fin_from_term('l10n_pe_fin_moratory_rate')

    @api.depends('l10n_pe_fin_active', 'invoice_payment_term_id')
    def _compute_l10n_pe_fin_installments(self):
        self._l10n_pe_fin_from_term('l10n_pe_fin_installments')

    @api.depends('l10n_pe_fin_active', 'invoice_payment_term_id')
    def _compute_l10n_pe_fin_down_percent(self):
        self._l10n_pe_fin_from_term('l10n_pe_fin_down_percent')

    @api.depends('l10n_pe_fin_active', 'l10n_pe_fin_down_percent', 'amount_total')
    def _compute_l10n_pe_fin_down_payment(self):
        for move in self:
            if move.state not in (False, 'draft'):
                continue
            if not move.l10n_pe_fin_active:
                move.l10n_pe_fin_down_payment = 0.0
            elif move.l10n_pe_fin_down_percent:
                move.l10n_pe_fin_down_payment = move.currency_id.round(
                    move.amount_total * move.l10n_pe_fin_down_percent / 100.0)
            else:
                move.l10n_pe_fin_down_payment = move.l10n_pe_fin_down_payment

    @api.depends('l10n_pe_fin_active', 'invoice_payment_term_id', 'invoice_date', 'l10n_pe_fin_contract_date')
    def _compute_l10n_pe_fin_first_due(self):
        for move in self:
            if move.state not in (False, 'draft'):
                continue
            start = move._l10n_pe_fin_start_date()
            move.l10n_pe_fin_first_due = move.l10n_pe_fin_active and start \
                and move.invoice_payment_term_id._l10n_pe_fin_first_due(start)

    def _l10n_pe_fin_start_date(self):
        """Fecha desde la que corren los intereses."""
        self.ensure_one()
        if self.invoice_payment_term_id.l10n_pe_fin_start == 'contract_date' and self.l10n_pe_fin_contract_date:
            return self.l10n_pe_fin_contract_date
        return self.invoice_date or fields.Date.context_today(self)

    def _l10n_pe_fin_tax_groups(self):
        """Impuestos de la venta y la parte del total que lleva cada combinación: el
        interés es un cargo accesorio y sigue el tratamiento de lo vendido."""
        self.ensure_one()
        totals = {}
        for line in self.invoice_line_ids.filtered(lambda l: l.display_type == 'product'):
            totals[line.tax_ids] = totals.get(line.tax_ids, 0.0) + line.price_total
        totals = {taxes: total for taxes, total in totals.items() if total > 0}
        total = sum(totals.values())
        return [(taxes, amount / total) for taxes, amount in totals.items()] if total else []

    @staticmethod
    def _l10n_pe_fin_percent(taxes):
        """IGV y demás impuestos porcentuales, sin las retenciones (negativas)."""
        return sum(tax.amount for tax in taxes.flatten_taxes_hierarchy()
                   if tax.amount_type == 'percent' and tax.amount > 0) / 100.0

    def _l10n_pe_fin_igv(self):
        self.ensure_one()
        return sum(share * self._l10n_pe_fin_percent(taxes) for taxes, share in self._l10n_pe_fin_tax_groups())

    # ------------------------------------------------------------------
    # Cronograma
    # ------------------------------------------------------------------

    def _l10n_pe_fin_plan(self, total, detraction=0.0):
        """Reparto del total de la factura (en su moneda). ``None`` si aún faltan datos.

        :return: dict con ``start``, ``down``, ``igv`` y ``principals`` [(fecha, capital)].
        """
        self.ensure_one()
        currency = self.currency_id or self.company_currency_id
        term = self.invoice_payment_term_id
        invoice_date = self.invoice_date or fields.Date.context_today(self)
        first_due = self.l10n_pe_fin_first_due
        financed = currency.round(total - self.l10n_pe_fin_down_payment - detraction)
        if (self.l10n_pe_fin_installments < 1 or not first_due or first_due <= invoice_date
                or currency.compare_amounts(financed, 0) <= 0 or self.l10n_pe_fin_down_payment < 0):
            return None
        start = self._l10n_pe_fin_start_date()
        dates = term._l10n_pe_fin_due_dates(start, first_due, self.l10n_pe_fin_installments)
        igv = self._l10n_pe_fin_igv()
        return {
            'start': start, 'igv': igv, 'down': self.l10n_pe_fin_down_payment,
            'principals': amortization.principals(
                financed, self.l10n_pe_fin_rate, start, dates, term.l10n_pe_fin_method, igv, currency.round),
        }

    def _l10n_pe_fin_detraction(self, total, balance):
        """Detracción en la moneda de la factura: la deposita el cliente en el Banco de la
        Nación, así que no se financia. ``total`` y ``balance``: el total de la factura en
        su moneda y en la de la compañía."""
        self.ensure_one()
        if not self.l10n_pe_detraction_applies or not balance:
            return 0.0
        return self.currency_id.round(self.l10n_pe_detraction_amount * abs(total / balance))

    @api.depends('l10n_pe_fin_active', 'l10n_pe_fin_rate', 'l10n_pe_fin_installments', 'l10n_pe_fin_down_payment',
                 'l10n_pe_fin_first_due', 'l10n_pe_fin_contract_date', 'l10n_pe_detraction_applies',
                 'l10n_pe_detraction_amount', 'invoice_line_ids.tax_ids', 'invoice_line_ids.price_total')
    def _compute_needed_terms(self):
        """Los vencimientos de la factura son la cuota inicial y el capital de cada cuota:
        se parte del reparto nativo (una línea del 100 %) y se sustituye, sin tocar los
        apuntes a mano. La detracción se suma al vencimiento mayor, de donde la separa
        ``al_l10n_pe_detraction`` al publicar."""
        super()._compute_needed_terms()
        for move in self.filtered('l10n_pe_fin_active'):
            terms = move.needed_terms
            total = sum(values['amount_currency'] for values in terms.values())
            balance = sum(values['balance'] for values in terms.values())
            if total <= 0:
                continue
            detraction = move._l10n_pe_fin_detraction(total, balance)
            plan = move._l10n_pe_fin_plan(total, detraction)
            if not plan:
                continue
            amounts = list(plan['principals'])
            if plan['down']:
                amounts.insert(0, (move.invoice_date or fields.Date.context_today(move), plan['down']))
            if detraction:
                index = max(range(len(amounts)), key=lambda i: amounts[i][1])
                amounts[index] = (amounts[index][0], amounts[index][1] + detraction)
            needed, pending = {}, balance
            for index, (date, amount) in enumerate(amounts):
                last = index == len(amounts) - 1
                company_amount = pending if last else move.company_currency_id.round(amount * balance / total)
                pending -= company_amount
                needed[frozendict({'move_id': move.id, 'date_maturity': date, 'discount_date': False})] = {
                    'balance': company_amount, 'amount_currency': move.currency_id.round(amount),
                    'discount_date': False, 'discount_balance': 0.0, 'discount_amount_currency': 0.0,
                }
            move.needed_terms = needed

    @api.depends('state', 'l10n_pe_fin_active', 'l10n_pe_fin_rate', 'l10n_pe_fin_installments',
                 'l10n_pe_fin_down_payment', 'l10n_pe_fin_first_due', 'l10n_pe_fin_contract_date', 'amount_total',
                 'amount_total_signed', 'invoice_date', 'currency_id', 'l10n_pe_detraction_applies',
                 'l10n_pe_detraction_amount', 'invoice_line_ids.tax_ids', 'invoice_line_ids.price_total')
    def _compute_l10n_pe_fin_schedule(self):
        for move in self:
            if move.state not in (False, 'draft'):
                continue  # el cronograma pactado no se recalcula
            plan = None
            if move.l10n_pe_fin_active and move.amount_total:
                plan = move._l10n_pe_fin_plan(move.amount_total, move._l10n_pe_fin_detraction(
                    move.amount_total, move.amount_total_signed))
            rows = move._l10n_pe_fin_rows(plan['principals'], plan['start'], plan['igv']) if plan else []
            if rows or move.l10n_pe_fin_line_ids:
                move.l10n_pe_fin_line_ids = [Command.clear()] + [
                    Command.create({'number': number, **row}) for number, row in enumerate(rows, start=1)]
            move.update(move._l10n_pe_fin_totals(rows, plan and plan['start']))

    def _l10n_pe_fin_rows(self, principals, start, igv):
        self.ensure_one()
        currency = self.currency_id or self.company_currency_id
        return amortization.interest_rows(principals, start, self.l10n_pe_fin_rate, igv, currency.round)

    def _l10n_pe_fin_totals(self, rows, start):
        self.ensure_one()
        financed = sum(row['principal'] for row in rows)
        interest = sum(row['interest'] for row in rows)
        tax = sum(row['interest_tax'] for row in rows)
        return {
            'l10n_pe_fin_financed': financed,
            'l10n_pe_fin_total_interest': interest,
            'l10n_pe_fin_total_tax': tax,
            'l10n_pe_fin_total_payable': self.amount_total + interest + tax if rows else 0.0,
            'l10n_pe_fin_tcea': amortization.annual_cost(
                financed, [((row['date_due'] - start).days, row['amount']) for row in rows]) if rows else 0.0,
        }

    # ------------------------------------------------------------------
    # Publicar y volver a borrador
    # ------------------------------------------------------------------

    def _l10n_pe_fin_check(self):
        """Condiciones para publicar una venta financiada."""
        self.ensure_one()
        term = self.invoice_payment_term_id
        currency = self.currency_id
        if term.l10n_pe_fin_start == 'contract_date' and not self.l10n_pe_fin_contract_date:
            raise UserError(_('Indique la fecha del contrato: el plan «%s» calcula los intereses desde ella.',
                              term.name))
        if self._l10n_pe_fin_start_date() > self.invoice_date:
            raise UserError(_('La fecha del contrato no puede ser posterior a la fecha de la factura.'))
        if term.l10n_pe_fin_down_required and currency.compare_amounts(self.l10n_pe_fin_down_payment, 0) <= 0:
            raise UserError(_('El plan «%s» exige una cuota inicial.', term.name))
        if not 1 <= self.l10n_pe_fin_installments <= 360:
            raise UserError(_('El número de cuotas debe estar entre 1 y 360.'))
        if self.l10n_pe_fin_rate < 0 or self.l10n_pe_fin_moratory_rate < 0 or self.l10n_pe_fin_down_payment < 0:
            raise UserError(_('Las tasas y la cuota inicial no pueden ser negativas.'))
        if not self.l10n_pe_fin_first_due or self.l10n_pe_fin_first_due <= self.invoice_date:
            # SUNAT rechaza una cuota con vencimiento en la fecha de emisión o antes.
            raise UserError(_('La primera cuota debe vencer después de la fecha de la factura.'))
        if self.l10n_pe_detraction_applies and not self.company_id.l10n_pe_detraction_split:
            raise UserError(_('La factura está sujeta a detracción: active «Separar la detracción en el asiento de '
                              'la factura» en Ajustes ▸ Perú para financiar solo el importe neto.'))
        # sudo: quien factura no siempre es usuario de Cobranza; las tasas del BCRP son públicas.
        caps_sudo = self.env['l10n_pe.collection.rate.cap'].sudo()
        cap_sudo = caps_sudo._l10n_pe_for_date(self._l10n_pe_fin_start_date(),
                                               caps_sudo._l10n_pe_currency_type(currency))
        if cap_sudo and self.l10n_pe_fin_rate > cap_sudo.compensatory_rate:
            raise UserError(_(
                'La tasa compensatoria de %(rate).2f %% supera la máxima del BCRP, %(cap).2f %% (Código Civil, '
                'art. 1243). Reduzca la tasa de la factura.',
                rate=self.l10n_pe_fin_rate, cap=cap_sudo.compensatory_rate))
        plan = self._l10n_pe_fin_plan(self.amount_total, self._l10n_pe_fin_detraction(
            self.amount_total, self.amount_total_signed))
        if not plan:
            raise UserError(_('No queda importe por financiar: revise la cuota inicial y la detracción.'))
        if any(currency.compare_amounts(amount, 0) <= 0 for _date, amount in plan['principals']):
            raise UserError(_('Alguna cuota no amortiza capital: hay demasiado tiempo hasta la primera cuota o '
                              'demasiadas cuotas para el importe. Acerque la primera cuota o reduzca el número.'))

    def _post(self, soft=True):
        financed = self.filtered(lambda m: m.l10n_pe_fin_active and m.state == 'draft')
        for move in financed:
            if not move.invoice_date:
                move.invoice_date = fields.Date.context_today(move)
            move._l10n_pe_fin_check()
        posted = super()._post(soft=soft)
        for move in posted & financed:
            move._l10n_pe_fin_sync_schedule()
        return posted

    def _l10n_pe_fin_sync_schedule(self):
        """El cronograma pactado repite los apuntes por cobrar: si la separación de la
        detracción movió algún céntimo, manda el asiento."""
        self.ensure_one()
        lines = self._l10n_pe_fin_capital_lines()
        principals = [(date, sum(group.mapped('amount_currency')))
                      for date, group in sorted(lines.grouped('date_maturity').items())]
        rows = self.l10n_pe_fin_line_ids.sorted('number')
        if [(row.date_due, self.currency_id.round(row.principal)) for row in rows] == [
                (date, self.currency_id.round(amount)) for date, amount in principals]:
            return
        start = self._l10n_pe_fin_start_date()
        values = self._l10n_pe_fin_rows(principals, start, self._l10n_pe_fin_igv())
        # sudo: el usuario de facturación solo lee el cronograma; lo escribe el sistema.
        self.sudo().with_context(l10n_pe_fin_sync=True).write({
            'l10n_pe_fin_line_ids': [Command.clear()] + [
                Command.create({'number': number, **row}) for number, row in enumerate(values, start=1)],
            **self._l10n_pe_fin_totals(values, start)})

    def write(self, vals):
        if (LOCKED_FIELDS & vals.keys() and not self.env.context.get('l10n_pe_fin_sync')
                and any(move.l10n_pe_fin_active and move.state == 'posted' for move in self)):
            raise UserError(_('Las condiciones de una venta financiada no se cambian con la factura publicada.'))
        return super().write(vals)

    def button_draft(self):
        for move in self.filtered('l10n_pe_fin_active'):
            notes = move._l10n_pe_fin_interest_notes()
            if notes:
                raise UserError(_('La venta financiada %(move)s tiene notas de débito de intereses (%(notes)s): '
                                  'anúlelas antes de restablecerla a borrador.', move=move.name,
                                  notes=', '.join(note.display_name for note in notes)))
        return super().button_draft()

    # ------------------------------------------------------------------
    # Saldo e intereses reales
    # ------------------------------------------------------------------

    def _l10n_pe_fin_receivable_lines(self):
        """Vencimientos de la factura sin la detracción, que cobra el Banco de la Nación."""
        detraction_account = self.company_id.l10n_pe_detraction_receivable_account_id
        return self.line_ids.filtered(
            lambda l: l.display_type == 'payment_term' and l.account_id not in detraction_account)

    def _l10n_pe_fin_capital_lines(self):
        """Cuotas de capital: los vencimientos posteriores a la fecha de la factura (la cuota
        inicial vence ese día)."""
        self.ensure_one()
        return self._l10n_pe_fin_receivable_lines().filtered(
            lambda l: l.date_maturity and l.date_maturity > self.invoice_date).sorted('date_maturity')

    def _l10n_pe_fin_interest_notes(self):
        """Notas de débito vigentes de intereses compensatorios."""
        return self.debit_note_ids.filtered(
            lambda m: m.l10n_pe_fin_interest_to and m.state != 'cancel' and m.payment_state != 'reversed')

    @api.depends('l10n_pe_fin_line_ids.residual', 'debit_note_ids.state', 'debit_note_ids.payment_state',
                 'debit_note_ids.l10n_pe_fin_interest_to')
    def _compute_l10n_pe_fin_status(self):
        for move in self:
            move.l10n_pe_fin_balance = sum(move.l10n_pe_fin_line_ids.mapped('residual'))
            move.l10n_pe_fin_billed_to = max(
                move._l10n_pe_fin_interest_notes().mapped('l10n_pe_fin_interest_to'), default=False)

    def _l10n_pe_fin_segments(self, date_to):
        """Tramos [(desde, hasta, interés sin IGV)] del interés compensatorio sin documentar
        hasta ``date_to``, sobre el saldo de capital de cada día según los cobros. Se corta en
        cada vencimiento, como el cronograma: pagando a tiempo da los mismos importes. De hoy
        en adelante supone que cada cuota se paga a su vencimiento."""
        self.ensure_one()
        date_from = self.l10n_pe_fin_billed_to or self._l10n_pe_fin_start_date()
        if not self.l10n_pe_fin_active or self.state != 'posted' or date_to <= date_from:
            return []
        today = fields.Date.context_today(self)
        lines = self._l10n_pe_fin_capital_lines()
        payments = [(partial.credit_move_id.date, partial.debit_amount_currency)
                    for partial in lines.matched_credit_ids]
        residual = sum(lines.mapped('amount_residual_currency'))
        cuts = {date for date in lines.mapped('date_maturity') + [date for date, _amount in payments]
                if date_from < date < date_to}
        cuts = sorted(cuts | {date_from, date_to})
        segments = []
        for begin, end in zip(cuts, cuts[1:]):
            balance = residual + sum(amount for date, amount in payments if date > begin) - sum(
                line.amount_residual_currency for line in lines if today <= line.date_maturity <= begin)
            segments.append((begin, end, self.currency_id.round(
                max(balance, 0.0) * amortization.period_rate(self.l10n_pe_fin_rate, (end - begin).days))))
        return segments

    def _l10n_pe_fin_accrual(self, date_to):
        """Interés compensatorio sin documentar hasta ``date_to``: dict con ``date_from``,
        ``date_to`` e ``interest`` (sin IGV)."""
        self.ensure_one()
        return {
            'date_from': self.l10n_pe_fin_billed_to or self._l10n_pe_fin_start_date(), 'date_to': date_to,
            'interest': self.currency_id.round(
                sum(interest for _begin, _end, interest in self._l10n_pe_fin_segments(date_to))),
        }

    def _l10n_pe_fin_projected_interest(self):
        """Interés por liquidar de cada vencimiento con el saldo real: {fecha: interés sin IGV}."""
        self.ensure_one()
        dates = sorted(set(self._l10n_pe_fin_capital_lines().mapped('date_maturity')))
        result = dict.fromkeys(dates, 0.0)
        for _begin, end, interest in self._l10n_pe_fin_segments(dates[-1]) if dates else []:
            result[next(date for date in dates if date >= end)] += interest
        return result

    def _l10n_pe_fin_interest_line_vals(self, accrual):
        """Líneas de la nota de débito: el interés con los impuestos de la venta."""
        self.ensure_one()
        account = self.company_id._l10n_pe_fin_interest_account()
        if not account:
            raise UserError(_('Configure la cuenta de intereses compensatorios en Ajustes ▸ Cobranza.'))
        groups = self._l10n_pe_fin_tax_groups()
        pending, vals = accrual['interest'], []
        for index, (taxes, share) in enumerate(groups):
            base = pending if index == len(groups) - 1 else self.currency_id.round(accrual['interest'] * share)
            pending -= base
            included = taxes.flatten_taxes_hierarchy().filtered(
                lambda t: t.price_include and t.amount_type == 'percent' and t.amount > 0)
            vals.append(Command.create({
                'name': _('Intereses compensatorios de %(doc)s del %(start)s al %(end)s (TEA %(rate).2f %%)',
                          doc=self.name, start=format_date(self.env, accrual['date_from']),
                          end=format_date(self.env, accrual['date_to']), rate=self.l10n_pe_fin_rate),
                'account_id': account.id, 'quantity': 1,
                'price_unit': self.currency_id.round(base * (1 + sum(included.mapped('amount')) / 100.0)),
                'tax_ids': [Command.set(taxes.ids)],
            }))
        return vals

    def _l10n_pe_fin_create_interest_note(self, date_to, date=None):
        """Nota de débito en borrador (motivo 02, aumento en el valor) por los intereses
        compensatorios hasta ``date_to``; vacío si no hay interés."""
        self.ensure_one()
        accrual = self._l10n_pe_fin_accrual(date_to)
        if self.currency_id.compare_amounts(accrual['interest'], 0) <= 0:
            return self.browse()
        date = date or date_to
        note = self.create({
            'move_type': 'out_invoice', 'partner_id': self.partner_id.id, 'journal_id': self.journal_id.id,
            'company_id': self.company_id.id, 'currency_id': self.currency_id.id, 'invoice_date': date,
            'invoice_payment_term_id': False, 'invoice_date_due': date, 'debit_origin_id': self.id,
            'ref': _('Intereses compensatorios de %s', self.name), 'l10n_pe_edi_charge_reason': '02',
            'l10n_pe_fin_interest_from': accrual['date_from'], 'l10n_pe_fin_interest_to': accrual['date_to'],
            'invoice_line_ids': self._l10n_pe_fin_interest_line_vals(accrual),
        })
        note.message_post(body=_('Intereses compensatorios de la venta financiada %s.', self._get_html_link()))
        return note

    @api.model
    def _l10n_pe_fin_pending_interest(self, company, date, partners=None):
        """Ventas financiadas con cuotas vencidas a ``date`` cuyo interés falta documentar:
        [(factura, devengo)]. El interés se exige por periodos vencidos (Código de Protección
        y Defensa del Consumidor, art. 96): se liquida hasta el último vencimiento."""
        domain = [('l10n_pe_fin_active', '=', True), ('state', '=', 'posted'), ('company_id', '=', company.id),
                  ('payment_state', '!=', 'reversed'), ('l10n_pe_fin_first_due', '<=', date)]
        if partners:
            domain.append(('commercial_partner_id', 'in', partners.commercial_partner_id.ids))
        result = []
        for move in self.search(domain, order='invoice_date, id'):
            dues = [due for due in move.l10n_pe_fin_line_ids.mapped('date_due') if due <= date]
            # Con capital vencido, el interés sigue corriendo tras la última cuota.
            all_due = len(dues) == len(move.l10n_pe_fin_line_ids)
            until = date if all_due and move.l10n_pe_fin_balance > 0 else max(dues, default=False)
            if not until:
                continue
            accrual = move._l10n_pe_fin_accrual(until)
            if move.currency_id.compare_amounts(accrual['interest'], 0) > 0:
                result.append((move, accrual))
        return result

    @api.model
    def _cron_l10n_pe_fin_interest(self):
        """Notas de débito en borrador de las cuotas que vencieron. Tras el último
        vencimiento no crea una por día: el resto se liquida al cobrar o a mano."""
        for company in self.env['res.company'].search([('l10n_pe_fin_auto_interest', '=', True)]):
            today = fields.Date.context_today(self)
            for move, _accrual in self.with_company(company)._l10n_pe_fin_pending_interest(company, today):
                until = max(due for due in move.l10n_pe_fin_line_ids.mapped('date_due') if due <= today)
                try:
                    with self.env.cr.savepoint():
                        move._l10n_pe_fin_create_interest_note(until, today)
                except UserError as error:
                    _logger.warning('Intereses de %s sin nota de débito: %s', move.name, error)

    # ------------------------------------------------------------------
    # Comprobante impreso
    # ------------------------------------------------------------------

    def _l10n_pe_fin_split_dues(self, dues):
        """(cuotas de crédito, importe de la cuota inicial) de ``get_data_dues``."""
        self.ensure_one()
        date = self.invoice_date and self.invoice_date.strftime('%d/%m/%Y')
        credit = [due for due in dues if due['date'] != date]
        return credit, sum(due['amount'] for due in dues if due['date'] == date)

    def get_data_dues(self):
        # La cuota inicial se cobra al contado: no es una cuota del crédito.
        dues = super().get_data_dues()
        if not self.l10n_pe_fin_active or not self.l10n_pe_fin_down_payment:
            return dues
        credit, _down = self._l10n_pe_fin_split_dues(dues)
        return [dict(due, nro=number) for number, due in enumerate(credit, start=1)]

    def _l10n_pe_report_net_pending(self):
        pending = super()._l10n_pe_report_net_pending()
        if not self.l10n_pe_fin_active or not self.l10n_pe_fin_down_payment:
            return pending
        _credit, down = self._l10n_pe_fin_split_dues(super().get_data_dues())
        return self.currency_id.round(pending - down)

    def _l10n_pe_fin_effective_moratory_rate(self):
        """Tasa moratoria de la hoja resumen: la de la factura o la de Cobranza, con el tope
        del BCRP vigente al inicio."""
        self.ensure_one()
        # sudo: tasas públicas del BCRP; quien imprime no siempre es usuario de Cobranza.
        caps_sudo = self.env['l10n_pe.collection.rate.cap'].sudo()
        cap_sudo = caps_sudo._l10n_pe_for_date(
            self._l10n_pe_fin_start_date(), caps_sudo._l10n_pe_currency_type(self.currency_id))
        rate = self.l10n_pe_fin_moratory_rate \
            or self.partner_id._l10n_pe_collection_interest_rate_value(self.company_id)
        return min(rate, cap_sudo.moratory_rate) if cap_sudo else rate

    # ------------------------------------------------------------------
    # Acciones
    # ------------------------------------------------------------------

    def action_l10n_pe_fin_print(self):
        return self.env.ref('al_l10n_pe_financing.action_report_financing_schedule').report_action(self)

    def action_l10n_pe_fin_pay(self):
        self.ensure_one()
        action = self.env['ir.actions.act_window']._for_xml_id(
            'al_l10n_pe_financing.action_financing_payment_wizard')
        action['context'] = {'default_move_id': self.id}
        return action


class AccountMoveLine(models.Model):
    _inherit = 'account.move.line'

    @api.depends('move_id.l10n_pe_fin_active', 'date_maturity')
    def _compute_name(self):
        """Etiqueta de cada vencimiento: «F001-1 cuota 3/12» o «F001-1 cuota inicial»."""
        super()._compute_name()
        lines = self.filtered(lambda l: l.display_type == 'payment_term' and l.move_id.l10n_pe_fin_active
                              and l.move_id.inalterable_hash is False)
        for move in lines.move_id:
            if not move.invoice_date:
                continue
            capital = move._l10n_pe_fin_capital_lines()
            dates = sorted(set(capital.mapped('date_maturity')))
            name = move.payment_reference or ''
            for line in move._l10n_pe_fin_receivable_lines() & lines:
                if line in capital:
                    line.name = _('%(name)s cuota %(number)s/%(total)s', name=name,
                                  number=dates.index(line.date_maturity) + 1, total=len(dates)).strip()
                elif line.date_maturity == move.invoice_date:
                    line.name = _('%s cuota inicial', name).strip()
