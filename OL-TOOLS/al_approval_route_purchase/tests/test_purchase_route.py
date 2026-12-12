# -*- coding: utf-8 -*-
"""Paquete 1.32, M132-03: la orden de compra por rutas, con los dos motores y
usuarios sin administrador."""
from odoo import Command
from odoo.exceptions import UserError
from odoo.tests import HttpCase, TransactionCase, new_test_user, tagged


class PurchaseRouteCommon(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.company = cls.env.company
        cls.company.construction_approval_engine = 'approvals'
        # La doble validación nativa no debe intervenir.
        cls.company.write({'po_double_validation': 'two_step', 'po_double_validation_amount': 0.0})
        cls.Route = cls.env['construction.approval.route']
        cls.Route.search([('document_type', '=', 'purchase_order')]).active = False
        groups = 'purchase.group_purchase_user'
        cls.buyer = new_test_user(cls.env, 'ruta_comprador', name='Comprador', groups=groups,
                                  password='ruta_comprador')
        cls.finance = new_test_user(cls.env, 'ruta_finanzas', name='Finanzas', groups=groups,
                                    password='ruta_finanzas')
        cls.manager = new_test_user(cls.env, 'ruta_gerencia', name='Gerencia', groups=groups,
                                    password='ruta_gerencia')
        cls.purchase_admin = new_test_user(cls.env, 'ruta_admin_compras', name='Admin de Compras',
                                           groups='purchase.group_purchase_manager')
        cls.vendor = cls.env['res.partner'].create({'name': 'Proveedor (ruta)'})
        cls.product = cls.env['product.product'].create({
            'name': 'Servicio (ruta)', 'type': 'service', 'purchase_method': 'purchase',
            'supplier_taxes_id': [Command.clear()]})

    @classmethod
    def _route(cls, name, user, threshold=0.0, **vals):
        return cls.Route.create({
            'name': name, 'document_type': 'purchase_order', 'basis': 'amount',
            'threshold': threshold, 'company_id': cls.company.id,
            'approver_ids': [Command.create({'user_id': user.id})], **vals})

    @classmethod
    def _ladder(cls, **vals):
        return (cls._route('Compra: finanzas', cls.finance)
                | cls._route('Compra: gerencia', cls.manager, 30000.0, **vals))

    def _order(self, amount, user=None):
        return self.env['purchase.order'].with_user(user or self.buyer).create({
            'partner_id': self.vendor.id, 'order_line': [Command.create({
                'product_id': self.product.id, 'product_qty': 1.0, 'price_unit': amount,
                'tax_ids': [Command.clear()]})]})


@tagged('post_install', '-at_install')
class TestPurchaseRoute(PurchaseRouteCommon):

    def test_one_step(self):
        """Criterio 1: 1,000 pide un tramo; aprobado, la orden se confirma."""
        self._ladder()
        order = self._order(1000.0)
        order.button_confirm()
        self.assertEqual(order.state, 'to approve')
        request = order.sudo().construction_approval_id
        self.assertEqual(order.construction_approval_step_label, 'Tramo 1 de 1')
        self.assertIn('Aprobación de compra', request.name)
        self.assertEqual(request.partner_id, self.vendor)
        self.assertEqual(request.construction_amount, 1000.0)
        self.assertEqual(request.product_line_ids.route_subtotal, 1000.0)
        order.with_user(self.finance).action_construction_approve()
        self.assertEqual(order.state, 'purchase')
        self.assertEqual(order.construction_approval_status, 'approved')
        self.assertIn('Aprobado en', ' '.join(order.sudo().message_ids.mapped('body')))

    def test_two_steps_in_order(self):
        """Criterio 2: 40,000 pide los dos tramos, en orden."""
        self._ladder()
        order = self._order(40000.0)
        order.button_confirm()
        self.assertEqual(order.construction_approval_step_label, 'Tramo 1 de 2')
        with self.assertRaises(UserError):
            order.with_user(self.manager).action_construction_approve()
        order.with_user(self.finance).action_construction_approve()
        self.assertEqual(order.state, 'to approve')
        order.with_user(self.manager).action_construction_approve()
        self.assertEqual(order.state, 'purchase')

    def test_last_step_replaces(self):
        """Criterio 4 de M132-01: con la casilla, 40,000 pide solo el segundo."""
        self._ladder(replaces_previous=True)
        order = self._order(40000.0)
        order.button_confirm()
        self.assertEqual(order.construction_approval_step_label, 'Tramo 1 de 1')
        self.assertEqual(order.sudo().construction_approval_id.approver_ids.user_id, self.manager)

    def test_refuse_and_cancel(self):
        """Criterio 3: rechazada vuelve a cotización con el motivo; cancelar la
        orden cancela su solicitud."""
        self._ladder()
        order = self._order(1000.0)
        order.button_confirm()
        request = order.sudo().construction_approval_id
        self.env['construction.approval.refuse.wizard'].with_user(self.finance).create({
            'approval_ids': [Command.set(request.ids)], 'reason': 'Muy caro'}).action_refuse()
        self.assertEqual(order.state, 'draft')
        self.assertIn('Muy caro', ' '.join(order.sudo().message_ids.mapped('body')))
        order.button_confirm()
        second = order.sudo().construction_approval_id
        self.assertNotEqual(second, request)
        order.button_cancel()
        self.assertEqual(order.state, 'cancel')
        self.assertEqual(second.request_status, 'cancel')

    def test_cannot_bypass(self):
        """Criterio 4: ni el comprador ni el administrador de Compras aprueban
        por fuera de la solicitud."""
        self._ladder()
        order = self._order(1000.0)
        order.button_confirm()
        self.assertFalse(order.construction_approval_can_review)
        for user in (self.buyer, self.purchase_admin):
            forged = order.with_user(user).with_context(construction_approval_granted=True)
            forged.button_approve()
            self.assertEqual(order.state, 'to approve')
            with self.assertRaises(UserError):
                forged.write({'state': 'purchase'})
            with self.assertRaises(UserError):
                forged.action_construction_approve()
        draft = self._order(1000.0)
        with self.assertRaises(UserError):
            draft.write({'state': 'purchase'})

    def test_amount_raised_while_waiting(self):
        self._ladder()
        order = self._order(1000.0)
        order.button_confirm()
        order.order_line.price_unit = 50000.0
        with self.assertRaisesRegex(UserError, 'subió de'):
            order.with_user(self.finance).action_construction_approve()

    def test_without_routes(self):
        """Criterio 5: sin tramos se confirma, aunque Compras pida dos pasos."""
        order = self._order(1000.0)
        order.button_confirm()
        self.assertEqual(order.state, 'purchase')
        self.assertFalse(order.construction_approval_count)
        self._route('Compra: gerencia', self.manager, 30000.0)
        order = self._order(1000.0)
        order.button_confirm()
        self.assertEqual(order.state, 'purchase')

    def test_tier_engine(self):
        """Criterio 6: con el otro motor, la doble validación de siempre."""
        self._ladder()
        self.company.construction_approval_engine = 'tier'
        order = self._order(1000.0)
        order.button_confirm()
        self.assertEqual(order.state, 'to approve')
        self.assertFalse(order.construction_approval_count)
        # Cambiar de motor no deja atrapada la que ya esperaba.
        self.company.construction_approval_engine = 'approvals'
        order.with_user(self.purchase_admin).button_approve()
        self.assertEqual(order.state, 'purchase')

    def test_dashboard_counts(self):
        """Criterio 7: la tarjeta cuenta lo pendiente del aprobador."""
        self._ladder()
        self._order(1000.0).button_confirm()
        category = self.env['approval.category']._approval_route_category(
            'purchase_order', self.company)
        self.assertEqual(category.name, 'Aprobación de compra')
        self.assertEqual(category.with_user(self.finance).request_to_validate_count, 1)
        self.assertEqual(category.with_user(self.buyer).request_to_validate_count, 0)


@tagged('post_install', '-at_install')
class TestPurchaseRouteScreens(PurchaseRouteCommon, HttpCase):

    def test_screens(self):
        self._ladder()
        order = self._order(40000.0)
        order.button_confirm()
        url = '/odoo/purchase-orders/%s' % order.id
        self.start_tour(url, 'al_approval_route_purchase_approve', login='ruta_finanzas')
        self.start_tour(url, 'al_approval_route_purchase_refuse', login='ruta_gerencia')
        self.assertEqual(order.state, 'draft')
