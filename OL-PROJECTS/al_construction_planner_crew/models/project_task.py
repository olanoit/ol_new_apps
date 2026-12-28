# -*- coding: utf-8 -*-
"""Paquete 30 de CREVAL, CR-222: los jornales y las horas
también dicen que la partida empezó, y su inicio se cuida."""
from odoo import fields, models


class ProjectTask(models.Model):
    _inherit = 'project.task'

    def _construction_record_days(self):
        result = super()._construction_record_days()
        # sudo: lo registrado por otros también cuenta.
        for line, task, day in self.env['construction.crew.day'].sudo()._read_group(
                [('kind', '=', 'executed'), '|', ('plan_line_id.space_task_id', 'in', self.ids),
                 '&', ('plan_line_id', '=', False), ('task_id', 'in', self.ids)],
                ['plan_line_id', 'task_id', 'date:day']):
            result.setdefault((line.space_task_id or task).id, []).append(
                fields.Date.to_date(day))
        for task, day in self.env['account.analytic.line'].sudo()._read_group(
                [('task_id', 'in', self.ids), ('employee_id', '!=', False)],
                ['task_id', 'date:day']):
            result.setdefault(task.id, []).append(fields.Date.to_date(day))
        return result
