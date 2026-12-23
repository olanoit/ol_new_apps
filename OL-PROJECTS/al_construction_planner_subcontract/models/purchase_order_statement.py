# -*- coding: utf-8 -*-
"""Paquete 18 de CREVAL, CR-147: estado de cuenta de la orden de contrata.

Una pestaña de la orden con condiciones con cuatro tarjetas (contratado,
valorizado, facturado, pagado) y los movimientos que las forman, uno por
documento y con su enlace. Se arma al vuelo: lo que cambia en una factura o un
pago se ve al abrir la orden. Los importes se leen con sudo, como los saldos de
la orden (paquete 1.29, M129-05); abrir un documento sigue con los permisos del
usuario."""
import base64
import io

import xlsxwriter
from markupsafe import Markup, escape

from odoo import fields, models
from odoo.tools.misc import format_amount, format_date

VALUED_STATES = ('approved', 'paid')
AMOUNT_KEYS = ('contracted', 'valued', 'invoiced', 'paid', 'guarantee', 'advance')


class PurchaseOrder(models.Model):
    _inherit = 'purchase.order'

    construction_statement_contracted = fields.Monetary(
        string='Contratado', compute='_compute_construction_statement',
        currency_field='currency_id')
    construction_statement_additional = fields.Monetary(
        string='Ampliaciones', compute='_compute_construction_statement',
        currency_field='currency_id')
    construction_statement_valued = fields.Monetary(
        string='Valorizado (estado de cuenta)', compute='_compute_construction_statement',
        currency_field='currency_id')
    construction_statement_to_value = fields.Monetary(
        string='Por valorizar', compute='_compute_construction_statement',
        currency_field='currency_id')
    construction_statement_invoiced = fields.Monetary(
        string='Facturado (estado de cuenta)', compute='_compute_construction_statement',
        currency_field='currency_id', help='Facturas publicadas, con IGV.')
    construction_statement_draft_amount = fields.Monetary(
        string='En borrador', compute='_compute_construction_statement',
        currency_field='currency_id')
    construction_statement_draft_count = fields.Integer(
        string='Facturas en borrador', compute='_compute_construction_statement')
    construction_statement_paid = fields.Monetary(
        string='Pagado (estado de cuenta)', compute='_compute_construction_statement',
        currency_field='currency_id')
    construction_statement_to_pay = fields.Monetary(
        string='Por pagar', compute='_compute_construction_statement',
        currency_field='currency_id')
    construction_statement_guarantee = fields.Monetary(
        string='Fondo de garantía retenido', compute='_compute_construction_statement',
        currency_field='currency_id')
    construction_statement_html = fields.Html(
        string='Movimientos', compute='_compute_construction_statement', sanitize=False)
    construction_progress_count = fields.Integer(
        string='Avances', compute='_compute_construction_progress_count')

    def _compute_construction_progress_count(self):
        Progress = self.env['construction.task.progress']
        for order in self:
            order.construction_progress_count = Progress.search_count(
                [('construction_purchase_order_id', '=', order.id)]) \
                if order.construction_uses_terms else 0

    def _compute_construction_statement(self):
        for order in self:
            if not order.construction_uses_terms or not order.id:
                order.update({
                    'construction_statement_contracted': 0.0,
                    'construction_statement_additional': 0.0,
                    'construction_statement_valued': 0.0,
                    'construction_statement_to_value': 0.0,
                    'construction_statement_invoiced': 0.0,
                    'construction_statement_draft_amount': 0.0,
                    'construction_statement_draft_count': 0,
                    'construction_statement_paid': 0.0,
                    'construction_statement_to_pay': 0.0,
                    'construction_statement_guarantee': 0.0,
                    'construction_statement_html': False,
                })
                continue
            data = order._construction_statement_data()
            order.update({
                'construction_statement_contracted': data['contracted'],
                'construction_statement_additional': data['additional'],
                'construction_statement_valued': data['totals']['valued'],
                'construction_statement_to_value': data['contracted'] - data['totals']['valued'],
                'construction_statement_invoiced': data['totals']['invoiced'],
                'construction_statement_draft_amount': data['draft_amount'],
                'construction_statement_draft_count': data['draft_count'],
                'construction_statement_paid': data['totals']['paid'],
                'construction_statement_to_pay': data['totals']['invoiced']
                - data['totals']['paid'],
                'construction_statement_guarantee': data['totals']['guarantee'],
                'construction_statement_html': order._construction_statement_render(data),
            })

    # ------------------------------------------------------------------
    # Datos
    # ------------------------------------------------------------------
    def _construction_statement_data(self):
        """Filas del estado de cuenta en orden de fecha y sus totales, con
        IGV y en la moneda de la orden."""
        self.ensure_one()
        # sudo: solo lectura de importes, como «Saldo de la orden».
        order = self.sudo()
        rows = []

        def add(date, record, concept, **amounts):
            row = {'date': date, 'model': record._name, 'res_id': record.id,
                   'document': record.display_name, 'concept': concept}
            row.update({key: amounts.get(key, 0.0) for key in AMOUNT_KEYS})
            rows.append(row)

        additional_lines = order.order_line.filtered(
            lambda l: l.construction_is_additional and not l.display_type
            and not l.construction_additional_pending)
        additional = sum(additional_lines.mapped('price_total'))
        start = (order.date_approve or order.date_order)
        start = start.date() if start else fields.Date.context_today(self)
        add(start, order, self.env._('Orden de contrata'),
            contracted=order.amount_total - sum(order.order_line.filtered(
                'construction_is_additional').mapped('price_total')))
        for line in additional_lines:
            add(line.create_date.date() if line.create_date else start, order,
                self.env._('Ampliación: %s', line.name), contracted=line.price_total)
        sign = {'in_invoice': 1, 'in_refund': -1}
        invoices = self.env['account.move'].sudo()
        for move in order.construction_advance_move_ids.filtered(lambda m: m.state != 'cancel'):
            total = sign.get(move.move_type, 0) * move.amount_total
            add(move.invoice_date or move.date, move,
                self.env._('Adelanto (%s)', self._construction_move_state(move)),
                advance=total, invoiced=total if move.state == 'posted' else 0.0)
            invoices |= move
        deductions_by_settlement = {}
        for deduction in order.construction_deduction_ids.filtered(
                lambda d: d.state != 'cancel'):
            deductions_by_settlement.setdefault(deduction.settlement_id.id, []).append(deduction)
        for settlement in order.construction_settlement_ids.filtered(
                lambda s: s.state != 'cancel').sorted(
                lambda s: (s.period_end or s.period_start or start, s.id)):
            valued = settlement.state in VALUED_STATES or settlement.settlement_type == 'opening'
            period = '%s – %s' % (format_date(self.env, settlement.period_start),
                                  format_date(self.env, settlement.period_end)) \
                if settlement.period_start and settlement.period_end else ''
            count = len(settlement.progress_ids)
            word = self.env._('avance') if count == 1 else self.env._('avances')
            title = settlement.title or settlement.name
            # CR-158: el título del valorizado ya lleva su periodo.
            if period and settlement._construction_period_label() not in title:
                title = '%s · %s' % (title, period)
            concept = self.env._('%(title)s · %(count)s %(word)s', title=title, count=count,
                                 word=word)
            if not valued:
                concept = self.env._('%(concept)s · %(state)s, no suma', concept=concept,
                                     state=dict(settlement._fields['state']._description_selection(
                                         self.env))[settlement.state])
            # La fecha en que se aprobó; sin aprobar, la prevista.
            when = settlement.date_approved.date() if settlement.date_approved \
                else settlement.settlement_date or settlement.period_end or start
            add(when, settlement, concept,
                valued=settlement.amount_total if valued else 0.0,
                guarantee=settlement.amount_retention if valued else 0.0,
                advance=-settlement.amount_advance if valued else 0.0)
            for deduction in deductions_by_settlement.pop(settlement.id, []):
                add(deduction.date, deduction, self.env._(
                    'Deductivo %(amount)s: %(text)s · descontado en %(settlement)s',
                    amount=format_amount(self.env, deduction.signed_amount, order.currency_id),
                    text=deduction.type_id.name or deduction.description or '',
                    settlement=settlement.name))
            move = settlement.invoice_id
            if move and move.state != 'cancel':
                add(move.invoice_date or move.date, move, self.env._(
                    'Factura de %(settlement)s (%(state)s)', settlement=settlement.name,
                    state=self._construction_move_state(move)),
                    invoiced=move.amount_total if move.state == 'posted' else 0.0)
                invoices |= move
        for deductions in deductions_by_settlement.values():
            for deduction in deductions:
                add(deduction.date, deduction, self.env._(
                    'Deductivo %(amount)s: %(text)s · pendiente',
                    amount=format_amount(self.env, deduction.signed_amount, order.currency_id),
                    text=deduction.type_id.name or deduction.description or ''))
        posted = invoices.filtered(lambda m: m.state == 'posted')
        paid = posted._construction_paid_amounts()
        for move in posted:
            pending = paid[move]
            for partial in move._get_all_reconciled_invoice_partials():
                line = self.env['account.move.line'].sudo().browse(partial['aml_id'])
                payment_move = line.move_id
                if partial.get('is_exchange') or payment_move == move:
                    continue
                record = payment_move.origin_payment_id or payment_move
                add(line.date, record, self.env._(
                    'Pago de %(invoice)s · %(ref)s', invoice=move.name,
                    ref=payment_move.ref or payment_move.name),
                    paid=sign.get(move.move_type, 1) * partial['amount'])
                pending -= sign.get(move.move_type, 1) * partial['amount']
            # CR-194: el pago registrado que el banco aún no concilia no tiene
            # asiento; con él la tarjeta «Pagado» da lo mismo que el resumen.
            payments = move.matched_payment_ids.filtered(
                lambda p: not p.move_id and p.state in ('in_process', 'paid')).sorted(
                lambda p: (p.date, p.id))
            for payment in payments:
                if order.currency_id.is_zero(pending):
                    break
                amount = pending
                if payment != payments[-1] and payment.currency_id == move.currency_id:
                    amount = max(min(pending, payment.amount), -payment.amount)
                add(payment.date, payment, self.env._(
                    'Pago de %(invoice)s · %(ref)s (en proceso)', invoice=move.name,
                    ref=payment.memo or payment.name or payment.display_name), paid=amount)
                pending -= amount
        for fund in order.construction_guarantee_fund_ids:
            # La cuota del fondo puede ser la de toda la factura (cargas antiguas):
            # lo devuelto nunca pasa del monto retenido ni baja de cero.
            returned = min(max(fund.amount - fund.amount_residual, 0.0), fund.amount)
            if not order.currency_id.is_zero(returned):
                add(fund.date_maturity, fund, self.env._('Devolución del fondo de garantía'),
                    guarantee=-returned)
        order_rank = {'purchase.order': 0, 'construction.contract.settlement': 1,
                      'construction.contract.deduction': 2, 'account.move': 3}
        rows.sort(key=lambda r: (r['date'] or start, order_rank.get(r['model'], 4)))
        totals = {key: sum(r[key] for r in rows) for key in AMOUNT_KEYS}
        drafts = invoices.filtered(lambda m: m.state == 'draft')
        return {
            'rows': rows, 'totals': totals,
            'contracted': totals['contracted'], 'additional': additional,
            'draft_count': len(drafts), 'draft_amount': sum(drafts.mapped('amount_total')),
            'currency': order.currency_id,
        }

    def _construction_move_state(self, move):
        if move.state != 'posted':
            return self.env._('borrador')
        if move.payment_state in ('paid', 'in_payment'):
            return self.env._('pagada')
        if move.payment_state == 'partial':
            return self.env._('pago parcial')
        return self.env._('publicada')

    def _construction_statement_render(self, data):
        currency = data['currency']
        labels = self._construction_statement_labels()

        def money(value):
            return '' if currency.is_zero(value) else format_amount(self.env, value, currency)

        head = Markup('').join(
            Markup('<th class="%s">%s</th>') % ('text-end' if key in AMOUNT_KEYS else '', label)
            for key, label in labels)
        body = []
        for row in data['rows']:
            cells = [escape(format_date(self.env, row['date'])),
                     Markup('<a href="/odoo/%s/%s">%s</a>') % (
                         row['model'], row['res_id'], row['document']),
                     escape(row['concept'])]
            cells += [escape(money(row[key])) for key in AMOUNT_KEYS]
            body.append(Markup('<tr>') + Markup('').join(
                Markup('<td class="%s">%s</td>') % (
                    'text-end text-nowrap' if index > 2 else ('o_cp_statement_concept'
                                                              if index == 2 else 'text-nowrap'),
                    cell) for index, cell in enumerate(cells)) + Markup('</tr>'))
        foot = Markup('<td colspan="3"><strong>%s</strong></td>') % self.env._('Total') + \
            Markup('').join(Markup('<td class="text-end text-nowrap"><strong>%s</strong></td>')
                            % money(data['totals'][key]) for key in AMOUNT_KEYS)
        return Markup(
            '<table class="table table-sm o_cp_statement"><thead><tr>%s</tr></thead>'
            '<tbody>%s</tbody><tfoot><tr>%s</tr></tfoot></table>') % (
            head, Markup('').join(body), foot)

    def _construction_statement_labels(self):
        return [
            ('date', self.env._('Fecha')), ('document', self.env._('Documento')),
            ('concept', self.env._('Concepto')), ('contracted', self.env._('Contratado')),
            ('valued', self.env._('Valorizado')), ('invoiced', self.env._('Facturado')),
            ('paid', self.env._('Pagado')), ('guarantee', self.env._('Fondo de garantía')),
            ('advance', self.env._('Adelanto')),
        ]

    # ------------------------------------------------------------------
    # Botones
    # ------------------------------------------------------------------
    def action_print_construction_statement(self):
        return self.env.ref(
            'al_construction_planner_subcontract.action_report_construction_order_statement'
        ).report_action(self)

    def action_export_construction_statement(self):
        self.ensure_one()
        data = self._construction_statement_data()
        output = io.BytesIO()
        workbook = xlsxwriter.Workbook(output, {'in_memory': True})
        sheet = workbook.add_worksheet(self.env._('Estado de cuenta')[:31])
        bold = workbook.add_format({'bold': True})
        head = workbook.add_format({'bold': True, 'bg_color': '#EEEEEE', 'border': 1})
        money = workbook.add_format({'num_format': '#,##0.00'})
        money_bold = workbook.add_format({'num_format': '#,##0.00', 'bold': True})
        datef = workbook.add_format({'num_format': 'dd/mm/yyyy'})
        sheet.write(0, 0, self.env._('Estado de cuenta · %(order)s · %(partner)s',
                                     order=self.name, partner=self.partner_id.display_name), bold)
        labels = self._construction_statement_labels()
        for col, (_key, label) in enumerate(labels):
            sheet.write(2, col, label, head)
        row_index = 3
        for row in data['rows']:
            if row['date']:
                sheet.write_datetime(row_index, 0, fields.Datetime.to_datetime(row['date']),
                                     datef)
            sheet.write(row_index, 1, row['document'])
            sheet.write(row_index, 2, row['concept'])
            for col, key in enumerate(AMOUNT_KEYS, start=3):
                sheet.write_number(row_index, col, row[key], money)
            row_index += 1
        sheet.write(row_index, 2, self.env._('Total'), bold)
        for col, key in enumerate(AMOUNT_KEYS, start=3):
            sheet.write_number(row_index, col, data['totals'][key], money_bold)
        sheet.set_column(0, 0, 12)
        sheet.set_column(1, 1, 28)
        sheet.set_column(2, 2, 60)
        sheet.set_column(3, 8, 15)
        sheet.freeze_panes(3, 0)
        workbook.close()
        # Sin documento asociado: solo lo descarga quien lo genera.
        attachment = self.env['ir.attachment'].create({
            'name': self.env._('Estado de cuenta %s.xlsx', self.name),
            'datas': base64.b64encode(output.getvalue()),
            'mimetype': 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
        })
        return {'type': 'ir.actions.act_url',
                'url': '/web/content/%s?download=true' % attachment.id, 'target': 'self'}

    def action_view_construction_progress(self):
        """CR-147: los avances de la orden por estado de valorización."""
        self.ensure_one()
        action = self.env['ir.actions.act_window']._for_xml_id(
            'al_construction_planner.action_construction_progress')
        action.update({
            'name': self.env._('Avances de %s', self.name),
            'domain': [('construction_purchase_order_id', '=', self.id)],
            'context': {'search_default_group_valuation_state': 1, 'create': False},
        })
        return action
