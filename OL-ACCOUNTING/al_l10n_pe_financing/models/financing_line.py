from odoo import api, fields, models


class L10nPeFinancingLine(models.Model):
    """Cuota del cronograma de una venta financiada. En borrador se recalcula con la
    factura; al publicar queda como el cronograma pactado y solo cambian el saldo y el
    interés vigente, que salen de los cobros reales."""
    _name = 'l10n_pe.financing.line'
    _description = 'Cuota de una venta financiada'
    _order = 'move_id desc, number'
    _rec_name = 'number'

    move_id = fields.Many2one('account.move', string='Factura', required=True, ondelete='cascade', index=True)
    company_id = fields.Many2one(related='move_id.company_id', store=True)
    partner_id = fields.Many2one(related='move_id.partner_id', store=True, string='Cliente')
    currency_id = fields.Many2one(related='move_id.currency_id', store=True, string='Moneda')
    move_state = fields.Selection(related='move_id.state', store=True, string='Estado de la factura')
    number = fields.Integer(string='Cuota')
    date_due = fields.Date(string='Vencimiento', required=True)
    principal = fields.Monetary(string='Capital')
    interest = fields.Monetary(string='Interés')
    interest_tax = fields.Monetary(string='IGV del interés')
    amount = fields.Monetary(string='Cuota total')
    balance = fields.Monetary(string='Saldo de capital', aggregator=None)
    residual = fields.Monetary(
        string='Capital pendiente', compute='_compute_residual', store=True,
        help='Capital de la cuota que falta cobrar según los apuntes de la factura.')
    payment_state = fields.Selection(
        [('pending', 'Pendiente'), ('partial', 'Pago parcial'), ('paid', 'Pagada')],
        string='Estado', compute='_compute_residual', store=True)
    is_overdue = fields.Boolean(string='Vencida', compute='_compute_is_overdue')
    current_interest = fields.Monetary(
        string='Interés por liquidar', compute='_compute_current_interest',
        help='Interés (sin IGV) por liquidar de la cuota con el saldo de capital real: baja con los pagos '
             'anticipados y es cero en los periodos ya documentados.')

    @api.depends('principal', 'date_due', 'move_id.state', 'move_id.line_ids.amount_residual_currency',
                 'move_id.line_ids.date_maturity', 'move_id.line_ids.account_id')
    def _compute_residual(self):
        for row in self:
            residual = row.principal
            if row.move_id.state == 'posted':
                residual = sum(row.move_id._l10n_pe_fin_capital_lines().filtered(
                    lambda l: l.date_maturity == row.date_due).mapped('amount_residual_currency'))
            currency = row.currency_id or row.move_id.company_currency_id
            row.residual = residual
            if currency and currency.compare_amounts(residual, 0) <= 0:
                row.payment_state = 'paid'
            elif currency and currency.compare_amounts(residual, row.principal) < 0:
                row.payment_state = 'partial'
            else:
                row.payment_state = 'pending'

    @api.depends('date_due', 'payment_state', 'move_state')
    def _compute_is_overdue(self):
        today = fields.Date.context_today(self)
        for row in self:
            row.is_overdue = bool(row.move_state == 'posted' and row.payment_state != 'paid'
                                  and row.date_due and row.date_due < today)

    @api.depends('residual', 'interest', 'move_id.state', 'move_id.debit_note_ids.state')
    def _compute_current_interest(self):
        for move in self.move_id:
            rows = self.filtered(lambda r: r.move_id == move)
            projected = move._l10n_pe_fin_projected_interest() if move.state == 'posted' else {}
            for row in rows:
                row.current_interest = projected.get(row.date_due, 0.0) if move.state == 'posted' else row.interest
        (self.filtered(lambda r: not r.move_id)).current_interest = 0.0
