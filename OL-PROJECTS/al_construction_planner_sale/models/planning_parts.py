# -*- coding: utf-8 -*-
"""Paquete 1.30, M130-01: la venta confirmada de la obra aprueba su
alcance."""
from odoo import models

from odoo.addons.al_construction_planner.models.construction_planning_parts import APPROVED


class ProjectProject(models.Model):
    _inherit = 'project.project'

    def _construction_planning_element_states(self, elements, plans):
        states = super()._construction_planning_element_states(elements, plans)
        # sudo: quien mira la planificación quizá no lee ventas; solo se
        # pregunta si la venta de la obra está confirmada.
        project_sudo = self.sudo()
        if project_sudo.construction_sale_order_id.state == 'sale':
            self._construction_raise_state(states, 'scope', elements.ids, APPROVED)
        return states
