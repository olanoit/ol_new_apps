# -*- coding: utf-8 -*-
"""Paquete 1.29, M129-05: la orden de compra se abre, edita, confirma y
aprueba sin roles de Planificación de obra. Los contadores y saldos de
contrata se calculan solo para mostrarlos, y el botón «Deductivos» se ve
solo para quien puede abrirlos. Datos ficticios."""
from odoo import Command
from odoo.tests import Form, new_test_user, tagged

from .test_contract_terms_creval import ContractTermsCommon


@tagged('post_install', '-at_install')
class TestPackage129PurchaseAccess(ContractTermsCommon):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.logistics = new_test_user(
            cls.env, login='logistica_129', groups='purchase.group_purchase_user',
            name='Logística (test 1.29)')
        cls.approver = new_test_user(
            cls.env, login='aprobador_compras_129', groups='purchase.group_purchase_manager',
            name='Aprobador de compras (test 1.29)')
        cls.executor = new_test_user(
            cls.env, login='ejecuta_129',
            groups='purchase.group_purchase_user,al_construction_planner.group_planner_user',
            name='Ejecuta (test 1.29)')
        cls.material = cls.env['product.product'].create({
            'name': 'Tornillo drywall (test 1.29)', 'type': 'consu', 'purchase_ok': True,
            'supplier_taxes_id': [Command.set(cls.igv.ids)]})
        _wizard, cls.contract_order = cls._assign(cls)
        cls._deduction(cls, cls.contract_order, 120.0)

    def _material_order(self, user):
        return self.env['purchase.order'].with_user(user).create({
            'partner_id': self.contractor.id,
            'order_line': [Command.create({
                'product_id': self.material.id, 'product_qty': 10, 'price_unit': 2.5})]})

    def _arch(self, user):
        view = self.env.ref('purchase.purchase_order_form')
        return self.env['purchase.order'].with_user(user).get_view(view.id)['arch']

    def test_purchase_user_opens_edits_and_confirms(self):
        material = self._material_order(self.logistics)
        material.invalidate_recordset()
        for order in (material, self.contract_order):
            with Form(order.with_user(self.logistics)) as form:
                form.partner_ref = 'COT-129'
        material.with_user(self.logistics).button_confirm()
        self.assertIn(material.state, ('purchase', 'to approve'))
        self.contract_order.with_user(self.logistics).button_confirm()
        self.assertIn(self.contract_order.state, ('purchase', 'to approve'))
        self.assertNotIn('action_view_construction_deductions', self._arch(self.logistics))
        self.assertNotIn('action_view_construction_advances', self._arch(self.logistics))

    def test_counters_are_zero_without_terms(self):
        material = self._material_order(self.logistics)
        self.assertFalse(material.construction_uses_terms)
        self.assertEqual(material.with_user(self.logistics).construction_deduction_count, 0)
        self.assertEqual(material.with_user(self.logistics).construction_amount_valued, 0.0)
        # Con condiciones, el cálculo es solo para mostrar: no da acceso.
        order = self.contract_order.with_user(self.logistics)
        self.assertEqual(order.construction_deduction_count, 1)

    def test_purchase_approver_approves(self):
        self.company.sudo().write({'po_double_validation': 'two_step',
                                   'po_double_validation_amount': 1.0})
        material = self._material_order(self.logistics)
        material.with_user(self.logistics).button_confirm()
        self.assertEqual(material.state, 'to approve')
        with Form(material.with_user(self.approver)):
            pass
        material.with_user(self.approver).button_approve()
        self.assertEqual(material.state, 'purchase')
        Form(self.contract_order.with_user(self.approver))

    def test_executor_still_sees_deductions(self):
        self.assertIn('action_view_construction_deductions', self._arch(self.executor))
        order = self.contract_order.with_user(self.executor)
        self.assertEqual(order.construction_deduction_count, 1)
        action = order.action_view_construction_deductions()
        self.assertEqual(self.env[action['res_model']].with_user(self.executor).search_count(
            action['domain']), 1)

