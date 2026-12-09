# -*- coding: utf-8 -*-

from odoo import api, fields, models
from odoo.exceptions import UserError


class L10nPeLetterAddInvoiceWizard(models.TransientModel):
    """Agrega de una vez varios documentos pendientes del socio al canje: el
    asistente los lista con una casilla, sin abrir otra ventana ni permitir
    crear apuntes."""
    _name = 'l10n_pe.letter.add.invoice.wizard'
    _description = 'Agregar documentos al canje'

    letter_id = fields.Many2one('l10n_pe.letter', string='Canje', required=True)
    line_ids = fields.One2many(
        'l10n_pe.letter.add.invoice.wizard.line', 'wizard_id', string='Documentos pendientes')
    currency_id = fields.Many2one(related='letter_id.currency_id')

    @api.model
    def default_get(self, fields_list):
        res = super().default_get(fields_list)
        letter = self.env['l10n_pe.letter'].browse(res.get('letter_id'))
        if letter and 'line_ids' in fields_list:
            res['line_ids'] = [(0, 0, {'move_line_id': line.id})
                               for line in letter._l10n_pe_pending_documents()]
        return res

    def action_select_all(self):
        self.line_ids.selected = True
        return self._reopen()

    def _reopen(self):
        return {
            'type': 'ir.actions.act_window', 'res_model': self._name, 'res_id': self.id,
            'view_mode': 'form', 'target': 'new', 'name': self.env._('Agregar documentos'),
        }

    def action_add(self):
        self.ensure_one()
        letter = self.letter_id
        if letter.state not in ('draft', 'checked'):
            raise UserError(self.env._('Solo se agregan documentos a un canje en borrador o confirmado.'))
        lines = self.line_ids.filtered('selected').move_line_id & letter._l10n_pe_pending_documents()
        if not lines:
            raise UserError(self.env._('Marque al menos un documento pendiente.'))
        letter.invoice_line_ids = [(0, 0, {
            'move_line_id': line.id,
            'document_type_id': line.move_id.l10n_latam_document_type_id.id,
            'imp_div': abs(line.amount_residual_currency),
        }) for line in lines]
        return {'type': 'ir.actions.act_window_close'}


class L10nPeLetterAddInvoiceWizardLine(models.TransientModel):
    _name = 'l10n_pe.letter.add.invoice.wizard.line'
    _description = 'Documento pendiente para el canje'
    _order = 'date_maturity, id'

    wizard_id = fields.Many2one('l10n_pe.letter.add.invoice.wizard', required=True, ondelete='cascade')
    selected = fields.Boolean(string='Agregar')
    move_line_id = fields.Many2one('account.move.line', string='Apunte', required=True, readonly=True)
    move_name = fields.Char(related='move_line_id.move_name', string='Documento')
    document_type_id = fields.Many2one(
        related='move_line_id.move_id.l10n_latam_document_type_id', string='Tipo')
    date = fields.Date(related='move_line_id.date', string='Emisión')
    date_maturity = fields.Date(related='move_line_id.date_maturity', string='Vencimiento', store=True)
    currency_id = fields.Many2one(related='move_line_id.currency_id')
    amount_total = fields.Monetary(related='move_line_id.amount_currency', string='Total')
    amount_residual = fields.Monetary(related='move_line_id.amount_residual_currency', string='Saldo')
