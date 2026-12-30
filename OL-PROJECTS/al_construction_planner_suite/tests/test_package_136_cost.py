# -*- coding: utf-8 -*-
"""Paquete 1.36, M136-04: costo, cobro al cliente y descuento a la contrata de
una reposición, y aprobación de cambios en una obra sin plan. Usuarios sin
administrador: el residente pide, el encargado de planta fabrica y el jefe de
proyecto decide quién paga."""
from unittest.mock import patch

from odoo import Command
from odoo.exceptions import AccessError, UserError
from odoo.tests import new_test_user, tagged

from odoo.addons.al_construction_planner_mrp_request.models.replacement_cost import (
    ConstructionReplacementCostMixin)

from . import test_package_130_e3, test_package_136_replacement

HEAD = 'al_construction_planner.group_planner_exec_approver'


@tagged('post_install', '-at_install')
class TestPackage136Cost(test_package_136_replacement.Replacement136):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.board.standard_price = 100.0
        cls.contractor_reason = cls.env['construction.production.reason'].create({
            'name': 'Daño en obra por terceros (test)', 'charged_to': 'contractor'})
        cls.client_reason = cls.env['construction.production.reason'].create({
            'name': 'Cambio del cliente (test)', 'charged_to': 'client'})

    def _service_order(self):
        order = self.env['purchase.order'].create({
            'partner_id': self.contract_partner.id, 'company_id': self.company.id,
            'construction_is_service_order': True, 'construction_project_id': self.site.id,
            'order_line': [Command.create({
                'name': 'Instalación', 'product_id': self.env['product.product'].create({
                    'name': 'Servicio de instalación (test)', 'type': 'service'}).id,
                'product_qty': 1, 'price_unit': 5000})]})
        order.button_confirm()
        if order.state == 'to approve':
            order.button_approve(force=True)
        return order

    def _cost_replacement(self, reason):
        photo = self.env['ir.attachment'].with_user(self.asker).create({
            'name': 'foto.png', 'raw': b'foto', 'mimetype': 'image/png'})
        replacement = self._new(
            task_id=self._space('Dpto 301').id, reason_id=reason.id, mode='full',
            product_id=self.board.id, photo_ids=[Command.link(photo.id)])
        self.env['mrp.bom'].create({
            'product_tmpl_id': self.board.product_tmpl_id.id, 'type': 'normal'})
        return replacement

    def _produce(self, replacement):
        replacement.action_submit()
        material = self.env['product.product'].create({
            'name': 'Tablero del test de costo', 'is_storable': True, 'standard_price': 107.3})
        self.env['stock.quant']._update_available_quantity(
            material, self.wh_asm.lot_stock_id, 10)
        replacement.with_user(self.asm_head).action_approve(
            [{'product_id': material.id, 'qty': 2}])
        order = replacement.sudo().production_id
        for picking in order.picking_ids:
            picking.action_assign()
            picking.button_validate()
        order.qty_producing = 1
        order.move_raw_ids.picked = True
        order.with_user(self.asm_head).button_mark_done()
        self.assertEqual(order.state, 'done')
        return order

    def test_contractor_pays(self):
        """Criterios 1 y 2."""
        service = self._service_order()
        replacement = self._cost_replacement(self.contractor_reason)
        self.assertTrue(replacement.sudo().charge_contractor)
        self.assertEqual(replacement.sudo().contractor_order_id, service)
        self.assertFalse(replacement.sudo().charge_client)
        data = replacement.get_replacement_cost_data()
        self.assertFalse(data['can_edit'])
        self.assertEqual([row['id'] for row in data['documents']], [False, False])
        self._produce(replacement)
        change, deduction = (replacement.sudo().change_order_id, replacement.sudo().deduction_id)
        self.assertEqual((change.kind, change.state, change.requested_by),
                         ('rework', 'draft', 'contractor'))
        self.assertAlmostEqual(change.amount_cost, 214.6)
        self.assertEqual(change.line_ids.task_id, self._space('Dpto 301'))
        self.assertEqual(change.construction_origin_ref, replacement.sudo())
        self.assertEqual((deduction.state, deduction.purchase_order_id), ('pending', service))
        self.assertAlmostEqual(deduction.amount, 214.6)
        self.assertEqual(deduction.type_id, self.env.ref(
            'al_construction_planner_subcontract.deduction_type_damage'))
        self.assertEqual(deduction.reference, replacement.sudo())
        self.assertEqual(len(deduction.attachment_ids), 1)
        self.assertNotEqual(deduction.attachment_ids, replacement.sudo().photo_ids)
        data = replacement.get_replacement_cost_data()
        self.assertEqual([row['name'] for row in data['documents']], [change.name, deduction.name])
        # Se desmarca: el deductivo pendiente se anula y el cambio queda.
        as_head = replacement.with_user(self.project_head)
        as_head.action_set_replacement_charges({'charge_contractor': False})
        self.assertEqual((deduction.state, change.state), ('cancel', 'draft'))
        as_head.action_set_replacement_charges({'charge_contractor': True})
        self.assertNotEqual(replacement.sudo().deduction_id, deduction)
        self.assertEqual(replacement.sudo().deduction_id.state, 'pending')

    def test_client_pays(self):
        """Criterio 3."""
        replacement = self._cost_replacement(self.client_reason)
        self.assertTrue(replacement.sudo().charge_client)
        self._produce(replacement)
        change = replacement.sudo().change_order_id
        self.assertEqual((change.kind, change.billing), ('additional', 'pending'))
        line = change.line_ids
        self.assertEqual(line.price_rule, {
            'planned': 'difference'}.get(line.unit_state, line.price_rule))
        self.assertAlmostEqual(change.amount_sale, 214.6)
        boss = new_test_user(self.env, 'm136_jefatura', groups=HEAD)
        change.with_user(boss).action_approve()
        self.assertEqual((change.state, change.billing), ('approved', 'billable'))
        with self.assertRaisesRegex(UserError, 'ya se aprobó'):
            replacement.with_user(self.project_head).action_set_replacement_charges(
                {'charge_client': False})

    def test_request_of_type_replacement(self):
        """M136-02: el requerimiento de tipo «Reposición» deja los mismos
        documentos, con el nivel pedido."""
        order = self._service_order()
        self._service_order()
        space = self._space('Dpto 301')
        wizard = self.env['construction.plan.production.wizard'].with_user(
            self.project_head).with_context(
            default_plan_id=self.plan_126.id, construction_selection_task_ids=space.ids).create({
                'request_type': 'replacement', 'reason_id': self.contractor_reason.id})
        request = self.env['construction.manufacturing.request'].browse(
            wizard.action_create()['res_id'])
        self.assertTrue(request.charge_contractor)
        self.assertFalse(request.contractor_order_id, 'con dos contratas se elige')
        with self.assertRaises(AccessError):
            request.with_user(self.manager).action_set_replacement_charges(
                {'contractor_order_id': order.id})
        Request = type(request)
        with patch.object(Request, '_replacement_cost_ready', return_value=True), \
                patch.object(Request, '_replacement_done_orders',
                             lambda r: r.sudo().production_ids), \
                patch.object(Request, '_replacement_cost_amount', return_value=80.0):
            request.with_user(self.project_head).action_set_replacement_charges(
                {'contractor_order_id': order.id})
        self.assertEqual((request.deduction_id.amount, request.deduction_id.task_id),
                         (80.0, space))
        self.assertEqual((request.change_order_id.kind, request.change_order_id.line_ids.task_id),
                         ('rework', space))
        # El requerimiento normal no crea nada al terminar.
        self.assertFalse(self.request.charge_contractor)
        self.assertNotIn(self.request, [
            r for group in self.request.production_ids._construction_replacement_documents()
            for r in group])

    def test_who_decides(self):
        """Criterios 4 y 8."""
        replacement = self._cost_replacement(self.contractor_reason)
        self.assertFalse(replacement.sudo().charge_contractor, 'la obra no tiene contrata')
        data = replacement.with_user(self.project_head).get_replacement_cost_data()
        self.assertTrue(data['can_edit'])
        self.assertEqual(data['contractor']['orders'], [])
        for call in (lambda: replacement.write({'charge_client': True}),
                     lambda: replacement.action_set_replacement_charges({'charge_client': True}),
                     lambda: self._new(charge_client=True, product_id=self.board.id)):
            with self.assertRaises(AccessError):
                call()
        with self.assertRaises(UserError):
            replacement.write({'change_order_id': 1})
        as_head = replacement.with_user(self.project_head)
        self.assertTrue(as_head.action_set_replacement_charges(
            {'charge_client': True})['client']['value'])
        self.assertFalse(replacement.sudo().change_order_id, 'la orden no terminó')

    def test_company_pays_and_without_bridges(self):
        """Con «Empresa» solo nace el «Rehacer»; sin los puentes, no hay
        casillas."""
        replacement = self._cost_replacement(self.failure)
        self.assertEqual(self.failure.charged_to, 'company')
        data = ConstructionReplacementCostMixin.get_replacement_cost_data(replacement)
        self.assertNotIn('contractor', data)
        self.assertNotIn('client', data)
        self._produce(replacement)
        self.assertEqual(replacement.sudo().change_order_id.kind, 'rework')
        self.assertFalse(replacement.sudo().deduction_id)

    def test_reason_old_field(self):
        """Criterio 5: el campo anterior sigue a «Quién asume»."""
        self.assertTrue(self.client_reason.generates_additional)
        self.failure.generates_additional = True
        self.assertEqual(self.failure.charged_to, 'client')
        self.assertIn(self.client_reason, self.env['construction.production.reason'].search(
            [('generates_additional', '=', True)]))


@tagged('post_install', '-at_install')
class TestPackage136ChangeWithoutPlan(test_package_130_e3.WithoutPlan):

    def test_change_waits_for_the_first_plan(self):
        """Criterios 6 y 7."""
        boss = new_test_user(self.env, 'm136_jefatura_sp', groups=HEAD)
        product = self.env['product.product'].create({
            'name': 'Pieza rehecha (test)', 'is_storable': True})
        space = self.env['project.task'].search([
            ('project_id', '=', self.bare.id), ('construction_level', '=', 'space')], limit=1)
        change = self.env['construction.change.order'].create({
            'project_id': self.bare.id, 'kind': 'rework', 'requested_by': 'internal',
            'reason': 'Reposición', 'line_ids': [Command.create({
                'task_id': space.id, 'resource_type': 'material', 'product_id': product.id,
                'qty': 1, 'price_unit': 186.4})]})
        self.assertFalse(self.bare._construction_current_plan())
        change.with_user(boss).action_approve()
        self.assertEqual(change.state, 'approved')
        self.assertTrue(change.without_plan)
        self.assertFalse(change.plan_line_ids)
        self.assertTrue(change.message_ids.filtered(
            lambda m: 'Aprobado sin plan' in (m.body or '')))
        with self.assertRaises(UserError):
            change.with_user(boss).without_plan = False
        plan = self.env['construction.resource.plan'].create({'project_id': self.bare.id})
        plan._write_approved()
        self.assertFalse(change.without_plan)
        self.assertEqual(change.plan_id, plan)
        self.assertEqual((change.plan_line_ids.source, change.plan_line_ids.qty_planned),
                         ('change', 1))
        self.assertIn(change.plan_line_ids, plan.line_ids)


for _name in dir(test_package_136_replacement.Replacement136):
    if _name.startswith('test_') and callable(
            getattr(test_package_136_replacement.Replacement136, _name, None)) \
            and _name not in vars(TestPackage136Cost):
        setattr(TestPackage136Cost, _name, None)
