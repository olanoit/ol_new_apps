# -*- coding: utf-8 -*-
"""Paquete 1.29, entrega 2: el requerimiento de fabricación en «Documento
origen» de sus transferencias (M129-01) y la franja «Atiende» con las columnas
por mueble (M129-02). Piso 3 de la obra de prueba: Dpto 301 (cocina y closet)
y Dpto 302 (cocina). Datos ficticios."""
from unittest.mock import patch

from odoo.tests import Form, HttpCase, tagged

from .test_package_126_stage2 import Package126Flow


@tagged('post_install', '-at_install')
class TestPackage129Delivery2(Package126Flow):

    def _request_pickings(self):
        return self.env['stock.picking'].search([
            ('construction_mrp_request_id', '=', self.request.id)])

    # ------------------------------------------------------------------
    # M129-01
    # ------------------------------------------------------------------
    def test_every_transfer_has_the_request_as_origin(self):
        self._request_assembly()
        self._cut()
        self._dispatch(site=False)
        pickings = self._request_pickings()
        self.assertGreaterEqual(len(pickings), 3)
        self.assertEqual(set(pickings.mapped('origin')), {self.request.name})
        # Las órdenes no cambian: siguen con su propio origen y la
        # transferencia las encuentra por el botón «Fabricación».
        orders = self.request.production_ids if 'production_ids' in self.request._fields \
            else self.env['mrp.production'].search(
                [('construction_mrp_request_id', '=', self.request.id)])
        self.assertTrue(orders)
        self.assertNotIn(self.request.name, set(orders.mapped('origin')) - {False})
        assembly = self.request._stage_pickings('assembly')
        self.assertTrue(assembly.production_ids)

    def test_existing_transfers_are_fixed_with_a_note(self):
        self.as_manager.action_request_cut()
        delivery = self._delivery()
        delivery.origin = 'MO/0001,MO/0002'
        changed = self._request_pickings()._construction_set_request_origin(note=True)
        self.assertIn(delivery, changed)
        self.assertEqual(delivery.origin, self.request.name)
        self.assertIn('MO/0001,MO/0002 → %s' % self.request.name,
                      delivery.message_ids[:1].body)
        # Ya corregida: no se vuelve a anotar.
        self.assertFalse(delivery._construction_set_request_origin(note=True))

    def test_other_transfers_keep_their_origin(self):
        picking = self.env['stock.picking'].create({
            'picking_type_id': self.wh_cut.int_type_id.id, 'origin': 'P00001',
            'location_id': self.wh_cut.lot_stock_id.id,
            'location_dest_id': self.wh_cut.lot_stock_id.id})
        self.assertFalse(picking._construction_set_request_origin(note=True))
        self.assertEqual(picking.origin, 'P00001')
        self.assertFalse(picking.construction_serves_text)
        self.assertEqual(picking.construction_serves_short, '—')

    # ------------------------------------------------------------------
    # M129-02
    # ------------------------------------------------------------------
    def test_serves_strip_of_the_assembly_delivery(self):
        self._request_assembly()
        picking = self.request._stage_pickings('assembly').with_user(self.keeper_asm)
        text = picking.construction_serves_text
        self.assertIn('Piso 3', text)
        self.assertIn('Dptos 301 y 302', text)
        self.assertIn('muebles (', text)
        self.assertIn('cocinas', text)
        self.assertIn('2 muebles (2 cocinas)', text)
        self.assertIn('1 orden de armado', text)
        short = picking.construction_serves_short
        self.assertIn('Piso 3 · Dptos 301 y 302', short)
        self.assertNotIn('muebles (', short)
        self.assertEqual(picking._construction_serves_report_text(), text)

    def test_operation_lines_say_which_furniture(self):
        self._request_assembly()
        picking = self.request._stage_pickings('assembly').with_user(self.keeper_asm)
        moves = picking.move_ids
        self.assertTrue(all(moves.mapped('construction_serve_group')))
        # Cada accesorio va a las dos cocinas: «Varios (2)» con la lista.
        line = moves[:1]
        self.assertEqual(line.construction_serve_furniture, 'Varios (2)')
        self.assertIn('Dpto 301 · Cocina', line.construction_serve_tooltip)
        self.assertIn('Dpto 302 · Cocina', line.construction_serve_tooltip)
        self.assertEqual(line.construction_serve_group, 'Piso 3 · Varios departamentos · 2 muebles')
        # Un mueble solo: su departamento, ambiente y mueble.
        unit_space = self._space('Dpto 302')
        data = {line.id: (unit_space, self.env['mrp.production'])}
        with patch.object(type(self.env['stock.move']), '_construction_serve_data',
                          lambda recs: data):
            line.invalidate_recordset()
            self.assertEqual(line.construction_serve_apartment, 'Dpto 302')
            self.assertEqual(line.construction_serve_space, 'Cocina')
            self.assertEqual(line.construction_serve_group, 'Piso 3 · Dpto 302 · 1 mueble')

    def test_cut_delivery_serves_the_whole_floor(self):
        self.as_manager.action_request_cut()
        delivery = self._delivery().with_user(self.keeper)
        self.assertIn('3 muebles', delivery.construction_serves_text)
        line = delivery.move_ids[:1]
        self.assertEqual(line.construction_serve_furniture, 'Varios (3)')
        self.assertEqual(len(line.construction_serve_tooltip.splitlines()), 3)
        data = delivery.get_prepare_data()
        self.assertIn(self.request.name, data['context'])
        self.assertIn('3 muebles', data['serves'])
        self.assertEqual(sum(len(group['spaces']) for group in data['furniture']), 3)

    def test_form_and_list_open_for_the_keeper(self):
        self._request_assembly()
        picking = self.request._stage_pickings('assembly')
        Form(picking.with_user(self.keeper_asm))
        self.env['stock.picking'].with_user(self.keeper_asm).web_search_read(
            [('id', '=', picking.id)], {'construction_serves_short': {}})
        html = self.env['ir.actions.report']._render_qweb_html(
            'stock.report_deliveryslip', picking.ids)[0].decode()
        self.assertIn('Atiende:', html)


@tagged('post_install', '-at_install')
class TestScreens129Delivery2(HttpCase, Package126Flow):
    """M129-02: la franja, la columna y las líneas agrupadas, clic a clic."""
    browser_size = '1280x720'

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.keeper_asm.password = cls.keeper_asm.login

    def test_tour_serves(self):
        self._request_assembly()
        picking = self.request._stage_pickings('assembly')
        self.start_tour('/odoo/action-stock.action_picking_tree_all/%s' % picking.id,
                        'al_construction_package129_serves', login=self.keeper_asm.login)
