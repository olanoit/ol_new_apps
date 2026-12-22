# -*- coding: utf-8 -*-
"""Paquete 23 de CREVAL, CR-182, criterio 8: el residente de la obra y el del
portal son el mismo dato. Datos ficticios."""
from odoo.exceptions import UserError
from odoo.tests import TransactionCase, new_test_user, tagged


@tagged('post_install', '-at_install')
class TestPackage23Resident(TransactionCase):

    def test_one_resident(self):
        env = self.env
        first, second = [new_test_user(env, 'p23p_%s' % i, groups='base.group_portal',
                                       name='Residente %s (test)' % i) for i in (1, 2)]
        coordinator = new_test_user(
            env, 'p23p_c', name='Coordinador (test)',
            groups='project.group_project_manager,al_construction_planner.group_planner_user')
        site = env['project.project'].create({
            'name': 'ZZ-P Obra (test)', 'is_construction_site': True,
            'user_id': coordinator.id})
        site.with_user(coordinator).construction_resident_id = first
        member = site.construction_portal_member_ids
        self.assertEqual((member.user_id, member.role, member.is_default_approver),
                         (first, 'resident', True))
        self.assertEqual(site.construction_portal_resident_id, first)
        # Desde el portal.
        member.is_default_approver = False
        env['construction.portal.member'].create({
            'project_id': site.id, 'user_id': second.id, 'role': 'resident',
            'is_default_approver': True})
        self.assertEqual(site.construction_resident_id, second)
        # De vuelta en la obra: el anterior queda sin la marca.
        site.construction_resident_id = first
        members = {m.user_id: m.is_default_approver for m in site.construction_portal_member_ids}
        self.assertEqual(members, {first: True, second: False})
        # El permiso es el mismo desde el portal.
        outsider = new_test_user(
            env, 'p23p_x', name='Fuera (test)',
            groups='project.group_project_manager,'
                   'al_construction_planner.group_planner_plan_planner')
        with self.assertRaisesRegex(UserError, 'No puede cambiar'):
            site.with_user(outsider).write({'construction_resident_id': second.id})
