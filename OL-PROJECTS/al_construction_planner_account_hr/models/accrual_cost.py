# -*- coding: utf-8 -*-
"""Personal y coordinación en el cierre de costos del mes (CR-87)."""
from collections import defaultdict
from datetime import timedelta

from dateutil.relativedelta import relativedelta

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

    def _accrual_find_deferrals(self):
        """Paquete 10, CR-96, punto 3: los días de asistencia posteriores al
        corte dentro del mes contable, al costo por hora de cada persona,
        pasan a gastos por devengar con fecha del último día del mes y
        vuelven al gasto el día 1 (filas de «Costos posteriores al corte»)."""
        super()._accrual_find_deferrals()
        period = self.period_id
        month_end = period.cutoff_date.replace(day=1) + relativedelta(day=31)
        if period.cutoff_date >= month_end:
            return
        Labor = self.env['construction.accrual.labor']
        labor = period._accrual_labor(create=False) or Labor.new({'period_id': period.id})
        previous = labor._accrual_previous_rates() if labor.id else {}
        treatments = labor._accrual_treatments()
        Employee_sudo = self.env['hr.employee'].sudo()
        Deferral_sudo = self.env['construction.accrual.cost.deferral'].sudo()
        currency = self.company_id.currency_id
        rates = {}
        rows = []
        for project in period._accrual_sites():
            hours = labor._accrual_attendance_hours(
                project, period.cutoff_date + timedelta(days=1), month_end)
            by_employee = defaultdict(float)
            for (employee_id, _day), value in hours.items():
                by_employee[employee_id] += value
            for employee_id, value in by_employee.items():
                employee = Employee_sudo.browse(employee_id)
                if treatments.get(employee.job_id.id, 'attendance') == 'none':
                    continue
                if employee_id not in rates:
                    rates[employee_id] = labor._accrual_rate(employee, previous)[0]
                amount = currency.round(value * rates[employee_id])
                if not amount:
                    continue
                rows.append({
                    'closing_id': self.id, 'project_id': project.id, 'amount': amount,
                    'selected': True,
                    'name': self.env._('Asistencia posterior al corte · %(person)s · %(hours)s h',
                                       person=employee.name,
                                       hours=('%.2f' % value).rstrip('0').rstrip('.'))})
        if rows:
            Deferral_sudo.create(rows)
