# -*- coding: utf-8 -*-
"""Unidad de una partida global: se mide una vez (paquete 30, CR-221)."""
from odoo import api, fields, models

from .construction_partida import normalize_name

GLOBAL_NAMES = ('global', 'glb', 'gbl')


class UomUom(models.Model):
    _inherit = 'uom.uom'

    construction_is_global = fields.Boolean(
        string='Unidad global', compute='_compute_construction_is_global', store=True,
        readonly=False,
        help='Las partidas con esta unidad entran al presupuesto con metrado 1. Se propone por '
             'el nombre de la unidad y se puede cambiar.')

    @api.depends('name')
    def _compute_construction_is_global(self):
        for uom in self:
            uom.construction_is_global = normalize_name(uom.name) in GLOBAL_NAMES
