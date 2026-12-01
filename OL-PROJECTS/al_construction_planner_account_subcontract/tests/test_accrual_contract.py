# -*- coding: utf-8 -*-
"""Paquete 9, entrega 2, CR-78: devengo de contratas con un contador sin
derechos de administrador. Datos ficticios sobre la obra de demostración del
puente de contratas (tabique a S/ 38.20 el m²)."""
from datetime import date

from freezegun import freeze_time

from odoo import Command
from odoo.exceptions import AccessError, UserError
from odoo.tests import new_test_user, tagged

from odoo.addons.al_construction_planner_subcontract.tests.test_contract_terms_creval import (
    ContractTermsCommon,
)

FEATURE = 'al_construction_planner_account.group_planner_feature_accrual'
PRICE = 38.20


@tagged('post_install', '-at_install')
class TestAccrualContract(ContractTermsCommon):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        env = cls.env
        company = cls.company
        company.construction_accrual_cutoff_day = 28
        env.ref('base.group_user').sudo()._apply_group(env.ref(FEATURE))
        profile = env.ref('al_construction_planner.profile_construction').copy(
            {'name': 'Contratas ZZ (test)', 'code': 'zz_contracts', 'feature_accrual': True})
        cls.project.construction_profile_id = profile
        customer = env['res.partner'].create({'name': 'Cliente contratas ZZ (test)'})
        product = env['product.product'].create({'name': 'Obra ZZ (test)', 'type': 'service'})
        order = env['sale.order'].create({'partner_id': customer.id, 'order_line': [
            Command.create({'product_id': product.id, 'name': 'Tabiquería', 'price_unit': 100000,
                            'tax_ids': False})]})
        order.action_confirm()
        cls.project.construction_sale_order_id = order
        cls.accountant = new_test_user(env, 'zz_contador_contratas', name='Contador (test)',
                                       groups='base.group_user,account.group_account_invoice')
        job = env['hr.job'].create({'name': 'Contador contratas (test)', 'company_id': company.id})
        env['hr.employee'].create({'name': cls.accountant.name, 'user_id': cls.accountant.id,
                                   'job_id': job.id, 'company_id': company.id})
        env['construction.accrual.scope'].create({
            'job_id': job.id, 'sites': 'all', 'see_cost': True, 'see_entries': True,
            'approve_closing': True})
        Account = env['account.account']
        company.write({
            'construction_accrual_bills_account_id': Account.create({
                'name': 'Facturas por recibir ZZ (test)', 'code': '4699901',
                'account_type': 'liability_current'}).id,
            'construction_accrual_prepaid_account_id': Account.create({
                'name': 'Gastos pagados por anticipado ZZ (test)', 'code': '1899901',
                'account_type': 'asset_current'}).id,
            'construction_accrual_journal_id': env['account.journal'].create({
                'name': 'Cierre del devengado ZZ (test)', 'code': 'ZZCT', 'type': 'general',
                'company_id': company.id}).id,
        })

    def _setup_order(self):
        _wizard, order = self._assign()
        order.construction_terms_id.write({'frequency': 'monthly', 'monthly_cutoff': 'day',
                                           'cutoff_day': 25})
        order.button_confirm()
        self._report(self.partida, self.act_wall, 340.0, date(2026, 11, 20))
        Settlement = self.env['construction.contract.settlement']
        settlement = Settlement._prepare_terms_settlements(today=date(2026, 11, 26)).filtered(
            lambda s: s.purchase_order_id == order)
        self.assertEqual(settlement.period_end, date(2026, 11, 25))
        settlement.action_submit()
        settlement.action_validate()
        self.assertEqual(settlement.state, 'approved')
        self._report(self.partida, self.act_wall, 60.0, date(2026, 11, 27))
        period = self.env['construction.accrual.period']._accrual_new(
            self.company, date(2026, 11, 1))
        accrual = period._accrual_contracts()
        accrual.with_user(self.accountant).action_compute()
        wall = accrual.line_ids.filtered(lambda l: l.task_id == self.partida)
        return order, settlement, period, accrual, wall

    # La reversión del 01/12 queda programada: la prueba no depende del día
    # en que se corre.
    @freeze_time('2026-11-30')
    def test_cr78_valuation_plus_later_progress(self):
        _order, _settlement, period, accrual, wall = self._setup_order()
        self.assertAlmostEqual(wall.amount_valued, 340 * PRICE, places=2)
        self.assertAlmostEqual(wall.amount_after, 60 * PRICE, places=2)
        self.assertAlmostEqual(wall.amount_to_accrue, 400 * PRICE, places=2)
        self.assertEqual(wall.last_valuation_cutoff, date(2026, 11, 25))
        # CR-87: las contratas llegan al cierre de costos, con lo calculado.
        closing = period._accrual_cost_closing()
        closing.with_user(self.accountant).action_bring_costs()
        site = closing.site_ids.filtered(lambda s: s.project_id == self.project)
        self.assertAlmostEqual(site.amount_contracts, 400 * PRICE, places=2)
        self.assertAlmostEqual(site.amount_calculated, 60 * PRICE, places=2)
        accrual.with_user(self.accountant).action_post()
        move = accrual.move_ids
        self.assertEqual((move.state, move.date), ('posted', date(2026, 11, 28)))
        receive = move.line_ids.filtered(
            lambda l: l.account_id == self.company.construction_accrual_bills_account_id)
        self.assertAlmostEqual(receive.credit, 400 * PRICE, places=2)
        self.assertEqual(move.reversal_move_ids.date, date(2026, 12, 1))
        # Estado por obra y paso 4.
        period._accrual_refresh_status()
        status = period.site_status_ids.filtered(lambda s: s.project_id == self.project)
        self.assertEqual(status.contracts_state, 'calculated')
        self.assertIn('25/11', status.contracts_label)
        step = period.step_ids.filtered(lambda s: s.code == 'contracts')
        self.assertEqual((step.state, step.calculated_count), ('done', 1))
        # Anular el devengo: contraasiento y reversión programada cancelada.
        accrual.with_user(self.accountant).action_cancel_accrual()
        self.assertEqual(accrual.state, 'draft')
        self.assertEqual(move.reversal_move_ids.filtered(
            lambda m: m.construction_accrual_reversal).state, 'cancel')

    def test_cr78_partial_invoice_and_over_invoiced(self):
        order, settlement, _period, accrual, wall = self._setup_order()
        # Factura parcial: la de la valorización, contabilizada el 27/11.
        self._post(settlement.invoice_id, date(2026, 11, 27))
        accrual.with_user(self.accountant).action_compute()
        wall = accrual.line_ids.filtered(lambda l: l.task_id == self.partida)
        self.assertAlmostEqual(wall.amount_invoiced, 340 * PRICE, places=2)
        self.assertAlmostEqual(wall.amount_to_accrue, 60 * PRICE, places=2)
        # Facturado de más: una factura adicional de 500 m².
        po_line = wall.purchase_line_id
        extra = self.env['account.move'].create({
            'move_type': 'in_invoice', 'partner_id': order.partner_id.id,
            'invoice_line_ids': [Command.create({
                'product_id': po_line.product_id.id, 'quantity': 100.0, 'price_unit': PRICE,
                'purchase_line_id': po_line.id, 'tax_ids': False})]})
        self._post(extra, date(2026, 11, 28))
        # Un anticipo de la contrata no cuenta como facturado.
        advance = self.env['account.move'].create({
            'move_type': 'in_invoice', 'partner_id': order.partner_id.id,
            'construction_advance_order_id': order.id,
            'invoice_line_ids': [Command.create({
                'product_id': self.advance_product.id, 'quantity': 1, 'price_unit': 999.0,
                'purchase_line_id': po_line.id, 'tax_ids': False})]})
        self._post(advance, date(2026, 11, 28))
        accrual.with_user(self.accountant).action_compute()
        wall = accrual.line_ids.filtered(lambda l: l.task_id == self.partida)
        self.assertAlmostEqual(wall.amount_invoiced, 440 * PRICE, places=2)
        self.assertAlmostEqual(wall.amount_to_accrue, -40 * PRICE, places=2)
        self.assertTrue(wall.over_invoiced)
        accrual.with_user(self.accountant).action_post()
        prepaid = accrual.move_ids.line_ids.filtered(
            lambda l: l.account_id == self.company.construction_accrual_prepaid_account_id)
        self.assertAlmostEqual(prepaid.debit, 40 * PRICE, places=2)

    def test_cr78_needs_accounts_and_scope(self):
        _order, _settlement, _period, accrual, _wall = self._setup_order()
        planner = new_test_user(self.env, 'zz_sin_alcance', groups='base.group_user')
        with self.assertRaises(AccessError):
            accrual.with_user(planner).action_post()
        self.company.construction_accrual_bills_account_id = False
        with self.assertRaises(UserError):
            accrual.with_user(self.accountant).action_post()
