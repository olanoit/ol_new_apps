# -*- coding: utf-8 -*-
"""Paquete 14 de CREVAL, CR-124: la obra de las revisiones que ya existían. Se
calculó al crear la columna, cuando los modelos de los puentes (tareo, consumo,
valorización) todavía no estaban cargados, y quedó vacía."""
from odoo import SUPERUSER_ID, api


def migrate(cr, version):
    if not version:
        return
    env = api.Environment(cr, SUPERUSER_ID, {})
    reviews = env['tier.review'].search([
        ('model', '=like', 'construction.%'), ('construction_project_id', '=', False)])
    env.add_to_compute(reviews._fields['construction_project_id'], reviews)
    reviews.flush_recordset(['construction_project_id'])
