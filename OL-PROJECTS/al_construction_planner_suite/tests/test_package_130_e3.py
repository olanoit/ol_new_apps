# -*- coding: utf-8 -*-
"""Paquete 1.30, entrega 3, M130-03: requerimiento de fabricación desde el
alcance, sin plan de recursos. Obra de mobiliario sin receta ni plan, que opera
con Alcance por autorización. Datos ficticios."""
import base64

from odoo.exceptions import UserError
from odoo.tests import HttpCase, tagged

from odoo.addons.al_construction_planner_furniture.wizards.master_import_layout import (
    build_workbook)

from .test_package_130_e2 import FamilyStructure


class WithoutPlan(FamilyStructure):

    def setUp(self):
        super().setUp()
        self._bare_import()
        self._cut_only_for_bath_and_duct()
        # La autorización de M130-02: opera solo con Alcance.
        self.bare.construction_waived_parts = 'scope,cost,materials'

    def _floor(self, name):
        return self.env['project.task'].search([
            ('project_id', '=', self.bare.id), ('construction_level', '=', 'floor'),
            ('name', '=', name)])

    def _wizard(self, floor='Piso 3', user=None):
        return self.env['construction.plan.production.wizard'].with_user(
            user or self.head).with_context(
            default_project_id=self.bare.id,
            construction_selection_task_ids=self._floor(floor).ids).create({})


@tagged('post_install', '-at_install')
class TestPackage130WithoutPlan(WithoutPlan):

    def test_site_operates_without_plan(self):
        self.assertTrue(self.bare.construction_without_plan)
        action = self.bare.with_user(self.head).action_construction_open_tree()
        self.assertEqual(action['context'], {'construction_tree_project_id': self.bare.id})
        Plan = self.env['construction.resource.plan'].with_user(self.head).with_context(
            construction_tree_project_id=self.bare.id)
        site = Plan.get_tree_site()
        self.assertEqual(site['verdict'], 'Opera con autorización')
        self.assertIn('Con Alcance', site['verdict_title'])
        self.assertEqual(site['actions'], ['al_construction_planner_mrp.action_plan_production_wizard'])
        [root] = Plan.get_tree_nodes('root', {})
        self.assertTrue(root['planning'])
        floors = Plan.get_tree_nodes(root['key'], {})
        self.assertIn('Piso 3', [node['name'] for node in floors])
        floor = next(node for node in floors if node['name'] == 'Piso 3')
        summary = Plan.get_selection_summary([floor['key']], {})
        self.assertEqual(summary['spaces'], 4)
        self.assertFalse(Plan.check_tree_action(
            'al_construction_planner_mrp.action_plan_production_wizard', [floor['key']]))

    def test_wizard_proposes_the_scope(self):
        wizard = self._wizard()
        self.assertFalse(wizard.plan_id)
        self.assertTrue(wizard.without_plan)
        self.assertEqual(len(wizard.line_ids), 4)
        self.assertEqual(set(wizard.line_ids.mapped('product_label')), {'Se crea al emitir'})
        self.assertEqual(wizard.summary_total, 4)
        self.assertEqual(wizard.summary_assembly, 2)
        self.assertEqual(wizard.summary_cut, 2)
        labels = {line.typology_id.code: line.fabrication for line in wizard.line_ids}
        self.assertEqual(labels, {'K130': 'Corte y armado', 'CL130': 'Corte y armado',
                                  'B130': 'Solo corte', 'D130': 'Solo corte'})

    def test_request_without_plan(self):
        request = self.env['construction.manufacturing.request'].browse(
            self._wizard().action_create()['res_id'])
        self.assertFalse(request.plan_id)
        self.assertEqual(request.waived_parts, 'scope,cost,materials')
        self.assertFalse(self.env['construction.resource.plan'].search(
            [('project_id', '=', self.bare.id)]))
        orders = request.production_ids
        self.assertEqual(len(orders), 4)
        self.assertFalse(orders.construction_plan_id)
        for order in orders:
            self.assertEqual(order._construction_get_excess(), [])
            self.assertNotIn('cronograma', order._construction_date_review_note())
        # Análisis sin presupuesto: solo alerta, sin envío a aprobación.
        self.assertEqual(request._analysis_policy(), ('warn', 0.0, 'none'))
        self.assertEqual(request._analysis_excess(), [])
        self.assertEqual(request._analysis_notice(), 'Sin presupuesto: solo alerta')
        self.assertTrue(request._construction_plan_or_site().project_id == self.bare)

    def test_site_without_exception_needs_a_plan(self):
        self.bare.construction_waived_parts = False
        self.assertFalse(self.bare.construction_without_plan)
        with self.assertRaisesRegex(UserError, 'aún no tiene plan'):
            self._wizard()
        with self.assertRaisesRegex(UserError, 'plan de recursos'):
            self.env['construction.resource.plan'].with_context(
                construction_tree_project_id=self.bare.id).get_tree_site()

    def test_draft_plan_does_not_stop_the_site(self):
        plan = self.env['construction.resource.plan'].create({'project_id': self.bare.id})
        wizard = self.env['construction.plan.production.wizard'].with_user(self.head).with_context(
            default_plan_id=plan.id,
            construction_selection_task_ids=self._floor('Piso 3').ids).create({})
        self.assertFalse(wizard.plan_id)
        self.assertEqual(wizard.project_id, self.bare)
        self.assertEqual(len(wizard.line_ids), 4)


@tagged('post_install', '-at_install')
class TestPackage130WithoutPlanFlow(WithoutPlan):
    """Recorrido de la obra sin plan hasta el pedido de corte, con cada motor."""

    def _run_flow(self):
        self.company.construction_global_order = True
        self.company.construction_no_stage_bom = 'manual'
        request = self.env['construction.manufacturing.request'].browse(
            self._wizard().action_create()['res_id'])
        self.assertTrue(request.is_global)
        request.action_manual_start()
        request.action_material_add('cut', self.board.id, 12)
        request.action_material_add('assembly', self.hinge.id, 40)
        request.action_manual_finish()
        self.assertTrue(request.get_versus(False)['no_budget'])
        dialog = request.get_analysis_dialog_data()
        self.assertTrue(dialog['no_budget'])
        self.assertEqual(dialog['policy_label'], 'Sin presupuesto: solo alerta')
        self.assertEqual(dialog['button'], 'Aprobar requerimiento')
        self.assertEqual(request.action_analysis_approve()['state'], 'approved')
        # Sin presupuesto no hay «Desvío aprobado» al pedir para corte.
        self.assertEqual(request._excess_rows('cut'), [])
        self.assertFalse(self.env['approval.request'].search(
            [('name', 'ilike', request.name)]) if 'approval.request' in self.env else False)
        request.action_request_cut()
        cut = request.global_cut_id
        self.assertTrue(cut)
        self.assertFalse(cut.construction_plan_id)
        self.assertEqual(cut._construction_get_excess(), [])
        self.assertFalse(cut._construction_global_excess_pending())
        self.assertNotEqual(cut.construction_exceed_state, 'exceeded')
        # No se detiene al empezar.
        cut._construction_check_can_start()
        return request

    def test_flow_with_tier_validation(self):
        self.company.construction_approval_engine = 'tier'
        self._run_flow()

    def test_flow_with_approvals(self):
        if 'approval.request' not in self.env:
            self.skipTest('Sin la aplicación Aprobaciones')
        self.company.construction_approval_engine = 'approvals'
        self._run_flow()

    def test_mixed_selection_is_refused(self):
        plan = self.env['construction.resource.plan'].create({'project_id': self.bare.id})
        kitchen = self.env['project.task'].search([
            ('project_id', '=', self.bare.id), ('construction_level', '=', 'space'),
            ('construction_floor_task_id.name', '=', 'Piso 3'), ('name', '=', 'Cocina')])
        self.env['construction.resource.plan.line'].create({
            'plan_id': plan.id, 'task_id': kitchen.id, 'resource_type': 'material',
            'product_id': self.board.id, 'qty_planned': 1,
            'product_uom_id': self.board.uom_id.id})
        plan.state = 'approved'
        wizard = self._wizard()
        self.assertFalse(wizard.plan_id)
        self.assertIn('mezcla elementos con plan y sin plan', wizard.note)
        with self.assertRaisesRegex(UserError, 'Sepárelos'):
            wizard.action_create()
        wizard = self.env['construction.plan.production.wizard'].with_user(self.head).with_context(
            default_plan_id=plan.id,
            construction_selection_task_ids=self._floor('Piso 3').ids).create({})
        self.assertEqual(wizard.plan_id, plan)
        self.assertIn('no tienen Costo en el plan', wizard.note)


@tagged('post_install', '-at_install')
class TestScreens130Delivery3(HttpCase):

    def test_without_plan_tour(self):
        admin = self.env.ref('base.user_admin')
        self.env = self.env(context=dict(self.env.context, allowed_company_ids=admin.company_id.ids))
        company = admin.company_id
        # Cadena de dos plantas en la compañía de la sesión (como la v1.10).
        Warehouse = self.env['stock.warehouse']
        wh_cut = Warehouse.create({'name': 'Planta de corte (tour 1.30)', 'code': 'T13C',
                                   'company_id': company.id})
        wh_asm = Warehouse.create({'name': 'Planta de armado (tour 1.30)', 'code': 'T13A',
                                   'company_id': company.id})
        Stage = self.env['construction.stage']
        Stage._by_code(['production']).with_company(company).production_picking_type_id = \
            wh_cut.manu_type_id
        Stage._by_code(['assembly']).with_company(company).production_picking_type_id = \
            wh_asm.manu_type_id
        Off = self.env['construction.family.stage.off']
        for family in ('bathroom', 'duct'):
            Off.toggle_family_stage(family, Stage._by_code(['assembly']).id)
        project = self.env['project.project'].create({
            'name': 'Obra sin receta (test 1.30)', 'is_construction_site': True,
            'company_id': admin.company_id.id})
        rows = FamilyStructure._bare_rows()
        wizard = self.env['construction.master.import.wizard'].create({
            'project_id': project.id, 'file': base64.b64encode(build_workbook(rows)),
            'filename': 'maestro.xlsx'})
        wizard.action_import()
        project.construction_waived_parts = 'scope,cost,materials'
        self.start_tour('/odoo', 'al_construction_package130_without_plan', login='admin')
