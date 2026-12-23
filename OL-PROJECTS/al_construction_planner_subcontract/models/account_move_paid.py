# -*- coding: utf-8 -*-
"""Paquete 25 de CREVAL, CR-194: «Pagado» de una factura, con una sola regla.

En Odoo 19 un pago sin cuenta de tránsito no tiene asiento: la factura pasa a
«En proceso de pago» y conserva su saldo (``amount_residual``) hasta que el
extracto del banco se concilia con ella. El importe registrado está en el pago
(``account.payment``), enlazado a la factura en ``matched_payment_ids``.

La regla vive en una consulta porque la usan dos lectores: el resumen de
valorizaciones, que es una consulta y agrupa en la base, y
``_construction_paid_amounts``, que leen el valorizado, los saldos de la orden
y su estado de cuenta."""
from odoo import api, models
from odoo.tools import SQL


class AccountMove(models.Model):
    _inherit = 'account.move'

    @api.model
    def _construction_paid_query(self, moves):
        """Consulta ``(move_id, paid)`` con lo pagado de las facturas
        publicadas cuyo id da ``moves`` (un SQL), en su moneda y con signo: una
        nota de crédito resta.

        Pagado = lo conciliado (total menos saldo) + los pagos sin asiento en
        proceso + los ya marcados como pagados que el banco aún no concilió,
        sin pasar del total. Un pago que cubre varias facturas se reparte por
        vencimiento, como lo hace la conciliación bancaria."""
        return SQL("""
            WITH target AS (
                SELECT m.id, m.move_type, m.amount_total, m.amount_residual
                  FROM account_move m
                 WHERE m.state = 'posted' AND m.id IN (%(moves)s)
            ), linked AS (
                SELECT rel.invoice_id, p.id AS payment_id, p.state, p.payment_type, p.amount,
                       p.currency_id, p.amount_company_currency_signed
                  FROM account_move__account_payment rel
                  JOIN account_payment p ON p.id = rel.payment_id
                 WHERE p.move_id IS NULL AND p.state IN ('in_process', 'paid')
                   AND rel.payment_id IN (
                        SELECT payment_id FROM account_move__account_payment
                         WHERE invoice_id IN (SELECT id FROM target))
            ), bank AS (
                SELECT line.move_id, SUM(part.amount) AS amount
                  FROM (SELECT credit_move_id AS line_id, debit_move_id AS other_id,
                               credit_amount_currency AS amount
                          FROM account_partial_reconcile
                         UNION ALL
                        SELECT debit_move_id, credit_move_id, debit_amount_currency
                          FROM account_partial_reconcile) part
                  JOIN account_move_line line ON line.id = part.line_id
                  JOIN account_move_line other ON other.id = part.other_id
                  JOIN account_move other_move ON other_move.id = other.move_id
                 WHERE other_move.statement_line_id IS NOT NULL
                   AND line.move_id IN (SELECT invoice_id FROM linked)
                 GROUP BY line.move_id
            ), due AS (
                SELECT l.invoice_id, l.payment_id, l.state, m.invoice_date_due,
                       CASE WHEN (m.move_type IN ('in_invoice', 'in_receipt', 'out_refund'))
                                 = (l.payment_type = 'outbound') THEN 1 ELSE -1 END AS side,
                       m.amount_residual + CASE WHEN l.state = 'paid'
                           THEN COALESCE(bank.amount, 0) ELSE 0 END AS amount_due,
                       CASE WHEN l.currency_id = m.currency_id THEN l.amount
                            ELSE ABS(l.amount_company_currency_signed) * m.amount_total
                                 / NULLIF(ABS(m.amount_total_signed), 0) END AS payment_amount
                  FROM linked l
                  JOIN account_move m ON m.id = l.invoice_id
                  LEFT JOIN bank ON bank.move_id = m.id
            ), shared AS (
                SELECT invoice_id, state,
                       CASE WHEN side = -1 THEN amount_due
                            ELSE LEAST(amount_due, GREATEST(payment_amount - COALESCE(
                                SUM(side * amount_due) OVER (
                                    PARTITION BY payment_id
                                    ORDER BY side, invoice_date_due, invoice_id
                                    ROWS BETWEEN UNBOUNDED PRECEDING AND 1 PRECEDING), 0), 0))
                            END AS amount
                  FROM due
            ), pending AS (
                SELECT invoice_id,
                       COALESCE(SUM(amount) FILTER (WHERE state = 'in_process'), 0) AS in_process,
                       COALESCE(SUM(amount) FILTER (WHERE state = 'paid'), 0) AS done
                  FROM shared GROUP BY invoice_id
            )
            SELECT t.id AS move_id,
                   ROUND((CASE WHEN t.move_type IN ('in_refund', 'out_refund') THEN -1 ELSE 1 END
                    * LEAST(t.amount_total,
                            t.amount_total - t.amount_residual + COALESCE(pending.in_process, 0)
                            + GREATEST(COALESCE(pending.done, 0) - COALESCE(bank.amount, 0), 0)
                      ))::numeric, 6) AS paid
              FROM target t
              LEFT JOIN pending ON pending.invoice_id = t.id
              LEFT JOIN bank ON bank.move_id = t.id
        """, moves=moves)

    def _construction_paid_amounts(self):
        """``{factura: pagado}`` con la regla única. Las que no están
        publicadas no tienen pagado."""
        if not self.ids:
            return {}
        self.env['account.move'].flush_model([
            'state', 'move_type', 'amount_total', 'amount_residual', 'amount_total_signed',
            'invoice_date_due', 'currency_id', 'statement_line_id'])
        self.env['account.payment'].flush_model([
            'state', 'move_id', 'amount', 'currency_id', 'payment_type',
            'amount_company_currency_signed'])
        self.env['account.partial.reconcile'].flush_model()
        rows = dict(self.env.execute_query(self._construction_paid_query(
            SQL('SELECT unnest(%s)', list(self.ids)))))
        return {move: move.currency_id.round(float(rows[move.id])) if move.id in rows else 0.0
                for move in self}
