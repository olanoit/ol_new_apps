# -*- coding: utf-8 -*-
"""Asignar responsables a varias obras a la vez (paquete 23, CR-182)."""
from odoo import api, fields, models
from odoo.exceptions import UserError
from odoo.fields import Domain

from ..models.construction_responsibles import ASSIGN_MANAGER_GROUP, VACANT_FIELD, WORK_FORMS


class ConstructionAssignResponsiblesWizard(models.TransientModel):
    _name = 'construction.assign.responsibles.wizard'
    _description = 'Asignar responsables de la obra'

    project_ids = fields.Many2many(
        'project.project', string='Obras', domain=[('is_construction_site', '=', True)])
    work_form = fields.Selection(WORK_FORMS, string='Forma de trabajo')
    resident_id = fields.Many2one('res.users', string='Residente de obra')
    coordinator_id = fields.Many2one('res.users', string='Coordinador de obra')
    operations_manager_id = fields.Many2one('res.users', string='Gerente de operaciones')
    everyone = fields.Boolean(
        string='Ver a los de otros equipos',
        help='Suma a las listas a quien tiene la función y no está a cargo de los responsables '
             'de estas obras.')
    can_assign_manager = fields.Boolean(compute='_compute_domains')
    resident_domain = fields.Binary(compute='_compute_domains')
    coordinator_domain = fields.Binary(compute='_compute_domains')
    manager_domain = fields.Binary(compute='_compute_domains')

    @api.depends('project_ids', 'work_form', 'coordinator_id', 'operations_manager_id', 'everyone')
    @api.depends_context('uid')
    def _compute_domains(self):
        """Las listas de cada obra con lo que se está eligiendo; con varias
        obras, quien sirve a todas."""
        for wizard in self:
            wizard.can_assign_manager = self.env.user.has_group(ASSIGN_MANAGER_GROUP)
            lists = {'resident': Domain.TRUE, 'coordinator': Domain.TRUE,
                     'operations_manager': Domain.TRUE}
            for project in wizard.project_ids._origin.filtered('is_construction_site'):
                site = project.new({
                    'is_construction_site': True, 'company_id': project.company_id.id,
                    'construction_work_form': wizard.work_form or project.construction_work_form,
                    'user_id': (wizard.coordinator_id or project.user_id).id,
                    'construction_operations_manager_id': (
                        wizard.operations_manager_id
                        or project.construction_operations_manager_id).id})
                for role in lists:
                    lists[role] &= site._construction_people_domain(role, wizard.everyone)
            wizard.resident_domain = list(lists['resident'])
            wizard.coordinator_domain = list(lists['coordinator'])
            wizard.manager_domain = list(lists['operations_manager'])

    @api.onchange('work_form')
    def _onchange_work_form(self):
        if self.work_form == 'no_coordinator':
            self.coordinator_id = False
        elif self.work_form == 'coordinator_executes':
            self.resident_id = False

    def action_apply(self):
        """Escribe solo lo que se eligió; el permiso lo valida cada obra."""
        self.ensure_one()
        vals = {name: user.id for name, user in (
            ('construction_resident_id', self.resident_id),
            ('user_id', self.coordinator_id),
            ('construction_operations_manager_id', self.operations_manager_id)) if user}
        if self.work_form:
            vals.pop(VACANT_FIELD.get(self.work_form), None)
            vals['construction_work_form'] = self.work_form
        sites = self.project_ids.filtered('is_construction_site')
        if not vals or not sites:
            raise UserError(self.env._('Elija al menos una obra y un responsable.'))
        sites.write(vals)
        return {'type': 'ir.actions.client', 'tag': 'soft_reload'}
