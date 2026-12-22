# -*- coding: utf-8 -*-
"""Paquete 23 de CREVAL, CR-183, punto 14: baja y ajuste de inventario por
ruta, con usuarios sin derechos de administrador."""
from odoo import Command
from odoo.exceptions import AccessError, UserError
from odoo.tests import Form, TransactionCase, new_test_user, tagged


@tagged('post_install', '-at_install')
class TestStockRoute(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.company = cls.env.company
        cls.company.construction_approval_engine = 'approvals'
        cls.Route = cls.env['construction.approval.route']
        cls.Route.search([('document_type', 'in', ('stock_scrap', 'stock_adjustment'))]).active = False
        cls.keeper = new_test_user(cls.env, 'ruta_almacen', name='Almacén',
                                   groups='stock.group_stock_user')
        cls.chief = new_test_user(cls.env, 'ruta_jefe_almacen', name='Jefe de almacén',
                                  groups='stock.group_stock_manager,'
                                         'product.group_product_manager')
        # Aprueba sin permisos de Inventario.
        cls.finance = new_test_user(cls.env, 'ruta_adm_fin', name='Administración y finanzas',
                                    groups='base.group_user')
        cls.outsider = new_test_user(cls.env, 'ruta_ajeno', name='Ajeno', groups='base.group_user')
        cls.warehouse = cls.env['stock.warehouse'].search(
            [('company_id', '=', cls.company.id)], limit=1)
        cls.location = cls.warehouse.lot_stock_id
        cls.products = cls.env['product.product'].create([
            {'name': name, 'type': 'consu', 'is_storable': True, 'standard_price': cost}
            for name, cost in (('Cemento (ruta)', 10.0), ('Fierro (ruta)', 20.0),
                               ('Pintura (ruta)', 5.0))])
        for product in cls.products:
            cls.env['stock.quant']._update_available_quantity(product, cls.location, 10.0)
        cls.product = cls.products[0]

    def _route(self, document, user=None, threshold=0.0, company=None):
        return self.Route.create({
            'name': 'Inventario: finanzas', 'document_type': document, 'basis': 'amount',
            'threshold': threshold, 'company_id': (company or self.company).id,
            'approver_ids': [Command.create({'user_id': (user or self.finance).id})]})

    def _stock(self, product=None):
        return self.env['stock.quant']._get_available_quantity(
            product or self.product, self.location)

    def _refuse(self, request, reason='No procede'):
        self.env['construction.approval.refuse.wizard'].with_user(self.finance).create({
            'approval_ids': [Command.set(request.ids)], 'reason': reason}).action_refuse()

    def _scrap(self, qty=2.0, user=None):
        return self.env['stock.scrap'].with_user(user or self.keeper).create({
            'product_id': self.product.id, 'scrap_qty': qty, 'location_id': self.location.id})

    def _quants(self, user=None, **counted):
        quants = self.env['stock.quant'].with_user(user or self.keeper).with_context(
            inventory_mode=True).search([
                ('product_id', 'in', self.products.ids), ('location_id', '=', self.location.id)],
                order='product_id')
        for index, value in enumerate(counted.get('values', (8.0, 11.0, 10.0))):
            quants[index].inventory_quantity = value
        return quants

    def _approval(self):
        return self.env['stock.inventory.approval'].search([], order='id desc', limit=1)

    # Baja ---------------------------------------------------------------
    def test_scrap_waits_and_applies(self):
        """Criterio 19: no mueve existencias hasta aprobarse."""
        self._route('stock_scrap')
        scrap = self._scrap()
        scrap.action_validate()
        self.assertEqual(scrap.state, 'to_approve')
        self.assertFalse(scrap.move_ids)
        self.assertEqual(self._stock(), 10.0)
        request = scrap.sudo().construction_approval_id
        self.assertEqual(request.construction_amount, 20.0)
        self.assertIn('Cemento (ruta)', request.construction_origin_name)
        for user in (self.keeper, self.chief):
            with self.assertRaises(UserError):
                scrap.with_user(user).with_context(construction_approval_granted=True).do_scrap()
            with self.assertRaises(UserError):
                scrap.with_user(user).write({'state': 'done'})
            with self.assertRaises(UserError):
                scrap.with_user(user).write({'scrap_qty': 9.0})
        request.with_user(self.finance).action_approve()
        self.assertEqual(scrap.state, 'done')
        self.assertEqual(scrap.move_ids.state, 'done')
        self.assertEqual(self._stock(), 8.0)
        self.assertEqual(request.construction_origin_name, scrap.name)

    def test_scrap_refused(self):
        """Criterio 19: rechazada vuelve a borrador con el motivo."""
        self._route('stock_scrap')
        scrap = self._scrap()
        scrap.action_validate()
        self._refuse(scrap.sudo().construction_approval_id, 'Se puede reparar')
        self.assertEqual(scrap.state, 'draft')
        self.assertEqual(self._stock(), 10.0)
        self.assertIn('Se puede reparar', ' '.join(scrap.sudo().message_ids.mapped('body')))
        scrap.scrap_qty = 1.0
        scrap.action_validate()
        self.assertEqual(scrap.state, 'to_approve')
        scrap.action_withdraw_approval()
        self.assertEqual(scrap.state, 'draft')
        self.assertFalse(scrap.sudo().construction_approval_id)

    def test_scrap_insufficient_quantity(self):
        """El aviso de cantidad insuficiente también pasa por la ruta."""
        self._route('stock_scrap')
        scrap = self._scrap(15.0)
        action = scrap.action_validate()
        self.assertEqual(action['res_model'], 'stock.warn.insufficient.qty.scrap')
        self.env['stock.warn.insufficient.qty.scrap'].with_user(self.keeper).with_context(
            action['context']).create({}).action_done()
        self.assertEqual(scrap.state, 'to_approve')
        scrap.sudo().construction_approval_id.with_user(self.finance).action_approve()
        self.assertEqual(scrap.state, 'done')

    def test_scrap_stock_gone(self):
        self._route('stock_scrap')
        scrap = self._scrap(5.0)
        scrap.action_validate()
        self.env['stock.quant']._update_available_quantity(self.product, self.location, -7.0)
        self.product.invalidate_recordset()
        with self.assertRaisesRegex(UserError, 'Ya no hay existencias'):
            scrap.sudo().construction_approval_id.with_user(self.finance).action_approve()

    def test_scrap_without_route(self):
        """Sin ruta, con el otro motor, bajo el monto o con la ruta de otra
        compañía: como siempre."""
        scrap = self._scrap(1.0)
        scrap.action_validate()
        self.assertEqual(scrap.state, 'done')
        other = self.env['res.company'].create({'name': 'Otra compañía (ruta)'})
        self.finance.company_ids += other
        self._route('stock_scrap', company=other)
        scrap = self._scrap(1.0)
        scrap.action_validate()
        self.assertEqual(scrap.state, 'done')
        route = self._route('stock_scrap', threshold=1000.0)
        scrap = self._scrap(1.0)
        scrap.action_validate()
        self.assertEqual(scrap.state, 'done')
        route.threshold = 0.0
        self.company.construction_approval_engine = 'tier'
        scrap = self._scrap(1.0)
        scrap.action_validate()
        self.assertEqual(scrap.state, 'done')

    # Ajuste -------------------------------------------------------------
    def test_adjustment_one_request(self):
        """Criterio 20: tres líneas, una solicitud; aprobada, se aplican."""
        self._route('stock_adjustment')
        quants = self._quants()
        before = self.env['stock.inventory.approval'].search_count([])
        self.env['stock.inventory.adjustment.name'].with_user(self.keeper).with_context(
            inventory_mode=True).create({
                'quant_ids': [Command.set(quants.ids)],
                'inventory_adjustment_name': 'Conteo de diciembre'}).action_apply()
        approval = self._approval()
        self.assertEqual(self.env['stock.inventory.approval'].search_count([]), before + 1)
        self.assertEqual(approval.line_count, 3)
        self.assertEqual(approval.line_ids.sorted('product_id').mapped('quantity_diff'),
                         [-2.0, 1.0, 0.0])
        self.assertEqual((approval.amount_diff, approval.amount_total), (0.0, 40.0))
        self.assertEqual(approval.user_id, self.keeper)
        self.assertEqual([self._stock(p) for p in self.products], [10.0, 10.0, 10.0])
        self.assertFalse(any(quants.mapped('inventory_quantity_set')))
        self.assertEqual(quants.inventory_approval_id, approval)
        # Mientras espera no se vuelve a contar.
        with self.assertRaisesRegex(UserError, 'espera la aprobación'):
            quants[0].inventory_quantity = 1.0
        request = approval.construction_approval_id
        self.assertEqual(len(request.product_line_ids), 3)
        # Quien aprueba lo abre sin ser de Inventario; otro no.
        self.assertEqual(approval.with_user(self.finance).line_ids.mapped('state'),
                         ['to_approve'] * 3)
        with self.assertRaises(AccessError):
            approval.with_user(self.outsider).read(['name'])
        request.with_user(self.finance).action_approve()
        self.assertEqual(approval.state, 'done')
        self.assertEqual([self._stock(p) for p in self.products], [8.0, 11.0, 10.0])
        moves = self.env['stock.move'].search([
            ('product_id', 'in', self.products.ids), ('is_inventory', '=', True)])
        self.assertEqual(set(moves.mapped('inventory_name')), {'Conteo de diciembre'})

    def test_adjustment_changed_stock_goes_back(self):
        """Las existencias cambiaron: no se aplica nada y se vuelve a contar."""
        self._route('stock_adjustment')
        quants = self._quants()
        quants.action_apply_inventory()
        approval = self._approval()
        request = approval.construction_approval_id
        self.env['stock.quant']._update_available_quantity(self.product, self.location, -3.0)
        action = request.with_user(self.finance).action_approve()
        self.assertEqual(action['tag'], 'display_notification')
        self.assertEqual(approval.state, 'returned')
        self.assertEqual(request.request_status, 'cancel')
        self.assertIn('Cemento (ruta)', approval.return_reason)
        self.assertEqual([self._stock(p) for p in self.products], [7.0, 10.0, 10.0])
        self.assertEqual(quants.mapped('inventory_quantity_set'), [False, True, True])
        self.assertEqual(quants[1].inventory_quantity, 11.0)
        self.assertEqual(quants[0].user_id, self.keeper)
        self.assertIn(self.keeper.partner_id, approval.message_ids.partner_ids)
        # Contada otra vez, se envía de nuevo.
        quants[0].inventory_quantity = 7.0
        quants.action_apply_inventory()
        self._approval().construction_approval_id.with_user(self.finance).action_approve()
        self.assertEqual([self._stock(p) for p in self.products], [7.0, 11.0, 10.0])

    def test_adjustment_refused_and_withdrawn(self):
        self._route('stock_adjustment')
        quants = self._quants()
        quants.action_apply_inventory()
        approval = self._approval()
        self._refuse(approval.construction_approval_id, 'Cuente otra vez')
        self.assertEqual((approval.state, approval.return_reason), ('returned', 'Cuente otra vez'))
        self.assertEqual(quants.mapped('inventory_quantity'), [8.0, 11.0, 10.0])
        self.assertTrue(all(quants.mapped('inventory_quantity_set')))
        quants.action_apply_inventory()
        second = self._approval()
        self.assertNotEqual(second, approval)
        with self.assertRaises(AccessError):
            second.with_user(self.keeper).write({'state': 'done'})
        second.with_user(self.keeper).action_withdraw_approval()
        self.assertEqual(second.state, 'returned')
        self.assertEqual(self._stock(), 10.0)

    def test_paths_without_the_button(self):
        """«Actualizar cantidad», la cantidad a mano del producto y borrar."""
        self._route('stock_adjustment')
        quant = self._quants(user=self.chief, values=())[0]
        quant.inventory_quantity_auto_apply = 6.0
        approval = self._approval()
        self.assertEqual(approval.line_ids.quantity_counted, 6.0)
        self.assertEqual(self._stock(), 10.0)
        approval.construction_approval_id.with_user(self.finance).action_approve()
        self.assertEqual(self._stock(), 6.0)
        product = self.products[1].with_user(self.chief)
        product.qty_available = 4.0
        self.assertEqual(self._stock(product), 10.0)
        self.assertEqual(self._approval().line_ids.product_id, product)
        # Ningún grupo de Odoo borra existencias; se prueba con uno que sí.
        self.env['ir.model.access'].create({
            'name': 'Borrar existencias (ruta)', 'perm_unlink': True,
            'model_id': self.env.ref('stock.model_stock_quant').id,
            'group_id': self.env.ref('stock.group_stock_manager').id})
        with self.assertRaisesRegex(UserError, 'no se borran'):
            self._quants(user=self.chief, values=())[2].unlink()

    def test_same_count_is_not_sent(self):
        self._route('stock_adjustment')
        before = self.env['stock.inventory.approval'].search_count([])
        self._quants(values=(10.0, 10.0, 10.0)).action_apply_inventory()
        self.assertEqual(self.env['stock.inventory.approval'].search_count([]), before)

    def test_new_quant_vacuumed(self):
        """Lo contado de un producto sin existencias se aplica aunque Odoo
        haya borrado su línea vacía."""
        self._route('stock_adjustment')
        product = self.env['product.product'].create({
            'name': 'Nuevo (ruta)', 'type': 'consu', 'is_storable': True, 'standard_price': 3.0})
        quant = self.env['stock.quant'].with_user(self.keeper).with_context(
            inventory_mode=True).create({
                'product_id': product.id, 'location_id': self.location.id,
                'inventory_quantity': 5.0})
        quant.with_env(self.env(user=self.keeper)).with_context(
            inventory_mode=True).action_apply_inventory()
        self.env.flush_all()
        self.env['stock.quant']._unlink_zero_quants()
        self._approval().construction_approval_id.with_user(self.finance).action_approve()
        self.assertEqual(self._stock(product), 5.0)

    def test_adjustment_without_route(self):
        quants = self._quants()
        quants.action_apply_inventory()
        self.assertEqual([self._stock(p) for p in self.products], [8.0, 11.0, 10.0])
        self.assertFalse(quants.inventory_approval_id)

    def test_other_movements_are_not_requests(self):
        """Criterio 22: una recepción y un despacho no crean solicitudes."""
        self._route('stock_adjustment')
        self._route('stock_scrap')
        Request = self.env['approval.request']
        before = Request.search_count([])
        supplier = self.env.ref('stock.stock_location_suppliers')
        customer = self.env.ref('stock.stock_location_customers')
        for picking_type, source, dest in (
                (self.warehouse.in_type_id, supplier, self.location),
                (self.warehouse.out_type_id, self.location, customer)):
            picking = self.env['stock.picking'].with_user(self.keeper).create({
                'picking_type_id': picking_type.id, 'location_id': source.id,
                'location_dest_id': dest.id, 'move_ids': [Command.create({
                    'product_id': self.product.id, 'product_uom_qty': 3.0,
                    'product_uom': self.product.uom_id.id,
                    'location_id': source.id, 'location_dest_id': dest.id})]})
            picking.action_confirm()
            picking.move_ids.quantity = 3.0
            picking.move_ids.picked = True
            picking.button_validate()
            self.assertEqual(picking.state, 'done')
        self.assertEqual(Request.search_count([]), before)
        self.assertEqual(self._stock(), 10.0)

    def test_scrap_form_opens(self):
        with Form(self.env['stock.scrap'].with_user(self.keeper)) as form:
            form.product_id = self.product
            form.scrap_qty = 1.0
        self.assertEqual(form.record.state, 'draft')
