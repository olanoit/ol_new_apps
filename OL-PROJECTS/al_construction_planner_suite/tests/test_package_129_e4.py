# -*- coding: utf-8 -*-
"""Paquete 1.29, entrega 4, M129-06: el selector «Plan:» del Cronograma dice
la obra y se busca por obra o número de plan. Datos ficticios."""
from odoo import Command
from odoo.tests import HttpCase, new_test_user, tagged
from odoo.tests.common import TransactionCase

from .test_schedule import _approved_demo


@tagged('post_install', '-at_install')
class TestPackage129Delivery4(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.first = _approved_demo(cls.env, 'ZETA 129')
        cls.second = _approved_demo(cls.env, 'ALFA 129')
        cls.planner = new_test_user(cls.env, 'm129_planificador',
                                    groups='al_construction_planner.group_planner_user')

    def test_title_has_the_project(self):
        plan = self.first['plan']
        result = self.env['construction.resource.plan'].with_user(self.planner) \
            .get_schedule_plans(plan.id)
        self.assertEqual(result['plan_id'], plan.id)
        self.assertEqual(result['project_label'], 'Obra')
        option = next(p for g in result['groups'] for p in g['plans'] if p['id'] == plan.id)
        self.assertEqual(option['title'], '%s · %s · v%s · Aprobado' % (
            plan.project_id.display_name, plan.name, plan.version))
        # La obra del plan abierto primero; las demás por nombre.
        projects = [g['project'] for g in result['groups']]
        self.assertEqual(projects[0], plan.project_id.display_name)
        self.assertEqual(projects[1:], sorted(projects[1:]))


@tagged('post_install', '-at_install')
class TestScreens129Delivery4(HttpCase):

    def setUp(self):
        super().setUp()
        self.env.ref('base.user_admin').write({
            'company_ids': [Command.link(self.env.company.id)],
            'company_id': self.env.company.id})

    def test_tour_plan_picker(self):
        _approved_demo(self.env, 'ZETA 129')
        _approved_demo(self.env, 'ALFA 129')
        self.start_tour('/odoo/action-al_construction_planner.action_construction_schedule',
                        'al_construction_package129_plan_picker', login='admin')
