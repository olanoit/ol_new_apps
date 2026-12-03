# -*- coding: utf-8 -*-
"""Activa «Contabilizar solo por lote» donde ya se trabajaba así: hay diario
del asiento de lote y ninguna estructura peruana tiene diario, de modo que el asiento
estándar no se generaba. Las demás compañías siguen igual."""
from odoo import SUPERUSER_ID, api


def migrate(cr, version):
    env = api.Environment(cr, SUPERUSER_ID, {'active_test': False})
    structures = env['hr.payroll.structure'].search([('country_id.code', '=', 'PE')])
    for param in env['hr.main.parameter'].search([('move_journal_id', '!=', False)]):
        if not structures.with_company(param.company_id).journal_id:
            param.move_batch_only = True
