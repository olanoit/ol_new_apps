# -*- coding: utf-8 -*-

from odoo import api, fields, models
from odoo.exceptions import UserError


class L10nPeLetterAddInvoiceWizard(models.TransientModel):
    """Agrega de una vez varios documentos pendientes del socio al canje, en
    lugar de una línea por documento con su tipo elegido antes."""
    _name = 'l10n_pe.letter.add.invoice.wizard'
    _description = 'Agregar documentos al canje'

    letter_id = fields.Many2one('l10n_pe.letter', string='Canje', required=True)
    available_line_ids = fields.Many2many(
        'account.move.line', string='Documentos pendientes', compute='_compute_available_line_ids')
    move_line_ids = fields.Many2many(
        'account.move.line', string='Documentos',
        domain="[('id', 'in', available_line_ids)]")
    currency_id = fields.Many2one(related='letter_id.currency_id')

    @api.depends('letter_id')
    def _compute_available_line_ids(self):
        InvoiceLine = self.env['l10n_pe.letter.invoice.line']
        for wizard in self:
            probe = InvoiceLine.new({'letter_id': wizard.letter_id.id})
            wizard.available_line_ids = probe.domain_move_line_id._origin

    def action_add(self):
        self.ensure_one()
        letter = self.letter_id
        if letter.state not in ('draft', 'checked'):
            raise UserError(self.env._('Solo se agregan documentos a un canje en borrador o confirmado.'))
        lines = self.move_line_ids & self.available_line_ids
        if not lines:
            raise UserError(self.env._('Seleccione al menos un documento pendiente.'))
        letter.invoice_line_ids = [(0, 0, {
            'move_line_id': line.id,
            'document_type_id': line.move_id.l10n_latam_document_type_id.id,
            'imp_div': abs(line.amount_residual_currency),
        }) for line in lines]
        return {'type': 'ir.actions.act_window_close'}
