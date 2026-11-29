# -*- coding: utf-8 -*-
"""Contratas en el cierre de costos del mes (CR-87)."""
from odoo import models


class ConstructionAccrualCostClosing(models.Model):
    _inherit = 'construction.accrual.cost.closing'

    def _accrual_cost_sources(self, project):
        rows = super()._accrual_cost_sources(project)
        record = self.period_id._accrual_contracts(create=False)
        for line in record.line_ids.filtered(lambda l: l.project_id == project):
            for origin, amount in (('approved', line.amount_valued),
                                   ('calculated', line.amount_after)):
                if amount:
                    rows.append({'source': 'contracts', 'origin': origin, 'amount': amount,
                                 'task_id': line.task_id.id, 'name': line.order_id.name})
        return rows
