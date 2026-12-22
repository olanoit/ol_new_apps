# -*- coding: utf-8 -*-
"""Paquete 24 de CREVAL, CR-185: una partida de personal propio con cuadrilla
asignada tiene completa su mano de obra."""
from odoo import models


class ProjectProject(models.Model):
    _inherit = 'project.project'

    def _construction_content_rows(self, plan):
        rows = super()._construction_content_rows(plan)
        waiting = [row['key'] for row in rows if row['mode'] == 'own' and not row['labor']]
        if waiting:
            # sudo: solo se comprueba que haya turnos, no de quién son.
            crewed = {task.id for task, in self.env['planning.slot'].sudo()._read_group(
                [('construction_task_id', 'in', waiting)], ['construction_task_id'])}
            for row in rows:
                row['labor'] = row['labor'] or row['key'] in crewed
        return rows
