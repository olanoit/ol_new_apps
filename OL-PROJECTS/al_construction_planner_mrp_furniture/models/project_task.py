# -*- coding: utf-8 -*-
from odoo import models


class ProjectTask(models.Model):
    _inherit = 'project.task'

    def write(self, vals):
        res = super().write(vals)
        if vals.get('construction_measured'):
            # Paquete 1.26, M126-11: con todo medido, falta cargar el despiece.
            # sudo: el supervisor que marca el ambiente no lee los requerimientos.
            requests_sudo = self.env['construction.manufacturing.request'].sudo().search([
                ('space_task_ids', 'in', self.ids), ('is_global', '=', True),
                ('breakdown_date', '=', False)])
            requests_sudo._check_measured_spaces()
        if 'construction_unit_state' in vals:
            # Paquete 1.34, M134-06: el módulo recibido, instalado o entregado
            # mueve la etapa de obra del requerimiento de su mueble.
            spaces = self.mapped('construction_space_task_id')
            if spaces:
                # sudo: la obra que registra el avance no lee los requerimientos.
                Request_sudo = self.env['construction.manufacturing.request'].sudo()
                requests_sudo = Request_sudo.search([
                    ('space_task_ids', 'in', spaces.ids), ('is_global', '=', True)])
                for name in ('board_stage', 'board_stage_id'):
                    self.env.add_to_compute(Request_sudo._fields[name], requests_sudo)
        return res
