# -*- coding: utf-8 -*-
"""Paquete 16 de CREVAL, CR-133: cuenta del contrato por línea de la venta.

Una fila por línea de la venta (partidas y pie) con lo acumulado a la fecha:
presupuestado, valorización por alcance, valorización cerrada, facturado y
saldos. Las filas se rehacen con «Actualizar»; su fecha queda en el
contrato."""
from odoo import api, fields, models

from .construction_valuation import DONE_STATES

ACCOUNT_BLOCKS = [
    ('partida', 'Partidas'),
    ('footer', 'Pie del presupuesto'),
]
AMOUNT_FIELDS = ('amount_budget', 'amount_scope', 'amount_closed', 'amount_pending',
                 'amount_ahead', 'amount_invoiced', 'amount_to_invoice', 'amount_balance')


class ConstructionContractAccountLine(models.Model):
    _name = 'construction.contract.account.line'
    _description = 'Cuenta del contrato por línea de la venta'
    # Paquete 19 de CREVAL, CR-157: partidas primero, después el pie; cada
    # bloque con su título y su subtotal, y al final el total.
    _order = 'contract_id, block_order, row_order, sequence, id'
    _check_company_auto = True

    contract_id = fields.Many2one(
        'construction.contract', string='Contrato', required=True, index=True,
        ondelete='cascade', check_company=True)
    company_id = fields.Many2one(
        related='contract_id.company_id', string='Compañía', store=True, index=True)
    project_id = fields.Many2one(related='contract_id.project_id', string='Obra', store=True)
    currency_id = fields.Many2one('res.currency', string='Moneda', required=True)
    sale_line_id = fields.Many2one(
        'sale.order.line', string='Línea de la venta (registro)', check_company=True)
    sequence = fields.Integer(string='Secuencia')
    block = fields.Selection(ACCOUNT_BLOCKS, string='Bloque')
    block_order = fields.Integer(string='Orden del bloque')
    row_type = fields.Selection(
        [('title', 'Título'), ('line', 'Línea'), ('subtotal', 'Subtotal'), ('total', 'Total')],
        string='Tipo de fila', default='line', required=True)
    row_order = fields.Integer(string='Orden de la fila')
    name = fields.Char(string='Línea de la venta', required=True)
    amount_budget = fields.Monetary(string='Presupuestado', aggregator='sum')
    pct_scope = fields.Float(string='% por alcance', digits=(16, 2), aggregator=False)
    amount_scope = fields.Monetary(string='Valorización por alcance', aggregator='sum')
    amount_closed = fields.Monetary(string='Valorización cerrada', aggregator='sum')
    amount_pending = fields.Monetary(
        string='Por valorizar', aggregator='sum',
        help='Valorización por alcance menos valorización cerrada, si es positiva.')
    amount_ahead = fields.Monetary(
        string='Valorizado por adelantado', aggregator='sum',
        help='Valorización cerrada por encima de la valorización por alcance.')
    is_ahead = fields.Boolean(string='Con valorizado por adelantado')
    amount_invoiced = fields.Monetary(string='Facturado', aggregator='sum')
    amount_to_invoice = fields.Monetary(string='Por facturar', aggregator='sum')
    amount_balance = fields.Monetary(string='Saldo del presupuesto', aggregator='sum')


class ConstructionContract(models.Model):
    _inherit = 'construction.contract'

    account_line_ids = fields.One2many(
        'construction.contract.account.line', 'contract_id', string='Cuenta del contrato',
        readonly=True)
    account_date = fields.Datetime(string='Acumulado al', readonly=True, copy=False)
    account_total_budget = fields.Monetary(
        string='Presupuestado', compute='_compute_account_totals')
    account_total_scope = fields.Monetary(
        string='Valorización por alcance', compute='_compute_account_totals')
    account_total_closed = fields.Monetary(
        string='Valorización cerrada', compute='_compute_account_totals')
    account_total_invoiced = fields.Monetary(
        string='Facturado', compute='_compute_account_totals')

    @api.depends('account_line_ids.amount_budget', 'account_line_ids.amount_closed')
    def _compute_account_totals(self):
        for contract in self:
            lines = contract.account_line_ids.filtered(lambda l: l.row_type == 'line')
            contract.account_total_budget = sum(lines.mapped('amount_budget'))
            contract.account_total_scope = sum(lines.mapped('amount_scope'))
            contract.account_total_closed = sum(lines.mapped('amount_closed'))
            contract.account_total_invoiced = sum(lines.mapped('amount_invoiced'))

    def _construction_account_values(self):
        """Filas de la cuenta, acumuladas a hoy."""
        self.ensure_one()
        order = self.sale_order_id
        if not order:
            return []
        currency = order.currency_id or self.currency_id
        # sudo: la cuenta reúne valorizaciones y facturas de la obra; quien la
        # consulta (proyectos, jefatura, contabilidad) no siempre ve las dos.
        ValLine = self.env['construction.valuation.line'].sudo()
        val_lines = ValLine.search([
            ('valuation_id.project_id', '=', self.project_id.id),
            ('valuation_id.state', '!=', 'cancel'),
            ('sale_line_id.order_id', '=', order.id)])
        rows = self.env['construction.valuation.invoiced'].sudo().search([
            ('sale_line_id.order_id', '=', order.id), ('invoice_id.state', '=', 'posted')])
        values = []
        for sale_line in order.order_line.filtered(
                lambda l: not l.display_type and not l.is_downpayment):
            mine = val_lines.filtered(lambda l, s=sale_line: l.sale_line_id == s)
            closed = sum(mine.filtered(
                lambda l: l.valuation_id.state in DONE_STATES).mapped('amount_confirmed'))
            last = mine.sorted(lambda l: (l.valuation_id.cutoff_date, l.valuation_id.id))[-1:]
            budget = sale_line.price_subtotal
            scope = last.amount_scope_cumulative if last else 0.0
            pct = last.pct_rule if last else 0.0
            invoiced = sum(row.amount * row._net_factor()
                           for row in rows.filtered(lambda r, s=sale_line: r.sale_line_id == s))
            pending = currency.round(scope - closed)
            block = 'partida' if sale_line.construction_line_role in (False, 'partida') \
                else 'footer'
            values.append({
                'contract_id': self.id,
                'currency_id': currency.id,
                'sale_line_id': sale_line.id,
                'sequence': sale_line.sequence,
                'block': block,
                'block_order': 1 if block == 'partida' else 2,
                'row_type': 'line',
                'row_order': 2,
                'name': sale_line._construction_line_label(),
                'amount_budget': budget,
                'pct_scope': pct,
                'amount_scope': currency.round(scope),
                'amount_closed': currency.round(closed),
                'amount_pending': max(pending, 0.0),
                'amount_ahead': max(-pending, 0.0),
                'is_ahead': currency.compare_amounts(pending, 0.0) < 0,
                'amount_invoiced': currency.round(invoiced),
                'amount_to_invoice': currency.round(closed - invoiced),
                'amount_balance': currency.round(budget - closed),
            })
        return self._construction_account_blocks(values, currency)

    def _construction_account_blocks(self, values, currency):
        """CR-157: título y subtotal por bloque y total general."""
        rows = []
        base = {'contract_id': self.id, 'currency_id': currency.id}
        for block, label in ACCOUNT_BLOCKS:
            lines = [vals for vals in values if vals['block'] == block]
            if not lines:
                continue
            order = 1 if block == 'partida' else 2
            rows.append(dict(base, block=block, block_order=order, row_type='title', row_order=1,
                             name=label))
            rows += lines
            rows.append(dict(base, block=block, block_order=order, row_type='subtotal',
                             row_order=3, name=self.env._('Subtotal %s', label.lower()),
                             **{f: currency.round(sum(v[f] for v in lines))
                                for f in AMOUNT_FIELDS}))
        if values:
            rows.append(dict(base, block_order=3, row_type='total', row_order=1,
                             name=self.env._('Total general'),
                             **{f: currency.round(sum(v[f] for v in values))
                                for f in AMOUNT_FIELDS}))
        return rows

    def action_refresh_account(self):
        for contract in self:
            # sudo: las filas las rehace el sistema con lo que ya se lee en la
            # cuenta; quien consulta el contrato puede no escribir en él.
            contract_sudo = contract.sudo()
            contract_sudo.account_line_ids.unlink()
            self.env['construction.contract.account.line'].sudo().create(
                contract._construction_account_values())
            contract_sudo.account_date = fields.Datetime.now()
        return True

    def action_export_account(self):
        """La cuenta como lista, para exportar a hoja de cálculo."""
        self.ensure_one()
        self.action_refresh_account()
        return {
            'type': 'ir.actions.act_window',
            'name': self.env._('Cuenta del contrato · %s', self.display_name),
            'res_model': 'construction.contract.account.line',
            'view_mode': 'list',
            'views': [(self.env.ref(
                'al_construction_planner_sale.construction_contract_account_line_view_list').id,
                'list')],
            'domain': [('contract_id', '=', self.id)],
            'context': {},
        }

    def action_print_account(self):
        self.ensure_one()
        self.action_refresh_account()
        return self.env.ref(
            'al_construction_planner_sale.action_report_construction_contract_account'
        ).report_action(self)
