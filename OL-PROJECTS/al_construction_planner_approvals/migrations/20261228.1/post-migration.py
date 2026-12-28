# -*- coding: utf-8 -*-
"""Paquete 30 de CREVAL, CR-226: los dos tramos de «Partida del catálogo» en las
compañías que ya usan la tabla de rutas."""
from odoo import SUPERUSER_ID, api


def migrate(cr, version):
    env = api.Environment(cr, SUPERUSER_ID, {})
    env['construction.approval.route']._construction_create_partida_routes(
        env['res.company'].search([]))
