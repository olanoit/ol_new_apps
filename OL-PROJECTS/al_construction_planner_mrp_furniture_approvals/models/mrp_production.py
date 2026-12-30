# -*- coding: utf-8 -*-
"""El complementario no pasa por la aprobación de exceso (paquete 1.36,
M136-03): lo acepta el encargado de la planta que lo corta."""
from odoo import models


class MrpProduction(models.Model):
    _inherit = 'mrp.production'

    def _construction_refresh_versus(self):
        return super(MrpProduction, self.filtered(
            lambda p: not p.construction_is_complement))._construction_refresh_versus()
