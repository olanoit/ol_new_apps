# -*- coding: utf-8 -*-
"""Paquete 23 de CREVAL, CR-183, punto 14: la programación de pagos por ruta,
con usuarios sin derechos de administrador."""
from datetime import date

from odoo import Command
from odoo.exceptions import UserError
from odoo.tests import new_test_user, tagged

from odoo.addons.al_l10n_pe_treasury.tests.common import TreasuryCommon


@tagged('post_install', '-at_install')
class TestPlanRoute(TreasuryCommon):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.company.write({'construction_approval_engine': 'approvals',
                           'l10n_pe_treasury_plan_approval_amount': 0.0,
                           'l10n_pe_treasury_plan_double_amount': 500.0})
        cls.Route = cls.env['construction.approval.route']
        cls.Route.search([('document_type', '=', 'treasury_payment_plan')]).active = False
        # Aprueba sin ser del grupo de aprobadores de Tesorería.
        cls.finance = new_test_user(
            cls.env, 'pago_finanzas', name='Finanzas', groups='base.group_user',
            company_id=cls.company.id, company_ids=[Command.set(cls.company.ids)])
        cls.bill = cls._bill(cls.vendor, 900.0, date(2026, 3, 20))

    def _route(self, name, user, threshold=0.0, company=None):
        return self.Route.create({
            'name': name, 'document_type': 'treasury_payment_plan', 'basis': 'amount',
            'threshold': threshold, 'company_id': (company or self.company).id,
            'approver_ids': [Command.create({'user_id': user.id})]})

    def _plan(self):
        plan = self.env['l10n_pe.treasury.payment.plan'].with_user(self.preparer).create({
            'journal_id': self.bank_pen.id, 'date': date(2026, 3, 16)})
        plan.line_ids = [Command.create({'move_line_id': self._payable_line(self.bill).id})]
        return plan

    def _refuse(self, plan, user, reason):
        self.env['construction.approval.refuse.wizard'].with_user(user).create({
            'approval_ids': [Command.set(plan.sudo().construction_approval_id.ids)],
            'reason': reason}).action_refuse()

    def test_one_step_is_enough(self):
        """Criterio 21: un tramo, una aprobación; reemplaza la segunda firma."""
        self._route('Pagos: finanzas', self.finance)
        plan = self._plan()
        self.assertEqual(plan.approval_level, 'route')
        plan.action_submit()
        self.assertEqual(plan.state, 'to_approve')
        request = plan.sudo().construction_approval_id
        self.assertEqual(request.construction_amount, 900.0)
        self.assertEqual(len(request.product_line_ids), 1)
        self.assertFalse(plan.activity_ids, 'no hay aviso al grupo de Tesorería')
        # Ni el aprobador de Tesorería ni quien prepara la liberan.
        for user in (self.approver, self.manager, self.preparer):
            with self.assertRaises(UserError):
                plan.with_user(user).action_approve()
            with self.assertRaises(UserError):
                plan.with_user(user).write({'state': 'approved'})
        # Lo enviado no cambia, ni antes ni después de aprobarse.
        with self.assertRaisesRegex(UserError, 'ya se envió'):
            plan.line_ids.amount = 1.0
        request.with_user(self.finance).action_approve()
        self.assertEqual(plan.state, 'approved')
        with self.assertRaisesRegex(UserError, 'ya se envió'):
            plan.line_ids.unlink()
        self.assertEqual(plan.first_approver_id, self.finance)
        self.assertFalse(plan.second_approver_id)
        plan.with_user(self.manager).action_pay()
        self.assertEqual(plan.state, 'paid')

    def test_two_steps_and_amount(self):
        self._route('Pagos: finanzas', self.finance)
        self._route('Pagos: gerencia', self.manager, 500.0)
        plan = self._plan()
        plan.action_submit()
        request = plan.sudo().construction_approval_id
        request.with_user(self.finance).action_approve()
        self.assertEqual(plan.state, 'to_approve')
        request.with_user(self.manager).action_approve()
        self.assertEqual(plan.state, 'approved')
        self.assertEqual((plan.first_approver_id, plan.second_approver_id),
                         (self.finance, self.manager))

    def test_refused_returns_to_draft(self):
        self._route('Pagos: finanzas', self.finance)
        plan = self._plan()
        plan.action_submit()
        self._refuse(plan, self.finance, 'Falta la factura')
        self.assertEqual(plan.state, 'draft')
        self.assertIn('Falta la factura', ' '.join(plan.sudo().message_ids.mapped('body')))
        plan.action_submit()
        second = plan.sudo().construction_approval_id
        plan.action_cancel()
        self.assertEqual(second.request_status, 'cancel')
        self.assertEqual(plan.state, 'cancel')

    def test_preparer_never_approves(self):
        """La envía otra persona y la ruta nombra a quien la preparó."""
        self._route('Pagos: preparador', self.preparer)
        plan = self._plan()
        plan.with_user(self.manager).action_submit()
        with self.assertRaisesRegex(UserError, 'Quien prepara'):
            plan.with_user(self.preparer).action_construction_approve()
        self.assertEqual(plan.state, 'to_approve')

    def test_amount_raised_while_waiting(self):
        self._route('Pagos: finanzas', self.finance)
        plan = self._plan()
        plan.line_ids.amount = 400.0
        plan.action_submit()
        plan.sudo().line_ids.amount = 900.0
        with self.assertRaisesRegex(UserError, 'subió de'):
            plan.sudo().construction_approval_id.with_user(self.finance).action_approve()

    def test_without_route_two_signatures(self):
        """Criterio 21: sin ruta (o la ruta es de otra compañía) siguen las dos."""
        other = self.env['res.company'].create({'name': 'Otra compañía (ruta pagos)'})
        self.finance.company_ids += other
        self._route('Pagos: otra', self.finance, company=other)
        plan = self._plan()
        self.assertEqual(plan.approval_level, 'double')
        plan.action_submit()
        self.assertFalse(plan.construction_approval_count)
        plan.with_user(self.approver).action_approve()
        self.assertEqual(plan.state, 'to_approve')
        plan.with_user(self.manager).action_approve()
        self.assertEqual(plan.state, 'approved')

    def test_sent_before_the_route(self):
        """Lo que se envió con las firmas termina con las firmas."""
        plan = self._plan()
        plan.action_submit()
        self._route('Pagos: finanzas', self.finance)
        self.assertEqual(plan.approval_level, 'double')
        plan.with_user(self.approver).action_approve()
        plan.with_user(self.manager).action_approve()
        self.assertEqual(plan.state, 'approved')

    def test_route_and_bank_batch(self):
        """Criterio 21: aprobada una vez, el pago arma el lote del banco."""
        if 'batch_payment_id' not in self.env['l10n_pe.treasury.payment.plan']._fields:
            self.skipTest('sin al_l10n_pe_treasury_batch_payment')
        bank = self.env['res.bank'].create({'name': 'BCP (ruta)', 'l10n_pe_batch_format': 'bcp'})
        account = self.env['res.partner.bank'].create({
            'partner_id': self.company.partner_id.id, 'bank_id': bank.id,
            'acc_number': '191-7654321-0-98', 'currency_id': self.pen.id})
        journal = self.env['account.journal'].create({
            'name': 'BCP lote (ruta)', 'code': 'TBRT', 'type': 'bank',
            'currency_id': self.pen.id, 'bank_account_id': account.id})
        method = journal.outbound_payment_method_line_ids.filtered(
            lambda l: l.code == 'pe_bank_txt')
        self.env['res.partner.bank'].create({
            'partner_id': self.vendor.id, 'bank_id': bank.id, 'acc_number': '193-1111111-0-12',
            'allow_out_payment': True})
        self._route('Pagos: finanzas', self.finance)
        plan = self._plan()
        plan.write({'journal_id': journal.id, 'payment_method_line_id': method.id})
        plan.action_submit()
        plan.sudo().construction_approval_id.with_user(self.finance).action_approve()
        plan.sudo().action_pay()
        self.assertEqual(plan.batch_payment_id.payment_ids, plan.payment_ids)
