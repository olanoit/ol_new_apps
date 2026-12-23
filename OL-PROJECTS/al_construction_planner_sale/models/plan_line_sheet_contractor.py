# -*- coding: utf-8 -*-
"""De dónde salió el contratista de una línea del plan (paquete 24 de CREVAL,
CR-189): el que puso la hoja se quita vaciándolo en la hoja; el que se asignó
en el plan, no."""
from odoo import fields, models


class ConstructionResourcePlanLine(models.Model):
    _inherit = 'construction.resource.plan.line'

    sheet_partner_id = fields.Many2one(
        'res.partner', string='Contratista de la hoja', readonly=True,
        help='El contratista que puso la hoja de planificación. Si la línea tiene otro, se '
             'asignó en el plan.')

    def _construction_partner_from_sheet(self):
        """Si el contratista de la línea lo puso la hoja."""
        self.ensure_one()
        return bool(self.partner_id) and self.partner_id == self.sheet_partner_id
