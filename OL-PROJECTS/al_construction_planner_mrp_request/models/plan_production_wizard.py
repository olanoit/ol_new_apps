# -*- coding: utf-8 -*-
from odoo import models


class ConstructionPlanProductionWizard(models.TransientModel):
    _inherit = 'construction.plan.production.wizard'

    def _replacement_picking_type(self):
        """La planta de «Reposición a planta» de Ajustes (paquete 1.36,
        M136-02)."""
        self.ensure_one()
        # sudo: la configuración de la compañía la lee el sistema.
        return self.company_id.sudo().construction_replacement_type_id.sudo(self.env.su)

    def _prepare_lines(self):
        values, notes = super()._prepare_lines()
        if self._is_replacement() and not self.picking_type_id \
                and not self._replacement_picking_type():
            notes.append(self.env._(
                'Falta la planta de las reposiciones: elígela en Ajustes › Fabricación o con '
                '«Forzar planta». Mientras tanto se usa la de cada lista de materiales.'))
        return values, notes
