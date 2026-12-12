# -*- coding: utf-8 -*-
"""Paquete 1.29, entrega 3, M129-04: muebles sin lista de fabricación por
etapa en el pedido para corte. En el piso de prueba el closet del Dpto 301 se
simula sin lista por etapa (su orden fabrica todas las etapas en una lista).
Datos ficticios."""
from unittest.mock import patch

from odoo.exceptions import UserError
from odoo.tests import HttpCase, tagged

from odoo.addons.al_construction_planner_mrp.models.mrp_production import MrpProduction

from .test_package_126_stage2 import Package126Flow


class Package129Manual(Package126Flow):

    def setUp(self):
        super().setUp()
        closet = self._space('Dpto 301', 'Closet')
        codes = self.request._stage_codes('cut') + self.request._stage_codes('assembly')
        original = MrpProduction._construction_order_stages

        def stages(order):
            if closet in order.construction_space_task_ids:
                return list(codes)
            return original(order)

        patcher = patch.object(MrpProduction, '_construction_order_stages', stages)
        patcher.start()
        self.addCleanup(patcher.stop)
        self.closet = closet


@tagged('post_install', '-at_install')
class TestPackage129Delivery3(Package129Manual):

    def test_default_stops_the_order(self):
        self.assertEqual(self.company.construction_no_stage_bom, 'stop')
        self.assertTrue(self.request._no_stage_bom_orders())
        with self.assertRaisesRegex(UserError, 'Sin lista de materiales por etapa'):
            self.as_manager.action_request_cut()
        self.assertFalse(self.as_manager.get_work_data()['manual_warning'])

    def test_manual_mode_orders_the_rest(self):
        self.company.construction_no_stage_bom = 'manual'
        data = self.as_manager.get_work_data()
        warning = data['manual_warning']
        self.assertEqual(warning['count'], 1)
        self.assertEqual(warning['ids'], self.closet.ids)
        self.assertIn('1 mueble sin lista de fabricación por etapa (1 closet)', warning['text'])
        self.assertIn('Los 2 restantes se piden con su lista', warning['text'])
        node = next(n for n in data['tree'] if n['task_id'] == self.closet.id)
        self.assertTrue(node['manual'])
        self.assertIn('sin lista de fabricación', node['sub'])
        self.assertFalse(next(n for n in data['tree'] if n['space'] and n['task_id'] != self.closet.id)
                         ['manual'])
        self.as_manager.action_request_cut()
        self.assertTrue(self.request.global_cut_id)
        self.assertEqual(self.request.manual_space_ids, self.closet)
        # Pedido: el aviso se va y la marca queda.
        data = self.as_manager.get_work_data()
        self.assertFalse(data['manual_warning'])
        self.assertTrue(next(n for n in data['tree'] if n['task_id'] == self.closet.id)['manual'])
        # Anular el pedido devuelve el requerimiento al paso 2.
        self.as_manager.action_cancel_cut()
        self.assertFalse(self.request.manual_space_ids)
        self.assertTrue(self.as_manager.get_work_data()['manual_warning'])

    def test_all_without_list_orders_by_hand(self):
        """Paquete 1.30, M130-04: con «Pedirlos a mano», que ningún mueble
        traiga lista ya no detiene el pedido (antes seguía la regla del 1.27)."""
        self.company.construction_no_stage_bom = 'manual'
        with patch.object(MrpProduction, '_construction_order_stages',
                          lambda order: list(self.request._stage_codes('cut')
                                             + self.request._stage_codes('assembly'))):
            mixed = self.request._no_stage_bom_orders()
            if mixed == self.request._first_level_orders():
                self.assertTrue(self.request._manual_no_stage_bom(mixed))
                self.assertEqual(self.request._manual_spaces(),
                                 mixed.construction_space_task_ids)


@tagged('post_install', '-at_install')
class TestScreens129Delivery3(HttpCase, Package129Manual):
    """M129-04: el aviso, el filtro y la marca «A mano», clic a clic."""
    browser_size = '1280x800'

    def test_tour_manual(self):
        self.company.construction_no_stage_bom = 'manual'
        self.manager.password = self.manager.login
        self.start_tour('/odoo', 'al_construction_package129_manual', login=self.manager.login)

    def test_tour_manual_after_cut(self):
        self.company.construction_no_stage_bom = 'manual'
        self.request.with_user(self.manager).action_request_cut()
        self.manager.password = self.manager.login
        self.start_tour('/odoo', 'al_construction_package129_manual_ordered',
                        login=self.manager.login)
