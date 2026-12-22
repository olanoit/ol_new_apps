# -*- coding: utf-8 -*-
"""Paquete 23 de CREVAL, versión 2: función en obra, listas de responsables y
formas de trabajo (CR-182, puntos 20 a 22; CR-183, puntos 3 y 15). Usuarios
sin derechos de administrador; datos ficticios."""
from odoo import Command
from odoo.exceptions import UserError, ValidationError
from odoo.tests import Form, new_test_user, tagged

from .test_creval_package_23 import PLANNER, Package23Common
from .test_creval_package_23_approvals import RouteHelpers


class FormsCommon(RouteHelpers, Package23Common):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        Function = cls.env['construction.site.function']
        functions = {f.role: f for f in Function.search([])}
        cls.resident_portal = new_test_user(
            cls.env, 'p23_r_portal', name='Residente portal (test)', groups='base.group_portal')
        cls.no_function = new_test_user(
            cls.env, 'p23_sin', name='Sin función (test)', groups='base.group_user')
        for site in 'ab':
            boss, coordinator, resident = (
                getattr(cls, '%s_%s' % (name, site)) for name in ('boss', 'coordinator', 'resident'))
            boss.construction_function_ids = functions['operations_manager']
            coordinator.write({'construction_function_ids': functions['coordinator'].ids,
                               'construction_boss_id': boss.id})
            resident.write({'construction_function_ids': functions['resident'].ids,
                            'construction_boss_id': coordinator.id})
        cls.resident_portal.write({'construction_function_ids': functions['resident'].ids,
                                   'construction_boss_id': cls.coordinator_a.id})
        cls.functions = functions

    def _people(self, site, field):
        self.env.invalidate_all()
        return self.env['res.users'].search(site[field])


@tagged('post_install', '-at_install')
class TestCrevalPackage23Forms(FormsCommon):

    def test_lists_by_function_and_boss(self):
        """CR-182, criterios 13, 14 y 18."""
        site = self.site_a.with_user(self.boss_a)
        self.assertEqual(self._people(site, 'construction_coordinator_domain'), self.coordinator_a)
        self.assertEqual(self._people(site, 'construction_resident_domain'),
                         self.resident_a | self.resident_portal)
        self.assertEqual(self._people(site, 'construction_manager_domain'),
                         self.boss_a | self.boss_b)
        with Form(site) as form:
            form.construction_all_residents = True
            self.assertIn(self.resident_b, self.env['res.users'].search(
                form.construction_resident_domain))
            self.assertNotIn(self.no_function, self.env['res.users'].search(
                form.construction_resident_domain))

    def test_server_checks_function_and_boss(self):
        """CR-182, criterio 14, también por importación."""
        site = self.site_a.with_user(self.coordinator_a)
        site.construction_resident_id = self.resident_portal
        with self.assertRaisesRegex(UserError, 'no está a cargo de usted'):
            site.construction_resident_id = self.resident_b
        with self.assertRaisesRegex(UserError, 'no tiene la función'):
            site.construction_resident_id = self.no_function
        result = self.env['project.project'].with_user(self.coordinator_a).load(
            ['.id', 'construction_resident_id/.id'],
            [[str(self.site_a.id), str(self.resident_b.id)]])
        self.assertFalse(result['ids'])
        self.assertIn('no está a cargo de usted', str(result['messages']))
        # La gerencia presta a la persona de otro equipo, pero con función.
        self.site_a.with_user(self.boss_a).construction_resident_id = self.resident_b
        self.assertEqual(self.site_a.construction_resident_id, self.resident_b)
        with self.assertRaisesRegex(UserError, 'no tiene la función'):
            self.site_a.with_user(self.boss_a).user_id = self.no_function
        self.env.invalidate_all(flush=False)
        # Cambiar «A cargo de» no altera la obra.
        self.coordinator_a.construction_boss_id = self.boss_b
        self.site_a.with_user(self.coordinator_a).construction_resident_id = self.resident_a
        self.assertEqual(self.site_a.user_id, self.coordinator_a)

    def test_only_the_manager_chooses_the_form(self):
        with self.assertRaisesRegex(UserError, 'La forma de trabajo'):
            self.site_a.with_user(self.coordinator_a).construction_work_form = 'no_coordinator'
        site = self.site_a.with_user(self.boss_a)
        site.construction_work_form = 'no_coordinator'
        self.assertFalse(site.user_id)
        self.assertEqual(site.construction_coordinator_placeholder, 'Supervisa el gerente')
        self.assertFalse(site.construction_missing_responsibles)
        self.assertIn(self.boss_a.partner_id, self.site_a.message_partner_ids)
        with self.assertRaisesRegex(UserError, 'sin «Coordinador de obra»'):
            site.user_id = self.coordinator_a
        # En esta forma, los residentes de los coordinadores del gerente.
        self.assertEqual(self._people(site, 'construction_resident_domain'),
                         self.resident_a | self.resident_portal)
        site.write({'construction_work_form': 'full', 'user_id': self.coordinator_a.id})
        self.assertEqual(self.site_a.construction_coordination_id, self.coordinator_a)

    def test_proposed_form(self):
        """La propuesta sale de los responsables de hoy."""
        self.company.construction_distinct_resident = False
        self.site_a.sudo().construction_resident_id = self.coordinator_a
        self.site_b.sudo().user_id = self.boss_b
        self.company.construction_distinct_resident = True
        sites = self.site_a | self.site_b
        self.assertEqual(sites.mapped('construction_proposed_form'),
                         ['coordinator_executes', 'no_coordinator'])
        self.assertEqual(self.env['project.project'].search([
            ('id', 'in', sites.ids), ('construction_work_form', '=', 'full'),
            ('construction_proposed_form', 'in', ('no_coordinator', 'coordinator_executes'))]),
            sites)
        sites.with_user(self.boss_a).action_construction_apply_proposed_form()
        self.assertEqual(sites.mapped('construction_work_form'),
                         ['coordinator_executes', 'no_coordinator'])
        self.assertFalse(self.site_a.construction_resident_id)
        self.assertFalse(self.site_b.user_id)
        self.assertEqual(self.site_a.construction_executor_id, self.coordinator_a)

    def test_assign_wizard(self):
        wizard = self.env['construction.assign.responsibles.wizard'].with_user(self.boss_a)
        with Form(wizard.with_context(default_project_ids=[
                Command.set((self.site_a | self.site_b).ids)])) as form:
            form.work_form = 'no_coordinator'
            form.operations_manager_id = self.boss_a
            self.assertEqual(self.env['res.users'].search(form.resident_domain),
                             self.resident_a | self.resident_portal)
        form.record.action_apply()
        self.assertEqual((self.site_a | self.site_b).mapped('construction_coordination_id'),
                         self.boss_a)
        wizard = self.env['construction.assign.responsibles.wizard'].with_user(
            self.coordinator_b).create({'project_ids': self.site_b.ids,
                                        'resident_id': self.resident_a.id})
        with self.assertRaises(UserError):
            wizard.action_apply()

    def test_propose_positions(self):
        users = self.coordinator_b | self.resident_b | self.boss_b
        users.write({'construction_function_ids': [Command.clear()], 'construction_boss_id': False})
        self.env['res.users']._construction_propose_positions(self.company)
        self.assertEqual(
            [(user.construction_function_ids.role, user.construction_boss_id) for user in users],
            [('coordinator', self.boss_b), ('resident', self.coordinator_b),
             ('operations_manager', self.env['res.users'])])

    def test_function_gives_the_group(self):
        group = self.env.ref(PLANNER + 'group_planner_operations_manager')
        self.assertFalse(self.no_function.has_group(PLANNER + 'group_planner_operations_manager'))
        self.no_function.construction_function_ids = self.functions['operations_manager']
        self.assertIn(group, self.no_function.all_group_ids)

    def test_labels_of_the_documents(self):
        """El coordinador que ejecuta sale como residente en los documentos."""
        request = self._request_for(self.site_a, self.coordinator_a)
        self.site_a.with_user(self.boss_a).construction_work_form = 'coordinator_executes'
        self.assertEqual(request.construction_resident_id, self.coordinator_a)
        self.assertEqual(request.project_manager_id, self.coordinator_a)
        self.site_b.with_user(self.boss_b).construction_work_form = 'no_coordinator'
        other = self._request_for(self.site_b, self.resident_b)
        self.assertEqual(other.project_manager_id, self.boss_b)
        self.assertEqual(self.site_b._construction_supervisor(), self.boss_b)


@tagged('post_install', '-at_install')
class TestCrevalPackage23FormApprovals(FormsCommon):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls._use_approvals()
        cls.company.construction_require_resident = True

    def _sent(self, user, site=None):
        request = self._request_for(site or self.site_a, user)
        request.with_user(user).action_request_approval()
        request.invalidate_recordset()
        return request

    def _history(self, record):
        return ' '.join(record.sudo().message_ids.mapped('body'))

    def test_without_coordinator(self):
        """CR-182, criterio 15; CR-183, criterio 17."""
        self._route('material_request', 'coordinator', 'operations_manager')
        self.site_a.with_user(self.boss_a).construction_work_form = 'no_coordinator'
        request = self._sent(self.resident_a)
        self.assertEqual(self._turn(request), self.boss_a)
        self.assertIn('No aplica: obra sin coordinador', self._history(request))
        approval = request.sudo().construction_approval_id
        self.assertIn('No aplica: obra sin coordinador', approval.construction_skipped_steps)
        self.assertEqual(approval.construction_step_count, 1)
        self._approve(request, self.boss_a)
        self.assertEqual(request.state, 'approved')

    def test_only_step_of_the_coordinator(self):
        """Con un solo tramo, el del coordinador, aprueba el gerente."""
        self._route('material_request', 'coordinator')
        for form in ('no_coordinator', 'coordinator_executes'):
            self.site_a.with_user(self.boss_a).write({
                'construction_work_form': 'full', 'user_id': self.coordinator_a.id,
                'construction_resident_id': self.resident_a.id})
            self.site_a.with_user(self.boss_a).construction_work_form = form
            sender = self.resident_a if form == 'no_coordinator' else self.coordinator_a
            request = self._sent(sender)
            self.assertEqual(self._turn(request), self.boss_a, form)
            self._approve(request, self.boss_a)
            self.assertEqual(request.state, 'approved')

    def test_coordinator_executes(self):
        """CR-182, criterio 16."""
        self._route('material_request', 'coordinator', 'operations_manager')
        self.site_a.with_user(self.boss_a).construction_work_form = 'coordinator_executes'
        self.assertFalse(self.site_a.construction_resident_id)
        request = self._sent(self.coordinator_a)
        self.assertEqual(self._turn(request), self.boss_a)
        self.assertIn('Cumplido: lo pidió el mismo coordinador', self._history(request))
        # Otra persona de la obra envía: el coordinador tampoco se aprueba.
        second = self._sent(self.resident_a)
        self.assertEqual(self._turn(second), self.boss_a)
        self.assertIn('la obra la ejecuta el coordinador', self._history(second))
        self.site_a._construction_check_resident()

    def test_missing_by_form(self):
        self.site_a.with_user(self.boss_a).construction_work_form = 'no_coordinator'
        self.site_a.sudo().construction_operations_manager_id = False
        with self.assertRaisesRegex(UserError, 'Gerente de operaciones'):
            self._sent(self.resident_a)
        self.site_a.sudo().write({'construction_operations_manager_id': self.boss_a.id,
                                  'construction_resident_id': False})
        with self.assertRaisesRegex(UserError, 'Residente de obra'):
            self.site_a._construction_check_resident()

    def test_form_changes_with_pending(self):
        """CR-182, criterio 17: lo del coordinador pasa al gerente y vuelve."""
        self._route('material_request', 'coordinator', 'operations_manager')
        request = self._sent(self.resident_a)
        self.assertEqual(self._turn(request), self.coordinator_a)
        self.site_a.with_user(self.boss_a).construction_work_form = 'no_coordinator'
        self.env.flush_all()
        self.assertEqual(self._turn(request), self.boss_a)
        self.assertTrue(self._request_activity(request, self.boss_a))
        self.assertFalse(self._request_activity(request, self.coordinator_a))
        self.assertIn('Cambió el responsable', self._history(request))
        self._approve(request, self.boss_a)
        self.assertEqual(request.state, 'approved')

    def test_levels_engine(self):
        """Con la validación por niveles, el gerente revisa en lugar del
        coordinador en las dos formas."""
        self.company.construction_approval_engine = 'tier'
        model = self.env['ir.model']._get('construction.material.request')
        field = self.env['ir.model.fields']._get(model.model, 'project_manager_id')
        self.env['tier.definition'].create({
            'name': 'Coordinador (test)', 'model_id': model.id, 'review_type': 'field',
            'reviewer_field_id': field.id, 'definition_domain': "[('request_type', '=', 'site')]",
            'company_id': self.company.id})
        for form, sender in (('no_coordinator', self.resident_a),
                             ('coordinator_executes', self.coordinator_a)):
            self.site_a.with_user(self.boss_a).write({
                'construction_work_form': 'full', 'user_id': self.coordinator_a.id})
            self.site_a.with_user(self.boss_a).construction_work_form = form
            if form == 'no_coordinator':
                self.site_a.with_user(self.boss_a).construction_resident_id = self.resident_a
            request = self._sent(sender)
            self.assertEqual(request.review_ids.reviewer_ids, self.boss_a, form)

    def test_team_with_its_own_route(self):
        """CR-183, punto 15 y criterio 18."""
        self._route('material_request', 'coordinator', 'operations_manager')
        team = "[('requested_by', 'in', [%s])]" % self.resident_a.id
        self._route('material_request', self.coordinator_b, apply_domain=team, exclusive=True)
        self._route('material_request', 'operations_manager', exclusive=True, sequence=90,
                    apply_domain=team[:-1] + ", ('construction_exceed_state', '=', 'exceeded')]")
        request = self._sent(self.resident_a)
        self.assertEqual(self._turn(request), self.coordinator_b)
        self.assertEqual(request.sudo().construction_approval_id.construction_step_count, 1)
        # Lo que pide otra persona sigue la ruta de la obra.
        other = self._sent(self.resident_b, self.site_b)
        self.assertEqual(other.sudo().construction_approval_id.construction_step_count, 2)
        with self.assertRaises(ValidationError):
            self._route('material_request', self.coordinator_b, exclusive=True)
