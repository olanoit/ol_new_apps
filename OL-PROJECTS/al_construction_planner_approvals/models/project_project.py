# -*- coding: utf-8 -*-
from odoo import models


class ProjectProject(models.Model):
    _inherit = 'project.project'

    def _construction_responsible_replaced(self, field_name, previous, user):
        """CR-183, punto 9: lo pendiente en Aprobaciones pasa a la persona
        nueva."""
        super()._construction_responsible_replaced(field_name, previous, user)
        # sudo: solicitudes de otras personas; las mueve el sistema.
        for request_sudo in self.env['approval.request'].sudo().search([
                ('construction_project_id', '=', self.id), ('request_status', '=', 'pending')]):
            origin = request_sudo._construction_origin()
            if origin:
                origin.invalidate_recordset()
                request_sudo._construction_reassign_roles(origin)
