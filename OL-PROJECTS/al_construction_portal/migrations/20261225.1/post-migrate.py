# -*- coding: utf-8 -*-
"""Paquete 26 de CREVAL, CR-201: la actividad «Validar avances» de lo que ya
estaba por validar en las obras con la regla encendida (la enciende la
migración del planificador). Va aquí porque el portal suma a los residentes."""
from odoo import SUPERUSER_ID, api


def migrate(cr, version):
    if not version:
        return
    env = api.Environment(cr, SUPERUSER_ID, {})
    env['construction.task.progress'].search(
        [('state', '=', 'draft')]).project_id._construction_sync_progress_activity()
