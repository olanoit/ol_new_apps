# -*- coding: utf-8 -*-
"""Contratista que una línea del plan ya no cambia (paquete 24 de CREVAL,
CR-189)."""
from odoo import models


class ConstructionResourcePlanLine(models.Model):
    _inherit = 'construction.resource.plan.line'

    def _construction_held_partner(self):
        """Gancho: el proveedor que tiene la línea por una orden ya emitida; el
        puente de contratas lo responde."""
        self.ensure_one()
        return self.env['res.partner']
