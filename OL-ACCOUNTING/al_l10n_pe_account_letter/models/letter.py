# -*- coding: utf-8 -*-
import logging

from odoo import models, fields, api
from datetime import timedelta
from odoo.exceptions import UserError, ValidationError
from odoo.tools.float_utils import float_is_zero

_logger = logging.getLogger(__name__)


class L10nPeLetterCanjeWizard(models.TransientModel):
    _name = 'l10n_pe.letter.canje.wizard'
    _description = 'Asistente de canje de letras'
    _check_company_auto = True

    letter_id = fields.Many2one('l10n_pe.letter', 'Canje', required=True)
    letter_line_ids = fields.One2many('l10n_pe.letter.line', string='Letras', compute='_compute_letter_line_ids')

    @api.depends('letter_id', 'date_canje')
    def _compute_letter_line_ids(self):
        for record in self:
            lines = record.letter_id.letter_line_ids.filtered(lambda line: line.payment_state == 'pending')
            record.letter_line_ids = [(6, 0, lines.ids)]

    date_canje = fields.Date('Fecha de envío', required=True, default=fields.Date.context_today)
    min_date = fields.Date('Fecha letra', related='letter_id.account_id.date', store=True)
    letter_type = fields.Selection(
        selection=[
            ('billing', 'Cobranza libre'),
            ('discount', 'Descuento'),
        ],
        string='Modalidad',
        default='billing',
        required=True,
    )
    canje_type = fields.Selection(
        selection=[
            ('all', 'Todas las letras en cartera'),
            ('one', 'Una letra'),
        ],
        string='Enviar',
        default='all',
        required=True,
    )
    show_canje_type = fields.Boolean(string='Mostrar tipo de canje', default=True)
    letter_line_id = fields.Many2one('l10n_pe.letter.line', 'Letra', required=False)

    bank_journal_id = fields.Many2one(
        'account.journal', string='Cuenta bancaria',
        domain="[('id', 'in', allowed_bank_journal_ids)]",
        help='Cuenta de la compañía en el banco que recibe las letras, en la moneda de las letras.')
    allowed_bank_journal_ids = fields.Many2many(
        'account.journal', compute='_compute_allowed_bank_journal_ids')
    company_id = fields.Many2one(related='letter_id.company_id')

    @api.depends('letter_id')
    def _compute_allowed_bank_journal_ids(self):
        for wizard in self:
            wizard.allowed_bank_journal_ids = wizard.letter_id._l10n_pe_bank_journals()
    bank_id = fields.Many2one(
        'l10n_pe.bank',
        string='Banco',
        required=True,
        compute='_compute_bank_id', store=True, readonly=False, precompute=True,
    )
    code = fields.Char(
        string='N.º de planilla del banco',
        help='Número con que el banco recibe las letras (planilla de cobranza o de descuento).',
    )

    @api.depends('bank_journal_id')
    def _compute_bank_id(self):
        for wizard in self:
            if wizard.bank_journal_id.bank_account_id.l10n_pe_bank_id:
                wizard.bank_id = wizard.bank_journal_id.bank_account_id.l10n_pe_bank_id

    def action_canje(self):
        if self.date_canje > fields.Date.context_today(self):
            raise UserError('La fecha de envío no puede ser posterior a hoy.')
        if self.min_date and self.date_canje < self.min_date:
            raise UserError('La fecha de envío no puede ser anterior a la fecha del canje.')
        letter_line_id = False
        if self.canje_type == 'one':
            if not self.letter_line_id:
                raise UserError('Necesitas seleccionar una letra.')
            letter_line_id = self.letter_line_id
        # «Todas las letras» = las que siguen en cartera: las ya enviadas al
        # banco (canje por letra) o pagadas no se vuelven a enviar.
        letter_line_ids = self.letter_id._get_letters_to_send()
        self.letter_id.action_canje_create(self.letter_type, self.date_canje, letter_line_id)
        if self.canje_type == 'one':
            letter_line_ids = self.letter_line_id
        letter_line_ids.write({
            'bank_id': self.bank_id.id,
            'code': self.code,
            'letter_type': self.letter_type,
        })
        return True


class L10nPeLetter(models.Model):
    _name = 'l10n_pe.letter'
    _description = 'Gestión de letras'
    _inherit = ['mail.thread', 'mail.activity.mixin']
    _check_company_auto = True

    type = fields.Selection([
        ('out_invoice', 'Cliente'),
        ('in_invoice', 'Proveedor')],
        string='Tipo'
    )
    name = fields.Char(
        string='N.º de canje',
        index=True, default=lambda self: ('Borrador'), readonly=True
    )
    partner_id = fields.Many2one(
        'res.partner',
        string='Contacto',
        tracking=True
    )
    journal_id = fields.Many2one(
        'account.journal',
        string='Diario',
        tracking=True,
        check_company=True,
        domain="[('id', 'in', domain_letter_ids)]",
    )

    domain_letter_ids = fields.Many2many(
        'account.journal',
        string='Diarios de letras permitidos',
        compute='_compute_domain_letter_ids'
    )

    @api.depends('type')
    def _compute_domain_letter_ids(self):
        Journal = self.env['account.journal']
        for record in self:
            company = record.company_id or self.env.company
            letter_type = 'receivable' if record.type == 'out_invoice' else 'payable'
            # Diarios marcados como de letras; si la compañía no marcó ninguno,
            # se reconocen por el nombre, como antes de la v9.
            journals = Journal.search([('company_id', '=', company.id),
                                       ('l10n_pe_letter_type', '=', letter_type)])
            if not journals and not Journal.search_count([
                    ('company_id', '=', company.id), ('l10n_pe_letter_type', '!=', False)], limit=1):
                word = 'cobrar' if letter_type == 'receivable' else 'pagar'
                journals = Journal.search([('company_id', '=', company.id),
                                           ('name', 'ilike', 'letra'), ('name', 'ilike', word)])
            record.domain_letter_ids = journals

    exchange_rate = fields.Float(
        string='Tipo de cambio',
        tracking=True,
        compute='_compute_tipo_cambio_usd',
        digits=(12, 4), store=True,
    )
    invoice_date = fields.Date(
        string='Fecha canje',
        tracking=True,
        default=fields.Date.context_today,
    )

    def _l10n_pe_bank_journals(self, bank=None):
        """Cuentas bancarias de la compañía en la moneda de las letras."""
        self.ensure_one()
        company_currency = self.company_id.currency_id
        currency = self.currency_id or company_currency
        domain = [('type', '=', 'bank'), ('company_id', '=', self.company_id.id)]
        if bank:
            domain.append(('bank_account_id.l10n_pe_bank_id', '=', bank.id))
        return self.env['account.journal'].search(domain).filtered(
            lambda journal: (journal.currency_id or company_currency) == currency)

    def _l10n_pe_pending_documents(self):
        """Documentos del socio que se pueden agregar al canje: los mismos que
        ofrece una línea nueva sin tipo de documento."""
        self.ensure_one()
        probe = self.env['l10n_pe.letter.invoice.line'].new({'letter_id': self.id})
        return probe.domain_move_line_id._origin

    @api.model
    def default_get(self, fields_list):
        res = super().default_get(fields_list)
        # Con un solo diario de letras del tipo, se propone sin preguntar.
        if 'journal_id' in fields_list and not res.get('journal_id'):
            probe = self.new({'type': res.get('type') or self.env.context.get('default_type')})
            if len(probe.domain_letter_ids) == 1:
                res['journal_id'] = probe.domain_letter_ids.id
        return res
    payment_reference = fields.Char(
        string='Referencia',
        index='trigram',
        tracking=True,
    )
    glosa = fields.Char(
        string='Glosa',
        tracking=True,
    )
    state = fields.Selection(
        selection=[
            ('draft', 'Borrador'),
            ('checked', 'Confirmado'),
            ('redeemed', 'Canjeado'),
            ('banked', 'Bancarizado'),
            ('cancel', 'Cancelado'),
        ],
        string='Estado',
        default='draft',
        required=True, readonly=True, tracking=True,
    )
    invoice_line_ids = fields.One2many(
        'l10n_pe.letter.invoice.line',
        'letter_id',
        string='Facturas',
    )
    letter_line_ids = fields.One2many(
        'l10n_pe.letter.line',
        'letter_id',
        string='Letra',
    )
    letter_residual_ids = fields.One2many(
        'l10n_pe.letter.residual',
        'letter_id',
        string='Redondeo',
    )
    account_move_line_ids = fields.Many2many(
        'account.move.line',
        string='Apunte contable',
    )
    account_id = fields.Many2one(
        'account.move',
        string='Asiento contable',
        readonly=True,
        check_company=True,
        ondelete='set null'
    )

    # Campo para calcular las letras
    number_letter = fields.Integer(
        string='Cantidad de letras',
        tracking=True,
    )
    letter_end_date = fields.Date(
        string='Primer vencimiento',
        tracking=True,
    )
    range_date = fields.Integer(
        string='Días entre letras',
        tracking=True,
        default=30,
    )
    type_payment = fields.Selection(
        selection=[
            ('partial', 'Importe parcial'),
            ('total', 'Saldo total'),
        ],
        string='Canjear', default='total',
        tracking=True,
    )
    partial_amount = fields.Monetary(
        string='Importe parcial',
        currency_field='currency_id',
    )
    rest_amount = fields.Monetary(
        string='Por distribuir',
        currency_field='company_currency_id',
        compute='_compute_rest_amount',
    )
    rest_amount_currency = fields.Monetary(
        string='Por distribuir (moneda)',
        currency_field='currency_id',
        compute='_compute_rest_amount',
    )
    # Resumen para la lista de canjes.
    l10n_pe_amount_total = fields.Monetary(
        string='Total en letras', currency_field='currency_id',
        compute='_compute_l10n_pe_summary', store=True)
    l10n_pe_amount_due = fields.Monetary(
        string='Saldo', currency_field='currency_id',
        compute='_compute_l10n_pe_summary', store=True)
    l10n_pe_next_due_date = fields.Date(
        string='Próximo vencimiento', compute='_compute_l10n_pe_summary', store=True)

    @api.depends('letter_line_ids.imp_div', 'letter_line_ids.adeudado',
                 'letter_line_ids.expiration_date', 'state')
    def _compute_l10n_pe_summary(self):
        for letter in self:
            lines = letter.letter_line_ids
            letter.l10n_pe_amount_total = sum(lines.mapped('imp_div'))
            if letter.state in ('redeemed', 'banked'):
                pending = lines.filtered(lambda l: not l.currency_id.is_zero(l.adeudado))
                letter.l10n_pe_amount_due = sum(pending.mapped('adeudado'))
            else:
                pending = lines
                letter.l10n_pe_amount_due = 0.0
            letter.l10n_pe_next_due_date = min(
                filter(None, pending.mapped('expiration_date')), default=False)

    rest_amount_adeudado = fields.Monetary(
        string='Monto adeudado',
        currency_field='currency_id',
    )
    # Campos extras
    company_id = fields.Many2one(
        'res.company',
        string='Compañía',
        default=lambda self: self.env.company,
    )
    company_currency_id = fields.Many2one(
        related='company_id.currency_id',
        string='Moneda de la compañía', store=True
    )
    currency_id = fields.Many2one(
        'res.currency', string='Moneda',
        tracking=True,
        related='journal_id.currency_id',
    )

    @api.depends('invoice_line_ids.debit', 'invoice_line_ids.credit',
                 'invoice_line_ids.document_type_id',
                 'letter_line_ids.debit', 'letter_line_ids.credit',
                 'letter_residual_ids.amount',
                 'exchange_rate', 'rest_amount_adeudado', 'is_refinance_children')
    def _compute_rest_amount(self):
        """
        Calcula el monto restante considerando:
        - Líneas de factura (débitos/créditos)
        - Líneas de carta (débitos/créditos)
        - Residuales (si existen)
        - Tipo de cambio para valor en moneda
        - Caso especial para refinanciamiento
        """
        for record in self:
            invoice_total = 0.0
            letter_total = 0.0
            exchange_rate = record.exchange_rate or 1.0

            # 1. Calcular totales de factura
            invoice_total = sum(line.debit + line.credit for line in record.invoice_line_ids)
            refinance_invoice_total = sum(
                line.debit + line.credit
                for line in record.invoice_line_ids
                if line.document_type_id.code == '99'
            )

            # 2. Calcular totales de carta
            letter_total = sum(line.debit + line.credit for line in record.letter_line_ids)

            # 3. Calcular residuales (puede haber más de uno)
            residual_amount = sum(record.letter_residual_ids.mapped('amount'))

            # 4. Calcular diferencia base
            if record.is_refinance_children:
                base_amount = (
                    (record.rest_amount_adeudado or 0.0) * exchange_rate
                    + (invoice_total - refinance_invoice_total)
                )
                diference = base_amount - letter_total
            else:
                diference = invoice_total - letter_total

            # 5. Ajustar por residuales
            diference += residual_amount

            # 6. Asignar valores finales
            record.rest_amount = diference
            record.rest_amount_currency = diference / exchange_rate

    # Método para autogeneracion de letras
    def action_create_letters(self):
        if not self.number_letter:
            raise UserError('Necesitas añadir la cantidad de letras.')
        if not self.letter_end_date:
            raise UserError('Necesitas añadir la fecha de vencimiento.')
        if not self.range_date:
            raise UserError('Necesitas añadir el rango de días.')
        if self.number_letter > 0:
            letter_imp_div = self.calculate_letter_imp_div()
            amounts = self._split_letter_amounts(letter_imp_div * self.number_letter)
            if letter_imp_div > 0:
                # Calculo de la fecha de vencimiento de la primera letra
                if self.letter_line_ids and self.range_date:
                    expiration_date = self.letter_line_ids[-1].expiration_date + timedelta(days=self.range_date)
                elif self.letter_end_date and self.range_date:
                    expiration_date = self.letter_end_date
                for amount in amounts:
                    self.letter_line_ids = [(0, 0, {
                        'currency_id': self.currency_id.id,
                        'expiration_date': expiration_date,
                        'imp_div': amount,
                        'adeudado': amount,
                        'letter_id': self.id,
                    })]
                    expiration_date += timedelta(days=self.range_date)

    def _split_letter_amounts(self, total):
        """Importes de las letras redondeados a la moneda; la última absorbe la
        diferencia para que sumen exactamente ``total``.

        Antes cada letra era ``total / N`` sin redondear: 1 000 en 3 letras
        daba 3 × 333,33 = 999,99 y el céntimo iba a gasto por redondeo en vez
        de cobrarse al cliente.
        """
        self.ensure_one()
        currency = self.currency_id or self.company_id.currency_id
        total = currency.round(total)
        count = self.number_letter
        base = currency.round(total / count)
        return [base] * (count - 1) + [currency.round(total - base * (count - 1))]

    # Método para calcular el importe de la letra
    def calculate_letter_imp_div(self):
        letter_imp_div = 0.0
        if self.type_payment == 'total':
            letter_imp_div = self.rest_amount_currency / self.number_letter
        elif self.type_payment == 'partial':
            if self.partial_amount > 0 and self.partial_amount <= self.rest_amount_currency:
                letter_imp_div = self.partial_amount / self.number_letter
        return letter_imp_div

    # Método para botón borrador
    def _l10n_pe_letter_paid_lines(self):
        """Apuntes de letras del canje conciliados con un pago (no con el
        envío al banco ni con una renovación, que se deshacen aparte)."""
        own = self.account_id | self.canje_move_id | self.canje_move_ids
        letter_lines = self.account_id.line_ids.filtered('l10n_pe_letter_line_id')
        counterparts = (letter_lines.matched_debit_ids.debit_move_id
                        | letter_lines.matched_credit_ids.credit_move_id)
        return counterparts.filtered(
            lambda l: l.move_id not in own
            and not (self.refinance_id and l.move_id == self.refinance_id.account_id))

    def action_draft(self):
        if self.bank_move_ids.filtered(lambda m: m.state == 'posted'):
            raise UserError(self.env._(
                'El canje %s tiene operaciones con el banco (descuento, cobro o protesto): '
                'anúlelas antes de restablecerlo a borrador.', self.name))
        if self.account_id and self._l10n_pe_letter_paid_lines():
            # Volver a canjear reescribe el asiento y desconciliaba en
            # silencio los pagos ya registrados contra las letras.
            raise UserError(self.env._(
                'Hay pagos conciliados con las letras del canje %s: anúlelos antes de '
                'restablecerlo a borrador.', self.name))
        if self.account_id:
            if self.account_id.state == 'posted':
                self.account_id.button_draft()
            # button_draft no deshace la conciliación en Odoo 19: las facturas
            # seguían «Pagado» contra un asiento en borrador y no se podían
            # volver a canjear.
            self.account_id.line_ids.remove_move_reconcile()
        if self.canje_move_id:
            self.canje_move_id.button_cancel()
            self.canje_move_id = False
        if self.canje_move_ids:
            for move in self.canje_move_ids:
                move.button_cancel()
            self.canje_move_ids = [(6, 0, [])]
        for line in self.invoice_line_ids:
            letter_id = False
            redeemed_state = 'not_redeemed'
            old_ids = line.move_line_id.move_id.l10n_pe_letter_ids.ids
            if self.id in old_ids:
                old_ids.remove(self.id)
            letter_ids = [(6, 0, old_ids)]
            if line.move_line_id.move_id.move_type != 'entry':
                letter_id = False
                redeemed_state = 'not_redeemed'
                letter_ids = [(6, 0, [])]
            line.move_id.write({
                'l10n_pe_letter_redeemed_state': redeemed_state,
                'l10n_pe_letter_id': letter_id,
                'l10n_pe_letter_ids': letter_ids,
            })
        if self.letter_residual_ids:
            self.letter_residual_ids.unlink()
        if self.is_refinance_parent:
            refinance = self.refinance_id
            self.is_refinance_parent = False
            self.refinance_id = False
            if refinance:
                # El unlink() del canje exige force_unlink; se devuelve antes
                # a borrador, igual que al eliminar el canje refinanciador.
                refinance.action_draft()
                refinance.with_context(force_unlink=True).unlink()
        self.name = f"{'Borrador'}*{self.id}"
        self.state = 'draft'

    # Método para botón de confirmar
    confirmed_reference = fields.Char(
        string='Referencia de nombre',
    )

    def _l10n_pe_check_invoice_balances(self):
        """Cada documento se canjea por lo que aún debe: sin esto, dos canjes
        con la misma factura duplicaban la cartera."""
        self.ensure_one()
        for line in self.invoice_line_ids.filtered('move_line_id'):
            move_line = line.move_line_id
            currency = line.currency_id or self.company_id.currency_id
            residual = abs(move_line.amount_residual_currency
                           if move_line.currency_id != self.company_id.currency_id
                           else move_line.amount_residual)
            if move_line.reconciled or currency.compare_amounts(line.imp_div, residual) > 0:
                raise UserError(self.env._(
                    'El documento %(doc)s solo tiene %(residual)s por canjear y en el canje '
                    'figura %(amount)s (¿está en otro canje o ya se pagó?).',
                    doc=line.invoice_name or move_line.move_id.name,
                    residual=currency.round(residual), amount=line.imp_div))
            # Un borrador es trabajo en curso: el conflicto es con otro canje
            # ya comprobado (los canjeados ya redujeron el saldo).
            others = self.search([
                ('id', '!=', self.id), ('state', '=', 'checked'),
                ('invoice_line_ids.move_line_id', '=', move_line.id)])
            if others and currency.compare_amounts(
                    sum(others.invoice_line_ids.filtered(
                        lambda l: l.move_line_id == move_line).mapped('imp_div'))
                    + line.imp_div, residual) > 0:
                raise UserError(self.env._(
                    'El documento %(doc)s también está en %(others)s y entre ambos superan '
                    'su saldo.', doc=line.invoice_name or move_line.move_id.name,
                    others=', '.join(others.mapped('name'))))

    def action_checked(self):
        if self.state != 'draft':
            raise UserError(self.env._('Solo se comprueban canjes en borrador.'))
        if not self.invoice_line_ids:
            raise UserError('Necesitas añadir documentos antes de validar.')
        if not self.invoice_date:
            raise UserError('Necesitas añadir la fecha de canje.')
        if not self.is_refinance_children:
            self._l10n_pe_check_invoice_balances()
        if not self.confirmed_reference:
            self.confirmed_reference = self.name
        else:
            self.name = self.confirmed_reference
        self.state = 'checked'

    def action_cancel(self):
        for letter in self:
            # Un canje contabilizado (canjeado/bancarizado) tiene asiento
            # publicado y facturas conciliadas: no se cancela sin más. Los
            # refinanciamientos (hijos) sí, porque se deshace su asiento abajo.
            if letter.state not in ('draft', 'checked', 'cancel') and not letter.is_refinance_children:
                raise UserError(self.env._(
                    'Solo se pueden cancelar canjes en borrador o comprobados. '
                    'Restablezca el canje %s a borrador antes de cancelarlo.', letter.name))
            # Un refinanciamiento con letras ya enviadas al banco, cobradas o
            # protestadas no se cancela: dejaría esos asientos huérfanos.
            if letter.is_refinance_children and (
                    letter.bank_move_ids.filtered(lambda m: m.state == 'posted')
                    or (letter.canje_move_id | letter.canje_move_ids).filtered(
                        lambda m: m.state == 'posted')
                    or letter._l10n_pe_letter_paid_lines()):
                raise UserError(self.env._(
                    'Las letras del refinanciamiento %s ya se enviaron al banco o tienen '
                    'pagos: anule esas operaciones antes de cancelarlo.', letter.name))
        for letter in self:
            if not letter.is_refinance_children and letter.account_id \
                    and letter.account_id.state == 'draft':
                # Asiento del canje que quedó en borrador al restablecerlo.
                letter.account_id.line_ids.remove_move_reconcile()
                letter.account_id.button_cancel()
            # Si la letra es un refinanciamiento (hijo), limpiar las referencias
            # hacia los canjes de origen para permitir un nuevo refinanciamiento.
            if letter.is_refinance_children:
                origins = letter._get_refinance_origins()
                if origins:
                    origins.write({
                        'is_refinance_parent': False,
                        'refinance_id': False,
                    })

                # Eliminar los apuntes de l10n_pe.letter.invoice.line asociados al hijo
                # y limpiar los enlaces con apuntes contables.
                if letter.invoice_line_ids:
                    letter.invoice_line_ids._clear_move_line_links()
                    letter.invoice_line_ids.unlink()

                # Si el canje refinanciado ya había generado asiento contable,
                # cancelarlo y borrar el vínculo para evitar residuos contables.
                if letter.account_id:
                    account_move = letter.account_id
                    if account_move.state == 'posted':
                        account_move.button_draft()
                    account_move.button_cancel()
                    letter.account_id = False
                    letter.account_move_line_ids = [(6, 0, [])]

                # Eliminar las letras creadas por el refinanciamiento para que el
                # canje padre pueda generarlas nuevamente en un nuevo proceso.
                if letter.letter_line_ids:
                    letter.letter_line_ids.unlink()

                letter.write({
                    'refinance_origin_ids': [(6, 0, [])],
                    'inverse_id': False,
                    'is_refinance_children': False,
                })

            # Si la letra tiene un refinanciamiento hijo vinculado, eliminar la relación
            # para que pueda ser refinanciada nuevamente.
            if letter.is_refinance_parent and letter.refinance_id:
                letter.refinance_id.write({
                    'refinance_origin_ids': [(6, 0, [])],
                    'inverse_id': False,
                    'is_refinance_children': False,
                })
                letter.refinance_id = False
                letter.is_refinance_parent = False
        self.state = 'cancel'

    def action_open_account_move(self):
        self.ensure_one()
        return {
            'name': 'Asiento contable',
            'type': 'ir.actions.act_window',
            'res_model': 'account.move',
            'view_mode': 'form',
            'res_id': self.account_id.id,
        }

    def _build_letter_move_line_vals(self, name, account_id, partner_id, amount_currency,
                                      currency_id, date_maturity=False, exchange_rate=1.0, **extra):
        """Construye un dict listo para ``account.move.line`` (create/(0,0,...)).

        Centraliza el cómputo de debe/haber en moneda de la compañía, repetido
        de forma casi idéntica en ``action_redeemed``, ``action_canje_create``
        y ``action_redeemed_refinance``.
        """
        self.ensure_one()
        vals = {
            'name': name,
            'account_id': account_id,
            'partner_id': partner_id,
            'amount_currency': amount_currency,
            'currency_id': currency_id,
            'date_maturity': date_maturity,
        }
        vals.update(extra)
        if currency_id != self.company_id.currency_id.id:
            # Redondeado como lo guarda el ORM: sin redondear, el asiento en USD
            # podía quedar descuadrado por un céntimo y no contabilizarse.
            debit_credit = self.company_id.currency_id.round(amount_currency * exchange_rate)
            vals['debit'] = debit_credit if debit_credit > 0 else 0.0
            vals['credit'] = -debit_credit if debit_credit < 0 else 0.0
        return vals

    def _l10n_pe_balance_cents(self, lines):
        """Lleva a la última letra el céntimo de diferencia en soles que deja
        convertir cada apunte por separado."""
        currency = self.company_id.currency_id
        total = currency.round(sum(
            vals.get('balance', vals.get('debit', 0.0) - vals.get('credit', 0.0))
            for vals in lines if 'debit' in vals or 'balance' in vals))
        if not total or abs(total) > 0.05:
            return lines
        target = next((vals for vals in reversed(lines)
                       if vals.get('l10n_pe_letter_line_id') and 'debit' in vals), None)
        if target:
            net = currency.round(target['debit'] - target['credit'] - total)
            target['debit'], target['credit'] = (net, 0.0) if net > 0 else (0.0, -net)
        return lines

    # Método para botón de canjear
    def action_redeemed(self):
        self.ensure_one()
        if self.state != 'checked':
            # Por RPC o con doble clic reescribía un canje ya contabilizado y
            # deshacía sus conciliaciones con el banco y los pagos.
            raise UserError(self.env._('Solo se canjean canjes comprobados.'))
        if not self.letter_line_ids:
            raise UserError('Necesitas añadir letras antes de canjear.')
        if not self.is_refinance_children:
            self._l10n_pe_check_invoice_balances()
            currency = self.currency_id or self.company_id.currency_id
            # El residual es solo redondeo: una diferencia mayor es un canje
            # parcial mal armado (p. ej. letras por 600 de una factura de 1000)
            # y antes iba entera a la cuenta de redondeo.
            if currency.compare_amounts(abs(self.rest_amount_currency or 0.0), 1.0) > 0:
                raise UserError(self.env._(
                    'Las letras no suman lo que se canjea de los documentos (diferencia '
                    '%(diff)s %(currency)s). Ajuste el importe a canjear de las facturas o '
                    'el de las letras: solo el redondeo va a la cuenta de redondeo.',
                    diff=currency.round(self.rest_amount_currency), currency=currency.name))
        sequence = self.journal_id.l10n_pe_letter_sequence_id
        if sequence:
            for letter in self.letter_line_ids.filtered(lambda line: not line.nro_letter):
                letter.nro_letter = sequence.next_by_id(sequence_date=self.invoice_date)
        if any(not letter.nro_letter for letter in self.letter_line_ids):
            raise UserError('Se necesita ingresar el número de letra de referencia.')
        early = self.letter_line_ids.filtered(
            lambda line: self.invoice_date and line.expiration_date
            and line.expiration_date <= self.invoice_date)
        if early:
            raise UserError(self.env._(
                'El vencimiento de la letra %(number)s debe ser posterior a la fecha del canje (%(date)s).',
                number=early[0].nro_letter, date=self.invoice_date))
        if self.is_refinance_children:
            # El estado cambia después de validar y contabilizar.
            self.action_redeemed_refinance()
            self.state = 'redeemed'
        else:
            self.state = 'redeemed'
            account_move_lines = []
            # Apunte contable del comprobante
            for invoice_line in self.invoice_line_ids:
                amount_currency = invoice_line.imp_div * (-1 if invoice_line.move_invoice_type == 'out_invoice' else 1)
                account_move_lines.append(self._build_letter_move_line_vals(
                    invoice_line.invoice_name,
                    invoice_line.account_id.id,
                    invoice_line.move_line_id.partner_id.id,
                    amount_currency,
                    invoice_line.currency_id.id,
                    date_maturity=invoice_line.move_line_id.date_maturity,
                    exchange_rate=self.exchange_rate,
                    l10n_pe_letter_invoice_line_id=invoice_line.id,
                ))

            # Apunte contable de las letras
            for letter_line in self.letter_line_ids:
                amount_currency = letter_line.imp_div * (1 if letter_line.move_invoice_type == 'out_invoice' else -1)
                account_move_lines.append(self._build_letter_move_line_vals(
                    letter_line.nro_letter,
                    letter_line.account_id.id,
                    letter_line.partner_id.id,
                    amount_currency,
                    letter_line.currency_id.id,
                    date_maturity=letter_line.expiration_date,
                    exchange_rate=self.exchange_rate,
                    l10n_pe_letter_line_id=letter_line.id,
                ))

            # Apunte contable del redondeo
            letter_residual = self.create_residual()
            if letter_residual and not letter_residual.account_id:
                raise UserError(self.env._(
                    'Falta la cuenta de redondeo: cree en la compañía %s una cuenta '
                    'llamada «Redondeo» de tipo gasto (redondeo a favor) e ingreso '
                    '(redondeo en contra).', self.company_id.name))
            if letter_residual:
                account_move_lines.append({
                    'name': 'Redondeo',
                    'account_id': letter_residual.account_id.id,
                    'partner_id': self.partner_id.id,
                    'balance': letter_residual.amount,
                })
            account_move_lines = self._l10n_pe_balance_cents(account_move_lines)
            move_line_commands = [(0, 0, line.copy()) for line in account_move_lines]
            update_line_commands = [(5, 0, 0)] + [(0, 0, line.copy()) for line in account_move_lines]

            move_vals = {
                'ref': self.name,
                'date': self.invoice_date,
                'journal_id': self.journal_id.id,
                'partner_id': self.partner_id.id,
                'line_ids': move_line_commands,
            }

            if self.account_id:
                account_move = self.account_id
                if account_move.state == 'posted':
                    account_move.button_draft()
                account_move.write({
                    'ref': self.name,
                    'date': self.invoice_date,
                    'journal_id': self.journal_id.id,
                    'partner_id': self.partner_id.id,
                    'line_ids': update_line_commands,
                })
            else:
                account_move = self.env['account.move'].create(move_vals)

            account_move.action_post()
            self.account_id = account_move.id
            self.account_move_line(account_move)
            self.action_reconcile_related_invoices(account_move)

            for invoice_line in self.invoice_line_ids:
                invoice_move = invoice_line.move_line_id.move_id
                payment_term_lines = invoice_move.line_ids.filtered(lambda l: l.display_type == 'payment_term')
                residual = sum(payment_term_lines.mapped('amount_residual_currency'))
                is_zero = float_is_zero(
                    residual,
                    precision_rounding=invoice_move.currency_id.rounding if invoice_move.currency_id else 0.01
                )
                redeemed_state = 'redeemed' if is_zero else 'not_redeemed'

                if invoice_move.move_type != 'entry':
                    values = {'l10n_pe_letter_redeemed_state': redeemed_state}
                    if redeemed_state == 'redeemed':
                        values.update({'l10n_pe_letter_id': self.id, 'l10n_pe_letter_ids': [(6, 0, [])]})
                    else:
                        values.update({
                            'l10n_pe_letter_ids': [(6, 0, list(set(self.ids + invoice_move.l10n_pe_letter_ids.ids)))],
                            'l10n_pe_letter_id': False
                        })
                    invoice_move.write(values)
                else:
                    invoice_move.write({'l10n_pe_letter_redeemed_state': redeemed_state})

    canje_move_id = fields.Many2one('account.move', string='Asiento de canje', readonly=True, check_company=True)
    canje_move_ids = fields.Many2many('account.move', 'account_letter_move_canje_rel', 'letter_id', 'move_id',
                                      string='Asientos de canje', readonly=True)
    bank_move_ids = fields.Many2many(
        'account.move', 'l10n_pe_letter_bank_move_rel', 'letter_id', 'move_id',
        string='Operaciones con el banco', readonly=True, copy=False,
        help='Liquidación del descuento, cobro del banco y protesto.')
    bank_move_count = fields.Integer(string='N.º de operaciones bancarias', compute='_compute_bank_move_count')

    @api.depends('bank_move_ids')
    def _compute_bank_move_count(self):
        for record in self:
            record.bank_move_count = len(record.bank_move_ids)

    def _action_bank_operation(self, operation):
        self.ensure_one()
        names = dict(self.env['l10n_pe.letter.bank.wizard']._fields['operation'].selection)
        return {
            'name': names[operation],
            'type': 'ir.actions.act_window',
            'res_model': 'l10n_pe.letter.bank.wizard',
            'view_mode': 'form',
            'target': 'new',
            'context': {'default_letter_id': self.id, 'default_operation': operation},
        }

    l10n_pe_can_settle_discount = fields.Boolean(compute='_compute_l10n_pe_bank_operations')
    l10n_pe_can_collect = fields.Boolean(compute='_compute_l10n_pe_bank_operations')
    l10n_pe_can_protest = fields.Boolean(compute='_compute_l10n_pe_bank_operations')

    @api.depends('state', 'letter_line_ids.letter_type', 'letter_line_ids.discount_move_id',
                 'bank_move_ids', 'canje_move_id', 'canje_move_ids')
    def _compute_l10n_pe_bank_operations(self):
        """Los botones del banco se muestran solo si alguna letra admite la
        operación: antes estaban siempre y fallaban al usarlos."""
        for letter in self:
            lines = letter.letter_line_ids if letter.type == 'out_invoice' \
                and letter.state in ('redeemed', 'banked') else self.env['l10n_pe.letter.line']
            letter.l10n_pe_can_settle_discount = any(
                line._l10n_pe_bank_operation_allowed('settle_discount') for line in lines)
            letter.l10n_pe_can_collect = any(
                line._l10n_pe_bank_operation_allowed('collected') for line in lines)
            letter.l10n_pe_can_protest = any(
                line._l10n_pe_bank_operation_allowed('protest') for line in lines)

    def action_bank_settle_discount(self):
        return self._action_bank_operation('settle_discount')

    def action_bank_collected(self):
        return self._action_bank_operation('collected')

    def action_bank_protest(self):
        return self._action_bank_operation('protest')

    def action_open_bank_moves(self):
        self.ensure_one()
        return {
            'name': self.env._('Operaciones con el banco'),
            'type': 'ir.actions.act_window',
            'res_model': 'account.move',
            'view_mode': 'list,form',
            'domain': [('id', 'in', self.bank_move_ids.ids)],
        }

    def action_canje(self):
        date_canje = fields.Date.context_today(self)
        show_canje_type = False
        letter_line_ids = self.letter_line_ids.filtered(lambda line: line.payment_state == 'pending')
        canje_type = 'all'
        if len(letter_line_ids) > 1:
            show_canje_type = True
        if self.canje_move_ids:
            canje_type = 'one'
        return {
            'name': self.env._('Enviar al banco'),
            'view_mode': 'form',
            'res_model': 'l10n_pe.letter.canje.wizard',
            'type': 'ir.actions.act_window',
            'target': 'new',
            'context': {
                'default_letter_id': self.id,
                'default_date_canje': date_canje,
                'default_show_canje_type': show_canje_type,
                'default_canje_type': canje_type,
            }
        }

    def action_canje_create(self, letter_type, letter_date, letter_line_id=False):
        self.ensure_one()
        account_move_lines = []
        company_currency = self.company_id.currency_id
        exchange_rate = 1
        letter_line_ids = self._get_letters_to_send()
        if letter_line_id:
            if letter_line_id not in letter_line_ids:
                # Ya enviada: se reclasifica (cobranza ↔ descuento) en vez de
                # volver a sacarla de cartera, que ya no la tiene.
                return self._l10n_pe_reclassify_sent(letter_line_id, letter_type, letter_date)
            letter_line_ids = letter_line_id
        if not letter_line_ids:
            raise UserError(self.env._('No quedan letras pendientes de enviar al banco en el canje %s.', self.name))
        if self.currency_id != company_currency:
            exchange_rate = self.currency_id._convert(1, company_currency, self.company_id, letter_date, round=False)
        for letter_line in letter_line_ids:
            amount_currency = letter_line.imp_div * (1 if letter_line.move_invoice_type == 'out_invoice' else -1)
            amount_currency = amount_currency * -1
            account_move_lines.append(self._build_letter_move_line_vals(
                letter_line.nro_letter,
                letter_line.account_id.id,
                letter_line.partner_id.id,
                amount_currency,
                letter_line.currency_id.id,
                exchange_rate=exchange_rate,
                l10n_pe_letter_line_id=letter_line.id,
            ))
        if self.type == 'in_invoice':
            account_type = 'liability_payable'
        elif self.type == 'out_invoice':
            account_type = 'asset_receivable'
        else:
            return
        invoice_account = self.env['l10n_pe.letter.account.config'].search([
            ('account_type', '=', account_type),
            ('document_type', '=', 'letter'),
            ('letter_type', '=', letter_type),
            ('currency_id', '=', self.currency_id.id),
            ('company_id', '=', self.company_id.id),
        ], limit=1)
        # Cuenta por defecto en Portafolio
        if invoice_account:
            account_id = invoice_account.account_id.id
        else:
            raise UserError('No se ha configurado la cuenta contable para el tipo de letra seleccionado.')

        for letter_line in letter_line_ids:
            amount_currency = letter_line.imp_div * (1 if letter_line.move_invoice_type == 'out_invoice' else -1)
            # El apunte en la cuenta de cobranza o descuento sigue siendo la
            # letra: sin el vínculo, la letra quedaba «Pagado» al enviarla al
            # banco aunque el cliente no hubiera pagado.
            account_move_lines.append(self._build_letter_move_line_vals(
                letter_line.nro_letter,
                account_id,
                letter_line.partner_id.id,
                amount_currency,
                letter_line.currency_id.id,
                date_maturity=letter_line.expiration_date,
                exchange_rate=exchange_rate,
                l10n_pe_letter_line_id=letter_line.id,
            ))
        name = self.name
        if letter_line_id:
            name = f'{self.name} - {letter_line_id.nro_letter}'
        if letter_type == 'discount':
            ref = 'Letra en descuento ' + name
        elif letter_type == 'billing':
            ref = 'Cobranza libre ' + name
        else:
            raise UserError('No se ha encontrado el tipo de letra seleccionado.')
        account_move = self.env['account.move'].create({
            'ref': ref,
            # La fecha del envío al banco, no la del canje: el asistente la
            # pide precisamente para eso (y valida que no sea anterior).
            'date': letter_date,
            'journal_id': self.journal_id.id,
            'partner_id': self.partner_id.id,
            'line_ids': [(0, 0, line) for line in account_move_lines],
        })
        account_move.action_post()
        if letter_line_id:
            self.canje_move_ids = [(4, account_move.id)]
        else:
            self.canje_move_id = account_move.id

        for letter_line_rec in letter_line_ids:
            counter_line = self.account_id.line_ids.filtered(
                lambda line: line.l10n_pe_letter_line_id == letter_line_rec)
            if not counter_line:
                raise UserError('No se ha encontrado el apunte contable relacionado a conciliar.')
            # El apunte que cierra la cartera tiene el signo contrario al de la
            # letra en el canje; el de destino, el mismo.
            closing_line = account_move.line_ids.filtered(
                lambda line: line.l10n_pe_letter_line_id == letter_line_rec
                and line.amount_currency * sum(counter_line.mapped('amount_currency')) < 0)
            (closing_line + counter_line).reconcile()

    def _l10n_pe_reclassify_sent(self, letter_lines, letter_type, move_date):
        """Pasa letras ya enviadas al banco de cobranza libre a descuento (o al
        revés): un asiento lleva el saldo abierto de la cuenta actual (1233 o
        1234) a la nueva, al mismo valor en soles (sin diferencia de cambio).

        Solo letras que siguen en el asiento de envío: con el descuento ya
        liquidado, cobradas o protestadas, el banco ya operó sobre ellas.
        """
        self.ensure_one()
        letter_lines = letter_lines.filtered(lambda line: line.letter_type != letter_type)
        if not letter_lines:
            raise UserError(self.env._('Las letras ya están en %s.', dict(
                self.env['l10n_pe.letter.line']._fields['letter_type'].selection)[letter_type]))
        sent_moves = self.canje_move_id | self.canje_move_ids
        move_lines = []
        to_reconcile = []
        for line in letter_lines:
            open_line = line._l10n_pe_open_line()
            if line.letter_type not in ('billing', 'discount') or line.discount_move_id \
                    or not open_line or open_line.move_id not in sent_moves:
                raise UserError(self.env._(
                    'La letra %s no se puede reclasificar: no está en el banco a la espera '
                    'de cobro (descuento ya liquidado, cobrada, protestada o en cartera).',
                    line.nro_letter))
            account = line._l10n_pe_config_account(letter_type)
            if account == open_line.account_id:
                continue
            common = {'partner_id': line.partner_id.id, 'currency_id': open_line.currency_id.id,
                      'l10n_pe_letter_line_id': line.id}
            move_lines.append({**common, 'name': line.nro_letter, 'account_id': open_line.account_id.id,
                               'amount_currency': -open_line.amount_residual_currency,
                               'balance': -open_line.amount_residual})
            move_lines.append({**common, 'name': line.nro_letter, 'account_id': account.id,
                               'amount_currency': open_line.amount_residual_currency,
                               'balance': open_line.amount_residual,
                               'date_maturity': line.expiration_date})
            to_reconcile.append((line, open_line))
        if move_lines:
            label = 'Letra en descuento ' if letter_type == 'discount' else 'Cobranza libre '
            move = self.env['account.move'].create({
                'ref': label + self.name + ' (reclasificación)',
                'date': move_date,
                'journal_id': self.journal_id.id,
                'partner_id': self.partner_id.id,
                'line_ids': [(0, 0, vals) for vals in move_lines],
            })
            move.action_post()
            self.canje_move_ids = [(4, move.id)]
            for line, open_line in to_reconcile:
                closing = move.line_ids.filtered(
                    lambda ml: ml.l10n_pe_letter_line_id == line and ml.account_id == open_line.account_id)
                (closing + open_line).reconcile()
        letter_lines.write({'letter_type': letter_type})
        return True

    def _get_letters_to_send(self):
        """Letras que siguen en cartera: ni enviadas ya al banco (tienen
        apunte en un asiento de canje) ni pagadas."""
        self.ensure_one()
        sent = (self.canje_move_id | self.canje_move_ids).line_ids.l10n_pe_letter_line_id
        return self.letter_line_ids.filtered(
            lambda line: line not in sent and line.payment_state != 'paid')

    # Método para conciliar las facturas relacionadas
    def action_reconcile_related_invoices(self, move_id):
        debit_lines = []
        credit_lines = []
        for move_line in move_id.line_ids:
            if self.type == 'out_invoice':
                debit_lines.extend(move_line.filtered(lambda line: line.account_id.account_type in ['asset_receivable',
                                                                                                    'liability_payable'] and line.amount_currency < 0.0))
            else:
                debit_lines.extend(move_line.filtered(lambda line: line.account_id.account_type in ['asset_receivable',
                                                                                                    'liability_payable'] and line.amount_currency > 0.0))
        if self.is_refinance_children:
            # Conciliar las facturas adicionales contra sus comprobantes originales
            extra_invoices = self.invoice_line_ids.filtered(
                lambda l: l.document_type_id.code != '99' and l.move_line_id and not l.move_line_id.reconciled)
            for invoice in extra_invoices:
                new_line = move_id.line_ids.filtered(
                    lambda ml: ml.l10n_pe_letter_invoice_line_id == invoice.id and not ml.reconciled)

                # Si la relación directa no existe (p.ej. líneas añadidas manualmente),
                # buscar una línea compatible por cuenta/partner para forzar la conciliación.
                if not new_line:
                    new_line = move_id.line_ids.filtered(
                        lambda ml: ml.account_id == invoice.account_id
                        and ml.partner_id == invoice.partner_id
                        and not ml.reconciled)

                if new_line:
                    (new_line + invoice.move_line_id).reconcile()

            origins = self._get_refinance_origins()
            for origin in origins:
                for letter in origin.letter_line_ids:
                    closing_line = move_id.line_ids.filtered(
                        lambda ml: ml.l10n_pe_letter_line_id == letter and not ml.reconciled)
                    original_line = letter._l10n_pe_open_line(exclude_move=move_id)
                    if original_line and closing_line \
                            and original_line.account_id == closing_line.account_id:
                        (original_line + closing_line).reconcile()
            return
        else:
            # Cada apunte del canje está enlazado a su línea de factura: se
            # concilia por ese vínculo y no emparejando por orden.
            for invoice_line in self.invoice_line_ids:
                canje_line = move_id.line_ids.filtered(
                    lambda ml: ml.l10n_pe_letter_invoice_line_id == invoice_line
                    and not ml.reconciled)
                if canje_line and invoice_line.move_line_id and not invoice_line.move_line_id.reconciled:
                    (canje_line + invoice_line.move_line_id).reconcile()
            # Asientos anteriores a este cambio, sin vínculo: emparejar por orden.
            unlinked = [line for line in debit_lines if not line.l10n_pe_letter_invoice_line_id]
            pending = [line for line in self.invoice_line_ids.move_line_id if not line.reconciled]
            for debit_line, credit_line in zip(unlinked, pending):
                (debit_line + credit_line).reconcile()

    # Estado «Bancarizado»
    def _banked_letter_lines(self):
        """Letras que cuentan para el estado «Bancarizado»."""
        self.ensure_one()
        return self.letter_line_ids

    def _update_banked_state(self):
        """Pasa a «Bancarizado» el canje con todas sus letras enviadas al
        banco (banco, código y tipo de cobranza libre o descuento) y lo
        devuelve a «Canjeado» si alguna deja de estarlo.

        Antes era un ``onchange`` sobre las letras: solo corría al editarlas
        en pantalla, y en estado canjeado están bloqueadas, así que tras el
        asistente de envío al banco el canje nunca cambiaba de estado.

        Son **todas** y no alguna: el botón «Canje» solo se ofrece en estado
        «Canjeado», y al enviar las letras de una en una el canje no puede
        cambiar de estado hasta que se envíe la última.
        """
        for record in self.filtered(lambda l: l.state in ('redeemed', 'banked')):
            lines = record._banked_letter_lines()
            banked = bool(lines) and all(
                line.bank_id and line.letter_type in ('billing', 'discount', 'protested')
                for line in lines)
            state = 'banked' if banked else 'redeemed'
            if record.state != state:
                record.state = state

    # Canje Masivo
    is_massive_letter = fields.Boolean(
        string='Canje masivo'
    )

    # Método para botón de canje masivo
    def action_multi_redeemed(self, letter_type, date_canje=None, bank_id=False, code=False):
        """Envía al banco las letras en cartera de varios canjes del mismo socio.

        Cada canje pasa por ``action_canje_create``, igual que el envío
        individual: el asiento lleva la letra de cartera (1231/1232) a la
        cuenta de cobranza o descuento. Antes solo se cambiaba el tipo de las
        letras y la contabilidad seguía en cartera.

        Una letra ya enviada con otro tipo se reclasifica con su asiento
        (``_l10n_pe_reclassify_sent``).
        """
        if letter_type not in ('billing', 'discount'):
            raise UserError(self.env._(
                'El canje masivo envía las letras al banco en cobranza libre o descuento.'))
        date_canje = date_canje or fields.Date.context_today(self)
        if date_canje > fields.Date.context_today(self):
            raise UserError('La fecha de canje no puede ser mayor a la fecha actual.')
        selected_invoices = self.env['l10n_pe.letter'].browse(self.env.context.get('active_ids', []))
        if len(selected_invoices) < 2:
            raise UserError('Necesitas seleccionar al menos dos canjes para continuar.')
        partner_ids = set(invoice.partner_id.id for invoice in selected_invoices)
        if len(partner_ids) > 1:
            raise UserError('Las facturas seleccionadas no pertenecen al mismo socio.')
        if len(selected_invoices.company_id) > 1 or len(set(selected_invoices.mapped('type'))) > 1:
            raise UserError(self.env._(
                'Los canjes deben ser de la misma compañía y del mismo tipo (cliente o proveedor).'))
        # extrae el partner_id de la ultima factura seleccionada
        partner_id = selected_invoices[-1].partner_id
        journal_id = selected_invoices[-1].journal_id
        type = selected_invoices[-1].type
        to_send = {}
        for letter in selected_invoices:
            if letter.state not in ['redeemed', 'banked']:
                raise UserError(f'La letra {letter.name} no está canjeada.')
            if letter.account_id.date and date_canje < letter.account_id.date:
                raise UserError(self.env._(
                    'La fecha de canje no puede ser menor a la del canje %s.', letter.name))
            pending = letter._get_letters_to_send()
            sent = letter.letter_line_ids - pending
            other_type = sent.filtered(
                lambda line: line.payment_state != 'paid' and line.letter_type != letter_type)
            to_send[letter] = (pending, other_type)
        for letter, (pending, other_type) in to_send.items():
            letter.is_massive_letter = True
            if other_type:
                # Enviadas con otro tipo: asiento de reclasificación.
                letter._l10n_pe_reclassify_sent(other_type, letter_type, date_canje)
            if not pending:
                continue
            letter.action_canje_create(letter_type, date_canje)
            values = {'letter_type': letter_type}
            if bank_id:
                values['bank_id'] = bank_id
            if code:
                values['code'] = code
            pending.write(values)

        # Crear un nuevo registro en l10n_pe.letter.massive
        massive_letter = self.env['l10n_pe.letter.massive'].create({
            'partner_id': partner_id.id,
            'journal_id': journal_id.id,
            'type': type,
            'state': 'redeemed',
            'is_massive_letter': True,
        })
        # Obtener los registros de las facturas seleccionadas
        invoice_lines = selected_invoices.mapped('invoice_line_ids')
        # Obtener los registros de las letras seleccionadas
        letter_lines = selected_invoices.mapped('letter_line_ids')
        # Agregar los registros de invoice_line_ids a letter_invoices_ids en la carta masiva
        massive_letter.write({
            'letter_invoices_ids': [(6, 0, invoice_lines.ids)],
            'letter_move_ids': [(6, 0, letter_lines.ids)],
        })
        massive_letter._update_banked_state()
        return massive_letter

    def action_link_account_move_by_ref(self):
        invalid_state = self.filtered(lambda letter: letter.state != 'redeemed')
        if invalid_state:
            raise UserError('Solo se puede vincular asientos para canjes en estado "Canjeado".')

        pending_letters = self.filtered(lambda letter: not letter.account_id)

        if not pending_letters:
            raise UserError('Todos los canjes seleccionados ya tienen un asiento contable vinculado.')

        not_found = []
        duplicates = []
        already_linked = []
        linked = []

        for letter in self:
            if letter.account_id:
                already_linked.append(letter.name)
                continue

            domain = [
                ('ref', '=', letter.name),
                ('company_id', '=', letter.company_id.id),
                ('state', '!=', 'cancel'),
            ]
            moves = self.env['account.move'].search(domain)

            if not moves:
                not_found.append(letter.name)
                continue

            if len(moves) > 1:
                duplicates.append(letter.name)
                continue

            letter.account_id = moves.id
            linked.append(letter.name)

        message_parts = [
            'Registros procesados: %s' % len(self),
        ]
        if linked:
            message_parts.append('Vinculados (%s): %s' % (len(linked), ', '.join(linked)))
        if already_linked:
            message_parts.append('Ya tenían asiento (%s): %s' % (len(already_linked), ', '.join(already_linked)))
        if not_found:
            message_parts.append('Sin coincidencias (%s): %s' % (len(not_found), ', '.join(not_found)))
        if duplicates:
            message_parts.append('Múltiples asientos (%s): %s' % (len(duplicates), ', '.join(duplicates)))

        summary_action = None
        if message_parts:
            message = '\n'.join(message_parts)
            if not_found or duplicates:
                self._notify_link_account_move(message, notification_type='warning')
            else:
                self._notify_link_account_move(message, notification_type='success')

            summary_wizard = self.env['l10n_pe.letter.link.summary'].create({
                'summary': message,
            })
            summary_action = {
                'type': 'ir.actions.act_window',
                'name': 'Resumen de vinculación',
                'res_model': 'l10n_pe.letter.link.summary',
                'view_mode': 'form',
                'target': 'new',
                'res_id': summary_wizard.id,
                'context': {
                    'reload_on_close': True,
                },
            }

        unresolved_letters = pending_letters.filtered(lambda l: l.name in not_found or l.name in duplicates)
        if unresolved_letters and not linked:
            detail = []
            if not_found:
                detail.append('Sin coincidencias por referencia: %s' % ', '.join(not_found))
            if duplicates:
                detail.append('Múltiples asientos encontrados: %s' % ', '.join(duplicates))
            raise UserError('No se pudo vincular ningún asiento.\n%s' % '\n'.join(detail))

        if summary_action:
            return summary_action

        return {
            'type': 'ir.actions.client',
            'tag': 'reload',
        }

    def _notify_link_account_move(self, message, notification_type='success'):
        """Send a user notification compatible with environments lacking notify helpers."""

        notify_method = getattr(self.env.user, f'notify_{notification_type}', None)
        if callable(notify_method):
            notify_method(message=message, title='Vinculación de asientos')
            return

        partner = self.env.user.partner_id
        if partner:
            self.env['bus.bus']._sendone(partner, 'simple_notification', {
                'title': 'Vinculación de asientos',
                'message': message,
                'type': notification_type,
                'sticky': False,
            })

    # Método para el cálculo del nombre de la letra
    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if 'type' in vals:
                if vals['type'] == 'out_invoice':
                    prefix = 'CLC'
                else:
                    prefix = 'CLP'
                # La secuencia de la compañía del canje, si se configuró una
                # propia; si no, la general.
                company = self.env['res.company'].browse(vals.get('company_id')) or self.env.company
                sequence = self.env['ir.sequence'].with_company(company).next_by_code('l10n_pe.letter')
                vals['name'] = f'{prefix}{sequence}' if sequence else f"{prefix}{vals.get('id', '')}"

        return super().create(vals_list)

    def copy_data(self, default=None):
        default = dict(default or {})
        default.setdefault('confirmed_reference', False)
        return super().copy_data(default)

    # Método para el tipo de cambio (compra/venta SUNAT vía al_l10n_pe_currency)
    @api.depends('currency_id', 'invoice_date')
    def _compute_tipo_cambio_usd(self):
        """Obtiene el tipo de cambio publicado (PEN por unidad de divisa) para la
        fecha del canje usando compra/venta SUNAT (``al_l10n_pe_currency``).

        - Canje de cliente (out_invoice): usa la tasa de compra.
        - Canje de proveedor (in_invoice): usa la tasa de venta.
        Si no hay tasa para esa fecha, cae al rate estándar de Odoo.
        """
        for record in self:
            rate = 1.0
            currency = record.currency_id
            company = record.company_id or self.env.company
            if currency and currency != company.currency_id:
                rate_date = record.invoice_date or fields.Date.context_today(record)
                field = 'rate_purchase' if record.type == 'out_invoice' else 'rate_sale'
                # sudo: la tasa vive en la compañía raíz, que puede no estar
                # entre las compañías permitidas del usuario (solo se lee).
                rate_sudo = self.env['res.currency.rate'].sudo().search([
                    ('currency_id', '=', currency.id),
                    ('company_id', '=', company.root_id.id),
                    ('name', '<=', rate_date),
                ], order='name desc', limit=1)
                pe_rate = rate_sudo[field] if rate_sudo else 0.0
                if pe_rate:
                    rate = pe_rate
                else:
                    # Fallback al tipo de cambio estándar de Odoo (compañía por divisa)
                    rate = currency._convert(1.0, company.currency_id, company, rate_date, round=False)
            record.exchange_rate = rate or 1.0

    # Los canjes no se eliminan a mano: solo el propio módulo, con force_unlink.
    @api.ondelete(at_uninstall=False)
    def _unlink_except_manual(self):
        if self and not self.env.context.get('force_unlink'):
            raise UserError(self.env._('No se puede eliminar la letra manualmente. Contacte al administrador.'))

    def unlink(self):
        for letter in self:
            # Limpiar relaciones de refinanciamiento si existen
            if letter.is_refinance_children:
                origins = letter.refinance_origin_ids
                if not origins and letter.inverse_id:
                    origins = letter.inverse_id
                if origins:
                    origins.write({
                        'is_refinance_parent': False,
                        'refinance_id': False,
                    })
            if letter.is_refinance_parent and letter.refinance_id:
                letter.refinance_id.action_draft()
                letter.refinance_id.with_context(force_unlink=True).unlink()

        return super().unlink()

    # Refinanciamiento
    refinance_id = fields.Many2one(
        'l10n_pe.letter',
        string='Canje refinanciado', check_company=True
    )
    inverse_id = fields.Many2one(
        'l10n_pe.letter',
        string='Canje relacionado', check_company=True
    )

    refinance_origin_ids = fields.Many2many(
        'l10n_pe.letter',
        'account_letter_refinance_origin_rel',
        'child_letter_id',
        'origin_letter_id',
        string='Canjes de origen',
        copy=False,
        readonly=True,
    )
    refinance_origin_display = fields.Char(
        string='Canjes relacionados',
        compute='_compute_refinance_origin_display',
        store=False,
    )

    is_refinance_children = fields.Boolean(
        string='Es refinanciado',
        default=False,
    )
    is_refinance_parent = fields.Boolean(
        string='Es refinanciador',
        default=False,
    )

    @api.onchange('refinance_id')
    def _onchange_refinance_id(self):
        if not self.refinance_id:
            self.is_refinance_parent = False

    refinance_pending_amount = fields.Monetary(
        string='Importe pendiente',
        compute='_compute_refinance_pending_amount',
        help='Saldo adeudado de las letras que se refinanciaría.')

    def _compute_refinance_pending_amount(self):
        for record in self:
            record.refinance_pending_amount = (
                record._prepare_refinance_invoice_lines()[0]
                if record.letter_line_ids else 0.0)

    def _prepare_refinance_invoice_lines(self):
        """Builds the duplicated invoice lines for refinancing purposes."""
        self.ensure_one()

        refinance_doc_type = self.env.ref('al_l10n_pe_account_letter.document_type_letter_99')
        duplicated_invoice_lines = []
        total_adeudado = 0.0

        # Solo se refinancia lo que se debe: el apunte que hoy sostiene el saldo
        # de cada letra (cartera, banco o protesto). Antes, una letra ya cobrada
        # volvía con su importe original y se tomaba el apunte del canje aunque
        # el protesto hubiera reabierto otro.
        for letter_line in self.letter_line_ids:
            open_line = letter_line._l10n_pe_open_line()
            if not open_line:
                continue
            base_amount = abs(open_line.amount_residual_currency)
            if open_line.currency_id.is_zero(base_amount):
                continue

            total_adeudado += base_amount
            line_vals = {
                'document_type_id': refinance_doc_type.id,
                'imp_div': base_amount,
                'refinance_base_amount': base_amount,
                'move_line_id': open_line.id,
                'account_id': open_line.account_id.id,
            }
            duplicated_invoice_lines.append((0, 0, line_vals))

        return total_adeudado, duplicated_invoice_lines

    def create_refinance(self, letter_id, refinance_date):
        letter_record = self.env['l10n_pe.letter'].browse(letter_id.id)
        if letter_record.state not in ('redeemed', 'banked'):
            raise UserError(self.env._(
                'Solo se refinancian canjes canjeados o bancarizados (%s).', letter_record.name))
        if letter_record.is_refinance_parent and letter_record.refinance_id:
            raise UserError(self.env._(
                'El canje %s ya tiene un refinanciamiento relacionado.', letter_record.name))
        protest_date = max(filter(None, letter_record.letter_line_ids.mapped('protest_date')), default=False)
        if protest_date and refinance_date and refinance_date < protest_date:
            raise UserError(self.env._(
                'La refinanciación no puede ser anterior al protesto (%s).', protest_date))
        total_adeudado, duplicated_invoice_lines = letter_record._prepare_refinance_invoice_lines()
        letter_values = {
            'partner_id': letter_record.partner_id.id,
            'type': letter_record.type,
            'journal_id': letter_record.journal_id.id,
            'invoice_date': refinance_date,
            'glosa': letter_record.glosa,
            'payment_reference': letter_record.payment_reference,
            'state': 'draft',
            'is_refinance_children': True,
            'inverse_id': letter_record.id,
            'refinance_origin_ids': [(6, 0, [letter_record.id])],
            'rest_amount_adeudado': total_adeudado,
            'invoice_line_ids': duplicated_invoice_lines,
        }

        new_letter = letter_record.create(letter_values)
        for invoice_line in new_letter.invoice_line_ids.filtered('move_line_id'):
            invoice_line.move_line_id.with_context(check_move_validity=False).write({
                'l10n_pe_letter_invoice_line_id': invoice_line.id,
            })
        letter_record.is_refinance_parent = True
        letter_record.is_refinance_children = False
        letter_record.refinance_id = new_letter.id
        return new_letter

    def _get_refinance_origins(self):
        self.ensure_one()
        origins = self.refinance_origin_ids
        if not origins and self.inverse_id:
            origins = self.inverse_id
        return origins

    @api.depends('refinance_origin_ids', 'inverse_id', 'refinance_origin_ids.name', 'inverse_id.name')
    def _compute_refinance_origin_display(self):
        for letter in self:
            origins = letter.refinance_origin_ids
            if not origins and letter.inverse_id:
                origins = letter.inverse_id
            if not origins:
                letter.refinance_origin_display = False
                continue
            names = origins.mapped('name')
            letter.refinance_origin_display = ', '.join(filter(None, names)) or False

    def _validate_massive_refinance_selection(self):
        if not self:
            raise UserError('Seleccione al menos un canje para refinanciar.')

        if any(letter.type != 'out_invoice' for letter in self):
            raise UserError('Solo se pueden refinanciar canjes de clientes.')

        blocked_parents = self.filtered(lambda l: l.is_refinance_parent and not l.is_refinance_children)
        if blocked_parents:
            raise UserError('El canje %s ya tiene un refinanciamiento relacionado.' % blocked_parents[0].name)

        partners = {letter.partner_id.id for letter in self}
        if len(partners) != 1:
            raise UserError('Todos los canjes deben pertenecer al mismo socio.')

        journals = {letter.journal_id.id for letter in self}
        if len(journals) != 1:
            raise UserError('Todos los canjes deben usar el mismo diario.')

        company_ids = {letter.company_id.id for letter in self}
        if len(company_ids) != 1:
            raise UserError('Todos los canjes deben pertenecer a la misma compañía.')

        currencies = {letter.currency_id.id for letter in self if letter.currency_id}
        if len(currencies) > 1:
            raise UserError('Todos los canjes deben tener la misma moneda.')

    @api.model
    def create_massive_refinance(self, letters, refinance_date):
        if not letters:
            raise UserError('Debe seleccionar al menos un canje para refinanciar.')

        letters._validate_massive_refinance_selection()

        total_amount = 0.0
        duplicated_invoice_lines = []
        for letter in letters:
            subtotal, line_commands = letter._prepare_refinance_invoice_lines()
            if not line_commands:
                raise UserError('El canje %s no tiene letras pendientes para refinanciar.' % letter.name)
            total_amount += subtotal
            duplicated_invoice_lines.extend(line_commands)

        template_letter = letters[0]
        inverse_id = letters[0].id if len(letters) == 1 else False

        letter_values = {
            'partner_id': template_letter.partner_id.id,
            'type': template_letter.type,
            'journal_id': template_letter.journal_id.id,
            'company_id': template_letter.company_id.id,
            'invoice_date': refinance_date,
            'glosa': template_letter.glosa,
            'payment_reference': template_letter.payment_reference,
            'state': 'draft',
            'is_refinance_children': True,
            'inverse_id': inverse_id,
            'refinance_origin_ids': [(6, 0, letters.ids)],
            'rest_amount_adeudado': total_amount,
            'invoice_line_ids': duplicated_invoice_lines,
        }
        new_letter = self.create(letter_values)

        for invoice_line in new_letter.invoice_line_ids.filtered('move_line_id'):
            invoice_line.move_line_id.with_context(check_move_validity=False).write({
                'l10n_pe_letter_invoice_line_id': invoice_line.id,
            })

        letters.write({
            'is_refinance_parent': True,
            'is_refinance_children': False,
            'refinance_id': new_letter.id,
        })

        return new_letter

    def action_open_massive_refinance_wizard(self):
        self._validate_massive_refinance_selection()

        action = self.env['ir.actions.actions']._for_xml_id(
            'al_l10n_pe_account_letter.account_massive_refinance_wizard_action')
        action['context'] = {
            'default_refinance_date': fields.Date.context_today(self),
            'active_model': 'l10n_pe.letter',
            'active_ids': self.ids,
        }
        return action

    # Método para el canje de refinanciamiento
    def action_redeemed_refinance(self):
        self.ensure_one()

        account_move_lines = []
        exchange_rate = self.exchange_rate or 1.0
        # Ensure journal entries from previous canjes no longer point to invoice lines
        # that will be reused during this refinancing.
        invoice_lines_to_clear = self.invoice_line_ids
        origins = self._get_refinance_origins()
        if origins:
            invoice_lines_to_clear |= origins.mapped('invoice_line_ids')
        invoice_lines_to_clear._clear_move_line_links()

        # Añade las facturas asociadas al refinanciamiento (excepto la letra duplicada)
        refinance_invoices = self.invoice_line_ids.filtered(lambda l: l.document_type_id.code != '99')
        for invoice_line in refinance_invoices:
            residual_currency = invoice_line.imp_div
            if invoice_line.move_line_id:
                residual_currency = abs(invoice_line.move_line_id.amount_residual_currency)

            amount_currency = residual_currency * (-1 if invoice_line.move_invoice_type == 'out_invoice' else 1)
            partner = invoice_line.move_line_id.partner_id if invoice_line.move_line_id else self.partner_id
            maturity = invoice_line.move_line_id.date_maturity if invoice_line.move_line_id else self.invoice_date
            account_move_lines.append(self._build_letter_move_line_vals(
                invoice_line.invoice_name,
                invoice_line.account_id.id,
                partner.id,
                amount_currency,
                invoice_line.currency_id.id,
                date_maturity=maturity,
                exchange_rate=exchange_rate,
                l10n_pe_letter_invoice_line_id=invoice_line.id,
            ))

        # Añade las letras refinanciadas
        for invoice_line in self.letter_line_ids:
            amount_currency = invoice_line.imp_div * (1 if invoice_line.move_invoice_type == 'out_invoice' else -1)
            account_move_lines.append(self._build_letter_move_line_vals(
                invoice_line.nro_letter,
                invoice_line.account_id.id,
                invoice_line.partner_id.id,
                amount_currency,
                invoice_line.currency_id.id,
                date_maturity=invoice_line.expiration_date,
                exchange_rate=exchange_rate,
                l10n_pe_letter_line_id=invoice_line.id,
            ))
        # Añade los apunte de las letras anteriores: se cierra el apunte que hoy
        # sostiene cada letra (cartera, banco o protesto), no siempre el de
        # cartera; antes la letra en cobranza o protestada quedaba abierta y el
        # cliente debía el doble.
        for origin_letter in origins:
            for invoice_line in origin_letter.letter_line_ids:
                open_line = invoice_line._l10n_pe_open_line()
                if invoice_line.letter_type == 'discount' and open_line \
                        and open_line.move_id in (origin_letter.canje_move_id
                                                  | origin_letter.canje_move_ids):
                    raise UserError(self.env._(
                        'La letra %s está descontada en el banco: no se renueva hasta que '
                        'el banco la cobre o la proteste.', invoice_line.nro_letter))
                if not open_line:
                    continue
                amount_currency = abs(open_line.amount_residual_currency) * (
                    -1 if invoice_line.move_invoice_type == 'out_invoice' else 1)
                account_move_lines.append(self._build_letter_move_line_vals(
                    invoice_line.nro_letter,
                    open_line.account_id.id,
                    invoice_line.partner_id.id,
                    amount_currency,
                    invoice_line.currency_id.id,
                    date_maturity=invoice_line.expiration_date,
                    exchange_rate=exchange_rate,
                    l10n_pe_letter_line_id=invoice_line.id,
                ))
        # Lo que se renueva (letras pendientes y documentos añadidos) debe ser
        # lo que suman las letras nuevas. Los intereses o gastos de la
        # renovación no se suman a mano: se facturan con una nota de débito
        # (forman parte de la base del IGV) que se añade como documento.
        # Antes la diferencia acababa en «asiento descuadrado».
        currency = self.currency_id or self.company_id.currency_id
        difference = sum(vals['amount_currency'] for vals in account_move_lines)
        if currency.compare_amounts(abs(difference), 0.05) > 0:
            new_total = sum(self.letter_line_ids.mapped('imp_div'))
            sign = 1 if self.type == 'out_invoice' else -1
            raise UserError(self.env._(
                'Las letras nuevas suman %(new)s %(currency)s y lo que se renueva '
                '(letras pendientes y documentos añadidos) %(old)s %(currency)s. '
                'Si la renovación lleva intereses o gastos, emita una nota de débito '
                'por ellos y añádala como documento del refinanciamiento.',
                new=currency.round(new_total),
                old=currency.round(new_total - sign * difference),
                currency=currency.name))
        account_move_lines = self._l10n_pe_balance_cents(account_move_lines)
        move_vals = {
            'ref': self.name,
            'journal_id': self.journal_id.id,
            'date': self.invoice_date,
            'partner_id': self.partner_id.id,
            'line_ids': [(0, 0, line) for line in account_move_lines],
        }
        account_move = self.env['account.move'].create(move_vals)
        account_move.action_post()
        self.account_id = account_move.id
        self.account_move_line(account_move)
        self.action_reconcile_related_invoices(account_move)

    # Método para el redondeo
    def create_residual(self):
        for record in self:
            reference = '-'.join(record.invoice_line_ids.mapped('invoice_name'))
        if self.rest_amount != 0.0 or self.rest_amount_currency != 0.0:
            self.letter_residual_ids.unlink()
            if self.type == 'out_invoice':
                amount = self.rest_amount
                amount_currency = self.rest_amount_currency
            else:
                amount = self.rest_amount * -1
                amount_currency = self.rest_amount_currency * -1
            letter_residual_ids = self.letter_residual_ids.create({
                'letter_id': self.id,
                'amount': amount,
                'amount_currency': amount_currency,
                'name': reference,
            })
            return letter_residual_ids
        else:
            self.letter_residual_ids.unlink()

    # Método para el apunte contable
    def account_move_line(self, account_move_line_ids):
        if account_move_line_ids:
            move_line_ids = []
            for record in account_move_line_ids.line_ids:
                move_line_ids.append(record.id)
            self.account_move_line_ids = [(6, 0, move_line_ids)]

    related_invoice_names = fields.Char(
        string='Facturas relacionadas',
        compute='_compute_related_invoice_names',
        store=True
    )

    @api.depends('invoice_line_ids.invoice_name')
    def _compute_related_invoice_names(self):
        for record in self:
            # Una línea aún sin factura (borrador guardado a medias) no tiene nombre.
            invoice_names = [name for name in record.invoice_line_ids.mapped('invoice_name') if name]
            record.related_invoice_names = '-'.join(invoice_names) or False

    # Método para el botón de abrir facturas relacionadas
    def action_open_related_invoices(self):
        self.ensure_one()
        invoices = self.mapped('invoice_line_ids.move_line_id.move_id')
        if self.type == 'out_invoice':
            action = self.env["ir.actions.actions"]._for_xml_id("account.action_move_out_invoice_type")
        else:
            action = self.env["ir.actions.actions"]._for_xml_id("account.action_move_in_invoice_type")
        if len(invoices) > 0:
            action['domain'] = [('id', 'in', invoices.ids)]
        else:
            action = {'type': 'ir.actions.act_window_close'}
        return action

    related_invoice_count = fields.Integer(
        string='N.º de facturas relacionadas',
        compute='_compute_related_invoice_count',
        store=True
    )

    @api.depends('invoice_line_ids')
    def _compute_related_invoice_count(self):
        for record in self:
            record.related_invoice_count = len(record.invoice_line_ids)

    # Relacion con los pagos de las letras
    payment_ids = fields.Many2many(
        'account.payment',
        string='Pagos',
        compute='compute_payment_ids',
        store=True
    )

    @api.depends('account_id.line_ids.matched_debit_ids',
                 'account_id.line_ids.matched_credit_ids')
    def compute_payment_ids(self):
        """Pagos conciliados con las letras del asiento del canje: se leen de
        las conciliaciones (no por nombre) y registro a registro."""
        for record in self:
            letter_lines = record.account_id.line_ids.filtered('l10n_pe_letter_line_id')
            partials = letter_lines.matched_debit_ids | letter_lines.matched_credit_ids
            counterparts = (partials.debit_move_id | partials.credit_move_id) - letter_lines
            record.payment_ids = counterparts.move_id.origin_payment_id

    # Método para el botón de abrir pagos relacionados
    def action_open_related_payments(self):
        self.ensure_one()
        payments = self.mapped('payment_ids')
        if self.type == 'out_invoice':
            action = self.env["ir.actions.actions"]._for_xml_id("account.action_account_payments")
        else:
            action = self.env["ir.actions.actions"]._for_xml_id("account.action_account_payments_payable")
        if len(payments) > 0:
            action['domain'] = [('id', 'in', payments.ids)]
        else:
            action = {'type': 'ir.actions.act_window_close'}
        return action

    related_payment_count = fields.Integer(
        string='Pagos relacionados',
        compute='_compute_related_payment_count',
        store=True
    )

    @api.depends('payment_ids')
    def _compute_related_payment_count(self):
        for record in self:
            record.related_payment_count = len(record.payment_ids)

    # Verificación si todas las letras estan pagadas
    is_all_paid = fields.Boolean(
        string='Todas las letras pagadas',
        compute='_compute_is_all_paid',
        store=True
    )

    @api.depends('letter_line_ids.adeudado')
    def _compute_is_all_paid(self):
        for record in self:
            total_adeudado = sum(record.letter_line_ids.mapped('adeudado'))
            rounding = (record.currency_id or record.company_currency_id).rounding or 0.01
            record.is_all_paid = float_is_zero(total_adeudado, precision_rounding=rounding)

    # ------------------------------------------ Validaciónes de fechas ------------------------------------------
    @api.constrains('invoice_date')
    def _check_invoice_date_not_future(self):
        """Valida que la fecha de canje no sea futura"""
        today = fields.Date.context_today(self)
        for record in self:
            if record.invoice_date and record.invoice_date > today:
                raise ValidationError(
                    'La fecha de canje no puede ser futura. '
                    f'Fecha máxima permitida: {today.strftime("%d/%m/%Y")}'
                )

    @api.constrains('invoice_date', 'letter_end_date')
    def _check_end_date_after_invoice_date(self):
        """Valida que la fecha de vencimiento sea posterior o igual a la fecha de canje"""
        for record in self:
            if record.invoice_date and record.letter_end_date:
                if record.letter_end_date < record.invoice_date:
                    raise ValidationError(
                        'La fecha de vencimiento debe ser igual o posterior a la fecha de canje. '
                        f'Fecha canje: {record.invoice_date.strftime("%d/%m/%Y")}, '
                        f'Fecha vencimiento: {record.letter_end_date.strftime("%d/%m/%Y")}'
                    )

    @api.onchange('invoice_date')
    def _onchange_invoice_date(self):
        """Validación en tiempo real para fecha de canje"""
        today = fields.Date.context_today(self)
        if self.invoice_date and self.invoice_date > today:
            return {
                'warning': {
                    'title': 'Fecha inválida',
                    'message': f'La fecha de canje no puede ser futura. Fecha máxima: {today.strftime("%d/%m/%Y")}',
                },
                'value': {'invoice_date': today}
            }

    @api.onchange('letter_end_date')
    def _onchange_letter_end_date(self):
        """Validación en tiempo real para fecha de vencimiento"""
        if self.invoice_date and self.letter_end_date:
            if self.letter_end_date < self.invoice_date:
                return {
                    'warning': {
                        'title': 'Fecha inválida',
                        'message': 'La fecha de vencimiento debe ser igual o posterior a la fecha de canje',
                    },
                    'value': {'letter_end_date': self.invoice_date}
                }


class L10nPeLetterLinkSummary(models.TransientModel):
    _name = 'l10n_pe.letter.link.summary'
    _description = 'Resumen de vinculación de asientos'

    summary = fields.Text(string='Resumen', readonly=True)

    def action_close(self):
        if self.env.context.get('reload_on_close'):
            return {
                'type': 'ir.actions.client',
                'tag': 'reload',
            }
        return {'type': 'ir.actions.act_window_close'}
