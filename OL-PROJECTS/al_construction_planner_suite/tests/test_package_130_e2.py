# -*- coding: utf-8 -*-
"""Paquete 1.30, entrega 2, M130-04: estructura de fabricación del mueble sin
lista de materiales. Cadena de dos plantas (corte y armado) de la v1.10; una
obra con cocina, closet, baño y ducto sin receta. Datos ficticios."""
import base64

from odoo.exceptions import AccessError, UserError
from odoo.tests import HttpCase, new_test_user, tagged

from odoo.addons.al_construction_planner_furniture.wizards.master_import_layout import (
    build_workbook)

from .test_package_129_e3 import Package129Manual
from .test_stage_chain_v110 import TestStageChainV110


class FamilyStructure(TestStageChainV110):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.off_model = cls.env['construction.family.stage.off']
        cls.setter = new_test_user(
            cls.env, 'm130_config', groups='al_construction_planner.group_planner_manager')
        cls.reader = new_test_user(
            cls.env, 'm130_lector', groups='al_construction_planner.group_planner_planner')
        cls.head = new_test_user(
            cls.env, 'm130_jefatura', groups='al_construction_planner.group_planner_project_head')
        cls.bare = cls.env['project.project'].create({
            'name': 'Obra sin receta (test 1.30)', 'is_construction_site': True})

    @staticmethod
    def _bare_rows(bom=()):
        return {
            'TIPOLOGIAS': [
                {'code': 'K130', 'name': 'COCINA 130', 'family': 'Cocina'},
                {'code': 'CL130', 'name': 'CLOSET 130', 'family': 'Closet'},
                {'code': 'B130', 'name': 'BAÑO 130', 'family': 'Baño'},
                {'code': 'D130', 'name': 'DUCTO 130', 'family': 'Ducto'}],
            'MODULOS': [
                {'typology': 'K130', 'sequence': 1, 'code': 'KB1', 'type': 'Bajo',
                 'name': 'MOD BAJO 130'}],
            'BOM': [{'typology': typology, 'module': module, 'product_code': code, 'qty': qty,
                     'stage': stage} for typology, module, code, qty, stage in bom],
            'ARBOL': [
                {'floor': 'Piso 3', 'apartment': 'Dpto 301', 'space': space, 'typology': code}
                for space, code in (('Cocina', 'K130'), ('Closet', 'CL130'),
                                    ('Baño', 'B130'), ('Ducto', 'D130'))] + [
                {'floor': 'Piso 4', 'apartment': 'Dpto 401', 'space': space, 'typology': code}
                for space, code in (('Cocina', 'K130'), ('Baño', 'B130'))],
        }

    def _bare_import(self, bom=()):
        wizard = self.env['construction.master.import.wizard'].create({
            'project_id': self.bare.id,
            'file': base64.b64encode(build_workbook(self._bare_rows(bom))),
            'filename': 'maestro.xlsx'})
        data = wizard._analyze()
        self.assertFalse(data['errors'])
        wizard.action_import()

    def _cut_only_for_bath_and_duct(self):
        for family in ('bathroom', 'duct'):
            self.off_model.with_user(self.setter).toggle_family_stage(family, self.stage_asm.id)

    def _bare_plan(self):
        plan = self.env['construction.resource.plan'].create({'project_id': self.bare.id})
        # Un plan sin líneas no se aprueba: aquí solo importa que esté vigente.
        plan.state = 'approved'
        # Sin receta no hay materiales: la obra opera con lo cargado (M130-02).
        self.bare.construction_waived_parts = 'scope,cost,materials'
        return plan

    def _emit(self, plan, floor):
        tasks = self.env['project.task'].search([
            ('project_id', '=', self.bare.id), ('construction_level', '=', 'space'),
            ('construction_floor_task_id.name', '=', floor)])
        # Emite la jefatura de proyecto, sin ser administradora.
        wizard = self.env['construction.plan.production.wizard'].with_user(self.head).with_context(
            default_plan_id=plan.id, construction_selection_task_ids=tasks.ids).create({})
        return wizard, self.env['construction.manufacturing.request'].browse(
            wizard.action_create()['res_id'])

    def _bare_typology(self, code):
        return self._typology(code, self.bare)

    def _structure(self):
        typologies = self.env['construction.typology'].search([('project_id', '=', self.bare.id)])
        templates = typologies.product_tmpl_id
        intermediates = self.env['product.product'].search(
            [('construction_project_id', '=', self.bare.id)])
        boms = self.env['mrp.bom'].search([('product_tmpl_id', 'in', (
            templates | intermediates.product_tmpl_id).ids)])
        return templates, intermediates, boms


@tagged('post_install', '-at_install')
class TestPackage130Table(FamilyStructure):

    def test_table_defaults_and_toggle(self):
        data = self.off_model.with_user(self.reader).get_family_stage_table()
        self.assertEqual([s['id'] for s in data['stages']], [self.stage_cut.id, self.stage_asm.id])
        self.assertEqual([r['family'] for r in data['rows']][:3], ['kitchen', 'closet', 'bathroom'])
        self.assertEqual({r['result'] for r in data['rows']}, {'Corte y armado'})
        self.assertFalse(data['can_edit'])
        with self.assertRaises(AccessError):
            self.off_model.with_user(self.reader).toggle_family_stage('bathroom', self.stage_asm.id)
        data = self.off_model.with_user(self.setter).toggle_family_stage(
            'bathroom', self.stage_asm.id)
        self.assertTrue(data['can_edit'])
        bath = next(r for r in data['rows'] if r['family'] == 'bathroom')
        self.assertEqual(bath['result'], 'Solo corte')
        self.assertEqual(bath['on'], self.stage_cut.ids)
        with self.assertRaisesRegex(UserError, 'al menos una etapa'):
            self.off_model.with_user(self.setter).toggle_family_stage('bathroom', self.stage_cut.id)
        data = self.off_model.with_user(self.setter).toggle_family_stage(
            'bathroom', self.stage_asm.id)
        self.assertEqual(next(r for r in data['rows'] if r['family'] == 'bathroom')['result'],
                         'Corte y armado')

    def test_list_stage_is_read_from_the_list(self):
        product = self.env['product.product'].create({'name': 'Mueble suelto (test 1.30)'})
        bom = self.env['mrp.bom'].create({
            'product_tmpl_id': product.product_tmpl_id.id, 'construction_stage': 'production'})
        order = self.env['mrp.production'].create({
            'product_id': product.id, 'bom_id': bom.id, 'project_id': self.site.id})
        self.assertEqual(tuple(order._construction_order_stages()), ('production',))
        bom.construction_stage = False
        self.assertGreater(len(order._construction_order_stages()), 1)


@tagged('post_install', '-at_install')
class TestPackage130Structure(FamilyStructure):

    def setUp(self):
        super().setUp()
        self._bare_import()
        self.plan = self._bare_plan()

    def test_emit_creates_structure_by_family(self):
        self._cut_only_for_bath_and_duct()
        self.assertFalse(self._bare_typology('K130').product_tmpl_id)
        wizard, request = self._emit(self.plan, 'Piso 3')
        self.assertIn('Se crea al emitir', wizard.note or '')
        templates, intermediates, boms = self._structure()
        self.assertEqual(len(templates), 4)
        self.assertEqual(len(intermediates), 2)
        recipes = boms.filtered(lambda b: b.sequence == 1000)
        stage_boms = boms - recipes
        self.assertEqual(len(recipes), 4)
        self.assertEqual(len(stage_boms.filtered(lambda b: b.construction_stage == 'production')), 4)
        self.assertEqual(len(stage_boms.filtered(lambda b: b.construction_stage == 'assembly')), 2)
        self.assertFalse(boms.bom_line_ids.filtered(lambda l: not l.construction_intermediate))
        for code in ('K130', 'CL130', 'B130', 'D130'):
            self.assertTrue(self._bare_typology(code).construction_structure_empty)
        orders = request.production_ids
        bath = orders.filtered(lambda p: p.construction_typology_id.code == 'B130')
        kitchen = orders.filtered(lambda p: p.construction_typology_id.code == 'K130')
        self.assertEqual(tuple(bath._construction_order_stages()), ('production',))
        self.assertIn('assembly', kitchen._construction_order_stages())
        self.assertNotIn('production', kitchen._construction_order_stages())
        self.assertEqual(bath.picking_type_id, self.wh_cut.manu_type_id)
        self.assertEqual(kitchen.picking_type_id, self.wh_asm.manu_type_id)
        # La estructura vacía no cuenta como Materiales cargados (M130-01).
        elements = self.bare._construction_planning_elements()
        states = self.bare._construction_planning_element_states(elements, self.plan)
        self.assertFalse(any(states['materials'][element.id] for element in elements))
        # Rótulo de la pantalla de trabajo: solo corte y corte y armado.
        self.assertEqual(request._cut_only_orders().construction_typology_id.mapped('code'),
                         ['B130', 'D130'])

    def test_second_request_does_not_duplicate(self):
        self._emit(self.plan, 'Piso 3')
        before = [len(records) for records in self._structure()]
        self._emit(self.plan, 'Piso 4')
        self.assertEqual([len(records) for records in self._structure()], before)

    def test_untouched_table_gives_both_lists(self):
        self._emit(self.plan, 'Piso 3')
        _templates, intermediates, boms = self._structure()
        self.assertEqual(len(intermediates), 4)
        self.assertEqual(len(boms.filtered(lambda b: b.construction_stage == 'assembly')), 4)

    def test_import_after_completes_the_same_lists(self):
        self._emit(self.plan, 'Piso 3')
        kitchen = self._bare_typology('K130')
        production_bom = kitchen.production_bom_id
        templates, intermediates, boms = self._structure()
        self._bare_import(bom=[('K130', 'KB1', 'V110-MEL', 2, 'Producción'),
                               ('K130', 'KB1', 'V110-BIS', 2, 'Armado')])
        kitchen.invalidate_recordset()
        after = self._structure()
        self.assertEqual(after[1], intermediates)
        self.assertEqual(after[2].filtered('active'), boms)
        self.assertEqual(kitchen.production_bom_id, production_bom)
        self.assertFalse(kitchen.construction_structure_empty)
        self.assertEqual(production_bom.bom_line_ids.filtered(
            lambda l: not l.construction_intermediate).product_id, self.hinge)
        cut_bom = boms.filtered(lambda b: b.product_tmpl_id == intermediates.filtered(
            lambda p: 'K130' in p.default_code).product_tmpl_id)
        self.assertEqual(cut_bom.bom_line_ids.product_id, self.board)
        self.assertTrue(self._bare_typology('B130').construction_structure_empty)


@tagged('post_install', '-at_install')
class TestPackage130CutOrder(Package129Manual):

    def test_site_without_materials_is_not_stopped(self):
        self.assertEqual(self.company.construction_no_stage_bom, 'stop')
        self.request.project_id.construction_waived_parts = 'scope,materials'
        self.as_manager.action_request_cut()
        self.assertTrue(self.request.global_cut_id)
        self.assertEqual(self.request.manual_space_ids, self.closet)

    def test_site_that_requires_materials_still_stops(self):
        with self.assertRaisesRegex(UserError, 'Sin lista de materiales por etapa'):
            self.as_manager.action_request_cut()


@tagged('post_install', '-at_install')
class TestScreens130Delivery2(HttpCase):

    def test_family_stages_tour(self):
        # La compañía con la que entra el administrador al recorrido.
        company = self.env.ref('base.user_admin').company_id
        Warehouse = self.env['stock.warehouse']
        cut = Warehouse.create({'name': 'Corte tour 1.30', 'code': 'T13C', 'company_id': company.id})
        asm = Warehouse.create({'name': 'Armado tour 1.30', 'code': 'T13A', 'company_id': company.id})
        Stage = self.env['construction.stage']
        Stage._by_code(['production']).with_company(company).production_picking_type_id = \
            cut.manu_type_id
        Stage._by_code(['assembly']).with_company(company).production_picking_type_id = \
            asm.manu_type_id
        self.assertEqual(len(Stage._production_chain(company)), 2)
        self.env['construction.family.stage.off'].search([('company_id', '=', company.id)]).unlink()
        self.start_tour('/odoo/settings', 'al_construction_package130_family_stages', login='admin')
        self.assertEqual(self.env['construction.family.stage.off'].search(
            [('company_id', '=', company.id)]).mapped('family'), ['bathroom'])
