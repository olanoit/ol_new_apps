# -*- coding: utf-8 -*-
from odoo import Command, fields, models
from odoo.exceptions import UserError

from ..models.al_user_role import ROLE_FLAGS


class AlUserRoleFromUserWizard(models.TransientModel):
    """Crea un rol con los grupos actuales de un usuario y su configuración
    propia de restricciones (menús ocultos, restricciones y opciones)."""
    _name = 'al.user.role.from.user.wizard'
    _description = 'Crear rol desde un usuario'

    name = fields.Char(string='Nombre del rol', required=True)
    user_id = fields.Many2one(
        'res.users', string='Usuario', required=True,
        default=lambda self: self._default_user_id(),
    )
    assign_to_user = fields.Boolean(
        string='Asignar el rol al usuario', default=True,
        help='El usuario pasa a tener sus permisos administrados por este rol; su configuración '
             'propia de restricciones pasa al rol.',
    )

    def _default_user_id(self):
        if self.env.context.get('active_model') == 'res.users':
            return self.env.context.get('active_id')
        return False

    def action_create_role(self):
        self.ensure_one()
        if self.user_id.share:
            raise UserError(self.env._('Solo se crean roles desde usuarios internos.'))
        user = self.user_id
        role = self.env['al.user.role'].create({
            'name': self.name,
            'implied_ids': [Command.set(user.group_ids.ids)],
            'hidden_menu_ids': [Command.set(user.al_hidden_menu_ids.ids)],
            'restriction_ids': [Command.create(vals) for vals in user.al_restriction_ids.copy_data(
                {'user_id': False})],
            **{name: user['al_' + name] for name in ROLE_FLAGS},
        })
        if self.assign_to_user:
            self.env['al.user.role.line'].create({
                'role_id': role.id, 'user_id': user.id,
            })
            # Lo propio pasó al rol: se deja de mantener en dos lugares.
            user.write({
                'al_restriction_mode': 'add',
                'al_hidden_menu_ids': [Command.clear()],
                'al_restriction_ids': [Command.clear()],
                **{'al_' + name: False for name in ROLE_FLAGS},
            })
        return {
            'type': 'ir.actions.act_window',
            'name': self.env._('Rol de usuario'),
            'res_model': 'al.user.role',
            'view_mode': 'form',
            'res_id': role.id,
            'target': 'current',
        }
