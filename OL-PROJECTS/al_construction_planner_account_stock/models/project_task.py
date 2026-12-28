# -*- coding: utf-8 -*-
"""Paquete 30 de CREVAL, CR-222: el consumo reportado
también dicen que la partida empezó, y su inicio se cuida."""
from odoo import models


class ProjectTask(models.Model):
    _inherit = 'project.task'

    def _construction_record_days(self):
        result = super()._construction_record_days()
        # sudo: lo registrado por otros también cuenta.
        for line in self.env['construction.accrual.consumption.line'].sudo().search(
                [('state', '!=', 'cancel'), ('qty_reported', '>', 0), '|',
                 ('plan_line_id.space_task_id', 'in', self.ids),
                 '&', ('plan_line_id', '=', False), ('task_id', 'in', self.ids)]):
            result.setdefault((line.plan_line_id.space_task_id or line.task_id).id, []).append(
                line.consumption_id.cutoff_date)
        return result
