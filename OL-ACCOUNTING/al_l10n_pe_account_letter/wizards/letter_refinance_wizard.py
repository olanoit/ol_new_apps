# -*- coding: utf-8 -*-

from odoo import models, fields, api
from odoo.exceptions import UserError


class L10nPeLetterRefinanceWizard(models.TransientModel):
    _name = 'l10n_pe.letter.refinance.wizard'
    _description = 'Factura refinanciada'

    letter_id = fields.Many2one(
        'l10n_pe.letter',
        string='Letra',
    )
    refinance_date = fields.Date(
        string='Fecha de refinanciación',
        required=True,
        default=fields.Date.context_today,
    )
    bank_warning = fields.Text(
        string='Letras en el banco', compute='_compute_bank_warning')

    @api.depends('letter_id')
    def _compute_bank_warning(self):
        """Letras que siguen en el banco (cobranza libre o descuento sin
        protestar): su saldo lo tiene el banco y refinanciarlas lo duplica."""
        for wizard in self:
            sent_moves = wizard.letter_id.canje_move_id | wizard.letter_id.canje_move_ids
            at_bank = wizard.letter_id.letter_line_ids.filtered(
                lambda line: line.letter_type in ('billing', 'discount')
                and line._l10n_pe_open_line().move_id in sent_moves)
            wizard.bank_warning = self.env._(
                'Las letras %s siguen en el banco: registre su cobro o su protesto '
                'antes de refinanciarlas.', ', '.join(at_bank.mapped('nro_letter'))) if at_bank else False

    def action_create_refinance(self):
        # El asistente toma el canje del ``active_id``: abierto desde otro
        # modelo (p. ej. el canje masivo) ese id sería el de otro canje.
        active_model = self.env.context.get('active_model')
        if active_model and active_model != 'l10n_pe.letter':
            raise UserError(self.env._('La refinanciación se hace desde el canje, no desde %s.', active_model))
        letter_id = self.letter_id
        refinance_date = self.refinance_date
        created_refinance_letter = self.env['l10n_pe.letter'].create_refinance(letter_id, refinance_date)

        return {
            'name': 'Canje de letra refinanciada',
            'type': 'ir.actions.act_window',
            'res_model': 'l10n_pe.letter',
            'res_id': created_refinance_letter.id,
            'view_mode': 'form',
            'target': 'current',
        }

    # Restriccion de la fecha de refinanciación
    @api.onchange('refinance_date')
    def _onchange_refinance_date(self):
        if self.refinance_date:
            min_date = min(self.letter_id.invoice_line_ids.move_line_id.mapped('date'), default=False)
            if min_date and self.refinance_date < min_date:
                return {
                    'warning': {
                        'title': 'Advertencia',
                        'message': f'La fecha de refinanciamiento no puede ser menor que la mínima fecha de pago en las líneas de factura ({min_date}).',
                    },
                    'value': {
                        'refinance_date': min_date,
                    }
                }
