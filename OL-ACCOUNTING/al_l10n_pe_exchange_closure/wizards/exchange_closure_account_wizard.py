# -*- coding: utf-8 -*-
from odoo import api, fields, models
from odoo.exceptions import AccessError, UserError

# Cuentas por cobrar y por pagar se llevan por socio para poder conciliar el
# ajuste con el documento; bancos y caja, consolidadas.
DETAIL_TYPES = ('asset_receivable', 'liability_payable')


class L10nPeExchangeClosureAccountWizard(models.TransientModel):
    """Marca de una vez, con casillas, las cuentas con saldo en moneda
    extranjera que quedaron fuera del cierre, y vuelve a calcularlo."""
    _name = 'l10n_pe.exchange.closure.account.wizard'
    _description = 'Cuentas fuera del cierre de tipo de cambio'

    closure_id = fields.Many2one(
        'l10n_pe.exchange.closure', string='Cierre', required=True)
    currency_id = fields.Many2one(related='closure_id.currency_id')
    line_ids = fields.One2many(
        'l10n_pe.exchange.closure.account.wizard.line', 'wizard_id',
        string='Cuentas')

    @api.model
    def default_get(self, fields_list):
        res = super().default_get(fields_list)
        closure = self.env['l10n_pe.exchange.closure'].browse(res.get('closure_id'))
        if closure and 'line_ids' in fields_list:
            res['line_ids'] = [(0, 0, {
                'account_id': account.id,
                'amount_currency': amount,
                'selected': True,
                'mode': 'detail' if account.account_type in DETAIL_TYPES else 'summary',
            }) for account, amount in closure._l10n_pe_unmarked_balances()]
        return res

    def action_apply(self):
        self.ensure_one()
        lines = self.line_ids.filtered('selected')
        if not lines:
            raise UserError(self.env._('Marque al menos una cuenta.'))
        if not self.env.user.has_group('account.group_account_manager'):
            raise AccessError(self.env._(
                'Solo un administrador de contabilidad puede cambiar el plan de cuentas. '
                'Pídale que marque las cuentas %s.',
                ', '.join(lines.account_id.mapped('code'))))
        for line in lines:
            line.account_id.l10n_pe_exchange_closing = line.mode
        closure = self.closure_id
        closure.message_post(body=self.env._(
            'Cuentas incluidas en el cierre de tipo de cambio: %s.',
            ', '.join(lines.account_id.mapped('display_name'))))
        if closure.state in ('draft', 'computed'):
            closure.action_compute()
        return {'type': 'ir.actions.act_window_close'}


class L10nPeExchangeClosureAccountWizardLine(models.TransientModel):
    _name = 'l10n_pe.exchange.closure.account.wizard.line'
    _description = 'Cuenta fuera del cierre de tipo de cambio'

    wizard_id = fields.Many2one(
        'l10n_pe.exchange.closure.account.wizard', required=True, ondelete='cascade')
    selected = fields.Boolean(string='Incluir')
    account_id = fields.Many2one('account.account', string='Cuenta', required=True, readonly=True)
    account_type = fields.Selection(related='account_id.account_type', string='Tipo')
    currency_id = fields.Many2one(related='wizard_id.currency_id')
    amount_currency = fields.Monetary(string='Saldo en M.E.', readonly=True)
    mode = fields.Selection(
        selection=[
            ('summary', 'Sin detalle (consolidado por cuenta)'),
            ('detail', 'Con detalle (por socio)'),
        ],
        string='Cómo se ajusta', required=True, default='detail')
