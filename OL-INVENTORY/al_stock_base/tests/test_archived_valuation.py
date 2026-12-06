# -*- coding: utf-8 -*-
"""Valorización periódica con productos archivados que aún tienen
existencias."""
from odoo.tests import TransactionCase, tagged


@tagged('post_install', '-at_install')
class TestArchivedValuation(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.company = cls.env.company
        cls.stock = cls.env['stock.warehouse'].search(
            [('company_id', '=', cls.company.id)], limit=1).lot_stock_id
        cls.product = cls.env['product.product'].create({
            'name': 'Resina archivada (test)', 'is_storable': True, 'standard_price': 4.0})
        cls.env['stock.quant'].with_context(inventory_mode=True).create({
            'product_id': cls.product.id, 'location_id': cls.stock.id,
            'inventory_quantity': 25.0,
        }).action_apply_inventory()

    def test_archived_product_with_stock_is_valued(self):
        """El inventario de un producto archivado sigue en la cuenta de
        existencias: el cierre no lo da por consumido."""
        value = self.product.total_value
        self.assertTrue(value)
        self.product.action_archive()
        accounts = self.company._get_accounts_by_product()
        self.assertIn(self.product, accounts)
        account = accounts[self.product]['valuation']
        active_only = self.env['product.product'].search(
            [('is_storable', '=', True), ('id', '!=', self.product.id)])
        without = self.company.stock_value(
            {p: a for p, a in accounts.items() if p in active_only})
        self.assertAlmostEqual(
            self.company.stock_value(accounts)[account] - without[account], value)
