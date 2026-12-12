# -*- coding: utf-8 -*-
"""Paquete 1.32, M132-02: se retira la autorización de la receta real. La vista
de Ajustes con su umbral se quita antes de validar las demás."""
from odoo import SUPERUSER_ID, api


def migrate(cr, version):
    env = api.Environment(cr, SUPERUSER_ID, {})
    view = env.ref('al_construction_planner_furniture.res_config_settings_view_form_real_recipe',
                   raise_if_not_found=False)
    if view:
        view.unlink()
