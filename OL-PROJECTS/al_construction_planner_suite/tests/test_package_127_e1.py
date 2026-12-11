# -*- coding: utf-8 -*-
"""Paquete 1.27, entrega 1: fabricación en bloque como módulo aparte con su
interruptor (M127-08) y jerarquía por tipo de ambiente (M127-07).

Obra de test_stage_chain_v110 con un segundo closet en el Dpto 301: Piso 3 con
Dpto 301 (Cocina, Closet, Closet 2) y Dpto 302 (Cocina). Sin administrador."""
from odoo import Command
from odoo.tests import HttpCase, new_test_user, tagged

from .test_stage_chain_v110 import TestStageChainV110

M = 'al_construction_planner_mrp_furniture.'


@tagged('post_install', '-at_install')
class TestPackage127Tree(TestStageChainV110):
    """M127-07: árboles del requerimiento, filtro del árbol de recursos y
    título del requerimiento."""

    @staticmethod
    def _rows():
        rows = TestStageChainV110._rows()
        rows['ARBOL'].insert(2, {'floor': 'Piso 3', 'apartment': 'Dpto 301', 'space': 'Closet 2',
                                 'typology': 'CL01B'})
        return rows

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.company.construction_global_order = True
        cls.company.construction_block_analysis = False
        cls.project_head = new_test_user(
            cls.env, 'm127_jefatura', groups='al_construction_planner.group_planner_project_head')
        cls.manager = new_test_user(cls.env, 'm127_planta', groups=M + 'group_plant_manager')
        cls.company.construction_production_head_id = cls.manager

    def setUp(self):
        super().setUp()
        self._import()
        self.plan = self._site_plan()
        self.floor = self._space('Dpto 301').construction_floor_task_id

    def _request(self, tasks, space_types=None):
        wizard = self.env['construction.plan.production.wizard'].with_user(
            self.project_head).with_context(
            default_plan_id=self.plan.id, construction_selection_task_ids=tasks.ids,
            construction_selection_space_types=space_types or []).create({})
        return self.env['construction.manufacturing.request'].browse(
            wizard.action_create()['res_id']), wizard

    def test_tree_by_apartment(self):
        request, _wizard = self._request(self.floor)
        tree = request.with_user(self.manager).get_work_data()['tree']
        by_name = {}
        for node in tree:
            by_name.setdefault(node['name'], []).append(node)
        closets = by_name['Closets'][0]
        self.assertTrue(closets['virtual'])
        self.assertEqual(closets['sub'], '2 modelos')
        self.assertEqual(len(closets['spaces']), 2)
        apartment = next(n for n in tree if n['name'] == 'Dpto 301')
        self.assertEqual(closets['parent'], apartment['key'])
        children = [n for n in tree if n['parent'] == closets['key']]
        self.assertEqual([n['name'] for n in children], ['Closet', 'Closet 2'])
        self.assertTrue(children[0]['sub'].startswith('modelo CL01B · '))
        self.assertEqual(children[0]['level'], closets['level'] + 1)
        # Un solo ambiente del tipo: sin nivel de tipo (paquete 1.28, M128-12).
        self.assertFalse([n for n in tree if n.get('virtual') and n['parent'] == apartment['key']
                          and n['kind'] == 'kitchen'])
        kitchen = next(n for n in tree if n['parent'] == apartment['key']
                       and n['kind'] == 'kitchen')
        self.assertTrue(kitchen['space'])
        self.assertEqual(kitchen['level'], apartment['level'] + 1)
        self.assertTrue(kitchen['sub'].startswith('modelo '))
        # Cada nodo va seguido de sus hijos.
        index = tree.index(closets)
        self.assertEqual(tree[index + 1:index + 3], children)

    def test_tree_by_type(self):
        request, _wizard = self._request(self.floor)
        tree = request.with_user(self.manager).get_work_data()['tree_type']
        kitchens = next(n for n in tree if n['key'] == 'type:kitchen')
        self.assertEqual(kitchens['name'], 'Cocinas')
        self.assertEqual(kitchens['sub'], 'en 2 departamentos')
        self.assertEqual(kitchens['title'], 'Cocinas de todo el Piso 3')
        names = [n['name'] for n in tree if n['parent'] == 'type:kitchen']
        self.assertEqual(names, ['Cocina · Dpto 301', 'Cocina · Dpto 302'])
        self.assertTrue(next(n for n in tree if n['parent'] == 'type:kitchen')['sub']
                        .startswith('modelo C07'))

    def test_resource_tree_filter(self):
        plan = self.plan.with_user(self.project_head)
        terms = plan.get_tree_terms()
        self.assertIn(['kitchen', 'Cocina'], terms['space_types'])
        self.assertIn(['closet', 'Closet'], terms['space_types'])
        self.assertEqual(terms['space_type_title'], 'Tipo de ambiente')
        kitchens = self._space('Dpto 301') | self._space('Dpto 302')
        filters = {'space_types': ['kitchen']}
        self.assertEqual(set(plan.get_selection_spaces([str(self.floor.id)], filters)),
                         set(kitchens.ids))
        # Sin el filtro de tipo la selección no cambia.
        self.assertFalse(plan.get_selection_spaces([str(self.floor.id)], {'stages': []}))
        summary = plan.get_selection_summary([str(self.floor.id)], filters)
        self.assertEqual(summary['type_label'], 'Piso 3 · Cocinas')
        self.assertEqual(summary['spaces'], 2)
        self.assertNotIn('type_label', plan.get_selection_summary([str(self.floor.id)], {}))

    def test_request_title_and_only_kitchens(self):
        kitchens = self._space('Dpto 301') | self._space('Dpto 302')
        request, wizard = self._request(kitchens, ['kitchen'])
        self.assertEqual(set(wizard.line_ids.space_task_ids.ids), set(kitchens.ids))
        self.assertEqual(request.space_type_label, 'Cocinas')
        self.assertEqual(request.space_type_keys, 'kitchen')
        long_name = request.with_context(construction_request_long_name=True).display_name
        self.assertTrue(long_name.endswith('Piso 3 · Cocinas'), long_name)
        self.assertTrue(request._title().endswith('Piso 3 · Cocinas'))
        # Pedido sin filtro: el título no cambia.
        everything, _wizard = self._request(self._space('Dpto 401').construction_floor_task_id)
        self.assertFalse(everything.space_type_label)

    def test_construction_has_no_types(self):
        """Construcción por partidas: sin tipos, el filtro no aparece."""
        site = self.env['project.project'].create({
            'name': 'Obra por partidas (test 1.27)', 'is_construction_site': True})
        plan = self.env['construction.resource.plan'].create({'project_id': site.id})
        self.assertEqual(plan.get_tree_terms()['space_types'], [])


@tagged('post_install', '-at_install')
class TestPackage127Switch(TestStageChainV110):
    """M127-08: el interruptor «Fabricación en bloque» y Manufactura estándar."""

    def _menus(self, company):
        user = new_test_user(self.env, 'm127_menus_%s' % len(self._menu_users),
                             groups=M + 'group_plant_manager',
                             company_id=company.id, company_ids=[company.id])
        self._menu_users.append(user)
        return self.env['ir.ui.menu'].with_user(user).with_company(company).load_web_menus(False)

    def setUp(self):
        super().setUp()
        self._menu_users = []

    def test_profile_turns_it_on(self):
        company = self.env['res.company'].create({'name': 'ZZ Mobiliario perfil (test 1.27)'})
        self.assertFalse(company.construction_global_order)
        self.env.ref('al_construction_planner.profile_furniture')._apply_configuration(company)
        self.assertTrue(company.construction_global_order)
        self.assertTrue(company.construction_block_analysis)
        self.assertTrue(company.construction_block_board)

    def test_menus_follow_the_switch(self):
        cut = self.env.ref(M + 'menu_mrp_request_cut').id
        requests = self.env.ref('al_construction_planner_mrp.menu_mrp_manufacturing_requests').id
        home = self.env.ref(M + 'action_construction_request_home').id
        listing = self.env.ref('al_construction_planner_mrp.action_construction_manufacturing_request')
        self.company.construction_global_order = False
        menus = self._menus(self.company)
        self.assertNotIn(cut, menus)
        self.assertFalse(any(cut in m.get('children', []) for m in menus.values()))
        self.assertEqual(menus[requests]['actionID'], listing.id)
        self.company.construction_global_order = True
        menus = self._menus(self.company)
        self.assertIn(cut, menus)
        self.assertEqual(menus[requests]['actionID'], home)

    def test_request_is_not_in_block_when_off(self):
        self.company.construction_global_order = False
        self._import()
        plan = self._site_plan()
        floor = self._space('Dpto 301').construction_floor_task_id
        wizard = self.env['construction.plan.production.wizard'].with_context(
            default_plan_id=plan.id, construction_selection_task_ids=floor.ids).create({})
        request = self.env['construction.manufacturing.request'].browse(
            wizard.action_create()['res_id'])
        self.assertFalse(request.is_global)
        self.assertFalse(request.global_cut_id)

    def test_native_order_is_standard(self):
        """Una orden creada en Manufactura, sin obra, en una compañía con el
        interruptor apagado: se confirma, consume y cierra como el estándar."""
        company = self.env['res.company'].create({'name': 'ZZ Manufactura estándar (test 1.27)'})
        user = new_test_user(self.env, 'm127_fabricacion', groups='mrp.group_mrp_manager',
                             company_id=company.id, company_ids=[company.id])
        env = self.env(user=user, context=dict(self.env.context, allowed_company_ids=[company.id]))
        # El maestro de productos lo crea otro rol; la orden, Manufactura.
        Product = self.env['product.product']
        part = Product.create({'name': 'ZZ tablero (test 1.27)', 'is_storable': True})
        finished = Product.create({'name': 'ZZ mueble (test 1.27)', 'is_storable': True})
        warehouse = env['stock.warehouse'].search([('company_id', '=', company.id)], limit=1)
        env['stock.quant'].sudo()._update_available_quantity(part, warehouse.lot_stock_id, 10)
        bom = env['mrp.bom'].create({
            'product_tmpl_id': finished.product_tmpl_id.id, 'product_qty': 1,
            'company_id': company.id,
            'bom_line_ids': [Command.create({'product_id': part.id, 'product_qty': 2})]})
        production = env['mrp.production'].create({
            'product_id': finished.id, 'bom_id': bom.id, 'product_qty': 3,
            'picking_type_id': warehouse.manu_type_id.id})
        production.action_confirm()
        self.assertEqual(production.state, 'confirmed')
        self.assertFalse(production.construction_plan_id)
        self.assertFalse(production.construction_mrp_request_id)
        self.assertFalse(production.construction_is_global_cut)
        production.action_assign()
        production.qty_producing = 3
        production.move_raw_ids.picked = True
        production.button_mark_done()
        self.assertEqual(production.state, 'done')
        self.assertEqual(production.move_raw_ids.mapped('state'), ['done'])
        self.assertEqual(production.move_raw_ids.quantity, 6)
        self.assertEqual(production.move_finished_ids.quantity, 3)
        self.assertFalse(production.move_raw_ids.construction_supply_hold)
        if 'analytic_distribution' in production.move_raw_ids._fields:
            self.assertFalse(production.move_raw_ids.analytic_distribution)


@tagged('post_install', '-at_install')
class TestScreens127Tree(HttpCase, TestPackage127Tree):
    """Pantallas 2 y árbol de recursos en el navegador, cada una con su rol."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        for user in cls.manager | cls.project_head:
            user.password = user.login

    def test_tour_view_by(self):
        self._request(self.floor)
        self.start_tour('/odoo', 'al_construction_package127_view_by', login='m127_planta')

    def test_tour_resource_filter(self):
        self.start_tour('/odoo', 'al_construction_package127_resource_filter',
                        login='m127_jefatura')
