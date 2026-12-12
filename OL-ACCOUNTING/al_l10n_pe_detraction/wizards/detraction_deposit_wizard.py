# -*- coding: utf-8 -*-
from odoo import api, fields, models
from odoo.exceptions import UserError


class L10nPeDetractionDepositWizard(models.TransientModel):
    """Registra el depósito de la detracción y su constancia.

    - Compras: la empresa deposita la detracción en la cuenta del Banco de
      la Nación del proveedor → pago parcial de la factura desde el diario
      elegido.
    - Ventas: el cliente depositó la detracción en nuestra cuenta del BN →
      cobro parcial de la factura en el diario que representa esa cuenta.

    En ambos casos se llena la constancia (número y fecha), que alimenta
    los campos 32-33 del PLE 8.1 (``l10n_pe_reports``)."""
    _name = 'l10n_pe.detraction.deposit.wizard'
    _description = 'Depósito de detracción SPOT'
    _check_company_auto = True

    move_id = fields.Many2one(
        'account.move', string='Comprobante', required=True, readonly=True)
    company_id = fields.Many2one(related='move_id.company_id', string='Compañía')
    company_currency_id = fields.Many2one(
        related='move_id.company_currency_id', string='Moneda de la compañía')
    amount = fields.Monetary(
        string='Monto del depósito', currency_field='company_currency_id',
        compute='_compute_amount', store=True, readonly=False)
    journal_id = fields.Many2one(
        'account.journal', string='Diario del depósito', required=True,
        check_company=True, domain="[('type', 'in', ('bank', 'cash'))]",
        compute='_compute_journal_id', store=True, readonly=False, precompute=True,
        help='Compras: diario del banco desde el que se depositó. Ventas: '
             'diario que representa la cuenta de detracciones del Banco de '
             'la Nación.')
    payment_date = fields.Date(
        string='Fecha de la constancia', required=True,
        default=fields.Date.context_today)
    constancy_number = fields.Char(
        string='Nº de constancia', required=True, size=24)

    @api.depends('move_id')
    def _compute_amount(self):
        for wizard in self:
            wizard.amount = wizard.move_id.l10n_pe_detraction_amount

    @api.depends('move_id')
    def _compute_journal_id(self):
        """Compras: el banco corriente de Ajustes; ventas: el diario de la
        cuenta de detracciones del Banco de la Nación."""
        for wizard in self:
            company = wizard.move_id.company_id
            if wizard.journal_id or not company:
                continue
            wizard.journal_id = (company.l10n_pe_detraction_purchase_journal_id
                                 if wizard.move_id.move_type == 'in_invoice'
                                 else company.l10n_pe_detraction_bn_journal_id)

    def _l10n_pe_detraction_check_journal(self):
        """La cuenta de detracciones propia no paga la detracción de un
        proveedor: el depósito va a la cuenta del proveedor desde un banco
        corriente."""
        self.ensure_one()
        own = self.move_id.company_id.l10n_pe_detraction_bn_journal_id
        if self.move_id.move_type == 'in_invoice' and own and self.journal_id == own:
            raise UserError(self.env._(
                'La detracción de %(move)s se deposita desde un banco corriente, no desde '
                '%(journal)s: los fondos de la cuenta de detracciones solo pagan tributos.',
                move=self.move_id.display_name, journal=own.display_name))

    def _l10n_pe_detraction_term_line(self):
        """La línea de plazo que recoge la detracción, si hubo reparto."""
        self.ensure_one()
        company = self.move_id.company_id
        accounts = (company.l10n_pe_detraction_receivable_account_id
                    | company.l10n_pe_detraction_payable_account_id)
        if not accounts:
            return self.env['account.move.line']
        return self.move_id.line_ids.filtered(
            lambda l: l.display_type == 'payment_term'
            and l.account_id in accounts)

    def action_confirm(self):
        self.ensure_one()
        move = self.move_id
        if move.move_type not in ('out_invoice', 'in_invoice'):
            raise UserError(self.env._(
                'Solo se registra el depósito de facturas de venta o de '
                'compra.'))
        if move.state != 'posted':
            raise UserError(self.env._(
                'El comprobante debe estar publicado.'))
        if not move.l10n_pe_detraction_applies:
            raise UserError(self.env._(
                '%(move)s no está sujeta a detracción (total bajo el mínimo '
                'o sin productos afectos).', move=move.display_name))
        # El botón se oculta con constancia, pero la acción también llega
        # por RPC: un segundo depósito duplicaría el pago.
        if move.l10n_pe_detraction_number:
            raise UserError(self.env._(
                'La detracción de %(move)s ya tiene la constancia %(number)s.',
                move=move.display_name,
                number=move.l10n_pe_detraction_number))
        if self.amount <= 0:
            raise UserError(self.env._(
                'El monto del depósito debe ser mayor a cero.'))
        self._l10n_pe_detraction_check_journal()
        # Con el reparto activo la factura tiene DOS líneas de plazo, y
        # Odoo 19 las trata como cuotas: registrar el pago sobre el
        # comprobante entero emite una por cuota, de modo que depositar la
        # detracción saldaba también la deuda con el tercero. El depósito
        # apunta solo a la línea de la detracción.
        det_line = self._l10n_pe_detraction_term_line()
        context = ({'active_model': 'account.move.line',
                    'active_ids': det_line.ids} if det_line else
                   {'active_model': 'account.move', 'active_ids': move.ids})
        register = self.env['account.payment.register'].with_context(
            **context
        ).create({
            'amount': self.amount,
            'currency_id': move.company_currency_id.id,
            'journal_id': self.journal_id.id,
            'payment_date': self.payment_date,
            'communication': self.env._(
                'Detracción %(number)s - %(move)s',
                number=self.constancy_number, move=move.name),
        })
        payments = register._create_payments()
        payments.l10n_pe_detraction_move_id = move
        move.write({
            'l10n_pe_detraction_number': self.constancy_number,
            'l10n_pe_detraction_date': self.payment_date,
        })
        return True
