# -*- coding: utf-8 -*-
"""Paquete 18 de CREVAL: numeración por obra (CR-144), orden y estado de
valorización del avance (CR-145), valorizar desde la lista de avances
(CR-146), estado de cuenta de la orden (CR-147) y liquidación con las
valorizaciones de la orden (CR-148). Datos ficticios."""
from datetime import date

from odoo.tests import new_test_user, tagged

from odoo import Command

from .test_contract_terms_creval import PHOTO, ContractTermsCommon


@tagged('post_install', '-at_install')
class TestCrevalPackage18(ContractTermsCommon):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        grp = 'al_construction_planner.group_planner_'
        cls.resident = new_test_user(
            cls.env, 'residente_p18', name='Residente (test 18)',
            groups=f'{grp}user,purchase.group_purchase_user')
        cls.billing = new_test_user(
            cls.env, 'facturacion_p18', name='Facturación (test 18)',
            groups='account.group_account_invoice,purchase.group_purchase_user')

    def _order(self):
        _wizard, order = self._assign()
        order.button_confirm()
        return order

    def _approve(self, settlement, day):
        settlement.action_submit()
        settlement.action_validate()
        self.assertEqual(settlement.state, 'approved')
        return settlement

    # CR-144 -------------------------------------------------------------
    def test_cr144_numbers_by_project(self):
        order = self._order()
        prefix = self.project._construction_document_prefix('AVN')
        first = self._report(self.partida, self.act_wall, 10.0, date(2026, 11, 4))
        second = self._report(self.partida, self.act_wall, 5.0, date(2026, 11, 5))
        self.assertEqual(first.name, prefix + '0001')
        self.assertEqual(second.name, prefix + '0002')
        settlement = self.env['construction.contract.settlement']._prepare_terms_settlements(
            today=date(2026, 11, 20))
        self.assertEqual(settlement.name, self.project._construction_document_prefix('VC') + '0001')
        self.assertTrue(settlement.display_name.startswith(settlement.name + ' · '))
        self._approve(settlement, date(2026, 11, 7))
        liquidation = self.env['construction.contract.settlement'].browse(
            order.action_construction_liquidate()['res_id'])
        self.assertEqual(liquidation.name,
                         self.project._construction_document_prefix('LQ') + '0001')
        deduction = self._deduction(order, 10.0)
        self.assertEqual(deduction.name, self.project._construction_document_prefix('DED') + '0001')
        other = self.env['project.project'].create({'name': 'OBR-02 Otra obra (test)'})
        self.assertEqual(other._construction_document_name(
            'construction.task.progress', 'AVN'), 'OBR-02-AVN-0001')

    # CR-145 -------------------------------------------------------------
    def test_cr145_order_and_valuation_state(self):
        order = self._order()
        progress = self._report(self.partida, self.act_wall, 100.0, date(2026, 11, 4))
        self.assertEqual(progress.construction_purchase_order_id, order)
        self.assertEqual(progress.valuation_state, 'to_value')
        settlement = self.env['construction.contract.settlement']._prepare_terms_settlements(
            today=date(2026, 11, 20))
        self.assertEqual(progress.settlement_id, settlement)
        self.assertEqual(progress.valuation_state, 'in_valuation')
        self._approve(settlement, date(2026, 11, 7))
        self.assertEqual(progress.valuation_state, 'valued')
        self._post(settlement.invoice_id, date(2026, 11, 7))
        self.assertEqual(progress.valuation_state, 'invoiced')
        self.env['account.payment.register'].with_context(
            active_model='account.move', active_ids=settlement.invoice_id.ids).create(
            {'payment_date': date(2026, 11, 10)})._create_payments()
        self.assertIn(progress.valuation_state, ('paid', 'invoiced'))
        reported = self.env['construction.task.progress'].create({
            'task_id': self.partida.id, 'activity_id': self.act_wall.id,
            'date': date(2026, 11, 6), 'qty': 1.0,
            'attachment_ids': [Command.create({'name': 'foto.jpg', 'datas': PHOTO})]})
        self.assertFalse(reported.valuation_state)
        self.assertFalse(reported.construction_purchase_order_id)

    # CR-146 -------------------------------------------------------------
    def test_cr146_value_from_the_progress_list(self):
        order = self._order()
        first = self._report(self.partida, self.act_wall, 5.0, date(2026, 11, 4))
        second = self._report(self.partida, self.act_wall, 3.0, date(2026, 11, 5))
        draft = self.env['construction.task.progress'].create({
            'task_id': self.partida.id, 'activity_id': self.act_wall.id,
            'date': date(2026, 11, 5), 'qty': 1.0,
            'attachment_ids': [Command.create({'name': 'foto.jpg', 'datas': PHOTO})]})
        Wizard = self.env['construction.progress.valuation.wizard'].with_user(self.resident)
        action = (first | second | draft).with_user(self.resident).action_open_valuation_wizard()
        wizard = Wizard.with_context(action['context']).create({})
        self.assertEqual(wizard.line_ids.purchase_order_id, order)
        self.assertEqual(wizard.line_ids.progress_count, 2)
        price = first.construction_purchase_line_id.price_unit
        self.assertAlmostEqual(wizard.line_ids.amount_estimated, 8.0 * price, places=2)
        self.assertEqual(wizard.skip_ids.progress_id, draft)
        self.assertEqual(wizard.skip_ids.reason, 'sin validar')
        result = wizard.action_confirm()
        settlement = self.env['construction.contract.settlement'].search(result['domain'])
        self.assertEqual(settlement.construction_origin, 'selection')
        self.assertEqual(settlement.state, 'draft')
        self.assertEqual(settlement.progress_ids, first | second)
        self.assertEqual((first | second).mapped('valuation_state'), ['in_valuation'] * 2)
        # Un avance nuevo se suma a la valorización en borrador de la orden.
        third = self._report(self.partida, self.act_wall, 2.0, date(2026, 11, 6))
        wizard = Wizard.with_context(construction_progress_ids=third.ids).create({})
        self.assertEqual(wizard.line_ids.settlement_id, settlement)
        wizard.action_confirm()
        self.assertIn(third, settlement.progress_ids)
        # La valorización por selección no corre el periodo de «Preparar».
        self._approve(settlement, date(2026, 11, 7))
        Settlement = self.env['construction.contract.settlement']
        self.assertFalse(Settlement._terms_next_start(order) and
                         Settlement._terms_next_start(order) > date(2026, 11, 6))
        late = self._report(self.partida, self.act_wall, 4.0, date(2026, 11, 6))
        prepared = Settlement._prepare_terms_settlements(today=date(2026, 11, 20))
        self.assertEqual(prepared.progress_ids, late)

    # CR-147 -------------------------------------------------------------
    def test_cr147_order_statement(self):
        order = self._order()
        self._report(self.partida, self.act_wall, 100.0, date(2026, 11, 4))
        settlement = self.env['construction.contract.settlement']._prepare_terms_settlements(
            today=date(2026, 11, 20))
        self._approve(settlement, date(2026, 11, 7))
        order_billing = order.with_user(self.billing)
        self.assertAlmostEqual(order_billing.construction_statement_valued,
                               settlement.amount_total, places=2)
        self.assertEqual(order_billing.construction_statement_invoiced, 0.0)
        self.assertEqual(order_billing.construction_statement_draft_count, 1)
        self.assertIn(settlement.name, order_billing.construction_statement_html)
        self._post(settlement.invoice_id, date(2026, 11, 7))
        order.invalidate_recordset()
        self.assertAlmostEqual(order.construction_statement_invoiced,
                               settlement.invoice_id.amount_total, places=2)
        self.assertEqual(order.construction_progress_count, 1)
        self.assertTrue(order.with_user(self.billing).action_export_construction_statement())

    # CR-148 -------------------------------------------------------------
    def test_cr148_liquidation_lists_the_order_valuations(self):
        order = self._order()
        progress = self._report(self.partida, self.act_wall, 100.0, date(2026, 11, 4))
        first = self.env['construction.contract.settlement']._prepare_terms_settlements(
            today=date(2026, 11, 20))
        self._approve(first, date(2026, 11, 7))
        liquidation = self.env['construction.contract.settlement'].with_user(
            self.resident).browse(order.with_user(self.resident).action_construction_liquidate()[
                'res_id'])
        self.assertEqual(liquidation.order_settlement_ids, first)
        self.assertAlmostEqual(liquidation.order_settlement_total, first.amount_total, places=2)
        self.assertIn(progress, liquidation.order_progress_ids)
        self.assertIn('Factura sin publicar', liquidation.close_missing_text or '')
