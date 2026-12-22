# -*- coding: utf-8 -*-
"""Paquete 1.28, entrega 2: desvío de tableros contra el plan en planchas
enteras (M128-02) y stock a la vista al pedir y al preparar (M128-07).

Obra de test_stage_chain_v110 con el análisis de 1.27: el tablero es
indivisible y la compañía pide planchas enteras; 50 planchas en el almacén
del corte. Sin administrador."""
from odoo.exceptions import UserError
from odoo.tests import tagged

from odoo.addons.al_construction_planner.models.common import PLAN_FORCE

from .test_package_127_e2 import TestPackage127Analysis

ACTIVITY = 'al_construction_planner_mrp_furniture.mail_activity_%s'


@tagged('post_install', '-at_install')
class TestPackage128Delivery2(TestPackage127Analysis):

    def setUp(self):
        super().setUp()
        self.plan_126.sudo().exceed_tolerance = 0.0

    def _fraction_plan(self, factor=0.9):
        """El plan del tablero en fracciones: 7 planchas × 0.9 = 6.3."""
        lines = self.request._plan_material('cut').filtered(
            lambda l: l.product_id == self.board)
        for line in lines:
            line.with_context(construction_plan_force=PLAN_FORCE).sudo().qty_planned = \
                line.qty_planned * factor
        self.assertAlmostEqual(sum(l._qty_to_product_uom(l.qty_planned) for l in lines), 6.3)

    def _board_row(self, versus):
        return next(r for r in versus['rows'] if r['product_id'] == self.board.id)

    # ------------------------------------------------------------------
    # M128-02
    # ------------------------------------------------------------------
    def test_rounding_to_whole_sheets_is_not_a_deviation(self):
        self._fraction_plan()
        self._line(self.board).sudo().qty = 7
        self.assertEqual(self.request._compare_plan(self.board, 6.3), 7)
        self.assertFalse(self.request._excess_rows('cut'))
        row = self._board_row(self.as_manager.get_versus())
        self.assertAlmostEqual(row['plan'], 6.3)
        self.assertEqual(row['plan_whole'], 7)
        self.assertEqual(row['diff_whole'], 0)
        self.assertFalse(row['over'])
        data = self.as_manager.get_work_data()
        line = next(l for l in data['stages']['cut']['lines'] if l['product_id'] == self.board.id)
        self.assertEqual(line['plan_whole'], 7)
        self.assertIn('Todo dentro de la tolerancia', data['analysis']['notice'])

    def test_without_real_the_exact_plan_is_not_a_deviation(self):
        """Visto en dev1: sin real cargado, lo pedido es el plan exacto (6.3)
        y salía −0.7 planchas (−10 %) contra las 7 enteras."""
        self._fraction_plan()
        self._line(self.board).sudo().qty = 6.3
        row = self._board_row(self.as_manager.get_versus())
        self.assertEqual(row['plan_whole'], 7)
        self.assertEqual(row['diff_whole'], 0)
        self.assertAlmostEqual(row['pct'], 0.0)
        self.assertFalse(row['under'])
        self.assertAlmostEqual(row['real'], 6.3)
        # La pestaña Material dice «igual»: lo pedido sale en 7 planchas.
        data = self.as_manager.get_work_data()
        line = next(l for l in data['stages']['cut']['lines'] if l['product_id'] == self.board.id)
        self.assertEqual((line['qty_whole'], line['plan_whole']), (7, 7))

    def test_one_more_sheet_is_a_deviation(self):
        self._fraction_plan()
        self._line(self.board).sudo().qty = 8
        rows = self.request._excess_rows('cut')
        self.assertEqual([(p, q, plan) for p, q, plan in rows], [(self.board, 8, 7)])
        row = self._board_row(self.as_manager.get_versus())
        self.assertEqual(row['diff_whole'], 1)
        self.assertTrue(row['over'])
        # El total en soles sigue contra el plan exacto.
        versus = self.as_manager.get_versus()
        self.assertAlmostEqual(versus['plan_amount'], 6.3 * 10.0)
        self.assertEqual(self.as_manager.get_analysis_dialog_data()['excess'], 1)

    def test_switched_off_goes_back_to_the_exact_plan(self):
        self._fraction_plan()
        self.company.construction_whole_sheet_production = False
        self._line(self.board).sudo().qty = 7
        self.assertEqual(self.request._compare_plan(self.board, 6.3), 6.3)
        self.assertEqual(len(self.request._excess_rows('cut')), 1)
        row = self._board_row(self.as_manager.get_versus())
        self.assertFalse(row['plan_whole'])
        self.assertTrue(row['over'])

    # ------------------------------------------------------------------
    # M128-07
    # ------------------------------------------------------------------
    def test_cut_dialog_shows_the_stock(self):
        self.as_manager.action_analysis_approve()
        stock = self.as_manager.get_cut_dialog_data()['stock']
        self.assertEqual((stock['complete'], stock['total']), (1, 1))
        self.assertFalse(stock['short'])
        self._line(self.board).sudo().qty = 60
        stock = self.as_manager.get_cut_dialog_data()['stock']
        self.assertEqual(stock['complete'], 0)
        self.assertEqual(len(stock['short']), 1)
        short = stock['short'][0]
        self.assertEqual((short['demand'], short['available'], short['missing']), (60, 50, 10))

    def test_prepare_blocks_what_is_not_there(self):
        # Paquete 1.33, M133-04: sin traslado ni compra, lo que falta se queda corto.
        self.company.write({'construction_shortage_transfer': False,
                            'construction_shortage_purchase': False})
        self.as_manager.action_analysis_approve()
        self._line(self.board).sudo().qty = 60
        self.request.sudo()._stage_lines('cut').qty_approved = 60
        self.as_manager.action_request_cut()
        delivery = self._delivery().with_user(self.keeper)
        data = delivery.get_prepare_data()
        row = data['rows'][0]
        self.assertFalse(row['enough'])
        self.assertEqual(row['available'], 50)
        self.assertEqual(row['qty'], 50)
        self.assertIn('1 material no tiene stock suficiente', data['short'])
        with self.assertRaises(UserError):
            delivery.action_prepare_move(row['id'], True, 60)
        delivery.action_prepare_move(row['id'], True, 50)
        delivery.action_deliver_to_cut()
        self.assertEqual(delivery.state, 'done')
        quants = self.env['stock.quant'].search([
            ('product_id', '=', self.board.id),
            ('location_id', 'child_of', self.wh_cut.lot_stock_id.id)])
        self.assertFalse(quants.filtered(lambda q: q.quantity < 0))
        # Lo que faltó queda avisado al jefe de planta, como antes.
        self.assertTrue(self.request.activity_ids.filtered(
            lambda a: a.activity_type_id == self.env.ref(ACTIVITY % 'material_short')))

    def test_enough_stock_is_marked_as_before(self):
        self.as_manager.action_analysis_approve()
        self.as_manager.action_request_cut()
        delivery = self._delivery().with_user(self.keeper)
        data = delivery.get_prepare_data()
        self.assertTrue(data['rows'][0]['enough'])
        self.assertFalse(data['short'])
        delivery.action_prepare_move(data['rows'][0]['id'], True)
        delivery.action_deliver_to_cut()
        self.assertEqual(delivery.state, 'done')
