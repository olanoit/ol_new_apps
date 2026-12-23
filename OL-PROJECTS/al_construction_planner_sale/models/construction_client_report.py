# -*- coding: utf-8 -*-
"""Impreso de la valorización de una obra por partidas (paquete 27 de CREVAL,
CR-205 y CR-206): el contrato por especialidad, sus adicionales, la historia
de valorizaciones con IGV y el detalle por partida. Lee y suma los importes
guardados: no recalcula nada."""
from collections import defaultdict
from datetime import datetime

from markupsafe import Markup

from odoo import api, fields, models
from odoo.tools.misc import formatLang

from .construction_valuation import DONE_STATES
from .construction_valuation_progress import LINE_ROLES

# Columnas de valorización que se imprimen; las demás se suman en «Anteriores».
PRINTED_VALUATIONS = 3


class ConstructionValuation(models.Model):
    _inherit = 'construction.valuation'

    client_format = fields.Boolean(
        string='Impreso por partidas', compute='_compute_client_format',
        help='La venta es de una obra por partidas y la valorización no va por hitos.')

    # ------------------------------------------------------------------
    # Qué informe corresponde
    # ------------------------------------------------------------------
    @api.depends('milestone_line_ids', 'sale_order_id')
    def _compute_client_format(self):
        for valuation in self:
            # sudo: quien prepara la valorización no siempre lee la venta.
            valuation.client_format = not valuation.milestone_line_ids and bool(
                valuation.sudo().sale_order_id) and \
                valuation.sudo().sale_order_id._construction_is_budget_quote()

    def _construction_client_report(self):
        """El informe que recibe el cliente: lo usan «Imprimir», «Enviar al
        cliente» y el anexo de la factura."""
        self.ensure_one()
        return self.env.ref(
            'al_construction_planner_sale.action_report_construction_valuation_partidas'
            if self.client_format
            else 'al_construction_planner_sale.action_report_construction_valuation')

    def action_print_client_report(self):
        self.ensure_one()
        return self._construction_client_report().report_action(self)

    # ------------------------------------------------------------------
    # Avance de la valorización: una sola fórmula
    # ------------------------------------------------------------------
    def _construction_previous_valuations(self):
        """Las confirmadas y facturadas de la obra anteriores a esta."""
        self.ensure_one()
        return self.search([
            ('project_id', '=', self.project_id.id), ('state', 'in', DONE_STATES),
            ('id', '!=', self.id), ('cutoff_date', '<=', self.cutoff_date),
        ]).filtered(lambda v: (v.cutoff_date, v.id) < (self.cutoff_date, self.id)).sorted(
            lambda v: (v.cutoff_date, v.id))

    def _construction_own_amount(self, valuation, amount):
        """Un importe de otra valorización en la moneda de esta (las de antes
        del paquete 16 están en la de la compañía)."""
        if valuation.currency_id == self.currency_id:
            return amount
        return valuation.currency_id._convert(
            amount, self.currency_id, self.company_id, valuation.cutoff_date)

    def _construction_contract_sale_lines(self):
        """(líneas del contrato, líneas de cambios) de la venta que cuentan en
        esta valorización: el pie va con el contrato, y un cambio aprobado
        después no entra al reimprimirla."""
        self.ensure_one()
        lines = self.sale_order_id.order_line.filtered(
            lambda l: not l.display_type and not l.is_downpayment)
        changed = lines._construction_from_change()
        mine = changed & self.line_ids.sale_line_id
        if self.milestone_line_ids:
            # Por hitos, la valorización solo lleva las partidas que avanzaron.
            # sudo: solo se compara la fecha en que se aprobó cada cambio.
            mine |= changed.filtered(lambda l: any(
                fields.Date.to_date(change.date_approved or datetime.min) <= self.cutoff_date
                for change in l.sudo().construction_change_ids))
        return lines - changed, mine

    def _construction_line_prices(self, sale_lines):
        """El precio guardado en la valorización; sin línea en ella, el de la
        venta."""
        stored = {line.sale_line_id: line.price for line in self.line_ids}
        return {line: stored[line] if line in stored
                else line._construction_price(self.cutoff_date, self.currency_id)
                for line in sale_lines}

    def _construction_progress_base(self):
        """El contrato con su pie más los adicionales: el divisor del «% de
        avance»."""
        contract, changes = self._construction_contract_sale_lines()
        return sum(self._construction_line_prices(contract | changes).values())

    def _construction_contract_progress(self):
        """Avance del periodo y acumulado, como fracción: la valorización
        cerrada antes de amortizar, entre el contrato más los adicionales
        (CR-205, punto 6). Lo usan la factura y el impreso."""
        self.ensure_one()
        # sudo: contabilidad factura sin ver siempre toda la venta ni las
        # demás valorizaciones de la obra; solo se suman sus importes.
        valuation_sudo = self.sudo()
        base = valuation_sudo._construction_progress_base()
        if not base:
            return 0.0, 0.0
        before = sum(valuation_sudo._construction_own_amount(v, v.amount_confirmed)
                     for v in valuation_sudo._construction_previous_valuations())
        period = valuation_sudo.amount_confirmed
        return period / base, (before + period) / base

    # ------------------------------------------------------------------
    # Avisos de la ficha antes de enviar (CR-205, puntos 13 y 14)
    # ------------------------------------------------------------------
    def _construction_client_warnings(self):
        warnings = super()._construction_client_warnings()
        # sudo: el anticipo facturado se lee de la venta; el aviso es para
        # quien prepara la valorización.
        advance = self.sudo()._construction_advance_warning()
        if advance:
            warnings.append(Markup('%s') % advance)
        pending = self.search([
            ('project_id', '=', self.project_id.id), ('state', 'in', ('sent', 'observed')),
            ('id', '!=', self._origin.id), ('cutoff_date', '<=', self.cutoff_date)])
        warnings += [Markup('%s') % self.env._(
            'La valorización %s no está confirmada: esta no la descuenta.', valuation.name)
            for valuation in pending
            if (valuation.cutoff_date, valuation.id) < (self.cutoff_date, self._origin.id)]
        return warnings

    # ------------------------------------------------------------------
    # Datos del impreso
    # ------------------------------------------------------------------
    def _construction_client_report_data(self):
        """Todo lo que imprime el documento; la plantilla no lee la venta."""
        self.ensure_one()
        self.check_access('read')
        # sudo: el residente imprime sin leer la venta, los cambios ni las
        # facturas; el documento es el que recibe el cliente, sin costos.
        return self.sudo()._construction_build_client_report()

    def _construction_build_client_report(self):
        order = self.sale_order_id
        currency = self.currency_id
        contract, changes = self._construction_contract_sale_lines()
        prices = self._construction_line_prices(contract | changes)
        columns, amounts, amortizations = self._construction_report_columns(contract | changes)
        footer = contract.filtered(lambda l: l._construction_is_footer())
        partidas = contract - footer

        def row(lines, **vals):
            """Una fila: contratado, cada columna, acumulado y por valorizar."""
            contracted = sum(prices[line] for line in lines)
            values = [sum(amounts[index].get(line, 0.0) for line in lines)
                      for index in range(len(columns))]
            return self._construction_report_row(contracted, values, **vals)

        titles = self._construction_report_titles(order, partidas, prices)
        summary = [row(title['lines'], item=title['item'], label=title['name'])
                   for title in titles if title['kind'] == 'section']
        direct = row(partidas, label=self.env._('Costo directo'))
        labels = dict(LINE_ROLES, discount=self.env._('Descuento comercial'))
        footer_rows = [row(line, label=labels[line.construction_line_role],
                           pct=line._construction_footer_pct_value())
                       for role, _label in LINE_ROLES[1:]
                       for line in footer.filtered(
                           lambda l, r=role: l.construction_line_role == r).sorted(
                           lambda l: (l.sequence, l.id))
                       if not currency.is_zero(prices[line])]
        subtotal = row(contract, label=self.env._('Subtotal sin IGV'))
        advance_pct = self._construction_advance_pct()
        amortization = False
        if advance_pct or any(not currency.is_zero(a) for a in amortizations):
            amortization = self._construction_report_row(
                currency.round(subtotal['contracted'] * advance_pct / 100.0), amortizations,
                label=self.env._('Amortización del adelanto sin IGV'), pct=advance_pct)
        total = self._construction_report_row(
            subtotal['contracted'] - (amortization['contracted'] if amortization else 0.0),
            [value - (amortization['values'][index] if amortization else 0.0)
             for index, value in enumerate(subtotal['values'])])
        change_rows = [row(line, item='2.%02d' % index, label=' '.join((line.name or '').split()))
                       for index, line in enumerate(changes.sorted(
                           lambda l: (l.sequence, l.id)), 1)]
        attention = (self.contract_id or self.works_contract_id
                     or self.project_id._construction_terms_contract()).attention_partner_id
        client_ref = self._construction_terms_contract_for_invoice().client_order_ref \
            or order.client_order_ref
        history = self._construction_report_history()
        return {
            'number': '%02d' % self.sequence_number,
            'client': self.partner_id.commercial_partner_id.name or self.partner_id.display_name,
            'attention': attention.name,
            'project': self.project_id.display_name,
            'address': self.project_id._construction_site_address(),
            'advance_pct': advance_pct,
            'advance_label': advance_pct and '%.2f %%' % advance_pct,
            'contract': ' · '.join(p for p in (
                order.name, client_ref and self.env._('O.S. %s', client_ref)) if p),
            'order': order.name,
            'currency': '%s (%s)' % (
                (currency.currency_unit_label or currency.name), currency.symbol),
            'columns': columns,
            'summary': summary, 'direct': direct, 'footer': footer_rows, 'subtotal': subtotal,
            'amortization': amortization, 'total': total,
            'changes': change_rows,
            'changes_total': row(changes) if changes else False,
            'history': history,
            'has_guarantee': any(h['guarantee'] for h in history),
            'guarantee_pct': self.guarantee_pct,
            'detail': self._construction_report_detail(titles, row, prices),
            'change_tables': [self._construction_report_change(line, row(line))
                              for line in changes.sorted(lambda l: (l.sequence, l.id))],
            'signer': self.confirm_name or attention.name or self.partner_id.display_name,
        }

    def _construction_report_row(self, contracted, values, **vals):
        currency = self.currency_id
        values = [currency.round(value) for value in values]
        contracted = currency.round(contracted)
        done = currency.round(sum(values))
        return dict({
            'item': '', 'label': '', 'pct': False, 'contracted': contracted, 'values': values,
            'done': done, 'pending': currency.round(contracted - done),
            'pcts': [self._construction_ratio(value, contracted) for value in values],
            'done_pct': self._construction_ratio(done, contracted),
            'pending_pct': self._construction_ratio(contracted - done, contracted),
        }, **vals)

    def _construction_ratio(self, amount, total):
        return round(amount / total * 100.0, 2) if total else 0.0

    def _construction_report_columns(self, sale_lines):
        """Las columnas de valorización con {línea de la venta: importe} y la
        amortización de cada una. Las que no caben, y lo facturado sin
        valorización, van en «Anteriores» (puntos 7 a 9)."""
        currency = self.currency_id
        valuations = self._construction_previous_valuations() | self
        valuations = valuations.sorted(lambda v: (v.cutoff_date, v.id))
        by_valuation = {}
        for valuation in valuations:
            values = defaultdict(float)
            for line in valuation.line_ids:
                values[line.sale_line_id] += self._construction_own_amount(
                    valuation, line.amount_confirmed)
            by_valuation[valuation] = values
        # Lo que la línea ya contaba como cerrado antes y no está en ninguna
        # valorización: facturas de la venta ajenas a una valorización.
        outside, outside_amortization = {}, 0.0
        earlier = valuations - self
        for line in self.line_ids.filtered(lambda l: l.sale_line_id in sale_lines):
            known = sum(by_valuation[v].get(line.sale_line_id, 0.0) for v in earlier)
            extra = currency.round(line.confirmed_before - known)
            if extra * (line.price or 1.0) <= 0:
                continue
            outside[line.sale_line_id] = extra
            known = sum(self._construction_own_amount(v, l.amount_amortization)
                        for v in earlier for l in v.line_ids
                        if l.sale_line_id == line.sale_line_id)
            outside_amortization += max(line.amortization_before - known, 0.0)
        printed = valuations[-PRINTED_VALUATIONS:]
        older = valuations - printed
        columns, amounts, amortizations = [], [], []
        if older or outside:
            values = defaultdict(float, outside)
            for valuation in older:
                for sale_line, amount in by_valuation[valuation].items():
                    values[sale_line] += amount
            columns.append({'title': self.env._('Anteriores'), 'current': False,
                            'short': self.env._('Anteriores'), 'tiny': self.env._('Ant.'),
                            'subtitle': self._construction_older_label(older, outside)})
            amounts.append(values)
            amortizations.append(outside_amortization + sum(
                self._construction_own_amount(v, v.amount_amortization) for v in older))
        for valuation in printed:
            current = valuation == self
            short = self.env._('Val. %s', valuation.sequence_number)
            columns.append({
                'title': self.env._('%s · actual', short) if current else short,
                'short': short, 'tiny': short, 'current': current,
                'subtitle': valuation.cutoff_date.strftime('%d/%m/%Y')})
            amounts.append(by_valuation[valuation])
            amortizations.append(
                self._construction_own_amount(valuation, valuation.amount_amortization))
        return columns, amounts, amortizations

    def _construction_older_label(self, older, outside):
        numbers = older.mapped('sequence_number')
        label = ''
        if len(numbers) == 1:
            label = self.env._('Val. %s', numbers[0])
        elif len(numbers) == 2:
            label = self.env._('Val. %(first)s y %(last)s', first=numbers[0], last=numbers[1])
        elif numbers:
            label = self.env._('Val. %(first)s a %(last)s', first=numbers[0], last=numbers[-1])
        if outside:
            extra = self.env._('Facturado sin valorización')
            label = '%s + %s' % (label, extra.lower()) if label else extra
        return label

    def _construction_report_titles(self, order, partidas, prices):
        """Títulos y partidas en el orden de la venta, sin cambios, partidas en
        cero ni títulos vacíos. Una partida sin título encima va en
        «Partidas»."""
        currency = self.currency_id
        rows, section, subsection = [], None, None
        for source in order._construction_budget_sections():
            if source['kind'] == 'note':
                continue
            if source['kind'] == 'partida':
                line = source['line']
                if line not in partidas:
                    continue
                if section is None:
                    section = {'kind': 'section', 'item': '', 'name': self.env._('Partidas'),
                               'lines': order.order_line.browse()}
                    rows.append(section)
                section['lines'] |= line
                if subsection is not None:
                    subsection['lines'] |= line
                if not currency.is_zero(prices[line]):
                    rows.append(dict(source, lines=line))
                continue
            title = {'kind': source['kind'], 'item': source['item'] or '',
                     'name': source['name'], 'lines': order.order_line.browse()}
            rows.append(title)
            if source['kind'] == 'section':
                section, subsection = title, None
            else:
                subsection = title
        return [row for row in rows if row['kind'] == 'partida' or any(
            not currency.is_zero(prices[line]) for line in row['lines'])]

    def _construction_report_detail(self, titles, make_row, prices):
        rows = []
        for title in titles:
            if title['kind'] != 'partida':
                rows.append({'kind': title['kind'], 'item': title['item'],
                             'label': title['name']})
                continue
            line = title['line']
            rows.append(make_row(
                line, kind='partida', item=title['item'], label=title['name'],
                uom=line.product_uom_id.name, qty=line.product_uom_qty,
                price=self._construction_report_unit_price(line, prices[line])))
        return rows

    def _construction_report_unit_price(self, line, price):
        """El precio unitario que, por el metrado, da el parcial: el de la
        venta si no tiene descuento ni impuestos incluidos."""
        qty = line.product_uom_qty
        currency = self.currency_id
        if not qty or currency.compare_amounts(currency.round(line.price_unit * qty), price) == 0:
            return line.price_unit
        return price / qty

    def _construction_report_change(self, sale_line, total):
        """La tabla de un cambio (CR-206, punto 7): sus líneas con precio al
        cliente, con el avance del cambio; sin costo ni contrata."""
        currency = self.currency_id
        change = sale_line.construction_change_ids[:1]
        code = change.name[change.name.find('CAM'):] if 'CAM' in change.name else change.name
        parts = []
        for line in change.line_ids:
            name = line.client_description or line.product_id.name or line.activity_id.name or ''
            reinstall = line.reinstall_amount if line.price_rule == 'reinstall' else 0.0
            amount = currency.round(line.amount_sale - reinstall)
            if not currency.is_zero(amount):
                parts.append({'label': name, 'uom': line.product_uom_id.name, 'qty': line.qty,
                              'price': line.sale_price_unit, 'amount': amount})
            if not currency.is_zero(reinstall):
                parts.append({'label': self.env._('Desmontaje y reinstalación · %s', name),
                              'uom': '', 'qty': 1.0, 'price': reinstall, 'amount': reinstall})
        if not parts or currency.compare_amounts(
                sum(part['amount'] for part in parts), total['contracted']):
            # La venta corrigió el importe: manda su línea.
            parts = [{'label': ' '.join((sale_line.name or '').split()),
                      'uom': sale_line.product_uom_id.name, 'qty': sale_line.product_uom_qty,
                      'price': self._construction_report_unit_price(
                          sale_line, total['contracted']),
                      'amount': total['contracted']}]
        rows = []
        left = list(total['values'])
        for index, part in enumerate(parts, 1):
            if index == len(parts):
                values = left
            else:
                share = part['amount'] / total['contracted'] if total['contracted'] else 0.0
                values = [currency.round(value * share) for value in total['values']]
                left = [rest - value for rest, value in zip(left, values)]
            rows.append(self._construction_report_row(
                part['amount'], values, kind='partida', item='%s.%s' % (code, index),
                label=part['label'], uom=part['uom'], qty=part['qty'], price=part['price']))
        reason = ((change.reason or '').strip().splitlines() or [''])[0]
        return {'title': ' · '.join(p for p in (change.name, reason) if p), 'rows': rows,
                'total': total}

    def _construction_report_history(self):
        """La tabla «Valorizaciones»: todas hasta la que se imprime (punto 6)."""
        base = self._construction_progress_base()
        rows = []
        for valuation in self._construction_previous_valuations() | self:
            def own(amount, valuation=valuation):
                return self._construction_own_amount(valuation, amount)
            net = own(valuation.amount_confirmed - valuation.amount_amortization)
            total = own(valuation.amount_invoice_total)
            guarantee = own(valuation.amount_guarantee)
            rows.append({
                'label': self.env._('Valorización %s', valuation.sequence_number),
                'current': valuation == self, 'cutoff': valuation.cutoff_date,
                'confirmed': own(valuation.amount_confirmed),
                'pct': self._construction_ratio(own(valuation.amount_confirmed), base),
                'net': net, 'tax': total - net, 'total': total, 'guarantee': guarantee,
                'collect': total - guarantee})
        rows.append(dict(
            {key: sum(row[key] for row in rows)
             for key in ('net', 'tax', 'total', 'guarantee', 'collect')},
            label=self.env._('Total'), current=False, cutoff=False, is_total=True,
            pct=self._construction_ratio(sum(row['confirmed'] for row in rows), base)))
        return rows

    # ------------------------------------------------------------------
    # Formato de los números del impreso
    # ------------------------------------------------------------------
    def _construction_report_amount(self, amount):
        """Sin símbolo; un cero se imprime «—»."""
        if self.currency_id.is_zero(amount):
            return '—'
        return formatLang(self.env, amount, digits=2)

    def _construction_report_number(self, number):
        return formatLang(self.env, number, digits=2)

    def _construction_report_pct(self, pct):
        """El porcentaje de una línea del pie: «8 %», «7.5 %»."""
        return '%s %%' % ('%.2f' % pct).rstrip('0').rstrip('.')
