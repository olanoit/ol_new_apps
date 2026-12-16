# -*- coding: utf-8 -*-
"""Paquete 19 de CREVAL, CR-158: el título de cada valorizado lleva su
periodo."""
from odoo import SUPERUSER_ID, api


def migrate(cr, version):
    env = api.Environment(cr, SUPERUSER_ID, {})
    settlements = env['construction.contract.settlement'].with_context(
        active_test=False).search([('uses_terms', '=', True)])
    if settlements:
        env.add_to_compute(settlements._fields['title'], settlements)
        settlements.flush_recordset(['title'])
