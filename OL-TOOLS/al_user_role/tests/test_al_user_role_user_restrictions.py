# -*- coding: utf-8 -*-
from lxml import etree

from odoo import Command
from odoo.tests import tagged

from .common import AlUserRoleCommon


@tagged('post_install', '-at_install')
class TestAlUserRoleUserRestrictions(AlUserRoleCommon):
    """Restricciones propias del usuario: las mismas opciones que un rol,
    solas (sin roles), sumadas a las de sus roles o en lugar de ellas."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.Restriction = cls.env['al.user.role.restriction']
        cls.ir_partner = cls.env['ir.model']._get('res.partner')
        cls.Menu = cls.env['ir.ui.menu']
        cls.menu_a = cls.Menu.create({'name': 'Menú A (roles)'})
        cls.menu_a_child = cls.Menu.create({'name': 'Hijo de A', 'parent_id': cls.menu_a.id})
        cls.menu_b = cls.Menu.create({'name': 'Menú B (roles)'})

    # ------------------------------------------------------------------ helpers
    def _field(self, name):
        return self.env['ir.model.fields']._get('res.partner', name)

    def _restrict(self, owner, **vals):
        key = 'user_id' if owner._name == 'res.users' else 'role_id'
        return self.Restriction.create({key: owner.id, 'model_id': self.ir_partner.id, **vals})

    def _invisible(self, fname):
        arch = etree.fromstring(
            self.env['res.partner'].with_user(self.user).get_view(view_type='form')['arch'])
        return arch.xpath(f"//field[@name='{fname}']")[0].get('invisible') == 'True'

    def _restrictions(self):
        return self.Role.with_user(self.user)._al_ui_restrictions()

    def _hidden_menus(self):
        return self.Menu.with_user(self.user)._al_role_hidden_menu_ids()

    # -------------------------------------------------------------------- tests
    def test_user_without_roles(self):
        self.assertEqual(self._restrictions(), {})
        self._restrict(self.user, hidden_field_ids=[Command.set(self._field('email').ids)])
        self.user.write({'al_block_debug': True, 'al_hidden_menu_ids': [Command.set(self.menu_a.ids)]})
        self.assertTrue(self._invisible('email'))
        self.assertTrue(self._restrictions()['block_debug'])
        self.assertEqual(self._hidden_menus(), frozenset((self.menu_a | self.menu_a_child).ids))

    def test_own_restrictions_add_to_roles(self):
        self.Line.create({'role_id': self.role_internal.id, 'user_id': self.user.id})
        self._restrict(self.role_internal, hidden_field_ids=[Command.set(self._field('email').ids)])
        self.role_internal.write({'hide_chatter': True, 'hidden_menu_ids': [Command.set(self.menu_a.ids)]})
        self._restrict(self.user, hidden_field_ids=[Command.set(self._field('phone').ids)],
                       hide_export=True)
        self.user.write({'al_readonly_all': True, 'al_hidden_menu_ids': [Command.set(self.menu_b.ids)]})
        self.assertTrue(self._invisible('email'), 'lo del rol sigue')
        self.assertTrue(self._invisible('phone'), 'lo propio se suma')
        restrictions = self._restrictions()
        self.assertTrue(restrictions['hide_chatter'])
        self.assertTrue(restrictions['readonly_all'])
        self.assertTrue(restrictions['models']['res.partner']['hide_export'])
        self.assertEqual(self._hidden_menus(),
                         frozenset((self.menu_a | self.menu_a_child | self.menu_b).ids))

    def test_own_restrictions_replace_roles(self):
        self.Line.create({'role_id': self.role_internal.id, 'user_id': self.user.id})
        self._restrict(self.role_internal, hidden_field_ids=[Command.set(self._field('email').ids)])
        self.role_internal.write({'block_debug': True, 'hidden_menu_ids': [Command.set(self.menu_a.ids)]})
        self._restrict(self.user, hidden_field_ids=[Command.set(self._field('phone').ids)])
        self.user.al_restriction_mode = 'replace'
        self.assertFalse(self._invisible('email'), 'lo del rol ya no cuenta')
        self.assertTrue(self._invisible('phone'))
        self.assertFalse(self._restrictions()['block_debug'])
        self.assertEqual(self._hidden_menus(), frozenset())
        # Los grupos siguen viniendo del rol.
        self.assertIn(self.group_user, self.user.group_ids)

    def test_own_domain_is_added(self):
        Partner = self.env['res.partner']
        partner_a = Partner.create({'name': 'Propio A'})
        partner_b = Partner.create({'name': 'Propio B'})
        both = partner_a | partner_b
        self._restrict(self.user, domain="[('name', '=', 'Propio A')]")
        self.assertEqual(Partner.with_user(self.user).search([('id', 'in', both.ids)]), partner_a)
        # Con un rol que también limita, se aplican los dos (AND).
        self.Line.create({'role_id': self.role_internal.id, 'user_id': self.user.id})
        self._restrict(self.role_internal, domain="[('name', 'like', 'Propio')]")
        self.assertEqual(Partner.with_user(self.user).search([('id', 'in', both.ids)]), partner_a)
        self.role_internal.restriction_ids.domain = "[('name', '=', 'Propio B')]"
        self.assertFalse(Partner.with_user(self.user).search([('id', 'in', both.ids)]))

    def test_cache_follows_the_user(self):
        """Dos usuarios con los mismos grupos no comparten la configuración propia."""
        other = self.user.copy({'login': 'al_otro_usuario'})
        self._restrict(self.user, hidden_field_ids=[Command.set(self._field('email').ids)])
        self.assertTrue(self._invisible('email'))
        self.assertEqual(self.Role.with_user(other)._al_ui_restrictions(), {})

    def test_copy_from_roles_then_edit(self):
        self.Line.create({'role_id': self.role_internal.id, 'user_id': self.user.id})
        self.Line.create({'role_id': self.role_contacts.id, 'user_id': self.user.id})
        for role in (self.role_internal, self.role_contacts):
            self._restrict(role, hide_delete=True, domain="[('active', '=', True)]",
                           hidden_field_ids=[Command.set((self._field('email') | self._field('phone')).ids)])
            role.write({'hide_chatter': True, 'hidden_menu_ids': [Command.set(self.menu_a.ids)]})
        self.role_contacts.restriction_ids.hidden_field_ids = self._field('email')
        self.role_internal.block_debug = True  # solo un rol: no se copia
        action = self.user.action_al_copy_role_restrictions()
        self.assertEqual(action['params']['type'], 'success')
        self.assertEqual(self.user.al_restriction_mode, 'replace')
        self.assertTrue(self.user.al_hide_chatter)
        self.assertFalse(self.user.al_block_debug)
        self.assertEqual(self.user.al_hidden_menu_ids, self.menu_a, 'solo el menú más alto')
        line = self.user.al_restriction_ids
        self.assertTrue(line.hide_delete)
        self.assertEqual(line.hidden_field_ids, self._field('email'), 'lo que tienen todos')
        self.assertEqual(line.domain, "[('active', '=', True)]")
        self.assertTrue(self._invisible('email'))
        # Ahora se edita solo en este usuario.
        line.hidden_field_ids = False
        self.assertFalse(self._invisible('email'))

    def test_copy_warns_on_different_domains(self):
        self.Line.create({'role_id': self.role_internal.id, 'user_id': self.user.id})
        self.Line.create({'role_id': self.role_contacts.id, 'user_id': self.user.id})
        self._restrict(self.role_internal, domain="[('name', '=', 'X')]")
        self._restrict(self.role_contacts, domain="[('name', '=', 'Y')]")
        action = self.user.action_al_copy_role_restrictions()
        self.assertEqual(action['params']['type'], 'warning')
        self.assertFalse(self.user.al_restriction_ids.domain)

    def test_role_from_user_takes_own_configuration(self):
        self._restrict(self.user, hide_create=True)
        self.user.write({'al_hide_chatter': True, 'al_hidden_menu_ids': [Command.set(self.menu_b.ids)]})
        wizard = self.env['al.user.role.from.user.wizard'].create({'name': 'Desde usuario', 'user_id': self.user.id})
        role = self.Role.browse(wizard.action_create_role()['res_id'])
        self.assertTrue(role.hide_chatter)
        self.assertEqual(role.hidden_menu_ids, self.menu_b)
        self.assertTrue(role.restriction_ids.hide_create)
        self.assertFalse(self.user.al_restriction_ids, 'pasó al rol')
        self.assertFalse(self.user.al_hide_chatter)
        self.assertTrue(self._restrictions()['hide_chatter'], 'ahora lo da el rol')

    def test_system_user_not_restricted(self):
        self.user.group_ids = [Command.link(self.env.ref('base.group_system').id)]
        self.user.al_readonly_all = True
        self.assertEqual(self._restrictions(), {})
