# -*- coding: utf-8 -*-
"""Asignar responsables a varias obras a la vez (paquete 23, CR-182)."""
from odoo import fields, models
from odoo.exceptions import UserError


class ConstructionAssignResponsiblesWizard(models.TransientModel):
    _name = 'construction.assign.responsibles.wizard'
    _description = 'Asignar responsables de la obra'

    project_ids = fields.Many2many(
        'project.project', string='Obras', domain=[('is_construction_site', '=', True)])
    resident_id = fields.Many2one('res.users', string='Residente de obra')
    coordinator_id = fields.Many2one(
        'res.users', string='Coordinador de obra', domain=[('share', '=', False)])
    operations_manager_id = fields.Many2one(
        'res.users', string='Gerente de operaciones',
        domain=lambda self: self.env['project.project']._construction_operations_manager_domain())

    def action_apply(self):
        """Escribe solo lo que se eligió; el permiso lo valida cada obra."""
        self.ensure_one()
        vals = {name: user.id for name, user in (
            ('construction_resident_id', self.resident_id),
            ('user_id', self.coordinator_id),
            ('construction_operations_manager_id', self.operations_manager_id)) if user}
        sites = self.project_ids.filtered('is_construction_site')
        if not vals or not sites:
            raise UserError(self.env._('Elija al menos una obra y un responsable.'))
        sites.write(vals)
        return {'type': 'ir.actions.client', 'tag': 'soft_reload'}
