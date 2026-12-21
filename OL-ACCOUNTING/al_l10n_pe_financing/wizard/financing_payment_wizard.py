from odoo import Command, _, api, fields, models
from odoo.exceptions import UserError
from odoo.tools.misc import clean_context


class L10nPeFinancingPaymentWizard(models.TransientModel):
    """Cobro de una venta financiada: documenta los intereses hasta el día del pago,
    registra el pago y lo aplica primero a los intereses y luego al capital (Código Civil,
    art. 1257). Pagar antes reduce los intereses al día de pago (Código de Protección y
    Defensa del Consumidor, art. 86)."""
    _name = 'l10n_pe.financing.payment.wizard'
    _description = 'Cobrar venta financiada'

    move_id = fields.Many2one('account.move', string='Factura', required=True, readonly=True)
    company_id = fields.Many2one(related='move_id.company_id')
    currency_id = fields.Many2one(related='move_id.currency_id')
    partner_id = fields.Many2one(related='move_id.partner_id', string='Cliente')
    date = fields.Date(string='Fecha de pago', required=True, default=fields.Date.context_today)
    mode = fields.Selection(
        [('installment', 'Lo vencido o la próxima cuota'), ('full', 'Cancelar toda la deuda'),
         ('custom', 'Otro importe')], string='Qué paga', required=True, default='installment')
    application = fields.Selection(
        [('next', 'Las próximas cuotas'), ('last', 'Las últimas cuotas (acorta el plazo)')],
        string='El exceso cancela', required=True, default='next',
        help='Lo que supera lo vencido y la próxima cuota. En ambos casos los intereses siguientes se calculan '
             'sobre el capital que queda.')
    journal_id = fields.Many2one(
        'account.journal', string='Diario', required=True, check_company=True,
        domain="[('type', 'in', ('bank', 'cash', 'credit')), ('company_id', 'parent_of', company_id)]",
        compute='_compute_journal_id', store=True, precompute=True, readonly=False)
    payment_method_line_id = fields.Many2one(
        'account.payment.method.line', string='Método de pago',
        domain="[('journal_id', '=', journal_id), ('payment_type', '=', 'inbound')]",
        compute='_compute_payment_method_line_id', store=True, readonly=False)
    charge_moratory = fields.Boolean(string='Cobrar intereses moratorios', default=True)
    memo = fields.Char(string='Memo', compute='_compute_memo', store=True, readonly=False)
    interest = fields.Monetary(string='Interés compensatorio', compute='_compute_charges')
    interest_tax = fields.Monetary(string='IGV del interés', compute='_compute_charges')
    moratory = fields.Monetary(string='Interés moratorio', compute='_compute_charges')
    notes_pending = fields.Monetary(
        string='Notas de débito pendientes', compute='_compute_charges',
        help='Notas de débito publicadas de esta factura que faltan cobrar.')
    capital_due = fields.Monetary(string='Capital vencido y próxima cuota', compute='_compute_capital_amounts')
    capital_balance = fields.Monetary(string='Capital pendiente', compute='_compute_capital_amounts')
    amount = fields.Monetary(string='Importe', compute='_compute_amount', store=True, readonly=False)
    capital = fields.Monetary(string='Capital que se amortiza', compute='_compute_capital')

    @api.depends('company_id')
    def _compute_journal_id(self):
        for wizard in self:
            wizard.journal_id = wizard.journal_id or self.env['account.journal'].search([
                *self.env['account.journal']._check_company_domain(wizard.company_id),
                ('type', 'in', ('bank', 'cash')), ('inbound_payment_method_line_ids', '!=', False)], limit=1)

    @api.depends('journal_id')
    def _compute_payment_method_line_id(self):
        for wizard in self:
            wizard.payment_method_line_id = wizard.journal_id.inbound_payment_method_line_ids[:1]

    @api.depends('move_id')
    def _compute_memo(self):
        for wizard in self:
            wizard.memo = wizard.move_id.name

    # ------------------------------------------------------------------ importes

    @staticmethod
    def _open(lines):
        return lines.filtered(lambda l: l.parent_state == 'posted' and l.amount_residual_currency > 0)

    def _pending_notes(self):
        return self.move_id.debit_note_ids.filtered(lambda m: m.state == 'posted')

    def _due_lines(self):
        """Lo vencido (con la cuota inicial) o, si no hay nada vencido, la próxima cuota."""
        lines = self._open(self.move_id._l10n_pe_fin_receivable_lines()).sorted('date_maturity')
        return lines.filtered(lambda l: l.date_maturity <= self.date) or lines[:1]

    def _moratory_lines(self):
        """[(cuota vencida, detalle del interés moratorio)] según Cobranza."""
        # sudo: quien cobra no siempre es usuario de Cobranza y solo se usan los importes.
        partner_sudo = self.move_id.partner_id.commercial_partner_id.sudo()
        result = []
        for line in self._open(self.move_id._l10n_pe_fin_receivable_lines()):
            detail = partner_sudo._l10n_pe_collection_interest_detail(line, self.date, self.company_id)
            if detail['amount'] > 0:
                result.append((line, detail))
        return result

    def _only_down_payment(self, amount=None):
        """El pago cubre solo la cuota inicial: no genera intereses, y los del saldo
        financiado se cobran con su cuota. Sin ``amount`` se supone que paga lo vencido."""
        self.ensure_one()
        due = self._due_lines()
        if self.mode == 'full' or not due or due & self.move_id._l10n_pe_fin_capital_lines():
            return False
        return amount is None or self.currency_id.compare_amounts(
            amount, sum(due.mapped('amount_residual_currency'))) <= 0

    def _get_charges(self, amount=None):
        """Lo que se cobra antes que el capital. No lee el campo ``amount``, que depende de esto."""
        self.ensure_one()
        move, currency = self.move_id, self.currency_id
        interest = tax = 0.0
        if not self._only_down_payment(amount):
            interest = pending = move._l10n_pe_fin_accrual(self.date)['interest']
            groups = move._l10n_pe_fin_tax_groups()
            for index, (taxes, share) in enumerate(groups):
                base = pending if index == len(groups) - 1 else currency.round(interest * share)
                pending -= base
                tax += currency.round(base * move._l10n_pe_fin_percent(taxes))
        return {
            'interest': interest, 'interest_tax': tax,
            'moratory': sum(detail['amount'] for _line, detail in self._moratory_lines())
            if self.charge_moratory else 0.0,
            'notes_pending': self._residual(self._pending_notes()._l10n_pe_fin_receivable_lines()),
        }

    def _residual(self, lines):
        return sum(self._open(lines).mapped('amount_residual_currency'))

    @api.depends('move_id', 'date', 'charge_moratory', 'mode', 'amount')
    def _compute_charges(self):
        for wizard in self:
            ready = wizard.move_id and wizard.date
            wizard.update(wizard._get_charges(wizard.amount if wizard.mode == 'custom' else None) if ready else {
                'interest': 0.0, 'interest_tax': 0.0, 'moratory': 0.0, 'notes_pending': 0.0})

    @api.depends('move_id', 'date')
    def _compute_capital_amounts(self):
        for wizard in self:
            ready = wizard.move_id and wizard.date
            wizard.capital_due = wizard._residual(wizard._due_lines()) if ready else 0.0
            wizard.capital_balance = wizard._residual(wizard.move_id._l10n_pe_fin_receivable_lines())

    def _charges(self):
        self.ensure_one()
        return self.interest + self.interest_tax + self.moratory + self.notes_pending

    @api.depends('mode', 'move_id', 'date', 'charge_moratory')
    def _compute_amount(self):
        for wizard in self:
            if not wizard.move_id or not wizard.date:
                wizard.amount = 0.0
            elif wizard.mode != 'custom' or not wizard.amount:
                capital = wizard.capital_balance if wizard.mode == 'full' else wizard.capital_due
                wizard.amount = sum(wizard._get_charges().values()) + capital

    @api.depends('amount', 'interest', 'interest_tax', 'moratory', 'notes_pending')
    def _compute_capital(self):
        for wizard in self:
            wizard.capital = max(wizard.amount - wizard._charges(), 0.0)

    # ------------------------------------------------------------------ registro

    def _check(self):
        self.ensure_one()
        move, currency = self.move_id, self.currency_id
        if not move.l10n_pe_fin_active or move.state != 'posted':
            raise UserError(_('Solo se cobran así las ventas financiadas publicadas.'))
        if self.date > fields.Date.context_today(self):
            raise UserError(_('La fecha de pago no puede ser futura.'))
        if self.date < move.invoice_date:
            raise UserError(_('La fecha de pago es anterior a la factura.'))
        drafts = move.debit_note_ids.filtered(lambda m: m.state == 'draft')
        if drafts:
            raise UserError(_('Hay notas de débito en borrador de esta factura (%s): publíquelas o elimínelas antes '
                              'de cobrar.', ', '.join(note.display_name for note in drafts)))
        if currency.compare_amounts(self.amount, self._charges()) < 0 or currency.compare_amounts(self.amount, 0) <= 0:
            raise UserError(_('El importe debe cubrir al menos los intereses, %s.', currency.format(self._charges())))
        if currency.compare_amounts(self.amount, self._charges() + self.capital_balance) > 0:
            raise UserError(_('El importe supera la deuda, %s.',
                              currency.format(self._charges() + self.capital_balance)))

    def _create_notes(self):
        """Publica las notas de débito del pago: compensatorios (con IGV) y moratorios
        (inafectos, con la liquidación de Cobranza)."""
        notes = self.env['account.move']
        if not self._only_down_payment(self.amount):
            notes |= self.move_id._l10n_pe_fin_create_interest_note(self.date)
        moratory = self._moratory_lines() if self.charge_moratory else []
        if moratory:
            # sudo: mismo motivo; crea las notas de esta factura con los importes ya mostrados.
            collection_sudo = self.env['l10n_pe.collection.interest.wizard'].sudo().create({
                'company_id': self.company_id.id, 'partner_ids': [Command.set(self.partner_id.commercial_partner_id.ids)],
                'date': self.date,
                'line_ids': [Command.create({
                    'move_line_id': line.id, 'days': detail['days'], 'amount': detail['amount'],
                    'capped': detail['capped'], 'uncovered_days': detail['uncovered'], 'selected': True,
                }) for line, detail in moratory],
            })
            moratory_notes = collection_sudo._create_notes().sudo(False)
            moratory_notes.write({'invoice_payment_term_id': False, 'invoice_date_due': self.date})
            notes |= moratory_notes
        notes.action_post()
        return notes

    def action_confirm(self):
        self.ensure_one()
        # El botón de la factura abre el asistente con default_move_id: sin limpiarlo, el pago
        # nacería enlazado a la factura en lugar de crear su asiento.
        self = self.with_context(clean_context(self.env.context))
        self._check()
        due = self._due_lines()
        self._create_notes()
        charges = self._open(self._pending_notes()._l10n_pe_fin_receivable_lines()).sorted('date_maturity')
        rest = (self._open(self.move_id._l10n_pe_fin_receivable_lines()) - due).sorted(
            'date_maturity', reverse=self.application == 'last')
        # Sin cuenta de pendientes en el método, el pago nativo no genera asiento hasta conciliar
        # el extracto y el capital seguiría devengando interés: se le pide uno.
        payment = self.env['account.payment'].with_context(
            force_payment_move=not self.payment_method_line_id.payment_account_id).create({
                'payment_type': 'inbound', 'partner_type': 'customer',
                'partner_id': self.partner_id.commercial_partner_id.id, 'amount': self.amount,
                'currency_id': self.currency_id.id, 'date': self.date, 'journal_id': self.journal_id.id,
                'payment_method_line_id': self.payment_method_line_id.id, 'memo': self.memo,
                'destination_account_id': due.account_id[:1].id,
            })
        payment.action_post()
        counterpart = payment.move_id.line_ids.filtered(lambda l: l.account_id == payment.destination_account_id)
        for line in [*charges, *due, *rest]:
            if counterpart.reconciled:
                break
            if line.account_id != counterpart.account_id:
                raise UserError(_('%(document)s está en la cuenta %(account)s y la factura en %(other)s: no se pueden '
                                  'cobrar con un solo pago.', document=line.move_id.name,
                                  account=line.account_id.code, other=counterpart.account_id.code))
            (counterpart | line).reconcile()
        self.move_id.message_post(body=_(
            'Cobro %(payment)s: %(amount)s, de los que %(capital)s amortizan capital.', payment=payment._get_html_link(),
            amount=self.currency_id.format(self.amount), capital=self.currency_id.format(self.capital)))
        return {
            'type': 'ir.actions.act_window', 'res_model': 'account.payment', 'res_id': payment.id,
            'view_mode': 'form', 'target': 'current',
        }
