# -*- coding: utf-8 -*-
"""Los arrendamientos en curso pagados por adelantado devengan el interés de
las cuotas que su préstamo aún no registra (las de periodos ya cerrados no se
tocan)."""
from odoo import SUPERUSER_ID, api


def migrate(cr, version):
    env = api.Environment(cr, SUPERUSER_ID, {})
    leases = env['l10n_pe.lease'].search([('state', '=', 'running'), ('payment_timing', '=', 'advance')])
    for lease in leases:
        lease = lease.with_company(lease.company_id)
        company = lease.company_id
        lock = max(filter(None, [company.fiscalyear_lock_date, getattr(company, 'hard_lock_date', False)]),
                   default=False)
        loan_lines = {line.date: line for line in lease.loan_id.line_ids}
        done = set(lease.bill_ids.mapped('l10n_pe_lease_accrual_due'))
        lines, company_lines = [], []
        for line in lease.line_ids:
            loan_line = loan_lines.get(line.date)
            if not loan_line or line.date in done or not lease._l10n_pe_accrues(line):
                continue
            payment_move = loan_line.generated_move_ids.filtered('is_loan_payment_move')
            if payment_move.filtered(lambda m: m.state == 'posted'):
                continue
            if lock and line.date.replace(day=1) <= lock:
                continue
            lines.append(line)
            company_lines.append({'interest': loan_line.interest})
        if lines:
            lease._l10n_pe_create_accruals(lines, company_lines)
