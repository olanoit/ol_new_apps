# -*- coding: utf-8 -*-
"""Paquete 1.32, entrega 5 (M132-07): la bandeja del aprobador."""
from odoo.tests import HttpCase, new_test_user, tagged

from .test_package_132_e3 import Package132Common


@tagged('post_install', '-at_install')
class TestPackage132Inbox(Package132Common, HttpCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        # Quien aprueba sin ser gerente de Aprobaciones ni ver montos.
        cls.plain = new_test_user(
            cls.env, 'm132_simple_aprueba', name='Aprobación simple (test)',
            groups='al_construction_planner.group_planner_user', password='m132_simple_aprueba')
        # Los montos son un grupo que se agrega por defecto.
        cls.amounts = cls.env.ref('al_construction_planner.group_planner_amounts')

    def _targets(self):
        self._route('Meta: jefatura', 'valuation_target', basis='amount', users=self.head)
        self._route('Meta: gerencia', 'valuation_target', basis='amount', threshold=1000.0,
                    users=self.plain)
        target = self._target(5000.0).with_user(self.boss)
        target.action_propose()
        return target

    def _inbox(self, user):
        action = self.env['ir.actions.act_window']._for_xml_id(
            'al_approval_route.action_approval_my_review')
        domain = eval(action['domain'], {'uid': user.id})
        return self.env['approval.request'].with_user(user).search(domain)

    def test_only_current_step(self):
        target = self._targets()
        request = target.construction_approval_id
        self.assertIn(request, self._inbox(self.head))
        self.assertNotIn(request, self._inbox(self.plain))
        request.with_user(self.head).action_approve()
        self.assertNotIn(request, self._inbox(self.head))
        self.assertIn(request, self._inbox(self.plain))
        self.assertEqual(request.activity_ids.user_id, self.plain)
        # El menú lo ve cualquier usuario interno.
        menu = self.env.ref('al_approval_route.menu_approval_my_review')
        self.assertIn(menu.id, self.env['ir.ui.menu'].with_user(self.plain)._visible_menu_ids())

    def test_amount_needs_the_group(self):
        request = self._targets().construction_approval_id
        self.assertEqual(request.with_user(self.head).construction_amount_shown,
                         5000.0 if self.head.has_group(
                             'al_construction_planner.group_planner_amounts') else 0.0)
        self.assertFalse(self.plain.has_group('al_construction_planner.group_planner_amounts'))
        self.assertFalse(request.with_user(self.plain).construction_amount_shown)
        self.plain.group_ids |= self.amounts
        request.invalidate_recordset()
        self.assertEqual(request.with_user(self.plain).construction_amount_shown, 5000.0)

    def test_cards_together(self):
        Category = self.env['approval.category']
        works = Category._construction_category(self.company)
        contract = Category._approval_route_category('contract_settlement', self.company)
        self.assertLess(contract.sequence, works.sequence)
        works.sequence = False
        Category._approval_route_sync_sequences()
        self.assertEqual(works.sequence, 1030)

    def test_inbox_screen(self):
        self._route('Meta: jefatura', 'valuation_target', basis='amount', users=self.plain)
        first = self._target(5000.0).with_user(self.boss)
        second = first.sudo().copy({'month': '2026-12-01', 'amount_proposed': 7000.0}).with_user(
            self.boss)
        third = first.sudo().copy({'month': '2027-01-01', 'amount_proposed': 9000.0}).with_user(
            self.boss)
        for target in (first, second, third):
            target.action_propose()
        self.start_tour('/odoo/action-al_approval_route.action_approval_my_review',
                        'al_planner_132_inbox', login='m132_simple_aprueba')
        self.assertEqual((first.state, second.state, third.state),
                         ('approved', 'draft', 'approved'))
