# -*- coding: utf-8 -*-
from odoo import models


class ProjectProject(models.Model):
    _inherit = 'project.project'

    def _construction_refresh_draft_requests(self, notify=True):
        """Paquete 15, CR-127: al aprobarse un plan, o al dejar de estar
        vigente, los requerimientos de obra en borrador toman el que
        corresponde."""
        if not self:
            return
        # sudo: lo corre el sistema; quien aprueba el plan puede no tener
        # permiso sobre los requerimientos.
        self.env['construction.material.request'].sudo().search([
            ('project_id', 'in', self.ids), ('state', '=', 'draft'),
            ('request_type', '!=', 'internal'),
        ])._construction_sync_open_plan(notify=notify)
