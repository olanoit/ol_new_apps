# -*- coding: utf-8 -*-
"""Paquete 14 de CREVAL, entrega 3 · CR-119 y CR-121 en contratas: jefe de
proyecto, deductivo, intervención y devolución del fondo con dos niveles.
Datos ficticios."""
from datetime import date

from odoo.exceptions import UserError
from odoo.tests import new_test_user, tagged

from .test_contract_terms_creval import ContractTermsCommon

P = 'al_construction_planner.'


@tagged('post_install', '-at_install')
class TestCrevalPackage14ContractTiers(ContractTermsCommon):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        env = cls.env
        groups = f'base.group_user,{P}group_planner_user'
        cls.coordinator = new_test_user(env, 'p14c_coord', name='Coordinación (test)',
                                        groups=f'{groups},{P}group_planner_own_sites')
        cls.other_coordinator = new_test_user(env, 'p14c_coord2', name='Coordinación 2 (test)',
                                              groups=f'{groups},{P}group_planner_own_sites')
        cls.manager = new_test_user(env, 'p14c_gerente', name='Gerencia (test)', groups=groups)
        cls.resident = new_test_user(env, 'p14c_residente', name='Residencia (test)',
                                     groups=groups)
        cls.management = env['res.groups'].create({
            'name': 'Gerencia de operaciones (test)', 'user_ids': [(6, 0, cls.manager.ids)]})
        cls.project.user_id = cls.coordinator
        cls.defect_type = env.ref(
            'al_construction_planner_subcontract.deduction_type_unfinished')
        env['tier.definition'].search([('model', '=like', 'construction.%')]).active = False

    def _rules(self, model, backup=False):
        field = self.env['ir.model.fields']._get(model, 'project_manager_id')
        common = {'model_id': self.env['ir.model']._get_id(model), 'approve_sequence': True,
                  'definition_type': 'domain', 'definition_domain': '[]'}
        return self.env['tier.definition'].create([
            dict(common, name='Nivel 1 (test)', sequence=20, review_type='field',
                 reviewer_field_id=field.id,
                 construction_backup_group_id=backup and self.management.id),
            dict(common, name='Nivel 2 (test)', sequence=10, review_type='group',
                 reviewer_group_id=self.management.id)])

    def _review(self, record, user):
        record.invalidate_recordset()
        record.with_user(user).validate_tier()
        self.env.flush_all()
        record.invalidate_recordset()

    def _order(self):
        _wizard, order = self._assign()
        order.button_confirm()
        self._report(self.partida, self.act_wall, 1000.0, date(2026, 11, 4))
        return order

    def _settle(self, order):
        return self.env['construction.contract.settlement']._prepare_terms_settlements(
            today=date(2026, 11, 20)).filtered(lambda s: s.purchase_order_id == order)

    # ------------------------------------------------------------------
    def test_settlement_is_validated_by_the_project_manager(self):
        self._rules('construction.contract.settlement')
        settlement = self._settle(self._order())
        self.assertEqual(settlement.project_manager_id, self.coordinator)
        settlement.action_submit()
        supervisor = new_test_user(self.env, 'p14c_superv', name='Supervisión (test)',
                                   groups=f'base.group_user,{P}group_planner_exec_validator')
        for user in (supervisor, self.other_coordinator):
            with self.assertRaises(UserError):
                settlement.with_user(user).action_validate()
        self.assertTrue(settlement.with_user(self.coordinator).construction_can_validate)
        settlement.with_user(self.coordinator).action_validate()
        settlement.invalidate_recordset()
        self.assertEqual(settlement.state, 'validated')
        self.assertEqual(settlement.review_ids.sorted('sequence').mapped('status'),
                         ['approved', 'pending'])
        self._review(settlement, self.manager)
        self.assertEqual(settlement.state, 'approved')

    def test_settlement_without_rules_is_validated_by_the_supervisor(self):
        settlement = self._settle(self._order())
        settlement.action_submit()
        self.assertFalse(settlement.with_user(self.coordinator).construction_can_validate)
        with self.assertRaises(UserError):
            settlement.with_user(self.coordinator).action_validate()
        settlement.action_validate()
        self.assertEqual(settlement.state, 'approved')

    def test_deduction_waits_for_both_levels(self):
        self._rules('construction.contract.deduction')
        order = self._order()
        deduction = self._deduction(order, 650.0)
        self.assertTrue(deduction.construction_can_request)
        settlement = self._settle(order)
        self.assertFalse(settlement.deduction_ids, 'sin aprobar no se descuenta')
        self.assertIn(deduction.name, settlement.construction_deduction_waiting)
        deduction.with_user(self.resident).action_construction_request_approval()
        self._review(deduction, self.coordinator)
        settlement._refresh_lines()
        self.assertFalse(settlement.deduction_ids)
        self._review(deduction, self.manager)
        self.assertEqual(deduction.state, 'pending')
        settlement._refresh_lines()
        settlement.invalidate_recordset()
        self.assertEqual(settlement.deduction_ids, deduction)
        self.assertEqual(deduction.state, 'in_valuation')
        self.assertFalse(settlement.construction_deduction_waiting)
        # Al soltarlo sigue aprobado.
        deduction.sudo().write({'state': 'pending', 'settlement_id': False})
        self.assertEqual(deduction.validation_status, 'validated')

    def test_rejected_deduction_is_requested_again(self):
        self._rules('construction.contract.deduction')
        deduction = self._deduction(self._order(), 650.0)
        deduction.action_construction_request_approval()
        deduction.with_user(self.coordinator).reject_tier()
        deduction.invalidate_recordset()
        self.assertTrue(deduction.construction_can_request)
        deduction.action_construction_request_approval()
        self.assertEqual(deduction.review_ids.mapped('status').count('pending'), 1)

    def test_intervention_takes_effect_with_the_last_level(self):
        self._rules('construction.contract.intervention')
        order = self._order()
        line = order.order_line.filtered(lambda l: l.construction_task_id == self.partida)
        wizard = self.env['construction.contract.intervention.wizard'].with_user(
            self.resident).create({'purchase_order_id': order.id, 'date': date(2026, 11, 25),
                                   'reason': 'Abandono de la obra'})
        wizard.action_confirm()
        intervention = order.construction_intervention_ids
        self.assertEqual(intervention.state, 'to_approve')
        self.assertFalse(order.construction_intervened)
        self.assertEqual(line.product_qty, 2000.0)
        self._review(intervention, self.coordinator)
        self.assertEqual(line.product_qty, 2000.0)
        # La contrata avanzó mientras se aprobaba: cuenta lo de hoy.
        self._report(self.partida, self.act_wall, 200.0, date(2026, 11, 27))
        self._review(intervention, self.manager)
        self.assertEqual(intervention.state, 'approved')
        self.assertTrue(order.construction_intervened)
        self.assertEqual(line.product_qty, 1200.0)
        self.assertEqual(intervention.line_ids.filtered(
            lambda l: l.purchase_line_id == line).qty_new, 1200.0)
        self.assertTrue(intervention.date_applied)

    def test_intervention_without_rules_needs_the_approver(self):
        order = self._order()
        self.assertFalse(order.with_user(self.resident)._construction_user_can_intervene())
        wizard = self.env['construction.contract.intervention.wizard'].with_user(
            self.resident).create({'purchase_order_id': order.id, 'date': date(2026, 11, 25),
                                   'reason': 'Abandono de la obra'})
        with self.assertRaises(UserError):
            wizard.action_confirm()

    def _fund(self):
        order = self._order()
        settlement = self._settle(order)
        settlement.action_submit()
        settlement.action_validate()
        self._post(settlement.invoice_id, date(2026, 11, 21))
        fund = order.construction_guarantee_fund_ids
        order.construction_requirement_ids.sudo().unlink()
        return fund, settlement.invoice_id

    def _register(self, lines, **vals):
        return self.env['account.payment.register'].with_context(
            active_model='account.move.line', active_ids=lines.ids).create(
            dict({'group_payment': True}, **vals))

    def test_fund_is_paid_after_its_return_is_approved(self):
        self._rules('construction.guarantee.fund')
        fund, invoice = self._fund()
        if fund.date_maturity > date.today():
            fund.sudo().write({'date_maturity': date.today()})
        fund.invalidate_recordset()
        fund._compute_state()
        self.assertEqual(fund.state, 'to_approve')
        line = fund.move_line_id
        rest = invoice.line_ids.filtered(
            lambda l: l.account_type == 'liability_payable') - line
        with self.assertRaises(UserError):
            self._register(line)._create_payments()
        self._register(rest)._create_payments()
        fund.with_user(self.resident).action_construction_request_approval()
        self._review(fund, self.coordinator)
        with self.assertRaises(UserError):
            self._register(line)._create_payments()
        self._review(fund, self.manager)
        fund.invalidate_recordset()
        self.assertEqual(fund.state, 'ready')
        self._register(line)._create_payments()

    def test_holding_the_fund_asks_for_approval_again(self):
        self._rules('construction.guarantee.fund')
        fund, _invoice = self._fund()
        fund.sudo().write({'date_maturity': date.today()})
        fund.invalidate_recordset()
        fund._compute_state()
        fund.action_construction_request_approval()
        self._review(fund, self.coordinator)
        self._review(fund, self.manager)
        fund.write({'hold': True, 'hold_reason': 'Defectos por corregir (test)'})
        self.assertFalse(fund.review_ids)
        self.assertEqual(fund.return_state, 'open')
        self.assertEqual(fund.state, 'retained')

    def test_backup_approves_and_is_recorded(self):
        self._rules('construction.contract.deduction', backup=True)
        deduction = self._deduction(self._order(), 650.0)
        deduction.action_construction_request_approval()
        first = deduction.review_ids.sorted('sequence')[:1]
        self.assertEqual(first.reviewer_ids, self.coordinator | self.manager)
        self._review(deduction, self.manager)
        self.assertEqual(first.status, 'approved')
        self.assertTrue(first.construction_by_backup)
        self.assertIn('Aprobado por respaldo', first.comment)

    def test_own_sites_covers_orders_and_contracts(self):
        order = self._order()
        deduction = self._deduction(order, 650.0)
        buyer = new_test_user(
            self.env, 'p14c_compras', name='Compras de obra (test)',
            groups=f'purchase.group_purchase_user,{P}group_planner_user,{P}group_planner_own_sites')
        free = self.env['purchase.order'].create({'partner_id': self.contractor.id})
        Order = self.env['purchase.order'].with_user(buyer)
        self.assertEqual(Order.search([('id', 'in', (order | free).ids)]), free)
        self.assertFalse(Order.env['construction.contract.deduction'].search(
            [('id', '=', deduction.id)]))
        self.project.message_subscribe(buyer.partner_id.ids)
        self.assertEqual(Order.search([('id', 'in', (order | free).ids)]), order | free)
        self.assertEqual(Order.env['construction.contract.deduction'].search(
            [('id', '=', deduction.id)]), deduction)
