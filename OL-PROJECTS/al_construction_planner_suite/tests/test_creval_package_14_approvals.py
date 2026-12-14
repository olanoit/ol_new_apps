# -*- coding: utf-8 -*-
"""Paquete 14 de CREVAL, entrega 3 · CR-119, CR-120, CR-121 (cambio de obra),
CR-124 y CR-125. Usuarios sin derechos de administrador; datos ficticios."""
from datetime import date, timedelta

from odoo import Command, fields
from odoo.exceptions import AccessError, UserError
from odoo.tests import HttpCase, new_test_user, tagged

from .common import PlannerCommon

P = 'al_construction_planner.'
OWN = P + 'group_planner_own_sites'


class CrevalApprovals14Common(PlannerCommon):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        env = cls.env
        base = f'base.group_user,{P}group_planner_planner,{P}group_planner_user'
        cls.ana = new_test_user(env, 'p14_ana', name='Coordinación A (test)',
                                groups=f'{base},{OWN}')
        cls.bea = new_test_user(env, 'p14_bea', name='Coordinación B (test)',
                                groups=f'{base},{OWN}')
        # Por correo: la actividad igual se ve en Odoo.
        cls.manager = new_test_user(env, 'p14_gerente', name='Gerencia (test)', groups=base,
                                    notification_type='email')
        cls.management = env['res.groups'].create({
            'name': 'Gerencia de operaciones (test)', 'user_ids': [(6, 0, cls.manager.ids)]})
        env['tier.definition'].search([('model', '=like', 'construction.%')]).active = False
        cls.project.user_id = cls.ana
        cls.other_site = env['project.project'].create({
            'name': 'Obra B (test)', 'is_construction_site': True, 'user_id': cls.bea.id})

    def _rules(self, model, backup=False, level2=None):
        field = self.env['ir.model.fields']._get(model, 'project_manager_id')
        common = {'model_id': self.env['ir.model']._get_id(model), 'approve_sequence': True,
                  'definition_type': 'domain', 'definition_domain': '[]'}
        second = {'review_type': 'individual', 'reviewer_id': level2.id} if level2 else {
            'review_type': 'group', 'reviewer_group_id': self.management.id}
        return self.env['tier.definition'].create([
            dict(common, name='Nivel 1 (test)', sequence=20, review_type='field',
                 reviewer_field_id=field.id,
                 construction_backup_group_id=backup and self.management.id),
            dict(common, name='Nivel 2 (test)', sequence=10, **second)])

    def _ready_plan(self):
        self._generate()
        lines = self.plan.line_ids
        lines.filtered(lambda l: not l.stage).stage = 'production'
        for line in lines.filtered(lambda l: not l.price_unit_planned):
            line.price_unit_planned = 10.0

    def _activities(self, record, user):
        return self.env['mail.activity'].search([
            ('res_model', '=', record._name), ('res_id', '=', record.id),
            ('user_id', '=', user.id)])

    def _review(self, record, user, method='validate_tier'):
        record.invalidate_recordset()
        res = getattr(record.with_user(user), method)()
        self.env.flush_all()
        record.invalidate_recordset()
        return res

    def _change(self, project=None, plan=None, task=None):
        return self.env['construction.change.order'].create({
            'project_id': (project or self.project).id, 'kind': 'additional',
            'reason': 'Pedido del cliente (test)',
            'line_ids': [Command.create({
                'task_id': task.id if task else self.space_501.id, 'resource_type': 'material',
                'product_id': self.p_cognac.id, 'stage': 'production', 'qty': 2,
                'price_unit': 50.0, 'sale_price_unit': 80.0})]})


@tagged('post_install', '-at_install')
class TestCrevalPackage14Approvals(CrevalApprovals14Common):

    # ------------------------------------------------------------------
    # CR-124 · actividades y bandeja
    # ------------------------------------------------------------------
    def test_plan_activity_follows_the_level(self):
        rules = self._rules('construction.resource.plan')
        self.assertEqual(set(rules.mapped('notify_on_pending')), {True})
        self.assertEqual(set(rules.mapped('notify_on_accepted')), {True})
        rules[1].construction_activity_days = 3
        self._ready_plan()
        self.plan.with_user(self.planner).action_request_approval()
        self.assertEqual(self.plan.state, 'to_approve')
        self.assertEqual(self.plan.project_manager_id, self.ana)
        first = self._activities(self.plan, self.ana)
        self.assertEqual(first.summary, 'Aprobar (Nivel 1 (test))')
        self.assertEqual(first.date_deadline,
                         fields.Date.context_today(self.plan) + timedelta(days=1))
        self.assertFalse(self._activities(self.plan, self.manager))
        self._review(self.plan, self.ana)
        self.assertFalse(self._activities(self.plan, self.ana))
        second = self._activities(self.plan, self.manager)
        self.assertEqual(second.summary, 'Aprobar (Nivel 2 (test))')
        self.assertEqual(second.date_deadline,
                         fields.Date.context_today(self.plan) + timedelta(days=3))
        self._review(self.plan, self.manager)
        self.assertEqual(self.plan.state, 'approved')
        self.assertFalse(self._activities(self.plan, self.manager))

    def test_reject_closes_the_activities(self):
        self._rules('construction.resource.plan', backup=True)
        self._ready_plan()
        self.plan.with_user(self.planner).action_request_approval()
        for user in (self.ana, self.manager):
            self.assertTrue(self._activities(self.plan, user))
        self._review(self.plan, self.ana, 'reject_tier')
        for user in (self.ana, self.manager):
            self.assertFalse(self._activities(self.plan, user))

    def test_inbox_lists_what_the_user_reviews_now(self):
        self._rules('construction.change.order')
        change = self._change()
        change.action_construction_request_approval()
        self.env.flush_all()
        action = self.env['ir.actions.act_window']._for_xml_id(
            P + 'action_construction_to_approve')
        self.assertIn('construction_todo', action['domain'])
        Review = self.env['tier.review']

        def inbox(user):
            return Review.with_user(user).search([
                ('construction_todo', '=', True), ('reviewer_ids', 'in', user.ids),
                ('model', '=', change._name), ('res_id', '=', change.id)])
        self.assertEqual(len(inbox(self.ana)), 1)
        self.assertFalse(inbox(self.manager))
        row = inbox(self.ana)
        self.assertIn(change.name, row.construction_document)
        self.assertEqual(row.construction_project_id, self.project)
        self.assertEqual(row.action_construction_open_document()['res_id'], change.id)
        self.assertEqual(self.env['construction.change.order'].with_user(self.ana).search(
            [('can_review', '=', True), ('id', '=', change.id)]), change)
        self.assertFalse(self.env['construction.change.order'].with_user(self.manager).search(
            [('can_review', '=', True), ('id', '=', change.id)]))

    # ------------------------------------------------------------------
    # CR-120 · respaldo
    # ------------------------------------------------------------------
    def test_backup_group(self):
        self._rules('construction.change.order', backup=True, level2=self.planner)
        change = self._change()
        change.action_construction_request_approval()
        self._review(change, self.manager)
        review = change.review_ids.sorted('sequence')[0]
        self.assertEqual(review.status, 'approved')
        self.assertTrue(review.construction_by_backup)
        self.assertTrue(change.message_ids.filtered(
            lambda m: 'Aprobado por respaldo' in (m.body or '')))

    def test_without_backup_only_the_manager_of_the_site(self):
        self._rules('construction.change.order')
        change = self._change()
        change.action_construction_request_approval()
        self.assertFalse(change.with_user(self.manager).can_review)
        self.assertFalse(change.with_user(self.planner).can_review)
        self.assertTrue(change.with_user(self.ana).can_review)
        self._review(change, self.ana)
        self.assertFalse(change.review_ids.sorted('sequence')[0].construction_by_backup)

    # ------------------------------------------------------------------
    # CR-121 · cambio de obra
    # ------------------------------------------------------------------
    def test_change_enters_the_plan_with_the_last_level(self):
        self._rules('construction.change.order')
        self._generate_and_approve()
        change = self._change()
        head = new_test_user(self.env, 'p14_jefatura', name='Jefatura (test)',
                             groups=P + 'group_planner_manager')
        with self.assertRaisesRegex(UserError, 'Solicitar aprobación'):
            change.with_user(head).action_approve()
        change.with_user(self.planner).action_construction_request_approval()
        with self.assertRaises(UserError):
            change.line_ids.with_user(self.planner).qty = 5
        self._review(change, self.ana)
        self.assertEqual(change.state, 'draft')
        self.assertFalse(change.plan_line_ids)
        self._review(change, self.manager)
        self.assertEqual(change.state, 'approved')
        self.assertEqual(len(change.plan_line_ids), 1)

    def test_change_manager_approves_alone(self):
        """Nota de la matriz, proceso 3: con la gerencia de respaldo en el
        primer nivel y la opción «Approve Sequence Bypass» de OCA en el
        segundo, aprueba los dos con un paso."""
        rules = self._rules('construction.change.order', backup=True)
        rules[1].approve_sequence_bypass = True
        self._generate_and_approve()
        change = self._change()
        change.action_construction_request_approval()
        self._review(change, self.manager)
        self.assertEqual(change.state, 'approved')

    # ------------------------------------------------------------------
    # CR-125 · solo sus obras
    # ------------------------------------------------------------------
    def test_own_sites(self):
        Project = self.env['project.project']
        both = self.project | self.other_site
        domain = [('id', 'in', both.ids)]
        self.assertEqual(Project.with_user(self.ana).search(domain), self.project)
        self.assertEqual(Project.with_user(self.manager).search(domain), both)
        Plan = self.env['construction.resource.plan']
        plans = self.plan | Plan.create({'project_id': self.other_site.id})
        self.assertEqual(Plan.with_user(self.ana).search([('id', 'in', plans.ids)]), self.plan)
        self.assertEqual(Plan.with_user(self.bea).search([('id', 'in', plans.ids)]),
                         plans - self.plan)
        self.assertFalse(self.env['construction.resource.plan.line'].with_user(self.bea).search(
            [('plan_id', '=', self.plan.id)]))
        self.assertFalse(self.env['project.task'].with_user(self.bea).search(
            [('project_id', '=', self.project.id)]))
        # Como seguidora también es suya.
        self.other_site.message_subscribe(self.ana.partner_id.ids)
        self.assertEqual(Project.with_user(self.ana).search(domain), both)
        # Un proyecto que no es obra no cambia.
        office = Project.create({'name': 'Oficina (test)'})
        self.assertTrue(office.with_user(self.bea).has_access('read'))

    def test_pending_reviewer_sees_a_document_of_another_site(self):
        self._rules('construction.change.order', level2=self.bea)
        self._generate_and_approve()
        change = self._change()
        self.assertFalse(change.with_user(self.bea).has_access('read'))
        change.action_construction_request_approval()
        self._review(change, self.ana)
        self.assertTrue(change.with_user(self.bea).has_access('read'))
        self.assertTrue(self._activities(change, self.bea))
        # Abre el formulario con su obra y sus líneas.
        data = change.with_user(self.bea).web_read({
            'project_id': {'fields': {'display_name': {}}}, 'line_ids': {'fields': {'qty': {}}}})
        self.assertEqual(data[0]['project_id']['display_name'], self.project.display_name)
        self.assertEqual(data[0]['line_ids'][0]['qty'], 2)
        res = self._review(change, self.bea)
        self.assertEqual(change.state, 'approved')
        self.assertFalse(change.with_user(self.bea).has_access('read'))
        self.assertEqual(res['res_model'], 'tier.review')
        self.assertFalse(self.project.with_user(self.bea).has_access('read'))

    def test_foreign_site_stays_closed(self):
        with self.assertRaises(AccessError):
            self.plan.with_user(self.bea).action_request_approval()

    # ------------------------------------------------------------------
    # Requerimiento de obra y metrado
    # ------------------------------------------------------------------
    def _request(self):
        requester = new_test_user(
            self.env, 'p14_solicita', name='Residencia (test)',
            groups='al_construction_material_request.group_construction_requester')
        self.project.message_subscribe(requester.partner_id.ids)
        self.company._al_construction_ensure_setup()
        return self.env['construction.material.request'].with_user(requester).create({
            'project_id': self.project.id,
            'line_ids': [Command.create({
                'product_id': self.p_screw.id, 'product_uom_id': self.p_screw.uom_id.id,
                'product_qty': 1})]})

    def test_request_levels_create_their_activity(self):
        groups = self.env.ref('al_construction_material_request.group_construction_requester')
        for user in (self.ana, self.bea, self.manager):
            user.group_ids += groups
        self._rules('construction.material.request', backup=True)
        request = self._request()
        self.assertFalse(request.with_user(self.bea).has_access('read'))
        request.action_request_approval()
        request = self.env[request._name].browse(request.id)
        self.assertTrue(self._activities(request, self.ana))
        self._review(request, self.ana)
        self.assertFalse(self._activities(request, self.ana))
        self.assertEqual(self._activities(request, self.manager).summary,
                         'Aprobar (Nivel 2 (test))')
        self._review(request, self.manager)
        self.assertFalse(self._activities(request, self.manager))


@tagged('post_install', '-at_install')
class TestCrevalPackage14ApprovalsEngine(TestCrevalPackage14Approvals):
    """Los mismos documentos con el motor de la app Aprobaciones: el plan sigue
    sus rutas y los que no la tienen, las reglas por niveles."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.company.construction_approval_engine = 'approvals'

    # El plan y el requerimiento van por Aprobaciones: lo cubre test_approvals_v19.
    test_plan_activity_follows_the_level = None
    test_reject_closes_the_activities = None
    test_request_levels_create_their_activity = None


@tagged('post_install', '-at_install')
class TestCrevalPackage14ApprovalsTour(CrevalApprovals14Common, HttpCase):

    def test_request_and_inbox(self):
        self._rules('construction.change.order', level2=self.bea)
        self._generate_and_approve()
        change = self._change()
        self.start_tour(
            '/odoo/action-al_construction_planner_sale.action_construction_change_order/%s'
            % change.id, 'al_planner_creval14_request', login=self.ana.login)
        self._review(change, self.ana)
        self.start_tour('/odoo/action-al_construction_planner.action_construction_to_approve',
                        'al_planner_creval14_inbox', login=self.bea.login)
        change.invalidate_recordset()
        self.assertEqual(change.state, 'approved')
