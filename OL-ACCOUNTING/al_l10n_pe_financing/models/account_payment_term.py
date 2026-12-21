from dateutil.relativedelta import relativedelta

from odoo import _, api, fields, models
from odoo.exceptions import ValidationError

from ..tools import amortization

METHODS = [('french', 'Cuota fija (francés)'), ('german', 'Capital fijo (alemán)')]


class AccountPaymentTerm(models.Model):
    _inherit = 'account.payment.term'

    l10n_pe_is_financing = fields.Boolean(
        string='Venta financiada',
        help='La factura se cobra en cuotas con interés compensatorio. El comprobante lleva solo el capital; '
             'los intereses se documentan con notas de débito.')
    l10n_pe_fin_installments = fields.Integer(string='Número de cuotas', default=12)
    l10n_pe_fin_method = fields.Selection(METHODS, string='Método', default='french')
    l10n_pe_fin_rate = fields.Float(
        string='Interés compensatorio (TEA %)', digits=(7, 4),
        help='Tasa efectiva anual, año de 360 días, sin IGV.')
    l10n_pe_fin_moratory_rate = fields.Float(
        string='Interés moratorio (TEA %)', digits=(7, 4),
        help='Se cobra además del compensatorio por el capital vencido. Cero: la tasa del cliente o de la '
             'compañía configurada en Cobranza.')
    l10n_pe_fin_interval = fields.Integer(string='Vence cada', default=1)
    l10n_pe_fin_interval_unit = fields.Selection(
        [('month', 'Meses'), ('week', 'Semanas')], string='Periodo', default='month')
    l10n_pe_fin_start = fields.Selection(
        [('invoice_date', 'Fecha de la factura'), ('contract_date', 'Fecha del contrato')],
        string='Intereses desde', default='invoice_date')
    l10n_pe_fin_due_type = fields.Selection(
        [('same_day', 'El mismo día de cada mes'), ('specific_day', 'Un día fijo del mes')],
        string='Vencimiento', default='same_day')
    l10n_pe_fin_due_day = fields.Integer(string='Día de vencimiento', default=1)
    l10n_pe_fin_down_percent = fields.Float(string='Cuota inicial (%)', digits=(5, 2))
    l10n_pe_fin_down_required = fields.Boolean(string='Cuota inicial obligatoria')
    l10n_pe_fin_warning = fields.Char(compute='_compute_l10n_pe_fin_warning')

    @api.depends('l10n_pe_is_financing', 'l10n_pe_fin_rate')
    def _compute_l10n_pe_fin_warning(self):
        today = fields.Date.context_today(self)
        for term in self:
            warning = False
            if term.l10n_pe_is_financing and term.l10n_pe_fin_rate:
                # sudo: quien crea plazos no siempre es usuario de Cobranza; las tasas son públicas.
                caps_sudo = self.env['l10n_pe.collection.rate.cap'].sudo().search(
                    [('date_from', '<=', today), ('date_to', '>=', today)])
                over = caps_sudo.filtered(lambda c: term.l10n_pe_fin_rate > c.compensatory_rate)
                if not caps_sudo:
                    warning = _('No hay tasas máximas del BCRP registradas para hoy (Cobranza ‣ Configuración ‣ '
                                'Tasas máximas del BCRP).')
                elif over:
                    warning = _('La tasa supera el interés compensatorio máximo del BCRP (%s): la factura no se '
                                'podrá publicar.',
                                ', '.join('%.2f %% en %s' % (
                                    c.compensatory_rate,
                                    'soles' if c.currency_type == 'pen' else 'moneda extranjera') for c in over))
            term.l10n_pe_fin_warning = warning

    def _l10n_pe_fin_first_due(self, start):
        """Primer vencimiento desde el inicio de los intereses. El día fijo solo rige en
        cuotas mensuales."""
        self.ensure_one()
        interval = self.l10n_pe_fin_interval or 1
        if self.l10n_pe_fin_interval_unit == 'week':
            return start + relativedelta(weeks=interval)
        return start + relativedelta(
            months=interval,
            day=self.l10n_pe_fin_due_day if self.l10n_pe_fin_due_type == 'specific_day' else start.day)

    def _l10n_pe_fin_due_dates(self, start, first_due, count):
        """Vencimientos de ``count`` cuotas desde ``first_due``."""
        self.ensure_one()
        interval = self.l10n_pe_fin_interval or 1
        if self.l10n_pe_fin_interval_unit == 'week':
            return [first_due + relativedelta(weeks=interval * index) for index in range(count)]
        if self.l10n_pe_fin_due_type == 'specific_day':
            day = self.l10n_pe_fin_due_day
        else:
            # Con inicio el 31, la cuota de febrero cae el 28 y la de marzo vuelve al 31.
            day = start.day if first_due == self._l10n_pe_fin_first_due(start) else first_due.day
        return amortization.due_dates(first_due, count, interval, day)

    @api.constrains('l10n_pe_is_financing', 'l10n_pe_fin_installments', 'l10n_pe_fin_rate', 'l10n_pe_fin_interval',
                    'l10n_pe_fin_moratory_rate', 'l10n_pe_fin_due_type', 'l10n_pe_fin_due_day',
                    'l10n_pe_fin_down_percent', 'line_ids', 'early_discount')
    def _check_l10n_pe_financing(self):
        for term in self.filtered('l10n_pe_is_financing'):
            if not 1 <= term.l10n_pe_fin_installments <= 360:
                raise ValidationError(_('El número de cuotas debe estar entre 1 y 360.'))
            if term.l10n_pe_fin_rate < 0 or term.l10n_pe_fin_moratory_rate < 0:
                raise ValidationError(_('Las tasas de interés no pueden ser negativas.'))
            if not 1 <= term.l10n_pe_fin_interval <= 12:
                raise ValidationError(_('Las cuotas deben vencer cada 1 a 12 meses o semanas.'))
            if term.l10n_pe_fin_due_type == 'specific_day' and not 1 <= term.l10n_pe_fin_due_day <= 31:
                raise ValidationError(_('El día de vencimiento debe estar entre 1 y 31.'))
            if not 0 <= term.l10n_pe_fin_down_percent < 100:
                raise ValidationError(_('La cuota inicial debe ser menor que el 100 %.'))
            if len(term.line_ids) != 1 or term.early_discount:
                raise ValidationError(_('Una venta financiada calcula sus propias cuotas: deje una sola línea del '
                                        '100 % y sin descuento por pronto pago.'))
