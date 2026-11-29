# -*- coding: utf-8 -*-
"""Devengo de contratas (paquete 9, CR-78).

Por orden de servicio de contrata y partida, a la fecha de corte:

* valorizado aprobado: lo de las valorizaciones de contrata aprobadas con
  corte hasta la fecha de corte;
* avance posterior: la cantidad validada que todavía no está en una
  valorización aprobada, hasta la fecha de corte, por el precio de la línea
  (calculado por el sistema);
* devengable = valorizado aprobado + avance posterior;
* facturado: lo contabilizado de la línea con fecha de factura hasta el
  corte, sin los anticipos;
* por devengar = devengable − facturado.

«Devengar el periodo» arma un solo asiento con fecha de corte y reversión el
primer día del mes siguiente: lo positivo va a la cuenta de gasto de la orden
contra facturas por recibir; lo negativo (facturado de más) a gastos pagados
por anticipado. Los servicios que no son de contrata usan el devengo nativo
de la orden de compra. Las valorizaciones, su liquidación y su factura no
cambian."""
from collections import defaultdict

from odoo import api, fields, models
from odoo.exceptions import UserError

VALUED_STATES = ('approved', 'paid')


class ConstructionAccrualContract(models.Model):
    _name = 'construction.accrual.contract'
    _description = 'Devengo de contratas del periodo'
    _inherit = ['mail.thread']
    _order = 'period_id desc'
    _check_company_auto = True

    name = fields.Char(related='period_id.name', string='Periodo')
    period_id = fields.Many2one('construction.accrual.period', string='Periodo de cierre',
                                required=True, ondelete='cascade', readonly=True,
                                check_company=True)
    company_id = fields.Many2one(related='period_id.company_id', store=True)
    currency_id = fields.Many2one(related='company_id.currency_id')
    cutoff_date = fields.Date(related='period_id.cutoff_date')
    state = fields.Selection([('draft', 'Borrador'), ('posted', 'Devengado')], default='draft',
                             required=True, readonly=True, tracking=True)
    line_ids = fields.One2many('construction.accrual.contract.line', 'accrual_id',
                               string='Órdenes de servicio', readonly=True)
    amount_valued = fields.Monetary(string='Valorizado aprobado', compute='_compute_amounts',
                                    store=True)
    amount_after = fields.Monetary(string='Avance posterior', compute='_compute_amounts',
                                   store=True)
    amount_to_accrue = fields.Monetary(string='Por devengar', compute='_compute_amounts',
                                       store=True)
    warning = fields.Text(string='Avisos', readonly=True)
    move_ids = fields.Many2many('account.move', string='Asientos', readonly=True, copy=False)

    _period_unique = models.Constraint('unique(period_id)',
                                       'El periodo ya tiene su devengo de contratas.')

    @api.depends('line_ids.amount_valued', 'line_ids.amount_after', 'line_ids.amount_to_accrue')
    def _compute_amounts(self):
        for record in self:
            record.amount_valued = sum(record.line_ids.mapped('amount_valued'))
            record.amount_after = sum(record.line_ids.mapped('amount_after'))
            record.amount_to_accrue = sum(record.line_ids.mapped('amount_to_accrue'))

    # ------------------------------------------------------------------
    # Cálculo
    # ------------------------------------------------------------------
    def _accrual_orders(self):
        """Órdenes de servicio de contrata confirmadas de las obras del
        periodo."""
        self.ensure_one()
        sites = self.period_id._accrual_sites()
        # sudo: las órdenes son de Compras; el cierre solo las lee.
        return self.env['purchase.order'].sudo().search([
            ('construction_is_service_order', '=', True),
            ('construction_project_id', 'in', sites.ids),
            ('state', 'in', ('purchase', 'done'))])

    def action_compute(self):
        self.ensure_one()
        self.period_id._accrual_check()
        self.period_id._accrual_check_editable()
        if self.state != 'draft':
            raise UserError(self.env._('Anule el devengo antes de recalcular.'))
        self._accrual_compute()
        return True

    def _accrual_compute(self):
        self.ensure_one()
        cutoff = self.cutoff_date
        orders = self._accrual_orders()
        self.sudo().line_ids.unlink()
        rows, warnings = [], []
        Settlement_sudo = self.env['construction.contract.settlement'].sudo()
        for order in orders:
            settlements = Settlement_sudo.search([
                ('purchase_order_id', '=', order.id), ('state', 'in', VALUED_STATES),
                ('period_end', '<=', cutoff)])
            last_cutoff = max(settlements.mapped('period_end'), default=False)
            valued = defaultdict(float)
            for line in settlements.line_ids:
                if line.purchase_line_id:
                    valued[line.purchase_line_id] += line.amount
            after = self._accrual_after_amounts(order, cutoff)
            invoiced = self._accrual_invoiced(order, cutoff)
            for po_line in order.order_line.filtered(lambda l: not l.display_type):
                if po_line.product_id.purchase_method == 'purchase':
                    warnings.append(self.env._(
                        '%(order)s · %(product)s: el producto tiene control «cantidades pedidas»; '
                        'el devengo nativo de esa orden tomaría la orden completa.',
                        order=order.name, product=po_line.product_id.display_name))
                amounts = (valued.get(po_line, 0.0), after.get(po_line, 0.0),
                           invoiced.get(po_line, 0.0))
                if not any(amounts):
                    continue
                rows.append({
                    'accrual_id': self.id, 'purchase_line_id': po_line.id,
                    'order_id': order.id, 'partner_id': order.partner_id.id,
                    'project_id': order.construction_project_id.id,
                    'task_id': po_line.construction_task_id.id,
                    'amount_valued': amounts[0], 'amount_after': amounts[1],
                    'amount_invoiced': amounts[2], 'last_valuation_cutoff': last_cutoff,
                })
        self.env['construction.accrual.contract.line'].sudo().create(rows)
        self.sudo().warning = '\n'.join(sorted(set(warnings))) or False

    def _accrual_after_amounts(self, order, cutoff):
        """{línea de la orden: avance validado sin valorización aprobada,
        hasta el corte, por el precio de la línea}."""
        Settlement = self.env['construction.contract.settlement']
        # sudo: los avances de la contrata los valida el coordinador.
        progresses = self.env['construction.task.progress'].sudo().search([
            ('project_id', '=', order.construction_project_id.id),
            ('partner_id', 'child_of', order.partner_id.commercial_partner_id.id),
            ('state', '=', 'validated'), ('is_rework', '=', False), ('date', '<=', cutoff),
            '|', ('settlement_id', '=', False),
            ('settlement_id.state', 'not in', VALUED_STATES)])
        result = defaultdict(float)
        for progress in progresses:
            po_line = Settlement._get_service_line(progress)
            if not po_line or po_line.order_id != order:
                continue
            qty = progress.qty_weighted
            activity_uom = progress.activity_id.uom_id
            if activity_uom and po_line.product_uom_id and activity_uom != po_line.product_uom_id:
                qty = activity_uom._compute_quantity(qty, po_line.product_uom_id)
            result[po_line] += qty * po_line.price_unit
        return result

    def _accrual_invoiced(self, order, cutoff):
        """{línea de la orden: lo contabilizado con fecha de factura hasta el
        corte}, sin anticipos ni su regularización."""
        advance_product = self.company_id.construction_advance_product_id \
            if 'construction_advance_product_id' in self.company_id._fields else False
        # sudo: las facturas de proveedor son de Contabilidad.
        lines = self.env['account.move.line'].sudo().search([
            ('purchase_line_id', 'in', order.order_line.ids),
            ('parent_state', '=', 'posted'),
            ('move_id.move_type', 'in', ('in_invoice', 'in_refund')),
            ('move_id.invoice_date', '<=', cutoff)])
        result = defaultdict(float)
        for line in lines:
            if line.is_downpayment or (advance_product and line.product_id == advance_product):
                continue
            if 'construction_advance_order_id' in line.move_id._fields \
                    and line.move_id.construction_advance_order_id:
                continue
            result[line.purchase_line_id] += line.balance
        return result

    # ------------------------------------------------------------------
    # Asiento
    # ------------------------------------------------------------------
    def action_post(self):
        """«Devengar el periodo»."""
        self.ensure_one()
        self.period_id._accrual_check()
        self.period_id._accrual_check_editable()
        if self.state != 'draft':
            raise UserError(self.env._('El devengo de contratas ya está contabilizado.'))
        company = self.company_id
        to_receive = company.construction_accrual_bills_account_id
        prepaid = company.construction_accrual_prepaid_account_id
        if not (to_receive and prepaid):
            raise UserError(self.env._(
                'Configure las cuentas de facturas por recibir y de gastos pagados por anticipado '
                'en Ajustes › Planificación de obra › Cierre del devengado.'))
        currency = company.currency_id
        lines, receive_total, prepaid_total = [], 0.0, 0.0
        for row in self.line_ids:
            amount = currency.round(row.amount_to_accrue)
            if not amount:
                continue
            expense = row._accrual_expense_account()
            distribution = row.purchase_line_id.analytic_distribution or False
            label = '%s · %s' % (row.order_id.name, row.purchase_line_id.name or '')
            if amount > 0:
                lines.append({'name': label, 'account_id': expense.id, 'debit': amount,
                              'analytic_distribution': distribution})
                receive_total += amount
            else:
                lines.append({'name': self.env._('Facturado de más: %s', label),
                              'account_id': expense.id, 'credit': -amount,
                              'analytic_distribution': distribution})
                prepaid_total += -amount
        if receive_total:
            lines.append({'name': self.env._('Facturas por recibir de contratas'),
                          'account_id': to_receive.id, 'credit': currency.round(receive_total)})
        if prepaid_total:
            lines.append({'name': self.env._('Contratas facturadas de más'),
                          'account_id': prepaid.id, 'debit': currency.round(prepaid_total)})
        period = self.period_id
        move = period._accrual_create_move(
            'contracts', lines, self.env._('Devengo de contratas · %s', period.name), reverse=True)
        self.sudo().write({'state': 'posted', 'move_ids': [(6, 0, move.ids)]})
        return True

    def action_cancel_accrual(self):
        """«Anular el devengo» mientras el periodo esté abierto."""
        self.ensure_one()
        self.period_id._accrual_check()
        self.period_id._accrual_check_editable()
        self.period_id._accrual_cancel_moves(self.move_ids)
        self.sudo().write({'state': 'draft', 'move_ids': [(5, 0, 0)]})
        return True

    def action_native_accrual(self):
        """«Devengo nativo de servicios»: el asistente de Odoo para las
        órdenes de servicio que no son de contrata, recibidas y sin factura."""
        self.ensure_one()
        self.period_id._accrual_check()
        sites = self.period_id._accrual_sites()
        accounts = sites.account_id
        # sudo: lectura de las órdenes para armar el asistente nativo.
        orders = self.env['purchase.order'].sudo().search([
            ('construction_is_service_order', '=', False), ('state', 'in', ('purchase', 'done')),
            ('company_id', '=', self.company_id.id),
            ('order_line.analytic_distribution', 'in', accounts.ids)]) if accounts else \
            self.env['purchase.order']
        if not orders:
            raise UserError(self.env._('No hay órdenes de servicio de las obras recibidas y sin '
                                       'factura.'))
        return {
            'type': 'ir.actions.act_window', 'name': self.env._('Devengo nativo de servicios'),
            'res_model': 'account.accrued.orders.wizard', 'view_mode': 'form',
            'views': [(False, 'form')], 'target': 'new',
            'context': {'active_model': 'purchase.order', 'active_ids': orders.ids,
                        'accrual_entry_date': self.cutoff_date},
        }


class ConstructionAccrualContractLine(models.Model):
    _name = 'construction.accrual.contract.line'
    _description = 'Devengo de contratas por orden y partida'
    _order = 'accrual_id, order_id, id'

    accrual_id = fields.Many2one('construction.accrual.contract', required=True,
                                 ondelete='cascade', index=True)
    company_id = fields.Many2one(related='accrual_id.company_id', store=True)
    currency_id = fields.Many2one(related='accrual_id.currency_id')
    order_id = fields.Many2one('purchase.order', string='Orden de servicio', readonly=True)
    purchase_line_id = fields.Many2one('purchase.order.line', string='Línea', readonly=True)
    partner_id = fields.Many2one('res.partner', string='Contrata', readonly=True)
    project_id = fields.Many2one('project.project', string='Obra', readonly=True)
    task_id = fields.Many2one('project.task', string='Partida', readonly=True)
    last_valuation_cutoff = fields.Date(string='Corte de la última valorización', readonly=True)
    amount_valued = fields.Monetary(string='Valorizado aprobado', readonly=True)
    amount_after = fields.Monetary(string='Avance posterior', readonly=True,
                                   help='Calculado por el sistema.')
    amount_accruable = fields.Monetary(string='Devengable', compute='_compute_amounts',
                                       store=True)
    amount_invoiced = fields.Monetary(string='Facturado', readonly=True)
    amount_to_accrue = fields.Monetary(string='Por devengar', compute='_compute_amounts',
                                       store=True)
    over_invoiced = fields.Boolean(string='Facturado de más', compute='_compute_amounts',
                                   store=True)

    @api.depends('amount_valued', 'amount_after', 'amount_invoiced')
    def _compute_amounts(self):
        for line in self:
            line.amount_accruable = line.amount_valued + line.amount_after
            line.amount_to_accrue = line.amount_accruable - line.amount_invoiced
            line.over_invoiced = line.amount_to_accrue < -0.005

    def _accrual_expense_account(self):
        """Cuenta de gasto de la línea de la orden (la de su producto)."""
        self.ensure_one()
        product = self.purchase_line_id.product_id
        accounts = product.product_tmpl_id.with_company(self.company_id).get_product_accounts(
            fiscal_pos=self.order_id.fiscal_position_id)
        account = accounts.get('expense')
        if not account:
            raise UserError(self.env._('El producto %s no tiene cuenta de gasto.',
                                       product.display_name))
        return account
