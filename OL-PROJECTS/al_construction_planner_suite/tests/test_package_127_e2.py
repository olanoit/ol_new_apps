# -*- coding: utf-8 -*-
"""Paquete 1.27, entrega 2: «Analizar y aprobar» (M127-01), versus (M127-02)
y desvío según la política de la obra (M127-05).

Obra de test_stage_chain_v110 (piso 3: dos cocinas y un closet; 7 planchas
del plan). Jefe de planta, jefatura de proyectos y un jefe de planta sin «Ve
montos»; sin administrador."""
from odoo.exceptions import AccessError, UserError
from odoo.tests import HttpCase, new_test_user, tagged

from .test_package_126_stage1 import TestPackage126Stage1

AMOUNTS = 'al_construction_planner.group_planner_amounts'


@tagged('post_install', '-at_install')
class TestPackage127Analysis(TestPackage126Stage1):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.company.construction_block_analysis = True
        cls.company.construction_approval_engine = 'tier'
        cls.site.user_id = cls.project_head
        cls.manager.group_ids |= cls.env.ref(AMOUNTS)
        cls.blind = new_test_user(
            cls.env, 'm127_planta_sin_montos',
            groups='al_construction_planner_mrp_furniture.group_plant_manager')

    def setUp(self):
        super().setUp()
        self.plan_126.sudo().write({'exceed_tolerance': 5.0, 'exceed_policy_production': 'warn'})

    def _over(self):
        """8 planchas contra 7 del plan: +14.3 %, sobre la tolerancia del 5 %."""
        self.as_manager.action_material_set(self._line(self.board).id, 8)

    def _logs(self):
        return self.env['construction.exceed.log'].search([
            ('res_model', '=', self.request._name), ('res_id', '=', self.request.id)])

    def _activities(self, summary):
        return self.request.activity_ids.filtered(lambda a: a.summary == summary)

    # ------------------------------------------------------------------
    # M127-01
    # ------------------------------------------------------------------
    def test_new_request_is_in_analysis(self):
        self.assertEqual(self.request.analysis_state, 'analysis')
        data = self.as_manager.get_work_data()['analysis']
        self.assertTrue(data['active'])
        self.assertTrue(data['can_approve'])
        self.assertEqual(data['button'], 'Aprobar requerimiento')
        with self.assertRaises(UserError):
            self.as_manager.action_request_cut()
        home = self.request.with_user(self.manager).get_home_data()
        card = next(c for c in home['columns']['analysis'] if c['id'] == self.request.id)
        self.assertEqual(card['button'], 'Analizar y aprobar')

    def test_approve_reopen_and_request(self):
        self.as_manager.action_analysis_approve('Todo calza')
        self.assertEqual(self.request.analysis_state, 'approved')
        self.assertEqual(self.request.analysis_approved_by, self.manager)
        self.assertTrue(self.request.analysis_approved_date)
        self.assertIn('aprobó el requerimiento', self.request.message_ids[0].body)
        self.assertFalse(self._logs())
        self.as_manager.action_analysis_reopen()
        self.assertEqual(self.request.analysis_state, 'analysis')
        self.assertFalse(self.request.analysis_approved_by)
        self.as_manager.action_analysis_approve()
        self.as_manager.action_request_cut()
        self.assertTrue(self.request.global_cut_id)
        self.assertFalse(self.as_manager.get_work_data()['analysis']['can_reopen'])
        with self.assertRaises(UserError):
            self.as_manager.action_analysis_reopen()

    def test_only_the_plant_manager_approves(self):
        for user in (self.project_head, self.worker, self.keeper):
            with self.assertRaises(AccessError):
                self.request.with_user(user).action_analysis_approve()
        self.assertFalse(self.request.with_user(self.project_head).get_work_data()[
            'analysis']['can_approve'])

    def test_more_material_after_approving_goes_back(self):
        self.as_manager.action_analysis_approve()
        self._over()
        self.assertEqual(self.request.analysis_state, 'analysis')

    def test_switch_off_creates_approved(self):
        self.company.construction_block_analysis = False
        floor = self._space('Dpto 401').construction_floor_task_id
        wizard = self.env['construction.plan.production.wizard'].with_user(
            self.project_head).with_context(
            default_plan_id=self.plan_126.id,
            construction_selection_task_ids=floor.ids).create({})
        request = self.env['construction.manufacturing.request'].browse(
            wizard.action_create()['res_id'])
        self.assertEqual(request.analysis_state, 'approved')
        self.assertFalse(request.with_user(self.manager).get_work_data()['analysis']['active'])

    # ------------------------------------------------------------------
    # M127-02
    # ------------------------------------------------------------------
    def test_versus_root_and_levels(self):
        self._over()
        versus = self.as_manager.get_versus()
        board = next(r for r in versus['rows'] if r['product_id'] == self.board.id)
        self.assertEqual((board['plan'], board['real']), (7, 8))
        self.assertTrue(board['over'])
        self.assertAlmostEqual(board['pct'], 100 / 7, places=2)
        self.assertEqual(versus['rows'][0]['kind'], 'board')
        # Paquete 1.33, M133-08: lo escrito es lo real desde que se guarda.
        self.assertEqual(versus['origin'], 'manual')
        self.assertAlmostEqual(versus['plan_amount'], 7 * 10.0)
        self.assertAlmostEqual(versus['real_amount'], 8 * 10.0)
        # Lo escrito es del total: un mueble solo dice su plan.
        kitchen = self._space('Dpto 301')
        level = self.as_manager.get_versus([kitchen.id])
        self.assertFalse(level['own_real'])
        self.assertEqual(next(r for r in level['rows'] if r['product_id'] == self.board.id)[
            'plan'], 3)

    def test_versus_without_amounts(self):
        blind = self.request.with_user(self.blind)
        self.assertFalse(self.blind.has_group(AMOUNTS))
        versus = blind.get_versus()
        self.assertFalse(versus['see_amounts'])
        self.assertNotIn('plan_amount', versus)
        for row in versus['rows']:
            for key in ('plan_amount', 'real_amount', 'diff_amount', 'price'):
                self.assertNotIn(key, row)
        dialog = blind.get_analysis_dialog_data()
        self.assertNotIn('plan_amount', dialog['versus'])

    # ------------------------------------------------------------------
    # M127-05
    # ------------------------------------------------------------------
    def test_within_tolerance_does_not_warn(self):
        self.as_manager.action_analysis_approve()
        self.assertEqual(self.request.analysis_state, 'approved')
        self.assertFalse(self.request.analysis_alert)
        self.assertFalse(self._activities('Revisar desvío de producción'))
        self.assertFalse(self._logs())

    def test_warn_approves_and_tells_the_head(self):
        self._over()
        notice = self.as_manager.get_work_data()['analysis']['notice']
        self.assertIn('1 material sobre la tolerancia del 5', notice)
        self.assertIn('Solo alerta', notice)
        self.as_manager.action_analysis_approve('Merma de la optimización')
        self.assertEqual(self.request.analysis_state, 'approved')
        self.assertTrue(self.request.analysis_alert)
        activity = self._activities('Revisar desvío de producción')
        self.assertEqual(activity.user_id, self.project_head)
        self.assertIn('8', activity.note)
        self.assertIn(self.request.name, self.site.message_ids[0].body)
        log = self._logs()
        self.assertEqual(log.product_id, self.board)
        self.assertEqual(log.qty, 1)
        self.assertEqual(log.reason, 'Merma de la optimización')
        # El pedido para corte no vuelve a pedir aprobación por lo aprobado.
        self.as_manager.action_request_cut()
        self.assertEqual(self.request.global_cut_id.construction_exceed_state, 'approved')
        self.assertFalse(self._activities('Aprobar el exceso del corte'))

    def test_warn_with_the_approvals_engine_does_not_ask(self):
        self.company.construction_approval_engine = 'approvals'
        self._over()
        self.as_manager.action_analysis_approve()
        self.assertEqual(self.request.analysis_state, 'approved')
        self.assertFalse(self.env['approval.request'].search([
            ('construction_res_model', '=', self.request._name),
            ('construction_res_id', '=', self.request.id)]))
        self.assertTrue(self._activities('Revisar desvío de producción'))

    def test_additional_approval_in_the_view(self):
        self.plan_126.sudo().exceed_policy_production = 'approval'
        self._over()
        self.assertEqual(self.as_manager.get_work_data()['analysis']['button'],
                         'Enviar a aprobación')
        self.as_manager.action_analysis_approve()
        self.assertEqual(self.request.analysis_state, 'pending')
        self.assertTrue(self._activities('Aprobar desvío del requerimiento'))
        with self.assertRaises(UserError):
            self.as_manager.action_request_cut()
        with self.assertRaises(AccessError):
            self.as_manager.action_analysis_approve_deviation('Soy planta')
        head = self.request.with_user(self.project_head)
        self.assertTrue(head.get_work_data()['analysis']['can_approve_deviation'])
        head.action_analysis_approve_deviation('Merma alta')
        self.assertEqual(self.request.analysis_state, 'approved')
        self.assertEqual(self.request.analysis_approved_by, self.project_head)
        self.assertEqual(self._logs().reason, 'Merma alta')
        self.assertFalse(self._activities('Aprobar desvío del requerimiento'))
        self.as_manager.action_request_cut()
        self.assertEqual(self.request.global_cut_id.construction_exceed_state, 'approved')

    def test_additional_approval_in_the_approvals_app(self):
        self.company.construction_approval_engine = 'approvals'
        self.plan_126.sudo().exceed_policy_production = 'approval'
        self.env['construction.approval.route'].search([]).active = False
        route = self.env['construction.approval.route'].create({
            'name': 'Producción (test 1.27)', 'company_id': self.company.id,
            'document_type': 'production', 'change_type': 'all',
            'approver_ids': [(0, 0, {'user_id': self.project_head.id})]})
        self._over()
        self.as_manager.action_analysis_approve()
        self.assertEqual(self.request.analysis_state, 'pending')
        approval = self.request.construction_approval_id
        self.assertTrue(approval)
        self.assertEqual(approval.category_id, route.category_id)
        with self.assertRaises(UserError):
            self.request.with_user(self.project_head).action_analysis_approve_deviation()
        approval.with_user(self.project_head).action_approve()
        self.assertEqual(self.request.analysis_state, 'approved')
        self.assertEqual(len(self._logs()), 1)

    def test_rejected_in_approvals_goes_back(self):
        self.company.construction_approval_engine = 'approvals'
        self.plan_126.sudo().exceed_policy_production = 'approval'
        self.env['construction.approval.route'].search([]).active = False
        self.env['construction.approval.route'].create({
            'name': 'Producción (test 1.27)', 'company_id': self.company.id,
            'document_type': 'production', 'change_type': 'all',
            'approver_ids': [(0, 0, {'user_id': self.project_head.id})]})
        self._over()
        self.as_manager.action_analysis_approve()
        # Volver a analizar cancela la solicitud.
        self.as_manager.action_analysis_reopen()
        self.assertEqual(self.request.analysis_state, 'analysis')
        self.assertEqual(self.request.construction_approval_ids.request_status, 'cancel')

    def test_block_does_not_approve(self):
        self.plan_126.sudo().exceed_policy_production = 'block'
        self._over()
        with self.assertRaisesRegex(UserError, 'bloquea el desvío.*Melamina|bloquea el desvío'):
            self.as_manager.action_analysis_approve()
        self.assertEqual(self.request.analysis_state, 'analysis')
        self.assertTrue(self.as_manager.get_analysis_dialog_data()['blocked'])

    def test_dialog_rule_and_source(self):
        data = self.as_manager.get_analysis_dialog_data()
        self.assertEqual(data['policy'], 'warn')
        self.assertEqual(data['policy_label'], 'Solo alerta')
        self.assertEqual(data['source'], 'del plan')
        self.assertEqual(data['tolerance'], 5.0)


@tagged('post_install', '-at_install')
class TestScreens127Analysis(HttpCase, TestPackage127Analysis):
    """Pantallas 20 y 21 en el navegador, con el jefe de planta."""
    browser_size = '1280x800'

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.manager.password = cls.manager.login

    def test_tour_analysis(self):
        self._over()
        self.start_tour('/odoo', 'al_construction_package127_analysis', login='m126_planta')
        self.assertEqual(self.request.analysis_state, 'approved')
        self.assertEqual(self.request.analysis_comment, 'Merma de la optimización')
