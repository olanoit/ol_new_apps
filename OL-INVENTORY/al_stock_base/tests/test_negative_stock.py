# -*- coding: utf-8 -*-
"""Hoja de control de fabricasacos, 2.7: impedir salidas sin stock."""
from odoo.exceptions import ValidationError
from odoo.tests import TransactionCase, tagged


@tagged('post_install', '-at_install')
class TestNegativeStock(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.company = cls.env.company
        cls.warehouse = cls.env['stock.warehouse'].search(
            [('company_id', '=', cls.company.id)], limit=1)
        cls.stock = cls.warehouse.lot_stock_id
        cls.category = cls.env['product.category'].create({'name': 'Tintas (test)'})
        cls.product = cls.env['product.product'].create({
            'name': 'Tinta flexográfica (test)', 'is_storable': True,
            'categ_id': cls.category.id})
        cls.env['stock.quant']._update_available_quantity(cls.product, cls.stock, 300.0)
        cls.customers = cls.env.ref('stock.stock_location_customers')

    def _deliver(self, qty):
        picking = self.env['stock.picking'].create({
            'picking_type_id': self.warehouse.out_type_id.id,
            'location_id': self.stock.id, 'location_dest_id': self.customers.id,
            'move_ids': [(0, 0, {'product_id': self.product.id, 'product_uom_qty': qty,
                                 'location_id': self.stock.id,
                                 'location_dest_id': self.customers.id})]})
        picking.action_confirm()
        picking.move_ids.quantity = qty
        picking.move_ids.picked = True
        picking._action_done()
        return picking

    def test_off_by_default_allows_negative(self):
        self.assertFalse(self.company.al_stock_block_negative)
        self._deliver(320.0)
        self.assertEqual(self.product.qty_available, -20.0)

    def test_blocks_delivery_without_stock(self):
        self.company.al_stock_block_negative = True
        with self.assertRaises(ValidationError):
            self._deliver(320.0)
        self._deliver(300.0)
        self.assertEqual(self.product.qty_available, 0.0)

    def test_category_exception(self):
        self.company.al_stock_block_negative = True
        self.category.al_stock_allow_negative = True
        self._deliver(320.0)
        self.assertEqual(self.product.qty_available, -20.0)

    def test_setting_in_the_form(self):
        arch = self.env['res.config.settings'].get_view(view_type='form')['arch']
        self.assertIn('al_stock_block_negative', arch)

    def test_receipt_into_negative_stock_passes(self):
        self._deliver(320.0)
        self.company.al_stock_block_negative = True
        self.env['stock.quant']._update_available_quantity(self.product, self.stock, 10.0)
        self.assertEqual(self.product.qty_available, -10.0)
