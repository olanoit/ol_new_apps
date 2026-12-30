# -*- coding: utf-8 -*-
from odoo import api, fields, models
from odoo.exceptions import UserError

# Liquidación que deja el avance como «liquidado» (no se revierte).
SETTLED_STATES = ('approved', 'paid')

# Paquete 18 de CREVAL, CR-145: dónde está el avance en la cadena.
VALUATION_STATES = [
    ('to_value', 'Por valorizar'),
    ('in_valuation', 'En valorización'),
    ('valued', 'Valorizado'),
    ('invoiced', 'Facturado'),
    ('paid', 'Pagado'),
    ('own', 'Sin contrata'),
]
VALUATION_STATES_HELP = (
    'Por valorizar: validado; todavía no entra a ninguna valorización.\n'
    'En valorización: ya está en una valorización que espera aprobación; no puede entrar a '
    'otra.\n'
    'Valorizado: su valorización está aprobada.\n'
    'Facturado: la factura de su valorización está publicada.\n'
    'Pagado: la factura de su valorización está pagada.\n'
    'Sin contrata: lo ejecutó personal propio; no se valoriza a una contrata.')


class ConstructionTaskProgress(models.Model):
    _inherit = 'construction.task.progress'

    settlement_id = fields.Many2one(
        'construction.contract.settlement', string='Valorización de contrata', readonly=True,
        copy=False, index='btree_not_null', check_company=True)
    settled = fields.Boolean(compute='_compute_settled', store=True)
    # Paquete 18 de CREVAL, CR-145: la orden de contrata del avance y su punto
    # en la cadena avance › valorización › factura › pago.
    construction_purchase_line_id = fields.Many2one(
        'purchase.order.line', string='Línea de la orden', readonly=True, copy=False,
        compute='_compute_construction_purchase_line', store=True, index='btree_not_null',
        help='La línea de la orden de contrata que paga el avance: la de la asignación de su '
             'línea del plan a la contrata. Se fija al validar el avance.')
    construction_purchase_order_id = fields.Many2one(
        related='construction_purchase_line_id.order_id', string='Orden de contrata',
        store=True, index='btree_not_null')
    valuation_state = fields.Selection(
        VALUATION_STATES, string='Estado de valorización', compute='_compute_valuation_state',
        store=True, index=True, help=VALUATION_STATES_HELP)
    settlement_invoice_id = fields.Many2one(
        related='settlement_id.invoice_id', string='Factura de la valorización')
    settlement_payment_state = fields.Selection(
        related='settlement_id.invoice_id.payment_state', string='Estado del pago')
    # Paquete 19, CR-158: la orden con condiciones se valoriza (no se liquida
    # por semana).
    construction_order_uses_terms = fields.Boolean(
        related='construction_purchase_order_id.construction_uses_terms',
        string='Orden con condiciones')

    @api.depends('settlement_id.state')
    def _compute_settled(self):
        for progress in self:
            progress.settled = progress.settlement_id.state in SETTLED_STATES

    @api.depends('state', 'partner_id', 'plan_line_id.allocation_ids.state',
                 'plan_line_id.allocation_ids.purchase_line_id',
                 'plan_line_id.allocation_ids.purchase_line_id.order_id.state',
                 'settlement_id.line_ids.purchase_line_id')
    def _compute_construction_purchase_line(self):
        Settlement = self.env['construction.contract.settlement']
        for progress in self:
            if progress.state != 'validated' or not progress.partner_id:
                progress.construction_purchase_line_id = False
                continue
            # Ya valorizado: la línea con la que se pagó.
            # sudo: solo para leer la línea de la orden del avance.
            paid_line = progress.sudo().settlement_id.line_ids.filtered(
                lambda l: progress in l.progress_ids)[:1].purchase_line_id \
                if 'progress_ids' in Settlement.line_ids._fields else False
            line = paid_line or Settlement._get_service_line(progress.sudo())
            if line and line.order_id.state == 'cancel':
                line = False
            progress.construction_purchase_line_id = line

    @api.depends('state', 'partner_id', 'plan_line_id', 'settlement_id.state',
                 'settlement_id.invoice_id.state',
                 'settlement_id.invoice_id.payment_state')
    def _compute_valuation_state(self):
        for progress in self:
            settlement = progress.settlement_id
            if progress.state != 'validated':
                state = False
            elif progress.base == 'scope' and not progress.plan_line_id:
                # Paquete 1.36, M136-06: espera la contrata y la tarifa del plan.
                state = 'to_value'
            elif not progress.partner_id:
                state = 'own'
            elif not settlement or settlement.state == 'cancel':
                state = 'to_value'
            elif settlement.state not in SETTLED_STATES:
                state = 'in_valuation'
            else:
                invoice = settlement.invoice_id
                if settlement.state == 'paid' or (
                        invoice.state == 'posted'
                        and invoice.payment_state in ('paid', 'in_payment')):
                    state = 'paid'
                elif invoice.state == 'posted':
                    state = 'invoiced'
                else:
                    state = 'valued'
            progress.valuation_state = state

    def action_open_valuation_wizard(self):
        """CR-146: «Valorizar» con los avances marcados en la lista."""
        return {
            'type': 'ir.actions.act_window', 'name': self.env._('Valorizar avances'),
            'res_model': 'construction.progress.valuation.wizard', 'view_mode': 'form',
            'target': 'new',
            'context': {'construction_progress_ids': self.ids, 'dialog_size': 'extra-large'},
        }

    def _construction_check_resettable(self):
        super()._construction_check_resettable()
        busy = self.filtered(lambda p: p.settlement_id.state in ('submitted', 'validated'))
        if busy:
            raise UserError(self.env._(
                'Estos avances están en una liquidación presentada o validada; devuélvala '
                'antes: %s.', ', '.join(busy.mapped('name'))))

    def _construction_reset_values(self):
        return dict(super()._construction_reset_values(), settlement_id=False)

    def action_reset(self):
        """Si estaba en una liquidación en borrador, sale de ella."""
        settlements = self.settlement_id
        res = super().action_reset()
        settlements._refresh_lines()
        return res

    def write(self, vals):
        res = super().write(vals)
        if 'settlement_id' in vals:
            self.plan_line_id._refresh_control()
        return res
