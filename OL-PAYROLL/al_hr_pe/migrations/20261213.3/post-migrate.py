# -*- coding: utf-8 -*-
"""Lotes creados desde el diálogo de Odoo 20 sin «Periodo»: toman el periodo
que contiene sus fechas (PLAME y beneficios lo necesitan)."""

from odoo import SUPERUSER_ID, api


def migrate(cr, version):
    env = api.Environment(cr, SUPERUSER_ID, {})
    Period = env['hr.period']
    runs = env['hr.payslip.run'].search([
        ('periodo_id', '=', False), ('date_start', '!=', False)])
    for run in runs:
        period = Period._get_period_for_payslip(run.company_id, run.date_start, run.date_end)
        if period:
            run.periodo_id = period
