# -*- coding: utf-8 -*-
"""Paquete 1.32, entrega 1 (M132-01 y M132-02): la tabla de rutas es del
módulo genérico y el planificador aprueba igual que antes."""
from odoo.exceptions import AccessError, ValidationError
from odoo.tests import HttpCase, new_test_user, tagged

from .common import PlannerCommon
from .test_approvals_v19 import ApprovalRoutesMixin


@tagged('post_install', '-at_install')
class TestPackage132Routes(ApprovalRoutesMixin, PlannerCommon):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls._setup_routes()
        cls.Route = cls.env['construction.approval.route']

    def _ladder(self, document, **values):
        return self.Route._construction_ladder(self.company, document, values)

    def test_replaces_previous(self):
        """Con la casilla queda solo el tramo más alto; sin ella, los dos. La
        casilla de un tipo de cambio no quita la aprobación del otro."""
        first = self._route('Primero', 'plan', basis='amount', users=self.head)
        second = self._route('Segundo', 'plan', basis='amount', threshold=30000.0,
                             users=self.boss)
        value = {'percent': 0.0, 'amount': 40000.0}
        self.assertEqual(self._ladder('plan', all=value), first | second)
        second.replaces_previous = True
        self.assertEqual(self._ladder('plan', all=value), second)
        self.assertEqual(self._ladder('plan', all={'percent': 0.0, 'amount': 1000.0}), first)
        material = self._route('Material', 'material_request', 'material', users=self.head)
        self._route('Cantidad', 'material_request', 'quantity', users=self.head)
        high = self._route('Cantidad alta', 'material_request', 'quantity', threshold=20.0,
                           users=self.boss)
        high.replaces_previous = True
        ladder = self._ladder('material_request', material={'percent': 100.0, 'amount': 5.0},
                              quantity={'percent': 50.0, 'amount': 5.0})
        self.assertEqual(ladder, material | high)

    def test_change_type_of_document(self):
        with self.assertRaisesRegex(ValidationError, 'Plan de recursos.*Cambio de material'):
            self._route('Malo', 'plan', 'material', users=self.head)
        with self.assertRaisesRegex(ValidationError, 'Operación de la obra.*Cambio de cantidad'):
            self._route('Malo', 'operation', 'quantity', users=self.head)

    def test_category_of_document(self):
        """Los documentos de obra conservan «Aprobación de obra»."""
        route = self._route('Plan', 'plan', users=self.head)
        self.assertEqual(route.category_id,
                         self.env['approval.category']._construction_category(self.company))
        self.assertTrue(route.category_id.route_managed)
        self.assertIn(route.category_id, self.env['approval.category'].search(
            [('route_managed', '=', True)]))

    def test_who_manages_routes(self):
        route = self._route('Plan', 'plan', users=self.head)
        simple = new_test_user(self.env, 'm132_simple', groups='base.group_user')
        officer = new_test_user(self.env, 'm132_oficial', groups='approvals.group_approval_user')
        admin = new_test_user(self.env, 'm132_admin', groups='approvals.group_approval_manager')
        menu = self.env.ref('al_approval_route.menu_approval_routes')
        for user in (simple, officer):
            with self.assertRaises(AccessError):
                self.Route.with_user(user).create({
                    'name': 'Ajena', 'document_type': 'plan',
                    'approver_ids': [(0, 0, {'user_id': user.id})]})
            self.assertNotIn(menu.id, self.env['ir.ui.menu'].with_user(user)._visible_menu_ids())
        self.assertIn(menu.id, self.env['ir.ui.menu'].with_user(admin)._visible_menu_ids())
        route.with_user(admin).threshold = 10.0

    def test_planner_menu_keeps_own_documents(self):
        """El menú del planificador abre la misma tabla, con lo de obra."""
        route = self._route('Plan', 'plan', users=self.head)
        other = self.env['approval.category'].create({
            'name': 'Otra', 'approval_type': 'route', 'company_id': self.company.id})
        action = self.env['ir.actions.act_window']._for_xml_id(
            'al_construction_planner_approvals.action_construction_approval_route')
        domain = [('category_id.approval_type', '=', 'construction')]
        self.assertEqual(action['domain'].replace(' ', ''), str(domain).replace(' ', ''))
        self.assertIn(route, self.Route.search(domain))
        route.category_id = other
        self.assertNotIn(route, self.Route.search(domain))


@tagged('post_install', '-at_install')
class TestPackage132Screens(ApprovalRoutesMixin, PlannerCommon, HttpCase):

    def test_routes_menu(self):
        self._setup_routes()
        self._route('Plan: jefatura', 'plan', users=self.head)
        new_test_user(self.env, 'm132_tour', groups='approvals.group_approval_manager',
                      password='m132_tour')
        self.start_tour(
            '/odoo/action-approvals.approval_category_action_new_request',
            'al_approval_route_menu', login='m132_tour')
