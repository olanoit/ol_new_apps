# -*- coding: utf-8 -*-
"""Paquete 10 de CREVAL, CR-92, punto 1.5: el nivel «Consumo de obra:
gerencia» pasa al grupo «Requerimientos de obra: gerencia de operaciones»
cuando la base lo tiene y la definición sigue con la jefatura de proyectos
(la definición es noupdate: la actualización no la cambia)."""
from odoo import SUPERUSER_ID, api


def migrate(cr, version):
    env = api.Environment(cr, SUPERUSER_ID, {})
    tier = env.ref('al_construction_planner_account_stock.tier_consumption_management',
                   raise_if_not_found=False)
    operations = env.ref('al_construction_material_request.group_construction_operations_manager',
                         raise_if_not_found=False)
    head = env.ref('al_construction_planner.group_planner_project_head', raise_if_not_found=False)
    if tier and operations and tier.reviewer_group_id == head:
        tier.reviewer_group_id = operations
