# -*- coding: utf-8 -*-
"""Paquete 1.30, entrega 1: estado de la planificación de la obra (M130-01)
y partes exigidas para operar con su autorización (M130-02). Obra A: solo
alcance, sin productos; obra B: el plan aprobado de la base común. Datos
ficticios."""
from odoo import Command
from odoo.exceptions import UserError
from odoo.tests import HttpCase, new_test_user, tagged

from .common import PlannerCommon
from .test_approvals_v19 import ApprovalRoutesMixin

GRP = 'al_construction_planner.group_planner_'


class OperationParts(PlannerCommon):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.company.construction_required_parts = 'scope,cost,materials'
        cls.env['tier.definition'].search(
            [('model', '=', 'construction.operation.request')]).active = False
        cls.head_user = new_test_user(
            cls.env, 'jefe_130', name='Jefatura de proyectos (test 1.30)',
            groups=f'{GRP}user,{GRP}plan_planner,{GRP}planner')
        cls.viewer = new_test_user(
            cls.env, 'usuario_130', name='Usuario del planificador (test 1.30)',
            groups=f'{GRP}user')
        cls.manager = new_test_user(
            cls.env, 'gerente_130', name='Gerencia (test 1.30)',
            groups=f'{GRP}user,{GRP}manager')
        Task = cls.env['project.task']
        cls.site_a = cls.env['project.project'].create({
            'name': 'Obra solo alcance (test 1.30)', 'is_construction_site': True})

        def task(name, level, parent=None):
            return Task.create({'name': name, 'project_id': cls.site_a.id,
                                'construction_level': level,
                                'parent_id': parent.id if parent else False})

        cls.floors_a = Task
        cls.spaces_a = Task
        for number in (1, 2, 3):
            floor = task('Piso %s' % number, 'floor')
            cls.floors_a |= floor
            apartment = task('Dpto %s01' % number, 'apartment', floor)
            for name in ('Cocina', 'Closet'):
                cls.spaces_a |= task(name, 'space', apartment)

    def _parts(self, project, user=None):
        data = project.with_user(user or self.viewer).get_construction_planning_matrix()
        return {part['code']: part for part in data['parts']}, data

    def _request(self, project, user=None, **toggles):
        wizard = self.env['construction.operation.request.wizard'].with_user(
            user or self.head_user).create(dict({'project_id': project.id,
                                                 'reason': 'Obra en curso (test)'}, **toggles))
        wizard.action_send()
        return project.construction_operation_request_ids[:1]


@tagged('post_install', '-at_install')
class TestPackage130Matrix(OperationParts):
    """M130-01: la matriz, la tira y el veredicto."""

    def test_site_a_just_loaded(self):
        parts, data = self._parts(self.site_a)
        self.assertEqual(data['verdict']['code'], 'no')
        self.assertEqual(data['verdict']['label'], 'No opera')
        self.assertEqual(data['verdict']['cause'], 'Faltan Costo y Materiales')
        self.assertEqual((parts['scope']['state'], parts['scope']['count'],
                          parts['scope']['total']), ('loaded', 6, 6))
        self.assertTrue(parts['scope']['required'])
        self.assertFalse(parts['scope']['missing'])
        for code in ('cost', 'materials'):
            self.assertEqual((parts[code]['state'], parts[code]['count']), ('none', 0))
            self.assertTrue(parts[code]['required'] and parts[code]['missing'])
        for code in ('time', 'labor'):
            self.assertEqual(parts[code]['state'], 'none')
            self.assertFalse(parts[code]['required'])
        self.assertEqual([row['name'] for row in data['rows']], ['Piso 1', 'Piso 2', 'Piso 3'])
        for row in data['rows']:
            counts = {part['code']: part['count'] for part in row['parts']}
            self.assertEqual(counts, {'scope': 2, 'time': 0, 'cost': 0, 'materials': 0,
                                      'labor': 0})
            self.assertEqual(row['operates'], 'no')
        self.assertFalse(data['can_request'], 'El usuario sin jefatura no solicita.')
        self.assertTrue(self._parts(self.site_a, self.head_user)[1]['can_request'])

    def test_draft_plan_loads_two_floors(self):
        plan = self.env['construction.resource.plan'].create({'project_id': self.site_a.id})
        for space in self.spaces_a.filtered(lambda s: s.parent_id.parent_id
                                            in self.floors_a[:2]):
            self.env['construction.resource.plan.line'].create({
                'plan_id': plan.id, 'task_id': space.id, 'resource_type': 'material',
                'product_id': self.p_white.id, 'product_uom_id': self.unit.id,
                'qty_planned': 1.0, 'price_unit_planned': 50.0,
                'stage': 'production'})
        parts, data = self._parts(self.site_a)
        for code in ('cost', 'materials'):
            self.assertEqual((parts[code]['state'], parts[code]['count']), ('loaded', 4))
        rows = {row['name']: {p['code']: p for p in row['parts']} for row in data['rows']}
        self.assertEqual((rows['Piso 1']['cost']['state'], rows['Piso 1']['cost']['count']),
                         ('loaded', 2))
        self.assertEqual(rows['Piso 3']['cost']['state'], 'none')
        self.assertEqual(data['verdict']['code'], 'no')

    def test_site_b_operates(self):
        self._generate_and_approve()
        parts, data = self._parts(self.project)
        self.assertEqual(data['verdict']['code'], 'ok')
        self.assertEqual(data['verdict']['label'], 'Opera')
        self.assertEqual(parts['cost']['state'], 'approved')
        self.assertEqual(parts['materials']['state'], 'approved')
        self.assertEqual(parts['scope']['state'], 'approved')

    def test_strip_and_home(self):
        home = self.env['construction.planner.home'].with_user(self.viewer).get_home_planning(
            self.site_a.ids)[self.site_a.id]
        self.assertEqual([cell['code'] for cell in home['strip']],
                         ['scope', 'time', 'cost', 'materials', 'labor'])
        strip = {cell['code']: cell for cell in home['strip']}
        self.assertEqual(strip['scope']['state'], 'loaded')
        self.assertTrue(strip['cost']['missing'] and strip['materials']['missing'])
        self.assertEqual(home['verdict']['short'], 'No opera')

    def test_tree_column(self):
        self._generate_and_approve()
        nodes = self.plan.with_user(self.planner).get_tree_nodes('root')
        self.assertEqual(len(nodes[0]['planning']), 5)
        floors = self.plan.with_user(self.planner).get_tree_nodes(nodes[0]['key'])
        self.assertTrue(all(node.get('planning') for node in floors))

    def test_missing_filter(self):
        Project = self.env['project.project'].with_user(self.viewer)
        missing = Project.search([('construction_missing_required', '=', True)])
        self.assertIn(self.site_a, missing)

    def test_cells_open_for_a_user(self):
        floor = self.floors_a[0]
        for code in ('scope', 'time', 'cost', 'materials', 'labor'):
            for group in (False, floor.id):
                action = self.site_a.with_user(self.viewer).action_construction_planning_open(
                    code, group)
                self.assertIn(action['type'], ('ir.actions.act_window', 'ir.actions.client'))
                if action.get('res_model'):
                    self.env[action['res_model']].with_user(self.viewer).search(
                        action.get('domain') or [])


@tagged('post_install', '-at_install')
class TestPackage130Operate(OperationParts):
    """M130-02: configuración, autorización y control."""

    def test_scope_always_required(self):
        self.company.construction_required_parts = 'cost'
        self.assertEqual(self.site_a._construction_company_parts(), {'scope', 'cost'})

    def test_wizard_toggles_and_reason(self):
        wizard = self.env['construction.operation.request.wizard'].with_user(
            self.head_user).create({'project_id': self.site_a.id})
        self.assertTrue(wizard.show_cost and wizard.show_materials)
        self.assertFalse(wizard.show_time or wizard.show_labor)
        self.assertIn('Tiempo y Mano de obra no se exigen', wizard.skipped_note)
        with self.assertRaisesRegex(UserError, 'motivo'):
            wizard.action_send()
        wizard.write({'waive_cost': False, 'waive_materials': False, 'reason': 'x'})
        self.assertFalse(wizard.can_send)
        with self.assertRaises(UserError):
            wizard.action_send()

    def test_only_head_requests(self):
        with self.assertRaises(UserError):
            self.site_a.with_user(self.viewer).action_construction_request_operation()

    def test_request_without_route_approves(self):
        request = self._request(self.site_a)
        self.assertEqual(request.state, 'approved')
        self.assertEqual(self.site_a.construction_waived_parts, 'cost,materials')
        parts, data = self._parts(self.site_a)
        self.assertEqual(data['verdict']['code'], 'authorized')
        self.assertEqual(data['verdict']['label'], 'Opera con autorización')
        self.assertEqual(parts['scope']['state'], 'approved')
        self.assertEqual({row['operates'] for row in data['rows']}, {'authorized'})
        self.assertTrue(data['can_restore'] is False, 'El usuario sin jefatura no vuelve atrás.')
        self.assertIn('Solo con Alcance', data['verdict']['cause'])
        # Volver a lo que exige la empresa.
        self.site_a.with_user(self.head_user).action_construction_restore_parts()
        self.assertFalse(self.site_a.construction_waiver_date)
        self.assertEqual(self._parts(self.site_a)[1]['verdict']['code'], 'no')

    def test_tier_validation_engine(self):
        self.env['tier.definition'].create({
            'model_id': self.env['ir.model']._get_id('construction.operation.request'),
            'review_type': 'individual', 'reviewer_id': self.manager.id,
            'definition_domain': '[]'})
        request = self._request(self.site_a, waive_materials=False)
        self.assertEqual(request.state, 'to_approve')
        self.assertEqual(self._parts(self.site_a)[1]['verdict']['code'], 'pending')
        self.assertFalse(self.site_a.construction_waiver_date)
        request.with_user(self.manager).validate_tier()
        self.assertEqual(request.state, 'approved')
        self.assertEqual(self.site_a.construction_waived_parts, 'cost')
        self.assertEqual(self.site_a.construction_waiver_user_id, self.manager)
        # Sigue faltando Materiales: no opera.
        self.assertEqual(self._parts(self.site_a)[1]['verdict']['cause'], 'Falta Materiales')

    def test_tier_validation_refused(self):
        self.env['tier.definition'].create({
            'model_id': self.env['ir.model']._get_id('construction.operation.request'),
            'review_type': 'individual', 'reviewer_id': self.manager.id,
            'definition_domain': '[]'})
        request = self._request(self.site_a)
        request.with_user(self.manager).reject_tier()
        self.assertEqual(request.state, 'refused')
        self.assertFalse(self.site_a.construction_waiver_date)
        self.assertIn('rechazó', self.site_a.message_ids[0].body)

    def test_control_stops_manufacturing(self):
        self._generate_and_approve()
        self.assertFalse(self.plan.check_tree_action(
            'al_construction_planner_mrp.action_plan_production_wizard', ['p']))
        # La empresa pasa a exigir Mano de obra y Tiempo.
        self.company.construction_required_parts = 'scope,time,cost,materials,labor'
        self.env['construction.space.stage'].search(
            [('project_id', '=', self.project.id)]).unlink()
        action = self.plan.with_user(self.planner).check_tree_action(
            'al_construction_planner_mrp.action_plan_production_wizard',
            [str(self.floor.id)])
        self.assertEqual(action['tag'], 'al_construction_planner.operation_blocked')
        self.assertEqual(action['params']['title'], 'Aún no se puede fabricar el Piso 05')
        self.assertEqual([p['code'] for p in action['params']['parts']], ['time'])
        self.assertIn('les falta una parte que la empresa exige', action['params']['subtitle'])
        # El control en el servidor.
        with self.assertRaisesRegex(UserError, 'Aún no se puede fabricar'):
            self.project._construction_operation_raise('manufacture', self.space_501)
        # Las demás acciones no cambian.
        self.assertFalse(self.plan.check_tree_action(
            'al_construction_planner_purchase.action_plan_purchase_wizard', ['p']))

    def test_control_result_per_part(self):
        self._generate_and_approve()
        self.company.construction_required_parts = 'scope,cost'
        check = self.project._construction_operation_check(
            'manufacture', self.space_501 | self.space_502)
        results = {part['code']: part['result'] for part in check['parts']}
        self.assertFalse(check['stop'])
        self.assertEqual(results['cost'], 'planned')
        self.assertIn(results['time'], ('planned', 'without'))


@tagged('post_install', '-at_install')
class TestPackage130Approvals(ApprovalRoutesMixin, OperationParts):
    """M130-02 con el motor Aprobaciones."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls._setup_routes()
        cls._route('Operar con lo cargado (test)', 'operation', users=cls.boss)

    def test_approvals_engine(self):
        wizard = self.env['construction.operation.request.wizard'].with_user(
            self.head_user).create({'project_id': self.site_a.id})
        self.assertIn('Gerencia (test)', wizard.approvers)
        request = self._request(self.site_a)
        self.assertEqual(request.state, 'to_approve')
        self.assertEqual(request.construction_approval_engine, 'approvals')
        approval = request.construction_approval_id
        self.assertTrue(approval)
        approval.with_user(self.boss).action_approve()
        self.assertEqual(request.state, 'approved')
        self.assertEqual(self.site_a.construction_waived_parts, 'cost,materials')

    def test_approvals_refused(self):
        request = self._request(self.site_a)
        approval = request.construction_approval_id
        approval.with_user(self.boss).action_refuse()
        self.assertEqual(request.state, 'refused')
        self.assertFalse(self.site_a.construction_waiver_date)


@tagged('post_install', '-at_install')
class TestScreens130Delivery1(HttpCase):

    def test_matrix_tour(self):
        Task = self.env['project.task']
        site = self.env['project.project'].create({
            'name': 'Obra tour 1.30 (test)', 'is_construction_site': True})
        for number in (1, 2):
            floor = Task.create({'name': 'Piso %s' % number, 'project_id': site.id,
                                 'construction_level': 'floor'})
            apartment = Task.create({'name': 'Dpto %s01' % number, 'project_id': site.id,
                                     'construction_level': 'apartment', 'parent_id': floor.id})
            Task.create({'name': 'Cocina', 'project_id': site.id, 'construction_level': 'space',
                         'parent_id': apartment.id})
        self.env.company.construction_required_parts = 'scope,cost,materials'
        self.env['tier.definition'].search(
            [('model', '=', 'construction.operation.request')]).active = False
        self.env.ref('base.user_admin').group_ids = [Command.link(self.env.ref(
            GRP + 'plan_planner').id)]
        self.start_tour('/odoo/action-al_construction_planner.action_planner_construction_sites/%s'
                        % site.id, 'al_construction_package130_matrix', login='admin')
        self.assertTrue(site.construction_waiver_date)
