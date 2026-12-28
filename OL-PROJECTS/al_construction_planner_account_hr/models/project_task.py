# -*- coding: utf-8 -*-
"""Paquete 30 de CREVAL, CR-222: las horas del tareo de obra
también dicen que la partida empezó, y su inicio se cuida."""
from odoo import models


class ProjectTask(models.Model):
    _inherit = 'project.task'

    def _construction_record_days(self):
        result = super()._construction_record_days()
        # sudo: lo registrado por otros también cuenta.
        for row in self.env['construction.site.timesheet.partida'].sudo().search(
                [('plan_line_id.space_task_id', 'in', self.ids), ('hours', '>', 0),
                 ('timesheet_id.state', '!=', 'cancel')]):
            # El reparto es por periodo: cuenta el último día que la persona trabajó.
            days = row.timesheet_id.line_ids.filtered(
                lambda line, row=row: line.employee_id == row.employee_id and line.hours).mapped('date')
            result.setdefault(row.plan_line_id.space_task_id.id, []).append(
                max(days, default=row.timesheet_id.date_to))
        return result
