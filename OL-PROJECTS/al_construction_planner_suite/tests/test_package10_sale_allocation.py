# -*- coding: utf-8 -*-
"""Paquete 10 de CREVAL, CR-79: el contrato de obra toma sus líneas de precio
de la venta y la venta se asigna a las partidas, con los datos de ejemplo del
requerimiento [E]: la cotización ZZ-05 del CR-84 y una suma alzada de
S/ 300,000 repartida 40/35/25 entre dos partidas de Arquitectura y una de
Instalaciones eléctricas."""
from odoo.exceptions import AccessError, UserError
from odoo.tests import HttpCase, tagged

from .test_package10_catalog_sale import TestPackage10CatalogSale


@tagged('post_install', '-at_install')
class TestPackage10SaleAllocation(TestPackage10CatalogSale, HttpCase):
    # Las pruebas del CR-84 corren en su clase.
    test_book_with_catalog = None
    test_task_gets_catalog_and_item = None

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        env = cls.env
        cls.iee = env['account.analytic.account'].create({
            'name': 'Instalaciones eléctricas', 'plan_id': cls.arq.plan_id.id,
            'construction_prefix': 'IEE'})
        Partida = env['construction.partida']
        cls.piso = Partida.create({'name': 'Piso porcelanato', 'uom_id': cls.m2.id,
                                   'specialty_account_id': cls.arq.id})
        cls.tablero = Partida.create({'name': 'Tablero eléctrico', 'uom_id': cls.und.id,
                                      'specialty_account_id': cls.iee.id})
        cls.product = env['product.product'].create({
            'name': 'Servicio de obra ZZ10 (test)', 'type': 'service',
            'service_tracking': 'no', 'uom_id': cls.und.id})
        cls.estimator.password = 'zz10_presupuestador'
        # Presupuestos «ve montos»: con ese grupo abre la ficha del contrato.
        cls.estimator.group_ids |= env.ref('al_construction_planner.group_planner_amounts')

    def _contract(self):
        return self.env['construction.contract'].search(
            [('sale_order_id', '=', self.order.id)])

    def _lump_sum(self, name='Suma alzada del piso 3', price=300000.0):
        return self.env['sale.order.line'].create({
            'order_id': self.order.id, 'product_id': self.product.id, 'name': name,
            'product_uom_qty': 1.0, 'price_unit': price})

    def test_contract_from_sale(self):
        """Criterio 3: una línea de precio por línea de la orden, con su ítem
        y su partida del catálogo, asignada al 100 %."""
        self._send(self._rows()[:2])
        self.order.action_confirm()
        contract = self._contract()
        self.assertEqual(len(contract), 1)
        lines = self.order.order_line.filtered(lambda l: not l.display_type)
        self.assertEqual(len(contract.sale_price_line_ids), len(lines))
        first = contract.sale_price_line_ids.filtered(lambda p: p.item == '02.01')
        self.assertEqual(first.partida_id, self.tipo3)
        # El ítem va en su columna, no repetido en la descripción.
        self.assertEqual(first.name, 'Tabique acústico')
        self.assertEqual(first.sale_line_id, self._line('02.01'))
        self.assertAlmostEqual(first.amount, 340 * 50, places=2)
        self.assertEqual(first.origin, 'Venta')
        self.assertEqual(first.allocation_ids.partida_id, self.tipo3)
        self.assertEqual(first.allocated_pct, 100.0)
        self.assertEqual(set(contract.sale_price_line_ids.mapped('allocated_pct')), {100.0})
        self.assertEqual(contract.sale_allocation_state, 'pending')
        # Las líneas por tipología (mobiliario) no cambian.
        self.assertFalse(contract.price_line_ids)
        # Actualizar desde la venta no duplica ni pierde el reparto.
        contract.action_sync_sale_prices()
        self.assertEqual(len(contract.sale_price_line_ids), len(lines))
        self.assertEqual(len(first.allocation_ids), 1)

    def test_lump_sum_allocation(self):
        """Criterios 1 y 2, con el presupuestador sin derechos de
        administrador."""
        self._send(self._rows()[:1])
        lump = self._lump_sum()
        self.order.action_confirm()
        contract = self._contract().with_user(self.estimator)
        price = contract.sale_price_line_ids.filtered(lambda p: p.sale_line_id == lump)
        self.assertFalse(price.partida_id)
        self.assertEqual(price.allocated_pct, 0.0)
        Allocation = self.env['construction.contract.sale.allocation'].with_user(
            self.estimator).with_context(default_contract_id=contract.id)
        empty = price.allocation_ids
        empty.write({'partida_id': self.tipo1.id, 'pct': 40.0})
        Allocation.create({'price_line_id': price.id, 'partida_id': self.tablero.id,
                           'pct': 20.0})
        # Criterio 2: al 60 % no procede y el mensaje nombra la línea.
        with self.assertRaises(UserError) as error:
            Allocation.action_confirm_allocation()
        self.assertIn('Suma alzada del piso 3', str(error.exception))
        self.assertIn('60', str(error.exception))
        self.assertEqual(contract.sale_allocation_state, 'pending')
        self.assertEqual(empty.line_state, 'partial')
        # Criterio 1: 40/35/25.
        price.allocation_ids.filtered(lambda a: a.partida_id == self.tablero).pct = 35.0
        Allocation.create({'price_line_id': price.id, 'partida_id': self.piso.id, 'pct': 25.0})
        by_partida = {a.partida_id: a.amount for a in price.allocation_ids}
        self.assertAlmostEqual(by_partida[self.tipo1], 120000.0, places=2)
        self.assertAlmostEqual(by_partida[self.tablero], 105000.0, places=2)
        self.assertAlmostEqual(by_partida[self.piso], 75000.0, places=2)
        arq = sum(a.amount for a in price.allocation_ids
                  if a.specialty_account_id == self.arq)
        self.assertAlmostEqual(arq, 195000.0, places=2)
        self.assertEqual(empty.line_state, 'complete')
        Allocation.action_confirm_allocation()
        self.assertEqual(contract.sale_allocation_state, 'confirmed')
        # Punto 4: la parte de cada especialidad en el precio de la obra.
        shares = self.env['construction.contract.sale.allocation']._construction_revenue_shares(
            self.project)
        total = 300000.0 + 340 * 50
        self.assertAlmostEqual(shares[self.arq], (195000.0 + 340 * 50) / total, places=6)
        self.assertAlmostEqual(shares[self.iee], 105000.0 / total, places=6)
        # Cambiar el reparto lo devuelve a «Por confirmar».
        price.allocation_ids.filtered(lambda a: a.partida_id == self.piso).pct = 20.0
        self.assertEqual(contract.sale_allocation_state, 'pending')
        self.assertFalse(self.env['construction.contract.sale.allocation']
                         ._construction_revenue_shares(self.project))
        # El presupuestador no escribe en el contrato.
        with self.assertRaises(AccessError):
            contract.name = 'Otro nombre'

    def test_suggest_by_description(self):
        """«Sugerir por descripción»: nombre, alias del cliente y unidad; no
        toca lo ya repartido."""
        self._send(self._rows()[:1])
        exact = self._lump_sum('Tabique tipo 1', 1000.0)
        alias = self._lump_sum('Tabique acústico', 2000.0)
        other = self._lump_sum('Suma alzada del piso 3', 3000.0)
        # Una línea del presupuesto con su ítem delante de la descripción.
        itemized = self._lump_sum('09.01 Tablero eléctrico', 500.0)
        itemized.construction_budget_item = '09.01'
        self.order.action_confirm()
        contract = self._contract().with_user(self.estimator)
        Allocation = self.env['construction.contract.sale.allocation'].with_user(
            self.estimator).with_context(default_contract_id=contract.id)
        Allocation.action_suggest()
        prices = {p.sale_line_id: p for p in contract.sale_price_line_ids}
        self.assertEqual(prices[exact].allocation_ids.partida_id.base_id or
                         prices[exact].allocation_ids.partida_id, self.tipo1)
        self.assertEqual(prices[alias].allocation_ids.partida_id, self.tipo3)
        self.assertTrue(prices[alias].allocation_ids.suggested)
        self.assertEqual(prices[alias].allocated_pct, 100.0)
        self.assertEqual(prices[itemized].allocation_ids.partida_id, self.tablero)
        self.assertFalse(prices[other].allocation_ids.partida_id)
        with self.assertRaises(UserError) as error:
            Allocation.action_confirm_allocation()
        self.assertIn('Suma alzada del piso 3', str(error.exception))

    def test_billable_change_adds_price_line(self):
        """Punto 1: el cambio cobrable se suma al contrato como línea de
        precio con su origen, sin perder el reparto ya hecho."""
        self._send(self._rows()[:1])
        self.order.action_confirm()
        contract = self._contract()
        before = len(contract.sale_price_line_ids)
        self.env.company.construction_change_product_id = self.product
        task = self.env['project.task'].create({'name': 'Nivel ZZ10 (test)',
                                                'project_id': self.project.id})
        change = self.env['construction.change.order'].create({
            'project_id': self.project.id, 'kind': 'additional',
            'reason': 'Pedido del cliente (test)',
            'line_ids': [(0, 0, {
                'task_id': task.id, 'resource_type': 'material', 'product_id': self.product.id,
                'qty': 2, 'price_unit': 50.0, 'sale_price_unit': 80.0})]})
        line = change._construction_add_sale_line()
        self.assertTrue(line)
        price = contract.sale_price_line_ids.filtered(lambda p: p.sale_line_id == line)
        self.assertEqual(len(contract.sale_price_line_ids), before + 1)
        self.assertEqual(price.origin, change.name)
        self.assertAlmostEqual(price.amount, change.amount_sale, places=2)
        self.assertEqual(price.allocated_pct, 0.0)
        self.assertEqual(contract.sale_allocation_state, 'pending')
        first = contract.sale_price_line_ids.filtered(lambda p: p.item == '02.01')
        self.assertEqual(first.allocated_pct, 100.0)

    def test_tour_allocation(self):
        """Pantalla: el presupuestador abre el contrato, pulsa «Asignar a
        partidas», «Sugerir por descripción» y «Confirmar asignación»."""
        self._send(self._rows()[:1])
        self._lump_sum('Tabique tipo 1', 1000.0)
        self.order.action_confirm()
        contract = self._contract()
        self.start_tour(
            '/odoo/action-al_construction_planner_sale.action_construction_contract/%s'
            % contract.id, 'al_construction_package10_sale_allocation',
            login='zz10_presupuestador')
        self.assertEqual(contract.sale_allocation_state, 'confirmed')
        self.assertEqual(set(contract.sale_price_line_ids.mapped('allocated_pct')), {100.0})
