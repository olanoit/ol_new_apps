# -*- coding: utf-8 -*-
from odoo import models


class ResUsers(models.Model):
    _inherit = 'res.users'

    def _construction_department_head(self, company):
        """El jefe de quien pide: el responsable de su departamento y, si es
        la misma persona, su superior en Empleados. Vacío si no hay."""
        self.ensure_one()
        head = self.env['res.users']
        if 'employee_ids' in self._fields:
            # sudo: el solicitante no lee las fichas de empleado de otros; solo
            # se busca el usuario del jefe de su departamento.
            employee_sudo = self.sudo().employee_ids.filtered(
                lambda e: e.company_id == company)[:1]
            head = employee_sudo.department_id.manager_id.user_id.sudo(False)
            if head == self:
                head = employee_sudo.parent_id.user_id.sudo(False)
        return head
