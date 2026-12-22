# -*- coding: utf-8 -*-
"""Función en obra de cada persona y de quién depende (paquete 23 de CREVAL,
versión 2, CR-182, punto 20). De aquí salen las listas para elegir a los
responsables de una obra."""
from odoo import Command, api, fields, models

SITE_ROLES = [
    ('operations_manager', 'Gerente de operaciones'),
    ('coordinator', 'Coordinador de obra'),
    ('resident', 'Residente de obra'),
]


class ConstructionSiteFunction(models.Model):
    _name = 'construction.site.function'
    _description = 'Función en obra'
    _order = 'sequence, id'

    name = fields.Char(string='Función', required=True, translate=True)
    sequence = fields.Integer(default=10)
    role = fields.Selection(SITE_ROLES, string='Puesto en la obra', required=True, readonly=True)
    group_id = fields.Many2one(
        'res.groups', string='Grupo que recibe', ondelete='set null',
        help='El usuario interno que recibe esta función entra a este grupo.')

    _role_unique = models.Constraint('unique(role)', 'Cada puesto de la obra tiene una función.')


class ResUsers(models.Model):
    _inherit = 'res.users'

    construction_function_ids = fields.Many2many(
        'construction.site.function', 'construction_site_function_user_rel', 'user_id',
        'function_id', string='Función en obra',
        help='Los puestos que puede ocupar en una obra. Las listas de responsables muestran '
             'solo a quien tiene la función.')
    construction_boss_id = fields.Many2one(
        'res.users', string='A cargo de', domain=[('share', '=', False)], index='btree_not_null',
        help='El residente, de su coordinador; el coordinador, de su gerente de operaciones. '
             'Cambiarlo no altera las obras ya asignadas.')

    @api.model_create_multi
    def create(self, vals_list):
        users = super().create(vals_list)
        users.filtered('construction_function_ids')._construction_function_groups()
        return users

    def write(self, vals):
        res = super().write(vals)
        if 'construction_function_ids' in vals:
            self._construction_function_groups()
        return res

    def _construction_function_groups(self):
        """El gerente de operaciones necesita su grupo para asignar y aprobar."""
        for user in self.filtered(lambda u: not u.share):
            groups = user.construction_function_ids.group_id - user.all_group_ids
            if groups:
                user.write({'group_ids': [Command.link(group.id) for group in groups]})

    # ------------------------------------------------------------------
    # Propuesta
    # ------------------------------------------------------------------
    def _construction_proposed_position(self):
        """Gancho: (funciones, jefe) que se proponen para la persona. Aquí, lo
        que hoy hace en sus obras; el puente con Empleados antepone su puesto y
        el gerente de su ficha."""
        self.ensure_one()
        Function = self.env['construction.site.function']
        sites = self.env['project.project'].search([
            ('is_construction_site', '=', True), ('is_template', '=', False), '|', '|',
            ('construction_resident_id', '=', self.id), ('user_id', '=', self.id),
            ('construction_operations_manager_id', '=', self.id)])
        roles, bosses = set(), self.env['res.users']
        for site in sites:
            if site.construction_operations_manager_id == self:
                roles.add('operations_manager')
            if site.user_id == self:
                roles.add('coordinator')
                bosses |= site.construction_operations_manager_id
            if site.construction_resident_id == self:
                roles.add('resident')
                bosses |= site.user_id or site.construction_operations_manager_id
        bosses -= self
        return (Function.search([('role', 'in', list(roles))]) if roles else Function,
                bosses if len(bosses) == 1 else self.env['res.users'])

    @api.model
    def _construction_propose_positions(self, company):
        """Llena la función y «A cargo de» de quien no los tiene. No cambia lo
        escrito. Devuelve los usuarios que cambiaron."""
        # sudo: propone sobre las obras y los usuarios de toda la compañía; lo
        # lanza quien configura la planificación de obra.
        users_sudo = self.sudo().search([
            ('company_ids', 'in', company.id), '|', ('construction_function_ids', '=', False),
            ('construction_boss_id', '=', False)])
        changed_sudo = users_sudo.browse()
        for user_sudo in users_sudo:
            functions, boss = user_sudo._construction_proposed_position()
            vals = {}
            if functions and not user_sudo.construction_function_ids:
                vals['construction_function_ids'] = [Command.set(functions.ids)]
            has_function = functions or user_sudo.construction_function_ids
            if boss and has_function and not user_sudo.construction_boss_id:
                vals['construction_boss_id'] = boss.id
            if vals:
                user_sudo.write(vals)
                changed_sudo |= user_sudo
        return changed_sudo.sudo(False)
