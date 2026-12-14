# -*- coding: utf-8 -*-
"""Paquete 15 de CREVAL, CR-127: los requerimientos de obra en borrador toman el
plan vigente de su obra (antes quedaban con el que había al crearlos)."""
from odoo import SUPERUSER_ID, api


def migrate(cr, version):
    env = api.Environment(cr, SUPERUSER_ID, {})
    drafts = env['construction.material.request'].search([
        ('state', '=', 'draft'), ('request_type', '!=', 'internal'), ('project_id', '!=', False)])
    drafts.project_id._construction_refresh_draft_requests(notify=False)
