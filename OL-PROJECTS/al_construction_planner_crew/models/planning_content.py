# -*- coding: utf-8 -*-
"""Paquete 24 de CREVAL, CR-185: una partida de personal propio con cuadrilla
asignada tiene completa su mano de obra."""
from odoo import models


class ProjectProject(models.Model):
    _inherit = 'project.project'

    def _construction_content_crew(self, task_ids):
        # sudo: solo se comprueba que haya turnos, no de quién son.
        return super()._construction_content_crew(task_ids) | {
            task.id for task, in self.env['planning.slot'].sudo()._read_group(
                [('construction_task_id', 'in', task_ids)], ['construction_task_id'])}
