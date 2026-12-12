# -*- coding: utf-8 -*-
from odoo.exceptions import UserError
from odoo.tests import HttpCase, TransactionCase, new_test_user, tagged


@tagged('post_install', '-at_install')
class TestSaleApproval(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.approver = new_test_user(cls.env, 'aprobador_venta', name='Gerencia (test)',
                                     groups='approvals.group_approval_user')
        cls.category = cls.env['approval.category'].create({
            'name': 'Aprobación de orden de venta (test)', 'has_reference': 'required',
            'approver_ids': [(0, 0, {'user_id': cls.approver.id, 'required': True})]})
        cls.env.company.sale_approval_category_id = cls.category
        Route = cls.env['construction.approval.route']
        Route.search([('document_type', '=', 'sale_order')]).unlink()
        cls.route = Route._sale_approval_routes_from_categories().filtered(
            lambda r: r.company_id == cls.env.company)
        cls.partner = cls.env['res.partner'].create({'name': 'Cliente (test)'})
        cls.guarded = cls.env['product.product'].create({
            'name': 'Muebles de melamina (test)', 'type': 'service',
            'sale_approval_required': True})
        cls.free = cls.env['product.product'].create({'name': 'Flete (test)', 'type': 'service'})
        cls.salesman = new_test_user(cls.env, 'vendedor_ap', name='Vendedor (test)',
                                     groups='sales_team.group_sale_salesman')

    def _order(self, product, **vals):
        return self.env['sale.order'].create(dict({
            'partner_id': self.partner.id,
            'order_line': [(0, 0, {'product_id': product.id, 'price_unit': 100.0})]}, **vals))

    def test_free_product_confirms(self):
        order = self._order(self.free)
        self.assertEqual(order.sale_approval_state, 'not_required')
        order.action_confirm()
        self.assertEqual(order.state, 'sale')

    def test_request_and_approve(self):
        order = self._order(self.guarded, user_id=self.salesman.id).with_user(self.salesman)
        self.assertEqual(order.sale_approval_state, 'to_request')
        with self.assertRaises(UserError):
            order.action_confirm()
        order.action_request_sale_approval()
        request = order.sudo().construction_approval_id
        self.assertEqual((request.sale_order_id, request.reference), (order, order.name))
        self.assertEqual(request.category_id, self.category)
        self.assertEqual(order.construction_approval_step_label, 'Tramo 1 de 1')
        self.assertFalse(order.construction_approval_can_review)
        # Criterio 4: quien vende no aprueba su propia orden.
        with self.assertRaises(UserError):
            order.action_construction_approve()
        order.invalidate_recordset(['sale_approval_state'])
        self.assertEqual(order.sale_approval_state, 'pending')
        with self.assertRaises(UserError):
            order.action_confirm()
        request.with_user(self.approver).action_approve()
        order.invalidate_recordset(['sale_approval_state', 'sale_approval_request_count'])
        self.assertEqual(order.sale_approval_state, 'approved')
        self.assertEqual(order.sale_approval_request_count, 1)
        order.action_confirm()
        self.assertEqual(order.state, 'sale')

    def test_legacy_request_by_reference(self):
        """Las solicitudes previas al módulo valen por la referencia."""
        order = self._order(self.guarded)
        request = self.env['approval.request'].create({
            'name': 'Aprobación (anterior)', 'category_id': self.category.id,
            'reference': order.name, 'request_owner_id': self.env.user.id})
        request.action_confirm()
        request.with_user(self.approver).action_approve()
        order.invalidate_recordset(['sale_approval_state'])
        self.assertEqual(order.sale_approval_state, 'approved')
        order.action_confirm()

    def test_historical_load_exempt(self):
        order = self._order(self.guarded, sale_approval_exempt=True)
        self.assertEqual(order.sale_approval_state, 'not_required')
        order.action_confirm()
        self.assertEqual(order.state, 'sale')

    def test_exempt_marked_later(self):
        order = self._order(self.guarded)
        self.assertEqual(order.sale_approval_state, 'to_request')
        order.sale_approval_exempt = True
        self.assertEqual(order.sale_approval_state, 'not_required')
        order.action_confirm()
        self.assertEqual(order.state, 'sale')

    def test_refused(self):
        order = self._order(self.guarded)
        order.action_request_sale_approval()
        self.env['construction.approval.refuse.wizard'].with_user(self.approver).create({
            'approval_ids': [(6, 0, order.construction_approval_id.ids)],
            'reason': 'Falta el adelanto'}).action_refuse()
        order.invalidate_recordset(['sale_approval_state'])
        self.assertEqual(order.sale_approval_state, 'refused')
        self.assertEqual(order.state, 'draft')
        self.assertIn('Falta el adelanto', ' '.join(order.message_ids.mapped('body')))
        order.action_request_sale_approval()
        request = order.construction_approval_id
        order._action_cancel()
        self.assertEqual(request.request_status, 'cancel')

    def test_migration(self):
        """Criterio 1: un aprobador obligatorio; con dos y mínimo 1, «Basta
        uno»; con mínimo 2, «Todos»."""
        route = self.route
        self.assertEqual((route.threshold, route.basis, route.approval_rule),
                         (0.0, 'amount', 'any'))
        self.assertEqual(route.approver_ids.user_id, self.approver)
        self.assertEqual(route.category_id, self.category)
        self.assertFalse(route._sale_approval_routes_from_categories(), 'no se repite')
        other = new_test_user(self.env, 'aprobador_venta_2', groups='approvals.group_approval_user')
        self.category.approver_ids.required = False
        self.category.approver_ids = [(0, 0, {'user_id': other.id})]
        for minimum, rule in ((1, 'any'), (2, 'all')):
            route.unlink()
            self.category.approval_minimum = minimum
            route = self.route._sale_approval_routes_from_categories().filtered(
                lambda r: r.company_id == self.env.company)
            self.assertEqual(route.approval_rule, rule)
            self.assertEqual(route.approver_ids.user_id, self.approver | other)

    def test_steps_by_amount(self):
        """Tramos por monto: bajo el primero no pide aprobación; si el monto
        sube después de aprobarse y pide otro tramo, se vuelve a solicitar."""
        boss = new_test_user(self.env, 'gerencia_venta', groups='approvals.group_approval_user')
        self.env['construction.approval.route'].create({
            'name': 'Venta: gerencia', 'document_type': 'sale_order', 'basis': 'amount',
            'threshold': 30000.0, 'approver_ids': [(0, 0, {'user_id': boss.id})]})
        order = self._order(self.guarded)
        order.order_line.tax_ids = False
        order.action_request_sale_approval()
        order.construction_approval_id.with_user(self.approver).action_approve()
        order.invalidate_recordset()
        self.assertEqual(order.sale_approval_state, 'approved')
        order.order_line.price_unit = 200.0
        self.assertEqual(order.sale_approval_state, 'approved', 'el mismo tramo')
        order.order_line.price_unit = 40000.0
        self.assertEqual(order.sale_approval_state, 'to_request')
        order.action_request_sale_approval()
        self.assertEqual(order.construction_approval_step_label, 'Tramo 1 de 2')
        self.route.active = False
        order.order_line.price_unit = 100.0
        small = self._order(self.guarded)
        self.assertEqual(small.sale_approval_state, 'not_required')

    def test_hide_confirm_parameter(self):
        """M123-13: con el parámetro, «Confirmar» se oculta hasta la aprobación;
        exenta o sin el parámetro, se ve como hoy; el bloqueo sigue igual."""
        order = self._order(self.guarded, user_id=self.salesman.id).with_user(self.salesman)
        free = self._order(self.free)
        self.assertFalse(order.sale_approval_hide_confirm, 'apagado por defecto')
        self.env.company.sale_approval_hide_confirm = True
        order.invalidate_recordset()
        free.invalidate_recordset()
        self.assertTrue(order.sale_approval_hide_confirm)
        self.assertFalse(free.sale_approval_hide_confirm, 'la orden exenta muestra Confirmar')
        with self.assertRaises(UserError):
            order.action_confirm()
        order.action_request_sale_approval()
        order.sudo().construction_approval_id.with_user(self.approver).action_approve()
        order.invalidate_recordset()
        self.assertFalse(order.sale_approval_hide_confirm)
        order.action_confirm()
        self.assertEqual(order.state, 'sale')


@tagged('post_install', '-at_install')
class TestSaleApprovalHeader(HttpCase):
    """M123-13 en pantalla, con un vendedor sin administración."""

    def test_header_buttons(self):
        approver = new_test_user(self.env, 'aprobador_m123', password='aprobador_m123',
                                 groups='approvals.group_approval_user,'
                                        'sales_team.group_sale_salesman_all_leads')
        category = self.env['approval.category'].create({
            'name': 'Aprobación de venta (test M123-13)', 'has_reference': 'required',
            'approver_ids': [(0, 0, {'user_id': approver.id, 'required': True})]})
        company = self.env.company
        company.write({'sale_approval_category_id': category.id, 'sale_approval_hide_confirm': True})
        Route = self.env['construction.approval.route']
        Route.search([('document_type', '=', 'sale_order')]).unlink()
        Route._sale_approval_routes_from_categories()
        salesman = new_test_user(self.env, 'vendedor_m123', groups='sales_team.group_sale_salesman')
        product = self.env['product.product'].create({
            'name': 'Muebles de cocina (test M123-13)', 'type': 'service',
            'sale_approval_required': True})
        order = self.env['sale.order'].create({
            'partner_id': self.env['res.partner'].create({'name': 'Cliente M123-13'}).id,
            'user_id': salesman.id,
            'order_line': [(0, 0, {'product_id': product.id, 'price_unit': 100.0})]})
        url = '/odoo/action-sale.action_quotations_with_onboarding/%s' % order.id
        self.start_tour(url, 'al_sale_approval_hide_confirm', login=salesman.login)
        order.with_user(salesman).action_request_sale_approval()
        # M132-04: el aprobador resuelve desde la orden.
        self.start_tour(url, 'al_sale_approval_approve', login=approver.login)
        self.assertEqual(order.construction_approval_status, 'approved')
        self.start_tour(url, 'al_sale_approval_show_confirm', login=salesman.login)
