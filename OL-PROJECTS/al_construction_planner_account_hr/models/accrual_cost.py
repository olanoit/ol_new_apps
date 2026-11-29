# -*- coding: utf-8 -*-
"""Personal y coordinación en el cierre de costos del mes (CR-87)."""
from odoo import models


class ConstructionAccrualCostClosing(models.Model):
    _inherit = 'construction.accrual.cost.closing'

    def _accrual_cost_sources(self, project):
        rows = super()._accrual_cost_sources(project)
        labor = self.period_id._accrual_labor(create=False)
        if not labor:
            return rows
        for line in labor.line_ids.filtered(lambda l: l.project_id == project):
            total = line.hours_total
            for part in line.partida_ids:
                share = part.hours / total if total else 0.0
                for origin, amount in (('approved', line.amount_approved * share),
                                       ('calculated', line.amount_calculated * share)):
                    if amount:
                        rows.append({'source': 'labor', 'origin': origin, 'amount': amount,
                                     'task_id': part.task_id.id,
                                     'name': line.employee_id.name})
        for row in labor.distribution_ids.filtered(lambda r: r.project_id == project):
            rows.append({'source': 'coordination', 'origin': 'approved', 'amount': row.amount})
        return rows
