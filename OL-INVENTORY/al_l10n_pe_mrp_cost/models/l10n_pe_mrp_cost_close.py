# -*- coding: utf-8 -*-
from collections import defaultdict
from datetime import datetime, time

import pytz
from dateutil.relativedelta import relativedelta

from odoo import Command, _, api, fields, models
from odoo.exceptions import UserError
from odoo.fields import Domain

PE_TZ = pytz.timezone('America/Lima')


def _utc(day, end=False):
    moment = datetime.combine(day, time.max if end else time.min)
    return PE_TZ.localize(moment).astimezone(pytz.utc).replace(tzinfo=None)


class L10nPeMrpCostClose(models.Model):
    """Cierre de costos de fabricación del mes.

    Calcula, para las órdenes terminadas en el mes:

    * el ajuste de mano de obra: horas de cada registro de tiempo × (costo
      hora real del mes del empleado − costo hora con que se cargó);
    * el reparto de cada bolsa de CIF según su base.

    Al validar, todo se carga con un costo en destino sobre las órdenes
    (``mrp_landed_costs``): sube el valor del producto terminado (y el costo
    de lo ya vendido) contra la contrapartida de cada concepto. La parte que
    seguía en el almacén al último día del mes va a la cuenta de existencias
    (asiento del costo en destino); la de lo que ya salió, en un asiento
    propio contra el costo de ventas (``sold_move_id``).
    """
    _name = 'l10n_pe.mrp.cost.close'
    _description = 'Cierre de costos de fabricación'
    _inherit = ['mail.thread']
    _order = 'date_from desc'
    _check_company_auto = True

    company_id = fields.Many2one(
        'res.company', string='Compañía', required=True, readonly=True,
        default=lambda self: self.env.company)
    date_from = fields.Date(
        string='Desde', required=True,
        default=lambda self: fields.Date.context_today(self).replace(day=1) - relativedelta(months=1))
    date_to = fields.Date(
        string='Hasta', required=True,
        default=lambda self: fields.Date.context_today(self).replace(day=1) - relativedelta(days=1))
    state = fields.Selection(
        [('draft', 'Borrador'), ('done', 'Validado')],
        string='Estado', default='draft', required=True, readonly=True, tracking=True)
    line_ids = fields.One2many('l10n_pe.mrp.cost.close.line', 'close_id', string='Cargos')
    landed_cost_id = fields.Many2one('stock.landed.cost', string='Costo en destino', readonly=True, copy=False)
    currency_id = fields.Many2one(related='company_id.currency_id')
    amount_total = fields.Monetary(string='Total', compute='_compute_amount_total')
    warning = fields.Text(string='Avisos', readonly=True)
    sold_move_id = fields.Many2one(
        'account.move', string='Asiento de lo ya vendido', readonly=True, copy=False,
        help='Parte del cierre de lo que ya salió del almacén, contra el costo de ventas.')

    stock_at_month_end = fields.Boolean(
        string='Existencias al cierre del mes', readonly=True, copy=False,
        help='La parte del cierre que va a existencias es la que seguía en el almacén '
             'al último día del mes. Vacío en los cierres validados antes de esta regla '
             '(Odoo la medía el día de la validación): «Corregir parte en existencias».')
    stock_fix_move_id = fields.Many2one(
        'account.move', string='Corrección de la parte en existencias', readonly=True, copy=False,
        help='Lleva a existencias, contra la cuenta de lo ya vendido, la diferencia entre lo '
             'que seguía en el almacén al cierre del mes y lo que se había contabilizado.')

    _company_period_uniq = models.Constraint(
        'UNIQUE(company_id, date_from)', 'Ya hay un cierre de costos para ese periodo.')

    @api.depends('date_from', 'date_to')
    def _compute_display_name(self):
        for close in self:
            close.display_name = _('Cierre de costos %(from)s – %(to)s',
                                   **{'from': close.date_from, 'to': close.date_to})

    @api.depends('line_ids.amount')
    def _compute_amount_total(self):
        for close in self:
            close.amount_total = sum(close.line_ids.mapped('amount'))

    # ------------------------------------------------------------------
    # Cálculo
    # ------------------------------------------------------------------
    def _l10n_pe_productions(self):
        self.ensure_one()
        return self.env['mrp.production'].search([
            ('company_id', '=', self.company_id.id),
            ('state', '=', 'done'),
            ('date_finished', '>=', _utc(self.date_from)),
            ('date_finished', '<=', _utc(self.date_to, end=True)),
        ])

    def action_compute(self):
        for close in self:
            if close.state != 'draft':
                raise UserError(_('Solo se recalcula un cierre en borrador.'))
            close.line_ids.unlink()
            productions = close._l10n_pe_productions()
            warnings = []
            vals_list = close._l10n_pe_labor_lines(productions, warnings)
            for pool in self.env['l10n_pe.mrp.cost.pool'].search([('company_id', '=', close.company_id.id)]):
                vals_list += close._l10n_pe_pool_lines(pool, productions, warnings)
            vals_list += close._l10n_pe_cascade_lines(vals_list, productions)
            self.env['l10n_pe.mrp.cost.close.line'].create(
                [{'close_id': close.id, **vals} for vals in vals_list])
            close.warning = '\n'.join(warnings) or False

    def _l10n_pe_labor_lines(self, productions, warnings):
        """Ajuste de la mano de obra al costo hora real de cada mes."""
        times = productions.workorder_ids.time_ids.filtered(lambda t: t.employee_id and t.date_end)
        if not times:
            return []
        first = min(times.mapped('date_start')).date().replace(day=1)
        Rate = self.env['l10n_pe.mrp.labor.rate']
        rates = Rate._l10n_pe_real_rates(self.company_id, first, self.date_to)
        # Operario sin costo hora propio (no está en la planilla del mes):
        # se usa el promedio de la mano de obra del mes.
        averages = Rate._l10n_pe_average_rates(self.company_id, first, self.date_to)
        adjustment = defaultdict(float)
        hours = defaultdict(float)
        missing = set()
        averaged = set()
        for log in times:
            month = pytz.utc.localize(log.date_start).astimezone(PE_TZ).date().replace(day=1)
            real = rates.get((log.employee_id, month))
            if real is None and month in averages:
                real = averages[month]
                averaged.add((log.employee_id.name, month.strftime('%m/%Y'), real))
            if real is None:
                missing.add((log.employee_id.name, month.strftime('%m/%Y')))
                continue
            log_hours = log.duration / 60.0
            adjustment[log.production_id] += log_hours * (real - log.employee_cost)
            hours[log.production_id] += log_hours
        if missing:
            warnings.append(_('Sin costo hora aplicado (no se ajustan): %s.',
                              ', '.join(f'{name} {month}' for name, month in sorted(missing))))
        if averaged:
            warnings.append(_('Con el costo hora promedio del mes (no están en la planilla): %s.',
                              ', '.join(f'{name} {month} ({rate:.2f})'
                                        for name, month, rate in sorted(averaged))))
        currency = self.company_id.currency_id
        result = [{
            'production_id': production.id,
            'element': 'labor',
            'basis': hours[production],
            'amount': currency.round(amount),
        } for production, amount in adjustment.items() if not currency.is_zero(amount)]
        return result + self._l10n_pe_labor_spread_lines(
            productions, hours, sum(adjustment.values()), warnings)

    def _l10n_pe_labor_spread_lines(self, productions, hours, adjusted, warnings):
        """Hoja de control 2.1: la mano de obra de producción que la planilla
        pagó y las órdenes no absorbieron se reparte entre las órdenes del mes
        por sus horas registradas.

        El saldo de las cuentas configuradas ya descuenta lo absorbido al
        terminar las órdenes (los centros de trabajo abonan su cuenta de
        gasto); el ajuste al costo hora real se abona a otra cuenta (71), así
        que también se descuenta."""
        prefixes = [p.strip() for p in (self.company_id.l10n_pe_mrp_labor_spread_prefixes or '').split(',')
                    if p.strip()]
        if not prefixes:
            return []
        currency = self.company_id.currency_id
        workcenters = productions.workorder_ids.workcenter_id
        outside = workcenters.filtered(lambda w: not (w.expense_account_id.code or '').startswith(
            tuple(prefixes)))
        if outside:
            warnings.append(_(
                'Centros de trabajo cuya cuenta de gasto no está entre las cuentas de la mano de '
                'obra a repartir (lo que absorben no se descuenta): %s.',
                ', '.join(outside.mapped('display_name'))))
        domain = Domain.AND([
            [('company_id', '=', self.company_id.id), ('parent_state', '=', 'posted'),
             ('date', '>=', self.date_from), ('date', '<=', self.date_to)],
            Domain.OR([[('account_id.code', '=like', f'{prefix}%')] for prefix in prefixes]),
        ])
        balance = self.env['account.move.line']._read_group(domain, [], ['balance:sum'])[0][0] or 0.0
        pending = currency.round(balance - adjusted)
        total_hours = sum(hours.values())
        if currency.compare_amounts(pending, 0.0) <= 0:
            return []
        if not total_hours:
            warnings.append(_(
                'Mano de obra por repartir %s sin horas registradas en las órdenes del mes: no '
                'se reparte.', currency.format(pending)))
            return []
        lines, allocated = [], 0.0
        ordered = [p for p in productions if hours.get(p)]
        for production in ordered:
            amount = currency.round(pending * hours[production] / total_hours)
            if production == ordered[-1]:
                amount = currency.round(pending - allocated)
            allocated += amount
            if not currency.is_zero(amount):
                lines.append({'production_id': production.id, 'element': 'labor',
                              'basis': hours[production], 'amount': amount, 'spread': True})
        warnings.append(_('Mano de obra no absorbida repartida por horas: %s.',
                          currency.format(pending)))
        return lines

    def _l10n_pe_pool_lines(self, pool, productions, warnings):
        """Reparto de una bolsa de CIF entre las órdenes del mes."""
        currency = self.company_id.currency_id
        amount = currency.round(pool._l10n_pe_amount(self.date_from, self.date_to))
        if currency.is_zero(amount):
            return []
        if pool.workcenter_ids:
            productions = productions.filtered(
                lambda p: p.workorder_ids.workcenter_id & pool.workcenter_ids)
        bases = {production: self._l10n_pe_basis(pool, production) for production in productions}
        total = sum(bases.values())
        if not total:
            warnings.append(_('La bolsa «%s» no tiene órdenes con base de reparto en el periodo: '
                              'no se reparte.', pool.name))
            return []
        lines = []
        allocated = 0.0
        for production, basis in bases.items():
            if not basis:
                continue
            share = currency.round(amount * basis / total)
            allocated += share
            lines.append({'production_id': production.id, 'element': 'overhead',
                          'pool_id': pool.id, 'basis': basis, 'amount': share})
        # El redondeo, a la orden con más base.
        biggest = max(lines, key=lambda vals: vals['basis'])
        biggest['amount'] = currency.round(biggest['amount'] + amount - allocated)
        return lines

    def _l10n_pe_cascade_lines(self, vals_list, productions):
        """Traslado del cargo de un intermedio a las órdenes que lo consumen.

        El costo en destino sube el valor de lo que produjo la orden. Si ese
        producto ya se consumió en otra orden del mes (una bobina en el saco),
        la parte consumida no llega al producto final: queda fuera del
        inventario. Por eso, en orden de fin de fabricación, el cargo de cada
        orden sigue a su producto con el promedio: cada consumo de otra orden
        del periodo se lleva la parte del cargo que corresponde a la cantidad
        que saca del saldo, y la orden que consume la recibe (y la traslada a
        su vez si su producto también se consumió). Lo vendido o consumido
        fuera del periodo se queda en la orden de origen.

        Devuelve pares de líneas: −importe en la orden de origen y +importe en
        la que consume, con la orden relacionada; el total no cambia.
        """
        currency = self.company_id.currency_id
        charges = defaultdict(lambda: defaultdict(float))
        for vals in vals_list:
            charges[vals['production_id']][vals['element'], vals.get('pool_id') or False] += vals['amount']
        in_period = set(productions.ids)
        date_end = _utc(self.date_to, end=True)
        moves_by_product = {}
        transfers = []
        for production in productions.sorted(lambda p: (p.date_finished, p.id)):
            charge = {key: amount for key, amount in charges[production.id].items()
                      if not currency.is_zero(amount)}
            if not charge:
                continue
            product = production.product_id
            finished = production.move_finished_ids.filtered(
                lambda m: m.state == 'done' and m.product_id == product and m.is_in)
            if not finished:
                continue
            last_finished = finished.sorted(lambda m: (m.date, m.id))[-1]
            if product not in moves_by_product:
                moves_by_product[product] = self.env['stock.move'].search([
                    ('product_id', '=', product.id), ('company_id', '=', self.company_id.id),
                    ('state', '=', 'done'), ('date', '<=', date_end),
                    '|', ('is_in', '=', True), ('is_out', '=', True),
                ], order='date, id')
            on_hand, started = 0.0, False
            remaining = dict(charge)
            for move in moves_by_product[product]:
                qty = move.product_uom._compute_quantity(move.quantity, product.uom_id)
                if not started:
                    on_hand += qty if move.is_in else -qty
                    started = move == last_finished
                    continue
                if move.is_in:
                    on_hand += qty
                    continue
                consumer = move.raw_material_production_id
                if on_hand > 0 and consumer.id in in_period and consumer != production:
                    share = min(qty / on_hand, 1.0)
                    for key, amount in remaining.items():
                        moved = currency.round(amount * share)
                        if currency.is_zero(moved):
                            continue
                        remaining[key] -= moved
                        charges[consumer.id][key] += moved
                        transfers.append((production, consumer, key, moved))
                elif on_hand > 0:
                    share = min(qty / on_hand, 1.0)
                    remaining = {key: amount - amount * share for key, amount in remaining.items()}
                on_hand -= qty
        lines = []
        for origin, consumer, (element, pool_id), amount in transfers:
            for production, related, sign in ((origin, consumer, -1), (consumer, origin, 1)):
                lines.append({'production_id': production.id, 'element': element,
                              'pool_id': pool_id, 'basis': 0.0, 'amount': sign * amount,
                              'related_production_id': related.id})
        return lines

    @api.model
    def _l10n_pe_basis(self, pool, production):
        if pool.split_basis == 'hours':
            workorders = production.workorder_ids
            if pool.workcenter_ids:
                workorders = workorders.filtered(lambda w: w.workcenter_id in pool.workcenter_ids)
            return sum(workorders.mapped('duration')) / 60.0
        finished = production.move_finished_ids.filtered(
            lambda m: m.state == 'done' and m.product_id == production.product_id)
        qty = sum(finished.mapped('product_qty'))
        if pool.split_basis == 'quantity':
            return qty
        if pool.split_basis == 'weight':
            return qty * production.product_id.weight
        if pool.split_basis == 'volume':
            return qty * production.product_id.volume
        return sum(production.move_raw_ids.filtered(lambda m: m.state == 'done').mapped('value')) \
            + sum(production.workorder_ids.mapped(lambda w: w._cal_cost()))

    # ------------------------------------------------------------------
    # Validación
    # ------------------------------------------------------------------
    def action_validate(self):
        for close in self:
            if close.state != 'draft':
                continue
            if not close.line_ids:
                raise UserError(_('Calcule el cierre antes de validarlo.'))
            close.landed_cost_id = close._l10n_pe_create_landed_cost()
            close.sold_move_id = close._l10n_pe_post_sold_part()
            close.state = 'done'

    def action_fix_stock_part(self):
        """Para cierres validados antes de medir la parte en existencias al
        cierre del mes."""
        for close in self:
            if close.state != 'done' or not close.landed_cost_id or close.stock_at_month_end:
                continue
            if not close.sold_move_id:
                close.sold_move_id = close._l10n_pe_post_sold_part()
            move = close._l10n_pe_fix_stock_part()
            close.write({'stock_fix_move_id': move.id, 'stock_at_month_end': True})

    def _l10n_pe_fix_stock_part(self):
        """Asiento que deja en existencias lo que seguía en el almacén al
        cierre del mes, contra la cuenta de lo ya vendido."""
        self.ensure_one()
        landed = self.landed_cost_id
        currency = self.company_id.currency_id
        share = self._l10n_pe_stock_share(landed)
        totals = defaultdict(float)
        for adjustment in landed.valuation_adjustment_lines:
            totals[adjustment.product_id] += adjustment.additional_landed_cost
        lines = []
        name = _('%(close)s: lo que seguía en el almacén al cierre del mes', close=self.display_name)
        for product, total in totals.items():
            valuation = product.product_tmpl_id.get_product_accounts()['stock_valuation']
            posted = sum(line.debit - line.credit for line in landed.account_move_id.line_ids
                         if line.product_id == product and line.account_id == valuation)
            correct = max(min(share.get(product, 0.0), max(total, 0.0)), min(total, 0.0))
            amount = currency.round(correct - posted)
            if currency.is_zero(amount):
                continue
            sold_account = self.company_id.l10n_pe_mrp_sold_account_id \
                or product.product_tmpl_id.get_product_accounts()['expense']
            if not valuation or not sold_account:
                raise UserError(_('Falta la cuenta de existencias o la de lo ya vendido de %s.',
                                  product.display_name))
            for account, sign in ((valuation, 1), (sold_account, -1)):
                lines.append(Command.create({
                    'name': name, 'product_id': product.id, 'account_id': account.id,
                    'debit': max(sign * amount, 0.0), 'credit': max(-sign * amount, 0.0),
                }))
        if not lines:
            return self.env['account.move']
        move = self.env['account.move'].create({
            'move_type': 'entry',
            'journal_id': landed.account_journal_id.id or self.company_id.account_stock_journal_id.id,
            'date': landed.date or self.date_to,
            'ref': self.display_name,
            'line_ids': lines,
        })
        move._post(soft=False)
        return move

    def action_post_sold_part(self):
        """Para cierres validados antes de que existiera el asiento de lo ya
        vendido."""
        for close in self:
            if close.state == 'done' and close.landed_cost_id and not close.sold_move_id:
                close.sold_move_id = close._l10n_pe_post_sold_part()

    def _l10n_pe_post_sold_part(self):
        """Asiento de la parte del cierre que Odoo no contabiliza.

        El costo en destino de Odoo solo lleva al inventario la parte que
        sigue en el almacén (``_create_account_move_line``: importe ×
        cantidad restante ÷ cantidad). Lo demás ya se vendió o consumió: se
        carga a la cuenta de lo ya vendido de la compañía (o a la de costo de
        la categoría) contra la misma contrapartida del concepto. La parte
        contabilizada se toma del asiento del costo en destino.
        """
        self.ensure_one()
        landed = self.landed_cost_id
        currency = self.company_id.currency_id
        total = defaultdict(float)
        for adjustment in landed.valuation_adjustment_lines:
            total[adjustment.product_id, adjustment.cost_line_id.account_id] += adjustment.additional_landed_cost
        for line in landed.account_move_id.line_ids:
            if (line.product_id, line.account_id) in total:
                total[line.product_id, line.account_id] -= line.credit - line.debit
        lines = []
        for (product, counterpart), amount in total.items():
            amount = currency.round(amount)
            if currency.is_zero(amount):
                continue
            account = self.company_id.l10n_pe_mrp_sold_account_id \
                or product.product_tmpl_id.get_product_accounts()['expense']
            if not account:
                raise UserError(_('Indique la cuenta del ajuste de lo ya vendido en los ajustes de '
                                  'Fabricación o la cuenta de costo de la categoría de %s.',
                                  product.display_name))
            name = _('%(close)s: lo ya vendido o consumido', close=self.display_name)
            for account_id, sign in ((account.id, 1), (counterpart.id, -1)):
                lines.append(Command.create({
                    'name': name, 'product_id': product.id, 'account_id': account_id,
                    'debit': max(sign * amount, 0.0), 'credit': max(-sign * amount, 0.0),
                }))
        if not lines:
            return False
        move = self.env['account.move'].create({
            'move_type': 'entry',
            'journal_id': landed.account_journal_id.id or self.company_id.account_stock_journal_id.id,
            'date': landed.date or self.date_to,
            'ref': self.display_name,
            'line_ids': lines,
        })
        move._post(soft=False)
        return move

    def _l10n_pe_create_landed_cost(self):
        self.ensure_one()
        company = self.company_id
        product = self.env.ref('al_l10n_pe_mrp_cost.product_production_cost_adjustment')
        groups = defaultdict(lambda: self.env['l10n_pe.mrp.cost.close.line'])
        for line in self.line_ids:
            default = (line.pool_id.counterpart_account_id if line.pool_id
                       else company.l10n_pe_mrp_labor_account_id)
            # Hoja de control 1.4: la categoría del producto puede llevar su
            # propia contrapartida (711 terminados, 713 semielaborados).
            categ_account = line.production_id.product_id.categ_id.with_company(
                company).l10n_pe_mrp_close_account_id
            groups[line.element, line.pool_id, categ_account or default] |= line
        # Un grupo que se anula (el cargo de un intermedio que pasó entero a
        # la orden que lo consumió) no deja línea de costo.
        currency = company.currency_id
        groups = {key: lines for key, lines in groups.items()
                  if not currency.is_zero(sum(lines.mapped('amount')))}
        cost_lines = []
        for (element, pool, account), lines in groups.items():
            if not account:
                raise UserError(_('Indique la contrapartida del ajuste de mano de obra en los ajustes '
                                  'de Fabricación.'))
            cost_lines.append(Command.create({
                'name': pool.name if pool else _('Ajuste de mano de obra'),
                'product_id': product.id,
                'price_unit': sum(lines.mapped('amount')),
                'split_method': 'equal',
                'account_id': account.id,
            }))
        landed = self.env['stock.landed.cost'].create({
            'company_id': company.id,
            'date': self.date_to,
            'target_model': 'manufacturing',
            'mrp_production_ids': [Command.set(self.line_ids.production_id.ids)],
            'account_journal_id': company.account_stock_journal_id.id,
            'description': self.display_name,
            'cost_lines': cost_lines,
        })
        landed.compute_landed_cost()
        self._l10n_pe_set_adjustments(landed, groups)
        stock_share = self._l10n_pe_stock_share(landed)
        landed.with_context(l10n_pe_mrp_cost_no_entries=True).button_validate()
        move = self._l10n_pe_post_stock_part(landed, stock_share)
        if move:
            landed.account_move_id = move
        self.stock_at_month_end = True
        return landed

    def _l10n_pe_stock_share(self, landed):
        """``{producto: importe}`` del cierre que seguía en el almacén al
        cierre del mes (no el día en que se valida): de cada producción, lo
        que quedaba ese día."""
        month_end = _utc(self.date_to, end=True)
        stock_share = defaultdict(float)
        for adjustment in landed.valuation_adjustment_lines:
            move = adjustment.move_id
            qty = move.product_uom._compute_quantity(move.quantity, move.product_id.uom_id)
            if qty:
                stock_share[adjustment.product_id] += adjustment.additional_landed_cost \
                    * self._l10n_pe_remaining_qty(move, month_end) / qty
        return stock_share

    @api.model
    def _l10n_pe_remaining_qty(self, move, moment):
        """Cantidad de la entrada ``move`` que seguía en el almacén en
        ``moment`` (UTC): el saldo de la compañía menos lo que entró después de
        ella, sin pasar de su cantidad. Las salidas se cuentan primero contra
        lo más antiguo, como el costo en destino de Odoo; es la misma regla del
        kardex (ol_stock_kardex_pe), así cuadran el kardex y la contabilidad.
        """
        product = move.product_id
        base = [('product_id', '=', product.id), ('company_id', '=', move.company_id.id),
                ('state', '=', 'done'), ('date', '<=', moment)]

        def total(domain):
            groups = self.env['stock.move']._read_group(domain, ['product_uom'], ['quantity:sum'])
            return sum(uom._compute_quantity(qty, product.uom_id) for uom, qty in groups)

        onhand = total(base + [('is_in', '=', True)]) - total(base + [('is_out', '=', True)])
        later = total(base + [('is_in', '=', True), ('date', '>', move.date)])
        qty = move.product_uom._compute_quantity(move.quantity, product.uom_id)
        return min(max(onhand - later, 0.0), qty)

    def _l10n_pe_post_stock_part(self, landed, stock_share):
        """Asiento de la parte del cierre que seguía en el almacén al cierre
        del mes: cuenta de existencias del producto contra la contrapartida de
        cada concepto, en proporción a su cargo."""
        currency = self.company_id.currency_id
        by_key = defaultdict(float)
        for adjustment in landed.valuation_adjustment_lines:
            by_key[adjustment.product_id, adjustment.cost_line_id.account_id] += adjustment.additional_landed_cost
        by_product = defaultdict(list)
        for (product, counterpart), amount in by_key.items():
            by_product[product].append((counterpart, amount))
        lines = []
        name = _('%(close)s: lo que sigue en el almacén', close=self.display_name)
        for product, parts in by_product.items():
            total = sum(amount for _counterpart, amount in parts)
            share = stock_share.get(product, 0.0)
            # Lo que queda no puede pasar del cargo del producto ni cambiar de signo.
            share = max(min(share, max(total, 0.0)), min(total, 0.0))
            share = currency.round(share)
            if currency.is_zero(share) or currency.is_zero(total):
                continue
            valuation = product.product_tmpl_id.get_product_accounts()['stock_valuation']
            if not valuation:
                raise UserError(_('La categoría de %s no tiene cuenta de existencias.', product.display_name))
            allocated = 0.0
            for index, (counterpart, amount) in enumerate(parts):
                value = share - allocated if index == len(parts) - 1 \
                    else currency.round(share * amount / total)
                allocated += value
                if currency.is_zero(value):
                    continue
                for account, sign in ((valuation, 1), (counterpart, -1)):
                    lines.append(Command.create({
                        'name': name, 'product_id': product.id, 'account_id': account.id,
                        'debit': max(sign * value, 0.0), 'credit': max(-sign * value, 0.0),
                    }))
        if not lines:
            return self.env['account.move']
        move = self.env['account.move'].create({
            'move_type': 'entry',
            'journal_id': landed.account_journal_id.id or self.company_id.account_stock_journal_id.id,
            'date': landed.date or self.date_to,
            'ref': landed.name,
            'line_ids': lines,
        })
        move._post(soft=False)
        return move

    def _l10n_pe_set_adjustments(self, landed, groups):
        """Reemplaza el reparto de Odoo por el del cierre: el cargo de cada
        orden se reparte entre sus productos terminados por cantidad."""
        currency = self.company_id.currency_id
        for cost_line, lines in zip(landed.cost_lines, groups.values()):
            adjustments = landed.valuation_adjustment_lines.filtered(lambda a: a.cost_line_id == cost_line)
            # Una orden puede tener varias líneas en el concepto (su cargo y
            # los traslados de la cascada): se carga el neto.
            for production in lines.production_id:
                amount = sum(lines.filtered(lambda l: l.production_id == production).mapped('amount'))
                own = adjustments.filtered(lambda a: a.move_id.production_id == production)
                if not own:
                    raise UserError(_(
                        'La orden %s no admite costo en destino: su producto debe usar costo '
                        'promedio o PEPS.', production.display_name))
                total_qty = sum(own.mapped('quantity'))
                allocated = 0.0
                for adjustment in own:
                    value = currency.round(amount * adjustment.quantity / total_qty) if total_qty else 0.0
                    adjustment.additional_landed_cost = value
                    allocated += value
                own[-1:].additional_landed_cost += currency.round(amount - allocated)
            # Las líneas de órdenes sin cargo en este concepto quedan en cero.
            (adjustments.filtered(lambda a: a.move_id.production_id not in lines.production_id)
             ).additional_landed_cost = 0.0


class L10nPeMrpCostCloseLine(models.Model):
    _name = 'l10n_pe.mrp.cost.close.line'
    _description = 'Cargo del cierre de costos'
    _order = 'element, pool_id, production_id'

    close_id = fields.Many2one('l10n_pe.mrp.cost.close', required=True, ondelete='cascade', index=True)
    company_id = fields.Many2one(related='close_id.company_id', store=True)
    currency_id = fields.Many2one(related='close_id.currency_id')
    production_id = fields.Many2one('mrp.production', string='Orden', required=True, index=True)
    product_id = fields.Many2one(related='production_id.product_id', store=True, string='Producto')
    element = fields.Selection(
        [('labor', 'Ajuste de mano de obra'), ('overhead', 'CIF')],
        string='Concepto', required=True)
    pool_id = fields.Many2one('l10n_pe.mrp.cost.pool', string='Bolsa')
    spread = fields.Boolean(
        string='Mano de obra no absorbida',
        help='Parte de la mano de obra de producción que las órdenes no registraron, repartida '
             'por horas.')
    related_production_id = fields.Many2one(
        'mrp.production', string='Trasladado con',
        help='Traslado del cargo de un intermedio a la orden que lo consumió: en la orden de origen '
             'resta y en la que consume suma.')
    basis = fields.Float(string='Base', digits=(16, 4))
    amount = fields.Monetary(string='Importe')
