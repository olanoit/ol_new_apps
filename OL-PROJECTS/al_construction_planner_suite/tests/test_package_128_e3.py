# -*- coding: utf-8 -*-
"""Paquete 1.28, entrega 3: ventana «Enviar a aprobación» y espera
(M128-05), línea de tiempo resumida y botón del paso (M128-08) e inicio del
jefe de planta con las etapas del tablero (M128-09).

Obra de test_stage_chain_v110 con el análisis de 1.27; sin administrador."""
from odoo.tests import tagged

from .test_package_127_e2 import TestPackage127Analysis


@tagged('post_install', '-at_install')
class TestPackage128Delivery3(TestPackage127Analysis):

    def _send(self):
        self.plan_126.sudo().exceed_policy_production = 'approval'
        self._over()
        self.as_manager.action_analysis_approve()
        self.assertEqual(self.request.analysis_state, 'pending')

    def _approvals_route(self):
        self.company.construction_approval_engine = 'approvals'
        self.env['construction.approval.route'].search([]).active = False
        self.env['construction.approval.route'].create({
            'name': 'Producción (test 1.28 E3)', 'company_id': self.company.id,
            'document_type': 'production', 'change_type': 'all',
            'approver_ids': [(0, 0, {'user_id': self.project_head.id})]})

    def _home_cards(self, column):
        data = self.request.with_user(self.manager).get_home_data(mine=False)
        return [card['id'] for card in data['columns'][column]]

    # ------------------------------------------------------------------
    # M128-05
    # ------------------------------------------------------------------
    def test_dialog_rule_in_one_line_and_table(self):
        self.plan_126.sudo().exceed_policy_production = 'approval'
        self._over()
        data = self.as_manager.get_analysis_dialog_data()
        self.assertEqual(data['button'], 'Enviar a aprobación')
        self.assertIn('Regla: «Aprobación adicional», tolerancia 5 %', data['rule'])
        self.assertIn('hasta que lo apruebe la jefatura', data['rule'])
        self.assertEqual(len(data['excess_rows']), 1)
        row = data['excess_rows'][0]
        self.assertEqual(row['product_id'], self.board.id)
        self.assertEqual((row['plan'], row['real'], row['diff']), (7, 8, 1))
        self.assertAlmostEqual(row['pct'], 100 / 7)
        # Las mismas unidades del versus.
        versus = next(r for r in self.as_manager.get_versus()['rows']
                      if r['product_id'] == self.board.id)
        self.assertEqual(row['unit'], versus['unit'])

    def test_pending_says_where_and_who_in_the_view(self):
        self._send()
        info = self.as_manager.get_work_data()['analysis']['pending_info']
        self.assertIn('En esta vista', info['text'])
        self.assertIn(self.project_head.name, info['text'])
        self.assertFalse(info['approval_id'])

    def test_pending_says_where_and_who_in_approvals(self):
        self._approvals_route()
        self._send()
        approval = self.request.construction_approval_id
        info = self.as_manager.get_work_data()['analysis']['pending_info']
        self.assertEqual(info['approval_id'], approval.id)
        self.assertIn('En Aprobaciones · tramo 1 de 1', info['text'])
        self.assertIn('enviado', info['text'])

    # ------------------------------------------------------------------
    # M128-08
    # ------------------------------------------------------------------
    def test_sent_event_is_one_line_with_detail(self):
        self._send()
        event = self.request.event_ids.filtered(
            lambda e: e.name.startswith('Envió el requerimiento'))
        self.assertEqual(len(event), 1)
        self.assertIn('1 material sobre la tolerancia · +', event.name)
        self.assertEqual(event.role, 'Jefe de planta de producción')
        self.assertEqual(len(event.rows), 1)
        self.assertEqual(event.rows[0]['real'], 8)
        # La lista completa sigue en el historial.
        self.assertTrue(self.request.message_ids.filtered(
            lambda m: 'Envió el requerimiento a aprobación del desvío' in (m.body or '')))

    def test_events_carry_day_time_and_post(self):
        self._send()
        self.request.with_user(self.project_head).action_analysis_approve_deviation('Merma')
        self.as_manager.action_request_cut()
        events = self.as_manager.get_work_data()['progress']['events']
        approved = next(e for e in events if e['name'] == 'Aprobó el desvío')
        self.assertIn('Jefatura de proyectos', approved['detail'])
        self.assertRegex(approved['detail'], r'^\w{3} \d{2}/\d{2} \d{2}:\d{2}')
        sent = next(e for e in events if e['name'].startswith('Envió'))
        self.assertTrue(sent['rows'])

    def test_delivery_step_opens_the_delivery(self):
        self.as_manager.action_analysis_approve()
        self.assertFalse(self.as_manager.get_work_data()['delivery_id'])
        self.as_manager.action_request_cut()
        data = self.as_manager.get_work_data()
        self.assertEqual(data['step'], 1)
        self.assertEqual(data['delivery_id'], self._delivery().id)

    # ------------------------------------------------------------------
    # M128-09
    # ------------------------------------------------------------------
    def test_home_uses_the_board_stages(self):
        self.assertEqual(self.request.board_stage, 'analysis')
        self.assertIn(self.request.id, self._home_cards('analysis'))
        self.as_manager.action_analysis_approve()
        self.assertEqual(self.request.board_stage, 'cut')
        self.assertIn(self.request.id, self._home_cards('order'))
        self.as_manager.action_request_cut()
        self.assertEqual(self.request.board_stage, 'cut')
        self.assertIn(self.request.id, self._home_cards('wait'))
