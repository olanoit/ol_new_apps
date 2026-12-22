# -*- coding: utf-8 -*-
"""Paquete 23 de CREVAL, CR-183: Aprobaciones por responsables de la obra.
Usuarios sin derechos de administrador; datos ficticios."""
from datetime import date

from odoo import Command
from odoo.exceptions import UserError, ValidationError
from odoo.tests import Form, new_test_user, tagged

from odoo.addons.al_construction_planner_subcontract.tests.test_contract_terms_creval import (
    ContractTermsCommon)

from .test_creval_package_14_approvals import CrevalApprovals14Common
from .test_creval_package_23 import PLANNER, Package23Common
from .test_income import IncomeCommon
from .test_measurement_v16 import TestMeasurement

ROLES = {'resident': 'construction_resident_id', 'coordinator': 'user_id',
         'operations_manager': 'construction_operations_manager_id'}


class RouteHelpers:

    def _route(self, document, *steps, **vals):
        """Un tramo por función o usuario, en orden."""
        return self.env['construction.approval.route'].create([{
            'name': 'Tramo %s (test)' % (index + 1), 'document_type': document,
            'change_type': 'all', 'basis': 'amount', 'threshold': 0.0,
            'sequence': (index + 1) * 10, 'company_id': self.company.id,
            'approver_ids': [Command.create(
                {'document_role': step} if isinstance(step, str) else {'user_id': step.id})],
            **vals} for index, step in enumerate(steps)])

    def _turn(self, record):
        """A quiénes les toca ahora."""
        requests = self.env['approval.request'].search([
            ('construction_res_model', '=', record._name),
            ('construction_res_id', '=', record.id), ('request_status', '=', 'pending')])
        return requests.approver_ids.filtered(lambda a: a.status == 'pending').user_id

    def _approve(self, record, user):
        record.invalidate_recordset()
        record.with_user(user).action_construction_approve()
        self.env.flush_all()
        record.invalidate_recordset()

    def _refuse(self, record, user, reason='Falta sustento'):
        record.invalidate_recordset()
        self.env['construction.approval.refuse.wizard'].with_user(user).create({
            'approval_ids': [Command.set(record.with_user(user).construction_approval_id.ids)],
            'reason': reason}).action_refuse()
        record.invalidate_recordset()

    def _request_activity(self, record, user):
        request = record.sudo().construction_approval_ids[:1]
        return self.env['mail.activity'].search([
            ('res_model', '=', 'approval.request'), ('res_id', '=', request.id),
            ('user_id', '=', user.id)])

    @classmethod
    def _use_approvals(cls):
        cls.env['construction.approval.route'].search([]).active = False
        cls.env['tier.definition'].search([]).active = False
        cls.company.construction_approval_engine = 'approvals'


@tagged('post_install', '-at_install')
class TestCrevalPackage23Approvals(RouteHelpers, Package23Common):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls._use_approvals()

    def _sent(self, user=None, **vals):
        request = self._request_for(self.site_a, user or self.resident_a, **vals)
        request.with_user(user or self.resident_a).action_request_approval()
        request.invalidate_recordset()
        return request

    # Escalera ----------------------------------------------------------
    def test_ladder_by_site(self):
        """Criterios 1, 2 y 14."""
        self._route('material_request', 'coordinator', 'operations_manager')
        self.board.standard_price = 12.5
        request = self._sent()
        self.assertEqual(request.state, 'to_approve')
        self.assertEqual(self._turn(request), self.coordinator_a)
        approval = request.construction_approval_id
        self.assertEqual(approval.construction_project_id, self.site_a)
        # Sin exceso, el monto de la solicitud es el valor del pedido.
        self.assertGreater(request.sudo().amount_estimated, 0)
        self.assertEqual(approval.construction_amount, request.sudo().amount_estimated)
        self.assertNotIn(self.boss_b, approval.approver_ids.user_id)
        Review = self.env['approval.request']
        mine = [('construction_my_turn', '=', True), ('id', '=', approval.id)]
        self.assertTrue(Review.with_user(self.coordinator_a).search(mine))
        self.assertFalse(Review.with_user(self.boss_a).search(mine))
        self.assertFalse(request.with_user(self.boss_a).construction_approval_can_review)
        with self.assertRaises(UserError):
            approval.with_user(self.boss_b).action_approve()
        # Desde el documento uno, desde la solicitud el otro.
        self._approve(request, self.coordinator_a)
        self.assertEqual(self._turn(request), self.boss_a)
        self.assertTrue(Review.with_user(self.boss_a).search(mine))
        # El gerente ve también el tramo que ya aprobó el coordinador.
        self.env.invalidate_all()
        seen = approval.with_user(self.boss_a)
        self.assertEqual(seen.approver_ids.user_id, self.coordinator_a | self.boss_a)
        self.assertEqual(seen.construction_step_shown, '2 de 2')
        approval.with_user(self.boss_a).action_approve()
        request.invalidate_recordset()
        self.assertEqual(request.state, 'approved')
        second = self._sent()
        self._approve(second, self.coordinator_a)
        self._refuse(second, self.boss_a, 'Muy caro')
        self.assertIn(second.state, ('draft', 'rejected'))
        self.assertIn('Muy caro', ' '.join(second.message_ids.mapped('body')))

    def test_manager_opens_the_site(self):
        """La gerencia sin permiso de valorizaciones abre la ficha de su obra."""
        boss = new_test_user(self.env, 'p23_gerencia', name='Gerencia (test)', groups=(
            'project.group_project_manager,' + PLANNER + 'group_planner_operations_manager'))
        self.assertFalse(self.env['construction.valuation'].with_user(boss).has_access('read'))
        site = self.site_a.with_user(boss)
        self.assertEqual(site.construction_valuation_count, 0)
        self.assertTrue(site._construction_stat_buttons())
        self.site = self.site_a
        self._plan()
        sheet = self.env['construction.project.indicators'].with_user(boss).get_indicator_sheet(
            site.id)
        self.assertEqual((sheet['valuations'], sheet['changes']), ([], []))

    def test_requester_is_the_coordinator(self):
        """Criterio 3."""
        self._route('material_request', 'coordinator', 'operations_manager')
        request = self._sent(self.coordinator_a)
        self.assertEqual(self._turn(request), self.boss_a)
        self.assertTrue(self._request_activity(request, self.boss_a))
        self.assertFalse(self._request_activity(request, self.coordinator_a))
        own = request.construction_approval_id.approver_ids.filtered(
            lambda a: a.user_id == self.coordinator_a)
        self.assertEqual((own.status, own.construction_note),
                         ('approved', 'Cumplido: lo pidió el mismo coordinador de obra'))
        self._approve(request, self.boss_a)
        self.assertEqual(request.state, 'approved')

    def test_only_step_is_the_requester(self):
        """El único tramo es de quien pide: aprueba el gerente de la obra."""
        self._route('material_request', 'coordinator')
        request = self._sent(self.coordinator_a)
        self.assertEqual(request.state, 'to_approve')
        self.assertEqual(self._turn(request), self.boss_a)
        self.site_b.construction_operations_manager_id = False
        orphan = self._request_for(self.site_b, self.coordinator_b)
        self.company.construction_default_operations_manager_id = False
        with self.assertRaisesRegex(UserError, 'Falta Gerente de operaciones'):
            orphan.action_request_approval()

    def test_requester_is_the_manager(self):
        """Criterio 16."""
        self._route('material_request', 'coordinator', 'operations_manager')
        self.boss_a.group_ids += self.env.ref(
            'al_construction_material_request.group_construction_requester')
        request = self._sent(self.boss_a)
        self.assertEqual(request.state, 'approved')
        self.assertIn('Cumplido con el envío de Gerente A (test)',
                      ' '.join(request.message_ids.mapped('body')))

    def test_same_person_in_two_steps(self):
        """Criterio 5."""
        self._route('material_request', 'coordinator', 'operations_manager')
        self.site_a.user_id = self.boss_a
        request = self._sent()
        self._approve(request, self.boss_a)
        self.assertEqual(request.state, 'approved')

    def test_backup(self):
        """Criterio 6."""
        backup = new_test_user(self.env, 'p23_respaldo', name='Respaldo (test)',
                               groups=PLANNER + 'group_planner_planner')
        routes = self._route('material_request', 'coordinator', 'operations_manager')
        routes[0].approver_ids.backup_user_id = backup
        request = self._sent()
        self.assertEqual(self._turn(request), self.coordinator_a)
        self.assertFalse(self._request_activity(request, backup))
        self.assertFalse(self.env['approval.request'].with_user(backup).search(
            [('construction_my_turn', '=', True)]))
        self._approve(request, backup)
        self.assertEqual(self._turn(request), self.boss_a)
        line = request.construction_approval_id.approver_ids.filtered(
            lambda a: a.user_id == backup)
        self.assertEqual(line.construction_note, 'Aprobado por respaldo')
        self.assertIn('por respaldo', ' '.join(request.message_ids.mapped('body')))
        # Solo respalda el tramo del coordinador.
        self.assertFalse(request.with_user(backup).construction_approval_can_review)

    def test_apply_domain(self):
        """Criterio 11."""
        first, second = self._route('material_request', 'coordinator', 'operations_manager')
        second.apply_domain = "[('requested_by', '=', %d)]" % self.coordinator_a.id
        request = self._sent()
        self._approve(request, self.coordinator_a)
        self.assertEqual(request.state, 'approved')
        self.assertEqual(self._turn(self._sent(self.coordinator_a)), self.boss_a)
        self.assertEqual(first.document_model, 'construction.material.request')
        # Un campo calculado sin guardar también vale, como en las reglas.
        first.apply_domain = "[('construction_without_rule', '=', True)]"
        self.assertEqual(self._turn(self._sent()), self.coordinator_a)
        with self.assertRaises(ValidationError):
            first.apply_domain = "[('no_existe', '=', 1)]"

    def test_responsible_changes(self):
        """Punto 9: lo pendiente pasa a la persona nueva; lo aprobado queda."""
        self._route('material_request', 'coordinator', 'operations_manager')
        request = self._sent()
        self.site_a.user_id = self.coordinator_b
        request.invalidate_recordset()
        self.assertEqual(self._turn(request), self.coordinator_b)
        self.assertFalse(request.with_user(self.coordinator_a).construction_approval_can_review)
        self._approve(request, self.coordinator_b)
        self.site_a.user_id = self.coordinator_a
        self.assertEqual(self._turn(request), self.boss_a)
        self.site_a.construction_operations_manager_id = self.boss_b
        self.assertEqual(self._turn(request), self.boss_b)
        self._approve(request, self.boss_b)
        self.assertEqual(request.state, 'approved')

    def test_engine_of_the_sent_document_stays(self):
        """Criterio 13."""
        self.company.construction_approval_engine = 'tier'
        self.site = self.site_a
        plan, _task = self._plan()
        plan.sudo().write({'state': 'draft'})
        plan.line_ids.stage = 'installation'
        self.env['tier.definition'].create({
            'name': 'Plan (test)', 'model_id': self.env['ir.model']._get_id(
                'construction.resource.plan'), 'review_type': 'individual',
            'reviewer_id': self.boss_a.id})
        plan.action_request_approval()
        self.assertEqual((plan.state, len(plan.review_ids)), ('to_approve', 1))
        self.company.construction_approval_engine = 'approvals'
        self._route('plan', 'coordinator')
        plan.invalidate_recordset()
        plan.with_user(self.boss_a).validate_tier()
        self.assertEqual(plan.state, 'approved')
        self.assertFalse(plan.construction_approval_ids)

    # Compras ------------------------------------------------------------
    def test_purchase_documents(self):
        """Criterios 9 (orden de contrata) y 10, y la compra masiva."""
        self._route('purchase_order', self.boss_b)
        self._route('contract_order', 'coordinator', 'operations_manager')
        self._route('purchase_request', 'operations_manager')
        self.site = self.site_a
        plan, _task = self._plan()
        mass = self._mass(plan)
        self.assertEqual(mass.state, 'draft')
        mass.with_user(self.logistics_a).button_to_approve()
        self.assertEqual((mass.state, self._turn(mass)), ('to_approve', self.boss_a))
        with self.assertRaises(UserError):
            mass.with_user(self.manager).button_approved()
        self._approve(mass, self.boss_a)
        self.assertEqual(mass.state, 'approved')
        # Con la opción, la orden toma la aprobación de su requerimiento.
        waiting = self._order(mass, {self.board: 10.0, self.rail: 0.0})
        self.assertEqual(waiting.state, 'to approve')
        self.company.construction_request_covers_order = True
        self.assertEqual(self._order(mass, {self.board: 10.0, self.rail: 0.0}).state, 'purchase')
        loose = self.env['purchase.order'].create({
            'partner_id': self.vendor.id, 'order_line': [Command.create({
                'product_id': self.board.id, 'product_qty': 1, 'price_unit': 5})]})
        loose.button_confirm()
        self.assertEqual((loose.state, self._turn(loose)), ('to approve', self.boss_b))
        service = self.env['purchase.order'].create({
            'partner_id': self.vendor.id, 'construction_is_service_order': True,
            'construction_project_id': self.site_a.id, 'order_line': [Command.create({
                'product_id': self.board.id, 'product_qty': 1, 'price_unit': 900})]})
        service.with_user(self.logistics_a).sudo().with_user(self.logistics_a).button_confirm()
        self.assertEqual((service.state, self._turn(service)), ('to approve', self.coordinator_a))
        self._approve(service, self.coordinator_a)
        self._approve(service, self.boss_a)
        self.assertEqual(service.state, 'purchase')

    def test_internal_request(self):
        """El interno con ruta va al jefe del departamento."""
        chief = new_test_user(self.env, 'p23_jefe', name='Jefatura (test)',
                              groups='al_construction_material_request.group_construction_requester')
        department = self.env['hr.department'].create({'name': 'Administración (test)'})
        boss = self.env['hr.employee'].create({'name': 'Jefatura (test)', 'user_id': chief.id})
        department.manager_id = boss
        self.env['hr.employee'].create({
            'name': 'Residente (test)', 'user_id': self.resident_a.id,
            'department_id': department.id})
        self._route('internal_request', 'department_manager')
        request = self.env['construction.material.request'].with_user(self.resident_a).create({
            'request_type': 'internal', 'date_required': self.today,
            'line_ids': [Command.create({'product_id': self.board.id, 'product_qty': 1,
                                         'product_uom_id': self.board.uom_id.id})]})
        self.assertEqual(request._construction_document_type(), 'internal_request')
        self.assertEqual(request.construction_department_manager_id, chief)
        request.sudo()._construction_set_approval_engine()
        request.sudo().state = 'to_approve'
        request._construction_submit_approval()
        self.assertEqual(self._turn(request), chief)

    # Fondos y gastos -----------------------------------------------------
    def _fund(self, site=None, user=None):
        return self.env['l10n_pe.cash.fund'].with_user(user or self.resident_a).create({
            'partner_id': self.resident_a.partner_id.id, 'purpose': 'Compras menores (test)',
            'amount': 500.0, 'construction_project_id': site.id if site else False,
            'account_id': self.fund_account.id})

    @property
    def fund_account(self):
        return self.env['account.account'].search([('code', '=', '1413999')], limit=1) \
            or self.env['account.account'].create({
                'name': 'Entregas a rendir (test)', 'code': '1413999', 'reconcile': True,
                'account_type': 'asset_receivable'})

    def test_cash_fund_three_forms(self):
        """Criterios 7 y 8."""
        self.fund_account  # noqa: B018 (se crea con el usuario de la prueba)
        for form, people in (('operations_manager', [self.boss_a]),
                             ('coordinator', [self.coordinator_a]),
                             ('both', [self.coordinator_a, self.boss_a])):
            self.company.construction_fund_form = form
            self.company._construction_apply_fund_form()
            fund = self._fund(self.site_a)
            fund.action_construction_request_approval()
            for person in people:
                self.assertEqual(self._turn(fund), person, form)
                with self.assertRaises(UserError):
                    fund.sudo().with_context(active_test=True).action_deliver()
                self._approve(fund, person)
            self.assertEqual(fund.state, 'approved', form)
            self.assertNotEqual(fund.name, '/')
            with self.assertRaisesRegex(UserError, 'ya está aprobado'):
                fund.amount = 900.0
        blocked = self._fund(self.site_a)
        with self.assertRaises(UserError):
            blocked.with_user(self.env.user).action_approve()
        with self.assertRaises(UserError):
            blocked.write({'state': 'approved'})
        free = self._fund(user=self.env.user)
        free.action_approve()
        self.assertEqual(free.state, 'approved')
        self.assertFalse(free.construction_approval_ids)

    def test_fund_form_of_the_resident(self):
        """El residente pide el fondo en pantalla sin permisos contables."""
        self.company.l10n_pe_cash_advance_account_id = self.fund_account
        self.company._construction_apply_fund_form()
        with Form(self.env['l10n_pe.cash.fund'].with_user(self.resident_a)) as form:
            form.partner_id = self.resident_a.partner_id
            form.purpose = 'Compras menores (test)'
            form.amount = 300.0
            form.construction_project_id = self.site_a
        self.assertTrue(form.record.construction_route_managed)
        form.record.action_construction_request_approval()
        self.assertEqual(self._turn(form.record), self.boss_a)
        self.env['l10n_pe.cash.fund'].with_user(self.boss_a).search([]).mapped('amount_balance')

    def test_inbox(self):
        """Punto 1: «Por aprobar» abre la bandeja del motor."""
        Request = self.env['approval.request'].with_user(self.boss_a)
        self.assertEqual(Request._construction_inbox_action()['res_model'], 'approval.request')
        self.company.construction_approval_engine = 'tier'
        self.assertEqual(Request._construction_inbox_action()['res_model'], 'tier.review')

    def test_site_expense(self):
        self.company._construction_apply_fund_form()
        employee = self.env['hr.employee'].create({
            'name': 'Residente gasto (test)', 'user_id': self.resident_a.id})
        product = self.env['product.product'].create({
            'name': 'Movilidad (test)', 'can_be_expensed': True, 'standard_price': 0.0})
        expense = self.env['hr.expense'].with_user(self.resident_a).create({
            'name': 'Taxi a la obra', 'employee_id': employee.id, 'product_id': product.id,
            'total_amount_currency': 80.0, 'construction_project_id': self.site_a.id})
        expense.action_submit()
        self.assertEqual((expense.state, self._turn(expense)), ('submitted', self.boss_a))
        with self.assertRaises(UserError):
            expense.sudo()._do_approve()
        self._approve(expense, self.boss_a)
        self.assertEqual(expense.state, 'approved')
        other = self.env['hr.expense'].with_user(self.resident_a).create({
            'name': 'Peaje', 'employee_id': employee.id, 'product_id': product.id,
            'total_amount_currency': 20.0, 'construction_project_id': self.site_a.id})
        other.action_submit()
        self._refuse(other, self.boss_a)
        self.assertEqual(other.state, 'refused')

    # Asistente ----------------------------------------------------------
    def _rule(self, model, sequence, **vals):
        return self.env['tier.definition'].create({
            'name': 'Regla %s %s (test)' % (model, sequence), 'sequence': sequence,
            'model_id': self.env['ir.model']._get_id(model), 'definition_type': 'domain',
            'definition_domain': '[]', 'company_id': self.company.id, **vals})

    def test_wizard_completes_the_table(self):
        """Una regla con condición no ocupa el lugar del gerente."""
        self.company.construction_approval_engine = 'tier'
        group = self.env['res.groups'].create({
            'name': 'Gerencia (test)', 'user_ids': [Command.set(self.boss_a.ids)]})
        self.company.construction_default_operations_manager_id = self.boss_a
        self._rule('construction.material.request', 10, review_type='group',
                   reviewer_group_id=group.id, definition_domain="[('is_extra', '=', True)]")
        lines = self.env['construction.approvals.switch.wizard'].create({}).line_ids.filtered(
            lambda l: l.document_type == 'material_request').sorted('sequence')
        self.assertEqual(lines.mapped('document_role'), [
            'coordinator', 'operations_manager', 'operations_manager'])
        self.assertEqual([bool(line.apply_domain) for line in lines], [False, True, False])

    def _fallback(self):
        """La regla «sin otra regla» de la compañía, como la deja Ajustes."""
        self.company.construction_approval_engine = 'tier'
        self.company.construction_site_request_without_rule = False
        self.company.construction_site_request_without_rule = 'manager'
        return self.env['tier.definition'].search([
            ('construction_site_fallback', '=', True), ('company_id', '=', self.company.id)])

    def _request_lines(self):
        wizard = self.env['construction.approvals.switch.wizard'].create({})
        return wizard, wizard.line_ids.filtered(
            lambda l: l.document_type == 'material_request').sorted('sequence')

    def test_wizard_split_by_requester(self):
        """Reglas repartidas por solicitante: cada requerimiento tiene un solo
        visto bueno y «sin otra regla» no agrega otro."""
        fallback = self._fallback()
        field = self.env['ir.model.fields']._get
        some = self.resident_a.ids
        group = self.env['res.groups'].create({'name': 'Administración (test)'})
        first = self._rule(
            'construction.material.request', 32, review_type='field',
            definition_domain=repr([('requested_by', 'not in', some), ('request_type', '=', 'site')]),
            reviewer_field_id=field('construction.material.request', 'project_manager_id').id)
        second = self._rule(
            'construction.material.request', 28, review_type='group', reviewer_group_id=group.id,
            definition_domain=repr([('requested_by', 'in', some)]))
        wizard, lines = self._request_lines()
        self.assertEqual(lines.filtered('include').definition_id, first | second)
        self.assertEqual(len(lines.filtered('include')), 2)
        self.assertTrue(lines.filtered(lambda l: l.definition_id == fallback).redundant)
        self.assertFalse(wizard.missing_documents)
        # Con un caso sin cubrir, la ruta corre solo en ese caso.
        first.active = False
        _wizard, lines = self._request_lines()
        line = lines.filtered(lambda l: l.definition_id == fallback)
        self.assertTrue(line.include)
        self.assertIn(repr(('requested_by', 'in', some)), line.apply_domain)
        self.assertIn("'!'", line.apply_domain)

    def test_fallback_rule_keeps_its_condition(self):
        """Cambiar la opción no borra la condición que ajustó el cliente."""
        fallback = self._fallback()
        own = [('requested_by', 'not in', self.resident_a.ids), ('request_type', '=', 'site'),
               ('construction_without_rule', '=', True), ('project_manager_id', '!=', False)]
        fallback.definition_domain = repr(own)
        self.company.construction_site_request_without_rule = 'manager'
        self.assertEqual(fallback.definition_domain, repr(own))

    def test_wizard_route_domain(self):
        """«Aplica a» queda sin lo que la ruta ya resuelve."""
        clean = self.env['construction.approvals.switch.wizard']._construction_route_domain
        role = {'approver_type': 'document', 'document_role': 'coordinator'}
        rule = [('request_type', '=', 'site'), ('construction_without_rule', '=', True),
                ('project_manager_id', '!=', False), ('company_id', '=', self.company.id)]
        self.assertEqual(clean(rule, role, self.company), "[('request_type', '=', 'site')]")
        self.assertIn('project_manager_id', clean(rule, {'approver_type': 'user'}, self.company))
        self.assertFalse(clean(rule[1:], role, self.company))
        either = ['|', ('project_manager_id', '!=', False), ('request_type', '=', 'site')]
        self.assertEqual(clean(either, role, self.company), repr(either))

    def test_switch_wizard(self):
        """Criterio 12 y punto 16."""
        self.company.construction_approval_engine = 'tier'
        field = self.env['ir.model.fields']._get
        site = "[('request_type', '=', 'site')]"
        group = self.env['res.groups'].create({
            'name': 'Gerencia (test)', 'user_ids': [Command.set((self.boss_a | self.boss_b).ids)]})
        rules = self._rule(
            'construction.material.request', 20, review_type='field', definition_domain=site,
            reviewer_field_id=field('construction.material.request', 'project_manager_id').id)
        rules |= self._rule('construction.material.request', 10, review_type='group',
                            definition_domain=site, reviewer_group_id=group.id)
        rules |= self._rule(
            'construction.material.request', 30, review_type='field',
            definition_domain="[('request_type', '=', 'internal')]",
            reviewer_field_id=field('construction.material.request',
                                    'construction_department_manager_id').id)
        rules |= self._rule('purchase.order', 10, review_type='individual',
                            reviewer_id=self.boss_b.id,
                            definition_domain="[('construction_is_service_order', '=', True)]")
        rules |= self._rule('construction.contract.deduction', 10, review_type='group',
                            reviewer_group_id=group.id)
        admin = new_test_user(self.env, 'p23_config', name='Configura (test)',
                              groups=PLANNER + 'group_planner_manager')
        Wizard = self.env['construction.approvals.switch.wizard'].with_user(admin)
        wizard = Wizard.create({})
        by_rule = {line.definition_id: line for line in wizard.line_ids if line.definition_id}
        self.assertEqual(set(by_rule), set(rules))
        self.assertEqual([by_rule[r].document_type for r in rules], [
            'material_request', 'material_request', 'internal_request', 'contract_order',
            'contract_deduction'])
        self.assertEqual([by_rule[r].document_role for r in rules], [
            'coordinator', 'operations_manager', 'department_manager', False,
            'operations_manager'])
        self.assertLess(by_rule[rules[0]].sequence, by_rule[rules[1]].sequence)
        # Una regla sin ruta detiene el cambio.
        by_rule[rules[3]].include = False
        with self.assertRaisesRegex(UserError, 'No se activa Aprobaciones'):
            wizard.action_apply()
        self.assertEqual(self.company.construction_approval_engine, 'tier')
        by_rule[rules[3]].include = True
        wizard.invalidate_recordset()
        wizard.action_apply()
        self.assertEqual(self.company.construction_approval_engine, 'approvals')
        self.assertFalse(any(rules.mapped('active')))
        request = self._sent()
        self.assertEqual(self._turn(request), self.coordinator_a)
        self.company.invalidate_recordset()
        Wizard._construction_go_back(self.company)
        self.assertTrue(all(rules.mapped('active')))
        self.assertEqual(self.company.construction_approval_engine, 'tier')
        # Lo enviado termina en Aprobaciones.
        self._approve(request, self.coordinator_a)
        self._approve(request, self.boss_a)
        self.assertEqual(request.state, 'approved')


@tagged('post_install', '-at_install')
class TestCrevalPackage23SiteDocuments(RouteHelpers, CrevalApprovals14Common):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.company = cls.project.company_id or cls.env.company
        cls._use_approvals()
        cls.manager.group_ids += cls.env.ref(PLANNER + 'group_planner_operations_manager')
        cls.project.construction_operations_manager_id = cls.manager

    def test_change_order(self):
        """Criterio 9: cambio de obra."""
        self._route('change_order', 'coordinator', 'operations_manager')
        self._ready_plan()
        change = self._change()
        self.assertTrue(change.construction_can_request)
        with self.assertRaises(UserError):
            change.with_user(self.head_user).action_approve()
        change.with_user(self.planner).action_construction_request_approval()
        self.assertEqual(self._turn(change), self.ana)
        with self.assertRaises(UserError):
            change.with_user(self.planner).reason = 'Otro motivo'
        self._refuse(change, self.ana)
        self.assertEqual(change.state, 'draft')
        change.with_user(self.planner).reason = 'Otro motivo'
        self.assertTrue(change.construction_can_request)
        change.with_user(self.planner).action_construction_request_approval()
        self._approve(change, self.ana)
        self._approve(change, self.manager)
        self.assertEqual(change.state, 'approved')

    @property
    def head_user(self):
        return self.env['res.users'].search([('login', '=', 'p23_jefatura')]) or new_test_user(
            self.env, 'p23_jefatura', name='Jefatura (test)',
            groups=PLANNER + 'group_planner_project_head')


class SitePeople:

    @classmethod
    def _site_people(cls, project):
        """Coordinador, gerente y administración, sin permisos de más."""
        cls._use_approvals()
        make = lambda login, name: new_test_user(  # noqa: E731
            cls.env, login, name=name, groups=PLANNER + 'group_planner_planner')
        cls.p23_coordinator = make('p23x_c', 'Coordinador (test)')
        cls.p23_boss = new_test_user(
            cls.env, 'p23x_g', name='Gerente (test)',
            groups=PLANNER + 'group_planner_operations_manager,' + PLANNER
                   + 'group_planner_planner')
        cls.p23_finance = make('p23x_f', 'Administración (test)')
        project.write({'user_id': cls.p23_coordinator.id,
                       'construction_operations_manager_id': cls.p23_boss.id})


@tagged('post_install', '-at_install')
class TestCrevalPackage23Valuation(RouteHelpers, SitePeople, IncomeCommon):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls._site_people(cls.project)

    def _ready(self):
        self._confirm(self._execute_until_week())
        return self._prepare_valuation(date(2026, 10, 28))

    def test_valuation_to_the_customer(self):
        """Criterio 15 y punto 13."""
        valuation = self._ready()
        self.assertFalse(valuation.construction_send_waiting)
        self._route('valuation', 'coordinator', 'operations_manager', self.p23_finance)
        valuation.invalidate_recordset()
        with self.assertRaisesRegex(UserError, 'Solicitar aprobación'):
            valuation.with_user(self.projects_user).action_send()
        valuation.with_user(self.projects_user).action_construction_request_approval()
        for person in (self.p23_coordinator, self.p23_boss, self.p23_finance):
            self.assertEqual(self._turn(valuation), person)
            with self.assertRaisesRegex(UserError, 'espera su aprobación'):
                valuation.with_user(self.projects_user).action_send()
            self._approve(valuation, person)
        self.assertTrue(valuation.construction_send_approved)
        valuation.with_user(self.projects_user).action_send()
        self.assertEqual(valuation.state, 'sent')
        # Observada, se aprueba otra vez.
        valuation._action_observe('Falta un plano')
        valuation.invalidate_recordset()
        self.assertTrue(valuation.construction_send_can_request)

    def test_valuation_with_one_step(self):
        self._route('valuation', 'coordinator')
        valuation = self._ready()
        valuation.with_user(self.projects_user).action_construction_request_approval()
        self._approve(valuation, self.p23_coordinator)
        valuation.with_user(self.projects_user).action_send()
        self.assertEqual(valuation.state, 'sent')


@tagged('post_install', '-at_install')
class TestCrevalPackage23Contracts(RouteHelpers, SitePeople, ContractTermsCommon):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls._site_people(cls.project)

    def test_contract_order_and_deduction(self):
        """Criterio 9: orden de contrata, deductivo e intervención."""
        self._route('contract_order', 'coordinator', 'operations_manager')
        self._route('contract_deduction', 'coordinator', 'operations_manager')
        self._route('contract_intervention', 'coordinator')
        _wizard, order = self._assign()
        order.button_confirm()
        self.assertEqual((order.state, self._turn(order)),
                         ('to approve', self.p23_coordinator))
        self._approve(order, self.p23_coordinator)
        self._approve(order, self.p23_boss)
        self.assertEqual(order.state, 'purchase')
        deduction = self._deduction(order, 650.0)
        self.assertTrue(deduction.construction_tier_waiting)
        deduction.action_construction_request_approval()
        self.assertEqual(deduction.construction_approval_id.construction_amount, 650.0)
        self._approve(deduction, self.p23_coordinator)
        self._approve(deduction, self.p23_boss)
        self.assertFalse(deduction._construction_tier_waiting())
        self._report(self.partida, self.act_wall, 100.0, date(2026, 11, 4))
        wizard = self.env['construction.contract.intervention.wizard'].create({
            'purchase_order_id': order.id, 'date': date(2026, 11, 5),
            'reason': 'Abandono (test)'})
        wizard.line_ids.intervene = True
        wizard.action_confirm()
        intervention = order.construction_intervention_ids
        self.assertEqual((intervention.state, self._turn(intervention)),
                         ('to_approve', self.p23_coordinator))
        self._approve(intervention, self.p23_coordinator)
        self.assertEqual(intervention.state, 'approved')


@tagged('post_install', '-at_install')
class TestCrevalPackage23Measurement(RouteHelpers, SitePeople, TestMeasurement):

    def setUp(self):
        super().setUp()
        self.company = self.project.company_id or self.env.company
        type(self).company = self.company
        type(self)._site_people(self.project)

    def test_measurement_sent_by_the_coordinator(self):
        """Criterio 4."""
        self._route('measurement', 'coordinator')
        measurement = self._measure(self.space_501, ml_low=2.90)
        self.p23_coordinator.group_ids += self.env.ref(PLANNER + 'group_planner_user')
        measurement.with_user(self.p23_coordinator).action_submit()
        self.assertEqual((measurement.state, self._turn(measurement)),
                         ('submitted', self.p23_boss))
        self._approve(measurement, self.p23_boss)
        self.assertEqual(measurement.state, 'approved')


# Las pruebas heredadas ya corren en su propia clase.
for _name in dir(TestMeasurement):
    if _name.startswith('test_') and callable(getattr(TestMeasurement, _name)):
        setattr(TestCrevalPackage23Measurement, _name, None)
