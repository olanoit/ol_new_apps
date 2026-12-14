# -*- coding: utf-8 -*-
"""Paquete 14 de CREVAL, CR-124: lo que ya espera a un revisor entra a su
bandeja con su actividad. Al final: necesita los modelos de todos los puentes."""
from odoo import SUPERUSER_ID, api


def migrate(cr, version):
    if not version:
        return
    env = api.Environment(cr, SUPERUSER_ID, {})
    env['tier.review'].search([
        ('model', '=like', 'construction.%'), ('status', 'in', ('waiting', 'pending')),
    ])._construction_sync_todo()
