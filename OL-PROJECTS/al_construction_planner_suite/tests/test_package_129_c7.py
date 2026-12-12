# -*- coding: utf-8 -*-
"""Paquete 1.29, corrección M129-07: «Operaciones» estándar y la pestaña
«Detalle RQF» con el piso, departamento, ambiente y mueble de cada mueble que
atiende la transferencia. Piso 3 de la obra de prueba: Dpto 301 (cocina y
closet) y Dpto 302 (cocina). Datos ficticios."""
from unittest.mock import patch

from odoo.tests import Form, HttpCase, tagged

from .test_package_126_stage2 import Package126Flow


@tagged('post_install', '-at_install')
class TestPackage129Correction7(Package126Flow):

    def _ambient(self, row):
        return row[3]

    def test_cut_delivery_lists_every_piece_of_the_floor(self):
        """Almacenero de corte (sin administrador): una fila por mueble, por
        departamento, y el pie con la cantidad."""
        self.as_manager.action_request_cut()
        delivery = self._delivery().with_user(self.keeper)
        rows = delivery._construction_detail_rows()
        self.assertEqual(len(rows), 3)
        floor = self._space('Dpto 301').construction_floor_task_id.name
        self.assertEqual({row[1] for row in rows}, {floor})
        self.assertEqual([row[2] for row in rows], ['Dpto 301', 'Dpto 301', 'Dpto 302'])
        self.assertEqual({row[0] for row in rows}, {self.request.name})
        html = str(delivery.construction_detail_html)
        for head in ('Piso', 'Departamento', 'Ambiente', 'Mueble'):
            self.assertIn('<th>%s</th>' % head, html)
        self.assertNotIn('Requerimiento', html)
        self.assertIn('3 muebles', html)
        self.assertNotIn('<a ', html)
        self.assertNotIn('<button', html)
        self.assertIn('width:14%', html)

    def test_assembly_delivery_by_apartment(self):
        """Almacenero de armado: solo las dos cocinas que se arman."""
        self._request_assembly()
        picking = self.request._stage_pickings('assembly').with_user(self.keeper_asm)
        rows = picking._construction_detail_rows()
        self.assertEqual([row[2] for row in rows], ['Dpto 301', 'Dpto 302'])
        self.assertEqual(len({row[4] for row in rows}), 1)
        self.assertIn('2 muebles', str(picking.construction_detail_html))
        Form(picking)

    def test_one_space_with_two_pieces_gives_two_rows(self):
        closet = self._space('Dpto 301', 'Closet')
        kitchen = self._space('Dpto 301')
        # Mismo ambiente, dos muebles (como CL01A y CL01B en un dormitorio).
        closet.name = '%s · %s' % (self.env['stock.picking']._construction_space_name(kitchen),
                                   closet.construction_typology_id.name)
        self.as_manager.action_request_cut()
        rows = self._delivery().with_user(self.keeper)._construction_detail_rows()
        same = [row for row in rows if row[2] == 'Dpto 301']
        self.assertEqual(len(same), 2)
        self.assertEqual(len({self._ambient(row) for row in same}), 1)
        self.assertEqual(len({row[4] for row in same}), 2)

    def test_several_requests_add_the_request_column(self):
        self.as_manager.action_request_cut()
        delivery = self._delivery().with_user(self.keeper)
        rows = [('RQF/2', 'Piso 3', 'Dpto 302', 'Cocina', 'COCINA'),
                ('RQF/1', 'Piso 3', 'Dpto 301', 'Cocina', 'COCINA')]
        with patch.object(type(delivery), '_construction_detail_rows', lambda rec: rows):
            delivery.invalidate_recordset(['construction_detail_html'])
            html = str(delivery.construction_detail_html)
        self.assertIn('<th>Requerimiento</th><th>Piso</th>', html)
        self.assertIn('<td>RQF/2</td>', html)
        self.assertIn('2 muebles', html)

    def test_one_row_says_one_piece(self):
        self.as_manager.action_request_cut()
        delivery = self._delivery().with_user(self.keeper)
        rows = [('RQF/1', 'Piso 3', 'Dpto 301', 'Cocina', 'COCINA')]
        with patch.object(type(delivery), '_construction_detail_rows', lambda rec: rows):
            delivery.invalidate_recordset(['construction_detail_html'])
            self.assertIn('1 mueble<', str(delivery.construction_detail_html))

    def test_transfer_without_request_has_no_tab(self):
        picking = self.env['stock.picking'].create({
            'picking_type_id': self.wh_cut.in_type_id.id, 'origin': 'P00001',
            'location_id': self.env.ref('stock.stock_location_suppliers').id,
            'location_dest_id': self.wh_cut.lot_stock_id.id,
            'move_ids': [(0, 0, {'product_id': self.board.id, 'product_uom_qty': 2,
                                 'location_id': self.env.ref('stock.stock_location_suppliers').id,
                                 'location_dest_id': self.wh_cut.lot_stock_id.id})]})
        picking = picking.with_user(self.keeper)
        self.assertFalse(picking.construction_serves_text)
        self.assertFalse(picking.construction_detail_html)
        self.assertFalse(picking._construction_detail_rows())


@tagged('post_install', '-at_install')
class TestScreens129Correction7(HttpCase, Package126Flow):
    """M129-07: de «Operaciones» a «Detalle RQF» y de vuelta, clic a clic."""
    browser_size = '1280x720'

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.keeper_asm.password = cls.keeper_asm.login

    def test_tour_detail_tab(self):
        self._request_assembly()
        picking = self.request._stage_pickings('assembly')
        self.start_tour('/odoo/action-stock.action_picking_tree_all/%s' % picking.id,
                        'al_construction_package129_detail_rqf', login=self.keeper_asm.login)
