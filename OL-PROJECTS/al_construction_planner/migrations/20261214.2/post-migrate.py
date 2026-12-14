# -*- coding: utf-8 -*-
"""Paquete 14 de CREVAL, CR-124: las reglas de los documentos del planificador
avisan cuando le toca a un revisor y cuando se aprueba."""
from odoo import SUPERUSER_ID, api


def migrate(cr, version):
    if not version:
        return
    env = api.Environment(cr, SUPERUSER_ID, {})
    definitions = env['tier.definition'].with_context(active_test=False).search(
        [('model', '=like', 'construction.%')])
    definitions.write({'notify_on_pending': True, 'notify_on_accepted': True})
