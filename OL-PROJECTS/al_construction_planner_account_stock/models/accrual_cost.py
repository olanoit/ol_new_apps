# -*- coding: utf-8 -*-
"""Materiales en el cierre de costos del mes (CR-87): lo aprobado por los
reportes de consumo y lo calculado de los reportes sin aprobar, que el
cierre devenga con reversión (CR-76, punto 8)."""
from collections import defaultdict

from odoo import models
from odoo.exceptions import UserError


class ConstructionAccrualCostClosing(models.Model):
    _inherit = 'construction.accrual.cost.closing'

    def _accrual_cost_sources(self, project):
        rows = super()._accrual_cost_sources(project)
        reports = self.period_id._accrual_consumptions().filtered(
            lambda r: r.project_id == project)
        for report in reports:
            approved = report.state == 'approved'
            for line in report.line_ids.filtered(lambda l: not l.unplanned or l.treatment in
                                                 ('replace', 'complement')):
                amount = line.amount_reported if approved else line.amount_calculated
                if amount:
                    rows.append({'source': 'materials',
                                 'origin': 'approved' if approved else 'calculated',
                                 'amount': amount, 'task_id': line.task_id.id,
                                 'name': line.product_id.display_name})
        return rows

    def _accrual_entry_lines(self):
        result = super()._accrual_entry_lines()
        lines = self._accrual_consumption_lines()
        if lines:
            result[self.env._('consumo calculado')] = (lines, True)
        return result

    def _accrual_consumption_lines(self):
        """Consumo calculado de los reportes sin aprobar: gasto de consumo de
        la categoría (con la analítica de la partida) contra la cuenta de
        valoración del inventario; se revierte el primer día del mes
        siguiente, cuando el periodo siguiente registra lo aprobado."""
        reports = self.period_id._accrual_consumptions().filtered(lambda r: r.state != 'approved')
        lines, credits = [], defaultdict(float)
        currency = self.company_id.currency_id
        for report in reports:
            for line in report.line_ids.filtered(lambda l: l.amount_calculated and not l.unplanned):
                product = line.product_id.product_tmpl_id.with_company(self.company_id)
                category = product.categ_id
                expense = category.l10n_pe_consumption_account_id \
                    if category and 'l10n_pe_consumption_account_id' in category._fields else False
                expense = expense or report.consumption_location_id.valuation_account_id
                # La cuenta de valoración con los valores por defecto de Odoo
                # (categoría, su valor por defecto o la de la compañía).
                stock = product._get_product_accounts().get('stock_valuation')
                if not (expense and stock):
                    raise UserError(self.env._(
                        '%s no tiene cuenta de consumo o de valoración del inventario.',
                        line.product_id.display_name))
                lines.append({'name': self.env._('Consumo calculado: %s', line.product_id.name),
                              'account_id': expense.id, 'debit': line.amount_calculated,
                              'analytic_distribution': line._accrual_distribution()})
                credits[stock] += line.amount_calculated
        for account, amount in credits.items():
            lines.append({'name': self.env._('Materiales consumidos por aprobar'),
                          'account_id': account.id, 'credit': currency.round(amount)})
        return lines
