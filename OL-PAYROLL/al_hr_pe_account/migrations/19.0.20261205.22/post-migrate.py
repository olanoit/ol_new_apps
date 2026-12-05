# -*- coding: utf-8 -*-
"""Concilia la provisión revertida en los asientos de CTS y gratificación
ya contabilizados."""
from odoo import SUPERUSER_ID, api


def migrate(cr, version):
    env = api.Environment(cr, SUPERUSER_ID, {})
    Param = env['hr.main.parameter']
    for record in env['hr.cts'].search([('account_move_id.state', '=', 'posted')]):
        param = Param.get_main_parameter(record.company_id)
        record._reconcile_reverted_provisions(
            record.account_move_id, param.cts_haber_account_id,
            *record._cts_semester_range())
    for record in env['hr.gratification'].search([('account_move_id.state', '=', 'posted')]):
        param = Param.get_main_parameter(record.company_id)
        record._reconcile_reverted_provisions(
            record.account_move_id,
            param.grati_haber_account_id | param.boni_haber_account_id,
            *record._grati_semester_range())
