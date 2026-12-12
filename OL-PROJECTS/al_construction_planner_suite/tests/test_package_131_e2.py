# -*- coding: utf-8 -*-
"""Paquete 1.31, entrega 2 (M131-02): los accesorios de armado en el versus y
en la aprobación del requerimiento, con los dos motores.

Obra de test_package_131_e1: 16 bisagras en la receta (4 y 12) y 8 tornillos.
Encargado de producción y jefatura de proyectos, sin administrador."""
from odoo.exceptions import AccessError, UserError
from odoo.tests import HttpCase, tagged

from .test_package_127_e2 import AMOUNTS
from .test_package_131_e1 import Split131


class Versus131(Split131):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.company.construction_block_analysis = True
        cls.company.construction_approval_engine = 'tier'
        cls.site.user_id = cls.project_head

    def setUp(self):
        super().setUp()
        self.plan_126.sudo().write(
            {'exceed_tolerance': 5.0, 'exceed_policy_production': 'approval'})
        self.as_head = self.request.with_user(self.project_head)

    def _route(self):
        self.company.construction_approval_engine = 'approvals'
        self.env['construction.approval.route'].search([]).active = False
        return self.env['construction.approval.route'].create({
            'name': 'Producción (test 1.31)', 'company_id': self.company.id,
            'document_type': 'production', 'change_type': 'all',
            'approver_ids': [(0, 0, {'user_id': self.project_head.id})]})

    def _set(self, product, qty, stage='assembly'):
        self.as_manager.action_material_set(self._line(product, stage).id, qty)

    def _request_hinges(self):
        return self.as_manager.action_request_assembly('2026-12-20', self._contracts(), 'Faltaban')

    def _block(self, versus, stage='assembly'):
        return next(block for block in versus['blocks'] if block['key'] == stage)


@tagged('post_install', '-at_install')
class TestPackage131Versus(Versus131):

    def test_two_blocks(self):
        self._set(self.hinge, 20)
        versus = self.as_manager.get_versus()
        self.assertEqual([b['key'] for b in versus['blocks']], ['cut', 'assembly'])
        block = self._block(versus)
        self.assertIn('Para armado · ', block['title'])
        self.assertEqual(block['summary'], '2 materiales · 1 sobre la tolerancia')
        row = next(r for r in block['rows'] if r['product_id'] == self.hinge.id)
        self.assertEqual((row['plan'], row['real'], row['pct']), (16, 20, 25.0))
        self.assertTrue(row['over'])
        self.assertEqual(versus['all']['over'], 1)
        # Sin «Ve montos» no viaja ningún importe.
        self.assertNotIn('plan_amount', block)
        self.assertNotIn('plan_amount', versus['all'])
        self.manager.group_ids |= self.env.ref(AMOUNTS)
        self.assertIn('plan_amount', self.as_manager.get_versus()['all'])

    def test_level_uses_the_split(self):
        self._set(self.hinge, 20)
        block = self._block(self.as_manager.get_versus(self._space('Dpto 301').ids))
        row = next(r for r in block['rows'] if r['product_id'] == self.hinge.id)
        self.assertEqual((row['plan'], row['real']), (4, 5))

    def test_recipe_without_changes_is_not_sent(self):
        data = self.as_manager.get_work_data()['analysis']
        self.assertEqual(data['button'], 'Aprobar requerimiento')
        self.as_manager.action_analysis_approve()
        self.assertEqual(self.request.analysis_state, 'approved')
        self._request_hinges()
        self.assertTrue(self.request.assembly_requested_date)
        self.assertFalse(self.request.assembly_deviation_state)

    def test_one_approval_for_both_parts(self):
        self._set(self.board, self._line(self.board).qty + 2, 'cut')
        self._set(self.hinge, 20)
        self.assertIn('2 materiales sobre la tolerancia',
                      self.as_manager.get_work_data()['analysis']['notice'])
        self.assertEqual(self.as_manager.get_analysis_dialog_data()['excess'], 2)
        self.as_manager.action_analysis_approve()
        self.assertEqual(self.request.analysis_state, 'pending')
        # Mientras espera no se cambia ninguna parte.
        with self.assertRaises(UserError):
            self._set(self.hinge, 30)
        self.as_head.action_analysis_approve_deviation('De acuerdo')
        logs = self.env['construction.exceed.log'].search([
            ('res_model', '=', self.request._name), ('res_id', '=', self.request.id)])
        self.assertEqual(logs.product_id, self.board | self.hinge)
        self._request_hinges()
        self.assertTrue(self.request.assembly_requested_date)
        self.assertFalse(self.request.assembly_deviation_state)

    def test_changed_after_approval_waits(self):
        self.as_manager.action_analysis_approve()
        self._set(self.hinge, 20)
        deviation = self.as_manager.get_assembly_dialog_data()['deviation']
        self.assertEqual(deviation['policy'], 'approval')
        self.assertFalse(deviation['blocked'])
        self.assertEqual([r['product_id'] for r in deviation['rows']], [self.hinge.id])
        self.assertEqual(self._request_hinges(), {'state': 'pending'})
        self.assertFalse(self.request.assembly_requested_date)
        self.assertTrue(self.request.activity_ids.filtered(
            lambda a: a.summary == 'Aprobar desvío del requerimiento'
            and a.user_id == self.project_head))
        data = self.as_manager.get_work_data()
        self.assertTrue(data['stages']['assembly']['locked'])
        self.assertTrue(data['analysis']['can_withdraw'])
        with self.assertRaises(UserError):
            self._request_hinges()
        with self.assertRaises(UserError):
            self._set(self.hinge, 30)
        with self.assertRaises(AccessError):
            self.as_manager.action_analysis_approve_deviation('Soy planta')
        # El corte sigue su camino.
        self.as_manager.action_request_cut()
        self.as_head.action_analysis_approve_deviation('Sí')
        self.assertEqual(self.request.assembly_deviation_state, 'approved')
        self.assertEqual(self.request.assembly_deviation_by, self.project_head)
        self.assertTrue(self.request.assembly_requested_date)
        self.assertEqual(self.request.assembly_requested_by, self.manager)
        self.assertEqual(str(self.request.date_assembly), '2026-12-20')
        self.assertEqual(self.request.contract_ids.partner_id, self.contract_partner)
        self.assertEqual(self._by_order(self.hinge), {'Dpto 301': 5, 'Dpto 302': 15})

    def test_withdraw_and_correct(self):
        self.as_manager.action_analysis_approve()
        self._set(self.hinge, 20)
        self._request_hinges()
        self.as_manager.action_assembly_withdraw()
        self.assertFalse(self.request.assembly_deviation_state)
        self._set(self.hinge, 16)
        self._request_hinges()
        self.assertTrue(self.request.assembly_requested_date)

    def test_in_analysis_goes_with_the_request(self):
        self._set(self.hinge, 20)
        self.assertTrue(self.as_manager.get_assembly_dialog_data()['deviation']['blocked'])
        with self.assertRaisesRegex(UserError, 'Enviar a aprobación'):
            self._request_hinges()

    def test_only_alert(self):
        self.plan_126.sudo().exceed_policy_production = 'warn'
        self.as_manager.action_analysis_approve()
        self._set(self.hinge, 20)
        self._request_hinges()
        self.assertTrue(self.request.assembly_requested_date)
        self.assertTrue(self.request.analysis_alert)
        self.assertFalse(self.request.assembly_deviation_state)

    def test_block(self):
        self.as_manager.action_analysis_approve()
        self.plan_126.sudo().exceed_policy_production = 'block'
        self._set(self.hinge, 20)
        self.assertTrue(self.as_manager.get_assembly_dialog_data()['deviation']['blocked'])
        with self.assertRaisesRegex(UserError, 'bloquea el desvío'):
            self._request_hinges()
        # Dentro de la tolerancia del total, el reparto no detiene a una orden.
        self.plan_126.sudo().exceed_tolerance = 10.0
        self._set(self.hinge, 17)
        self._request_hinges()
        self.assertTrue(self.request.assembly_requested_date)

    def test_plan_without_accessories(self):
        self._without_recipe()
        self.as_manager.action_material_add('assembly', self.hinge.id, 5)
        versus = self.as_manager.get_versus()
        row = self._block(versus)['rows'][0]
        self.assertEqual((row['plan'], row['real'], row['over']), (0, 5, True))
        self.as_manager.action_analysis_approve()
        self.assertEqual(self.request.analysis_state, 'pending')

    # ------------------------------------------------------------------
    # Motor de Aprobaciones
    # ------------------------------------------------------------------
    def test_single_request_in_approvals(self):
        self._route()
        self._set(self.board, self._line(self.board).qty + 2, 'cut')
        self._set(self.hinge, 20)
        self.as_manager.action_analysis_approve()
        approval = self.request.construction_approval_id
        self.assertEqual(approval.product_line_ids.product_id, self.board | self.hinge)
        approval.with_user(self.project_head).action_approve()
        self.assertEqual(self.request.analysis_state, 'approved')
        self._request_hinges()
        self.assertEqual(len(self.request.construction_approval_ids), 1)
        self._check_orders(self.request.analysis_approved_date)

    def _check_orders(self, date):
        orders = self.request._assembly_orders()
        self.assertEqual(len(orders), 2)
        for order, amount in zip(orders.sorted(
                lambda o: o.construction_excess_amount), (10.0, 30.0)):
            self.assertEqual(order.construction_exceed_state, 'approved')
            self.assertAlmostEqual(order.construction_excess_approved_amount, amount)
            self.assertEqual(order.construction_excess_approved_by, self.project_head)
            self.assertEqual(order.construction_excess_approved_date, date)
            self.assertFalse(order._construction_excess_pending())
            order._construction_check_can_start()
        # Lo que consuma por encima de lo repartido vuelve al control de la orden.
        move = orders[0].move_raw_ids.filtered(lambda m: m.product_id == self.hinge)
        move.product_uom_qty += 5
        orders[0]._construction_refresh_versus()
        self.assertTrue(orders[0]._construction_excess_pending())

    def test_assembly_only_in_approvals(self):
        self._route()
        self.as_manager.action_analysis_approve()
        self._set(self.hinge, 20)
        self._request_hinges()
        approval = self.request.construction_approval_id
        self.assertEqual(approval.product_line_ids.product_id, self.hinge)
        info = self.as_manager.get_work_data()['analysis']['assembly_pending']
        self.assertEqual(info['approval_id'], approval.id)
        with self.assertRaises(UserError):
            self.as_head.action_analysis_approve_deviation()
        approval.with_user(self.project_head).action_approve()
        self.assertEqual(self.request.assembly_deviation_state, 'approved')
        self.assertTrue(self.request.assembly_requested_date)
        self._check_orders(self.request.assembly_deviation_date)

    def test_assembly_refused_in_approvals(self):
        self._route()
        self.as_manager.action_analysis_approve()
        self._set(self.hinge, 20)
        self._request_hinges()
        approval = self.request.construction_approval_id
        approval.with_user(self.project_head).action_refuse()
        self.assertEqual(approval.request_status, 'refused')
        self.assertFalse(self.request.assembly_deviation_state)
        self.assertFalse(self.request.assembly_requested_date)
        self.assertEqual(self.request.analysis_state, 'approved')
        self._set(self.hinge, 16)


@tagged('post_install', '-at_install')
class TestScreens131Versus(HttpCase, Versus131):
    browser_size = '1280x720'

    def test_tour_versus(self):
        self.manager.password = self.manager.login
        self.start_tour('/odoo', 'al_construction_package131_versus', login='m126_planta')
        self.assertEqual(self.request.assembly_deviation_state, 'pending')


for _class in (TestPackage131Versus, TestScreens131Versus):
    for _name in [n for n in dir(_class) if n.startswith('test_') and n not in vars(_class)
                  and callable(getattr(_class, n))]:
        setattr(_class, _name, None)
