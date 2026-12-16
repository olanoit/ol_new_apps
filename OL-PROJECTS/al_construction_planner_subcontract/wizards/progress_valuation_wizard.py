# -*- coding: utf-8 -*-
"""Paquete 18 de CREVAL, CR-146: valorizar los avances elegidos en su lista.

Una valorización periódica por orden de contrata con los avances marcados o,
si la orden ya tiene una en borrador, se suman a esa. La valorización por
selección no corre el periodo de «Preparar valorizaciones»."""
from collections import defaultdict

from odoo import Command, api, fields, models
from odoo.exceptions import UserError

OPEN_STATES = ('draft', 'submitted', 'validated')


class ConstructionProgressValuationWizard(models.TransientModel):
    _name = 'construction.progress.valuation.wizard'
    _description = 'Valorizar avances'

    progress_ids = fields.Many2many('construction.task.progress', 'construction_progress_val_wiz_rel',
                                    'wizard_id', 'progress_id', string='Avances marcados')
    line_ids = fields.One2many('construction.progress.valuation.wizard.line', 'wizard_id',
                               string='Valorizaciones')
    skip_ids = fields.One2many('construction.progress.valuation.wizard.skip', 'wizard_id',
                               string='Avances que quedan fuera')
    has_lines = fields.Boolean(compute='_compute_has_lines')

    @api.depends('line_ids')
    def _compute_has_lines(self):
        for wizard in self:
            wizard.has_lines = bool(wizard.line_ids)

    @api.model
    def _construction_split(self, progresses):
        """Avances que entran, agrupados por orden, y los que quedan fuera con
        su motivo."""
        groups = defaultdict(lambda: progresses.browse())
        skipped = []
        project = progresses.filtered(
            lambda p: p.state == 'validated' and p.construction_purchase_order_id)[:1].project_id
        for progress in progresses.sorted(lambda p: (p.date or fields.Date.today(), p.id)):
            # sudo: la orden de compra y su valorización abierta se leen aunque
            # quien valoriza no tenga acceso a compras; solo para decidir.
            order = progress.sudo().construction_purchase_order_id
            settlement = progress.sudo().settlement_id
            if progress.state != 'validated':
                reason = self.env._('sin validar')
            elif settlement and settlement.state != 'cancel':
                reason = self.env._('ya está en %s', settlement.name)
            elif not order:
                reason = self.env._('sin orden de contrata')
            elif progress.project_id != project:
                reason = self.env._('de otra obra')
            elif not order.construction_uses_terms:
                reason = self.env._('la orden %s no tiene condiciones de contrata', order.name)
            elif order.construction_closed or order.state != 'purchase':
                reason = self.env._('la orden %s no está vigente', order.name)
            else:
                blocking = order.construction_settlement_ids.filtered(
                    lambda s: s.state in ('submitted', 'validated'))[:1]
                if blocking:
                    reason = self.env._('la orden %(order)s tiene %(settlement)s por aprobar',
                                        order=order.name, settlement=blocking.name)
                else:
                    groups[order] |= progress
                    continue
            skipped.append((progress, reason))
        return groups, skipped

    @api.model
    def default_get(self, fields_list):
        res = super().default_get(fields_list)
        ids = self.env.context.get('construction_progress_ids') or []
        progresses = self.env['construction.task.progress'].browse(ids).exists()
        if not progresses:
            return res
        groups, skipped = self._construction_split(progresses)
        lines = []
        for order, items in groups.items():
            draft = order.construction_settlement_ids.filtered(lambda s: s.state == 'draft')[:1]
            dates = [d for d in items.mapped('date') if d]
            lines.append(Command.create({
                'purchase_order_id': order.id,
                'partner_id': order.partner_id.id,
                'progress_ids': [Command.set(items.ids)],
                'date_from': min(dates) if dates else False,
                'date_to': max(dates) if dates else False,
                'currency_id': order.currency_id.id,
                'amount_estimated': sum(
                    p.qty * p.construction_purchase_line_id.price_unit for p in items.sudo()),
                'settlement_id': draft.id,
                'result': self.env._('Se suma a %s en borrador', draft.name) if draft
                else self.env._('Nueva valorización'),
            }))
        res.update({
            'progress_ids': [Command.set(progresses.ids)],
            'line_ids': lines,
            'skip_ids': [Command.create({'progress_id': p.id, 'reason': r}) for p, r in skipped],
        })
        return res

    def action_confirm(self):
        """Crea o completa la valorización de cada orden y abre su lista."""
        self.ensure_one()
        groups, _skipped = self._construction_split(self.progress_ids)
        if not groups:
            raise UserError(self.env._('Ninguno de los avances marcados se puede valorizar.'))
        Settlement = self.env['construction.contract.settlement']
        done = Settlement.browse()
        for order, items in groups.items():
            draft = order.construction_settlement_ids.filtered(lambda s: s.state == 'draft')[:1]
            dates = [d for d in items.mapped('date') if d]
            if draft:
                settlement = Settlement.browse(draft.id)
            else:
                settlement = Settlement.create({
                    'purchase_order_id': order.id,
                    'settlement_type': 'periodic',
                    'construction_origin': 'selection',
                    'period_start': min(dates),
                    'date_cutoff': max(dates),
                })
            # sudo: el avance guarda su valorización con sudo, como al armarla
            # (_refresh_terms_lines); quien valoriza no escribe avances validados.
            items.sudo().write({'settlement_id': settlement.id})
            if settlement.construction_origin == 'selection' and dates \
                    and settlement.date_cutoff and max(dates) > settlement.date_cutoff:
                settlement.sudo().date_cutoff = max(dates)
            settlement._refresh_lines()
            done |= settlement
        return {
            'type': 'ir.actions.act_window', 'name': self.env._('Valorizaciones'),
            'res_model': 'construction.contract.settlement', 'view_mode': 'list,form',
            'domain': [('id', 'in', done.ids)],
        }


class ConstructionProgressValuationWizardLine(models.TransientModel):
    _name = 'construction.progress.valuation.wizard.line'
    _description = 'Valorizar avances: orden de contrata'

    wizard_id = fields.Many2one('construction.progress.valuation.wizard', required=True,
                                ondelete='cascade')
    purchase_order_id = fields.Many2one('purchase.order', string='Orden de contrata',
                                        readonly=True)
    partner_id = fields.Many2one('res.partner', string='Contratista', readonly=True)
    progress_ids = fields.Many2many('construction.task.progress',
                                    'construction_progress_val_wiz_line_rel', 'line_id',
                                    'progress_id', string='Avances', readonly=True)
    progress_count = fields.Integer(string='Nº de avances', compute='_compute_progress_count')
    date_from = fields.Date(string='Desde', readonly=True)
    date_to = fields.Date(string='Hasta', readonly=True)
    currency_id = fields.Many2one('res.currency', readonly=True)
    amount_estimated = fields.Monetary(
        string='Valor estimado', readonly=True,
        help='Cantidad por la tarifa de la línea de la orden, sin las condiciones de la orden '
             '(ajustes, deductivos, adelanto, fondo e IGV).')
    settlement_id = fields.Many2one('construction.contract.settlement', readonly=True)
    result = fields.Char(string='Resultado', readonly=True)

    @api.depends('progress_ids')
    def _compute_progress_count(self):
        for line in self:
            line.progress_count = len(line.progress_ids)


class ConstructionProgressValuationWizardSkip(models.TransientModel):
    _name = 'construction.progress.valuation.wizard.skip'
    _description = 'Valorizar avances: avance que queda fuera'

    wizard_id = fields.Many2one('construction.progress.valuation.wizard', required=True,
                                ondelete='cascade')
    progress_id = fields.Many2one('construction.task.progress', string='Avance', readonly=True)
    task_id = fields.Many2one(related='progress_id.task_id', string='Partida')
    reason = fields.Char(string='Motivo', readonly=True)
