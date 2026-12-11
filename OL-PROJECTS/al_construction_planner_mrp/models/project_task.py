# -*- coding: utf-8 -*-
from odoo import api, models


class ProjectTask(models.Model):
    _inherit = 'project.task'

    def _construction_space_label(self):
        """Paquete 1.28, M128-11: «401 · Cocina · COCINA07». En construcción
        por partidas el nivel con etapas no tiene departamento ni tipología y
        queda solo su nombre."""
        self.ensure_one()
        typology = self.construction_typology_id
        return ' · '.join(filter(None, [
            self.construction_apartment_task_id.name, self.name,
            typology.code or typology.name]))

    @api.depends_context('construction_space_label')
    def _compute_display_name(self):
        super()._compute_display_name()
        if not self.env.context.get('construction_space_label'):
            return
        for task in self.filtered(lambda t: t.construction_level == 'space'):
            task.display_name = task._construction_space_label()
