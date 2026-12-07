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
        return res
