# -*- coding: utf-8 -*-
from odoo import SUPERUSER_ID, api


def migrate(cr, version):
    """La categoría de ventas de cada compañía pasa a la tabla de rutas."""
    env = api.Environment(cr, SUPERUSER_ID, {})
    env['construction.approval.route']._sale_approval_routes_from_categories()
