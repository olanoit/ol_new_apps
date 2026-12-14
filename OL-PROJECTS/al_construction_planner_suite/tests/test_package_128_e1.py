# -*- coding: utf-8 -*-
"""Paquete 1.28, entrega 1: fecha pedida en la entrega y en los avisos
(M128-01), aprobación del desvío en la ventana, la orden de corte y la línea
de tiempo (M128-03) y fecha propuesta del pedido (M128-06).

Obra de test_stage_chain_v110 con el análisis de 1.27 (jefe de planta,
jefatura de proyectos y almacenero; sin administrador)."""
from datetime import date as Date, timedelta
from unittest.mock import patch

import pytz

from odoo import fields
from odoo.tests import tagged

from .test_package_127_e2 import TestPackage127Analysis

ACTIVITY = 'al_construction_planner_mrp_furniture.mail_activity_%s'


@tagged('post_install', '-at_install')
class TestPackage128Delivery1(TestPackage127Analysis):

    def _activity(self, record, name):
        return record.activity_ids.filtered(
            lambda a: a.activity_type_id == self.env.ref(ACTIVITY % name))

    def _local_day(self, moment, user):
        tz = pytz.timezone(user.tz or 'UTC')
        return pytz.utc.localize(moment).astimezone(tz).date()

    def _approve_in_view(self):
        self.plan_126.sudo().exceed_policy_production = 'approval'
        self._over()
        self.as_manager.action_analysis_approve()
        self.request.with_user(self.project_head).action_analysis_approve_deviation('Merma')

    # ------------------------------------------------------------------
    # M128-01
    # ------------------------------------------------------------------
    def test_requested_date_reaches_delivery_and_activities(self):
        self.as_manager.action_analysis_approve()
        day = fields.Date.context_today(self.request) + timedelta(days=10)
        self.as_manager.action_request_cut(fields.Date.to_string(day))
        cut = self.request.global_cut_id
        self.assertEqual(cut.construction_date_confirmed, day)
        delivery = self._delivery()
        self.assertEqual(self._local_day(delivery.scheduled_date, self.manager), day)
        prepare = self._activity(delivery, 'prepare_material')
        self.assertEqual(prepare.date_deadline, day)
        self.assertEqual(self.request.date_cut, day)
        # «Iniciar corte» también vence ese día.
        keeper = delivery.with_user(self.keeper)
        for row in keeper.get_prepare_data()['rows']:
            keeper.action_prepare_move(row['id'], True)
        keeper.action_deliver_to_cut()
        self.assertEqual(self._activity(self.request, 'start_cut').date_deadline, day)

    def test_past_date_keeps_today(self):
        self.as_manager.action_analysis_approve()
        # «Hoy» de quien pide: cerca de la medianoche UTC, el del administrador
        # de la prueba ya es mañana.
        today = fields.Date.context_today(self.as_manager)
        self.as_manager.action_request_cut(fields.Date.to_string(today - timedelta(days=3)))
        prepare = self._activity(self._delivery(), 'prepare_material')
        self.assertEqual(prepare.date_deadline, today)

    # ------------------------------------------------------------------
    # M128-06
    # ------------------------------------------------------------------
    def test_proposed_date_when_the_need_passed(self):
        self.as_manager.action_analysis_approve()
        Request = type(self.request)
        today = fields.Date.context_today(self.request)
        with patch.object(Request, '_needed_date', return_value=Date(2026, 8, 8)):
            data = self.as_manager.get_cut_dialog_data()
        proposed = fields.Date.to_date(data['date'])
        self.assertGreater(proposed, today)
        calendar = self.company.resource_calendar_id
        self.assertTrue(calendar._works_on_date(proposed))
        # Ningún día hábil queda entre hoy y el propuesto.
        day = today + timedelta(days=1)
        while day < proposed:
            self.assertFalse(calendar._works_on_date(day))
            day += timedelta(days=1)
        self.assertTrue(data['late'])
        self.assertEqual(data['needed_date'], '2026-08-08')
        future = today + timedelta(days=20)
        with patch.object(Request, '_needed_date', return_value=future):
            data = self.as_manager.get_cut_dialog_data()
        self.assertEqual(data['date'], fields.Date.to_string(future))
        self.assertFalse(data['late'])

    # ------------------------------------------------------------------
    # M128-03
    # ------------------------------------------------------------------
    def test_dialog_shows_one_green_line(self):
        self._approve_in_view()
        data = self.as_manager.get_cut_dialog_data()
        self.assertEqual(data['excess'], [])
        self.assertEqual(data['approved']['who'], self.project_head.name)
        self.assertIn('en la vista', data['approved']['text'])
        self.assertIn('1 material sobre la tolerancia', data['approved']['text'])

    def test_without_approval_the_dialog_still_warns(self):
        self.as_manager.action_analysis_approve()
        self.request.sudo()._stage_lines('cut').qty_approved = 0.0
        self.request.sudo().analysis_approved_date = False
        self._line(self.board).sudo().qty = 8
        data = self.as_manager.get_cut_dialog_data()
        self.assertEqual(len(data['excess']), 1)
        self.assertFalse(data['approved'])

    def test_cut_order_carries_the_approval(self):
        self._approve_in_view()
        self.as_manager.action_request_cut()
        cut = self.request.global_cut_id
        self.assertEqual(cut.construction_exceed_state, 'approved')
        self.assertEqual(cut.construction_excess_approved_by, self.project_head)
        self.assertEqual(cut.construction_excess_approved_date, self.request.analysis_approved_date)
        self.assertGreater(cut.construction_excess_approved_amount, 0)
        self.assertEqual(cut.construction_excess_approved_amount, cut.construction_excess_amount)
        # El recálculo del exceso (al terminar el corte) la deja aprobada.
        cut._construction_refresh_versus()
        self.assertEqual(cut.construction_exceed_state, 'approved')
        self.assertFalse(cut._construction_global_excess_pending())

    def test_timeline_has_the_approval(self):
        self._approve_in_view()
        self.as_manager.action_request_cut()
        names = self.request.event_ids.sorted('id').mapped('name')
        sent = next(i for i, n in enumerate(names) if n.startswith('Envió'))
        approved = names.index('Aprobó el desvío')
        asked = next(i for i, n in enumerate(names) if n.startswith('Pidió el material'))
        self.assertLess(sent, approved)
        self.assertLess(approved, asked)
        event = self.request.event_ids.filtered(lambda e: e.name == 'Aprobó el desvío')
        # Paquete 1.28, M128-08: el puesto, no el nombre.
        self.assertEqual(event.role, 'Jefatura de proyectos')

    def test_approved_without_deviation_is_an_event(self):
        self.as_manager.action_analysis_approve()
        self.assertIn('Aprobó el requerimiento', self.request.event_ids.mapped('name'))

    def test_approval_amount_uses_the_exact_plan(self):
        """Visto en dev1: la solicitud de Aprobaciones medía el monto en
        planchas enteras (S/ 122.87) y la ventana y la orden de corte, contra
        el plan exacto (S/ 196.59). Pedido 19, plan 17.40, 18 en planchas."""
        Request = type(self.request)
        versus = {'rows': [{'product_id': self.board.id, 'plan': 17.40}], 'plan_amount': 3345.28}
        excess = {'cut': [(self.board, 19.0, 18.0)]}
        with patch.object(Request, '_excess_rows', lambda req, stage: excess.get(stage, [])), \
                patch.object(Request, '_versus', lambda req, space_ids=None, stage=None: (
                    versus if stage in excess else {'rows': [], 'plan_amount': 0.0})), \
                patch.object(Request, '_plan_prices', lambda req, stage='cut': {self.board: 122.87}):
            info = self.request._construction_approval_info()
        self.assertAlmostEqual(info['amount'], 196.59, 2)
        self.assertAlmostEqual(info['percent'], 196.59 / 3345.28 * 100, 2)
        line = info['lines'][0]
        # Las cantidades siguen en planchas enteras (M128-02).
        self.assertEqual((line['construction_qty_planned'], line['construction_qty_diff']), (18.0, 1.0))
        self.assertAlmostEqual(line['construction_amount_diff'], 196.59, 2)

    def test_approved_in_the_approvals_app(self):
        self.company.construction_approval_engine = 'approvals'
        self.plan_126.sudo().exceed_policy_production = 'approval'
        self.env['construction.approval.route'].search([]).active = False
        self.env['construction.approval.route'].create({
            'name': 'Producción (test 1.28)', 'company_id': self.company.id,
            'document_type': 'production', 'change_type': 'all',
            'approver_ids': [(0, 0, {'user_id': self.project_head.id})]})
        self._over()
        self.as_manager.action_analysis_approve()
        self.request.construction_approval_id.with_user(self.project_head).action_approve()
        self.assertEqual(self.request.analysis_approved_in, 'approvals')
        self.assertIn('Aprobó el desvío en Aprobaciones', self.request.event_ids.mapped('name'))
        data = self.as_manager.get_cut_dialog_data()
        self.assertIn('en Aprobaciones', data['approved']['text'])
        self.as_manager.action_request_cut()
        cut = self.request.global_cut_id
        self.assertEqual(cut.construction_exceed_state, 'approved')
        self.assertEqual(cut.construction_excess_approved_by, self.project_head)
        # Visto en dev1: la orden decía que esperaba la aprobación que ya traía.
        self.assertFalse(cut.message_ids.filtered(
            lambda m: 'se apruebe el exceso' in (m.body or '')))
