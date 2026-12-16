# -*- coding: utf-8 -*-
"""Paquete 19 de CREVAL, puente de contratas: «Cerrar orden» visible y
documento con su nombre (CR-154), documentos adjuntables hasta cerrar la
orden (CR-155) y textos (CR-158). Datos ficticios."""
from datetime import date

from odoo import Command
from odoo.exceptions import UserError
from odoo.tests import new_test_user, tagged

from .test_contract_terms_creval import PHOTO, ContractTermsCommon


@tagged('post_install', '-at_install')
class TestCrevalPackage19(ContractTermsCommon):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.coordinator = new_test_user(
            cls.env, 'coordinador_p19', name='Coordinación (test 19)',
            groups='base.group_user,al_construction_planner.group_planner_exec_approver,'
                   'purchase.group_purchase_user,account.group_account_invoice')

    def _approved_liquidation(self):
        order, _advance, first = self._scenario()
        first.action_submit()
        first.action_validate()
        if first.state == 'validated':
            first.with_user(self.coordinator).validate_tier()
        self._post(first.invoice_id, date(2026, 11, 7))
        self._report(self.partida, self.act_wall, 500.0, date(2026, 11, 24))
        liquidation = self.env['construction.contract.settlement'].browse(
            order.action_construction_liquidate()['res_id'])
        liquidation.action_submit()
        liquidation.action_validate()
        if liquidation.state == 'validated':
            liquidation.with_user(self.coordinator).validate_tier()
        self.assertEqual(liquidation.state, 'approved')
        if liquidation.invoice_id and liquidation.invoice_id.state == 'draft':
            self._post(liquidation.invoice_id, date(2026, 11, 28))
        return order, liquidation

    def _attach_through_the_settlement(self, liquidation, user):
        document = liquidation.order_document_ids[:1]
        liquidation.with_user(user).write({'order_document_ids': [Command.update(document.id, {
            'attachment_ids': [Command.create({'name': 'no_deuda.pdf', 'datas': PHOTO})]})]})
        return document

    # CR-154 -------------------------------------------------------------
    def test_cr154_close_order_visible_and_says_what_is_missing(self):
        order, liquidation = self._approved_liquidation()
        self.assertTrue(liquidation.show_close_order)
        self.assertFalse(liquidation.can_close_order)
        document = liquidation.order_document_ids[:1]
        self.assertTrue(document.display_name.endswith('(sin adjuntar)'))
        self.assertNotIn('construction.contract.order.document', document.display_name)
        with self.assertRaisesRegex(UserError, 'sin adjuntar') as error:
            liquidation.with_user(self.coordinator).action_close_order()
        self.assertIn(document.document_type_id.name, str(error.exception))
        self.assertFalse(order.construction_closed)
        self.assertIn(document.document_type_id.name, liquidation.close_missing_text)

    # CR-155 -------------------------------------------------------------
    def test_cr155_documents_attach_after_approval_with_tiers(self):
        tier = self.env.ref(
            'al_construction_planner_subcontract.tier_contract_settlement_manager')
        tier.active = True
        order, liquidation = self._approved_liquidation()
        self.assertIn('order_document_ids', liquidation._get_after_validation_exceptions())
        self.assertIn('order_document_ids', liquidation._get_all_validation_exceptions())
        if 'review_ids' in order._fields:
            self.assertIn('construction_document_ids', order._get_after_validation_exceptions())
        document = self._attach_through_the_settlement(liquidation, self.coordinator)
        self.assertTrue(document.is_attached)
        self.assertEqual(order.construction_document_ids.filtered('is_attached'), document)
        liquidation.with_user(self.coordinator).action_close_order()
        self.assertTrue(order.construction_closed)
        with self.assertRaisesRegex(UserError, 'está cerrada'):
            document.with_user(self.coordinator).write({'attachment_ids': [Command.clear()]})

    def test_cr155_documents_attach_with_the_approvals_engine(self):
        if 'construction_approval_engine' in self.company._fields:
            self.company.construction_approval_engine = 'approvals'
        order, liquidation = self._approved_liquidation()
        document = self._attach_through_the_settlement(liquidation, self.coordinator)
        self.assertTrue(document.is_attached)
        self.assertTrue(liquidation.can_close_order)

    # CR-158 -------------------------------------------------------------
    def test_cr158_titles_and_texts(self):
        _wizard, order = self._assign()
        order.button_confirm()
        progress = self._report(self.partida, self.act_wall, 100.0, date(2026, 11, 4))
        self.assertTrue(progress.construction_order_uses_terms)
        settlement = self.env['construction.contract.settlement']._prepare_terms_settlements(
            today=date(2026, 11, 20))
        self.assertIn(' · ', settlement.title)
        self.assertIn(settlement._construction_period_label(), settlement.title)
        self.assertRegex(settlement._construction_period_label(), r'^\d{2}(-\w{3})? al \d{2}-\w{3}$')
        concept = [row['concept'] for row in order._construction_statement_data()['rows']
                   if row['model'] == settlement._name and row['res_id'] == settlement.id]
        self.assertEqual(len(settlement.progress_ids), 1)
        self.assertRegex(concept[0], r'· 1 avance(?!s)')
        self.assertEqual(concept[0].count(settlement._construction_period_label()), 1)
