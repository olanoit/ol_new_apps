from odoo import Command, _, api, fields, models
from odoo.exceptions import UserError


class L10nPeFinancingInterestWizard(models.TransientModel):
    """Notas de débito en borrador por los intereses compensatorios de las cuotas vencidas."""
    _name = 'l10n_pe.financing.interest.wizard'
    _description = 'Liquidar intereses compensatorios'

    company_id = fields.Many2one('res.company', required=True, default=lambda self: self.env.company)
    date = fields.Date(string='Cuotas vencidas al', required=True, default=fields.Date.context_today)
    partner_ids = fields.Many2many('res.partner', string='Clientes', help='Vacío: todos.')
    line_ids = fields.One2many(
        'l10n_pe.financing.interest.wizard.line', 'wizard_id', string='Intereses',
        compute='_compute_line_ids', store=True, readonly=False)

    @api.depends('date', 'partner_ids', 'company_id')
    def _compute_line_ids(self):
        for wizard in self:
            pending = self.env['account.move']._l10n_pe_fin_pending_interest(
                wizard.company_id, wizard.date, wizard.partner_ids._origin) if wizard.date else []
            wizard.line_ids = [Command.clear()] + [Command.create({
                'move_id': move.id, 'date_from': accrual['date_from'], 'date_to': accrual['date_to'],
                'interest': accrual['interest'], 'selected': True}) for move, accrual in pending]

    def action_create(self):
        self.ensure_one()
        if self.date > fields.Date.context_today(self):
            raise UserError(_('El interés se cobra por periodos vencidos: elija una fecha que no sea futura.'))
        notes = self.env['account.move']
        for line in self.line_ids.filtered('selected'):
            notes |= line.move_id._l10n_pe_fin_create_interest_note(line.date_to, self.date)
        if not notes:
            raise UserError(_('No hay intereses que liquidar.'))
        action = self.env['ir.actions.act_window']._for_xml_id('account.action_move_out_invoice_type')
        action.update(domain=[('id', 'in', notes.ids)], context={'create': False})
        if len(notes) == 1:
            action.update(views=[(False, 'form')], res_id=notes.id)
        return action


class L10nPeFinancingInterestWizardLine(models.TransientModel):
    _name = 'l10n_pe.financing.interest.wizard.line'
    _description = 'Interés compensatorio de una venta financiada'

    wizard_id = fields.Many2one('l10n_pe.financing.interest.wizard', required=True, ondelete='cascade')
    selected = fields.Boolean(string='Liquidar', default=True)
    move_id = fields.Many2one('account.move', string='Factura', required=True, readonly=True)
    partner_id = fields.Many2one(related='move_id.partner_id', string='Cliente')
    currency_id = fields.Many2one(related='move_id.currency_id', string='Moneda')
    balance = fields.Monetary(related='move_id.l10n_pe_fin_balance', string='Capital pendiente')
    date_from = fields.Date(string='Desde', readonly=True)
    date_to = fields.Date(string='Hasta', readonly=True)
    interest = fields.Monetary(string='Interés sin IGV', readonly=True)
