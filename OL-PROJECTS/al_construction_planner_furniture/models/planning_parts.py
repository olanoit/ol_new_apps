# -*- coding: utf-8 -*-
"""Paquete 1.30, M130-01: en mobiliario, la lista de materiales de la
tipología es la parte Materiales del mueble (de ella salen las líneas de
material del plan y los componentes de la orden de fabricación)."""
from odoo import models

from odoo.addons.al_construction_planner.models.construction_planning_parts import (
    APPROVED, LOADED,
)
from odoo.addons.al_construction_planner.models.construction_resource_plan import OPEN_STATES


class ProjectProject(models.Model):
    _inherit = 'project.project'

    def _construction_planning_element_states(self, elements, plans):
        states = super()._construction_planning_element_states(elements, plans)
        # Paquete 1.30, M130-04: la estructura creada sin receta no trae materiales.
        with_bom = elements.filtered(lambda t: t.construction_typology_id.bom_id
                                     and not t.construction_typology_id.construction_structure_empty)
        if with_bom:
            level = APPROVED if plans.filtered(lambda p: p.state in OPEN_STATES) else LOADED
            self._construction_raise_state(states, 'materials', with_bom.ids, level)
        return states
