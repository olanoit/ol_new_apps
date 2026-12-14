# -*- coding: utf-8 -*-
from odoo import api, fields, models


class PurchaseRequestCloseWizard(models.TransientModel):
    _name = 'al.purchase.request.close.wizard'
    _description = 'Cerrar requerimiento de compra'

    request_id = fields.Many2one(
        'purchase.request', string='Requerimiento de compra', required=True, readonly=True,
        ondelete='cascade')
    line_ids = fields.Many2many(
        'purchase.request.line', string='Queda por ordenar', compute='_compute_line_ids')
    reason = fields.Text(string='Motivo', required=True)

    @api.depends('request_id')
    def _compute_line_ids(self):
        for wizard in self:
            wizard.line_ids = wizard.request_id.line_ids.filtered(
                lambda line: line._al_is_to_order())

    def action_close(self):
        self.ensure_one()
        self.request_id._al_close(self.reason)
        return {'type': 'ir.actions.act_window_close'}
