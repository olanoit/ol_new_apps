# -*- coding: utf-8 -*-
"""Paquete 1.27, entrega 3: registro manual del material real (M127-03) y
despiece que no calza mueble a mueble (M127-04).

Cadena de test_package_126_stage2 (dos cocinas y un closet; 7 planchas del
plan). Jefe de planta y jefatura de proyectos, sin administrador."""
import base64

from odoo.exceptions import AccessError, UserError
from odoo.tests import HttpCase, tagged

from .test_package_126_stage2 import Package126Flow

PDF = base64.b64encode(b'%PDF-1.4 orden de corte impresa').decode()


def _row(versus, product):
    return next(r for r in versus['rows'] if r['product_id'] == product.id)


@tagged('post_install', '-at_install')
class TestPackage127Manual(Package126Flow):
    """M127-03 con el paso de análisis encendido."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.company.construction_block_analysis = True
        cls.company.construction_approval_engine = 'tier'

    def setUp(self):
        super().setUp()
        self.plan_126.sudo().write({'exceed_tolerance': 5.0, 'exceed_policy_production': 'warn'})

    def _register(self, qty, attach=True):
        self.as_manager.action_manual_start()
        self.as_manager.action_material_set(self._line(self.board).id, qty)
        self.as_manager.action_manual_finish('orden.pdf' if attach else False,
                                             PDF if attach else False)

    def test_manual_is_the_real_and_keeps_the_plan(self):
        self._register(7.5)
        self.assertEqual(self.request.real_source, 'manual')
        versus = self.as_manager.get_versus()
        self.assertEqual(versus['origin'], 'manual')
        self.assertTrue(versus['origin_text'].startswith('Real: registrado a mano hoy'))
        board = _row(versus, self.board)
        self.assertEqual((board['plan'], board['real']), (7, 7.5))
        self.assertAlmostEqual(board['pct'], 50 / 7, places=2)
        message = self.request.message_ids.filtered(lambda m: 'Registró a mano' in (m.body or ''))
        self.assertEqual(message.attachment_ids.name, 'orden.pdf')
        self.assertIn('Versión anterior', message.body)
        self.assertEqual(self.as_manager.get_work_data()['breakdown']['manual'], True)
        # Lo manual es del total: un mueble no tiene real propio.
        self.assertFalse(self.as_manager.get_versus([self._space('Dpto 301').id])['own_real'])

    def test_material_outside_the_plan(self):
        """Sin plan para el material, el versus lo compara contra cero."""
        self._setup_breakdown()
        self.as_manager.action_manual_start()
        self.as_manager.action_material_add('cut', self.edge.id, 12)
        self.as_manager.action_manual_finish()
        edge = _row(self.as_manager.get_versus(), self.edge)
        self.assertEqual((edge['plan'], edge['real']), (0, 12))
        self.assertTrue(edge['over'])

    def test_breakdown_replaces_manual_and_back(self):
        self._setup_breakdown()
        self._register(9)
        self._apply_breakdown()
        self.assertEqual(self.request.real_source, 'breakdown')
        self.assertEqual(self._line(self.board).qty, 6.5)
        self.assertIn('El despiece reemplaza lo registrado a mano',
                      self.request.message_ids[0].body)
        self.assertIn('Versión anterior', self.request.message_ids[0].body)
        self._register(8, attach=False)
        self.assertEqual(self.request.real_source, 'manual')
        self.assertTrue(self.request.message_ids.filtered(
            lambda m: 'reemplaza al despiece' in (m.body or '')))

    def test_only_the_plant_manager_registers(self):
        with self.assertRaises(AccessError):
            self.request.with_user(self.project_head).action_manual_start()
        with self.assertRaises(AccessError):
            self.request.with_user(self.project_head).action_manual_finish()
        self.assertTrue(self.as_manager.get_work_data()['analysis']['can_manual'])
        self.as_manager.action_analysis_approve()
        self.assertFalse(self.as_manager.get_work_data()['analysis']['can_manual'])
        with self.assertRaises(UserError):
            self.as_manager.action_manual_start()

    def test_manual_counts_when_the_breakdown_is_required(self):
        self._setup_breakdown()
        self.company.construction_breakdown_required = True
        self._register(7)
        self.as_manager.action_analysis_approve()
        self.as_manager.action_request_cut()
        self.assertTrue(self.request.global_cut_id)


@tagged('post_install', '-at_install')
class TestPackage127Unmatched(Package126Flow):
    """M127-04: el closet del archivo (CL-04B) queda sin asignar."""

    def _apply_unmatched(self):
        self._setup_breakdown()
        step = self.as_manager.breakdown_read('despiece.xlsx', self._xlsx())
        self.assertEqual([u['name'] for u in step['unmatched']], ['301 CL-04B'])
        self.assertTrue(step['can_next'])
        self.as_manager.breakdown_confirm(
            step['load_id'], {'MELBL': self.board.id, 'D.BL': self.edge.id})
        return self.as_manager.breakdown_apply(step['load_id'])

    def test_loads_and_the_real_is_the_whole_file(self):
        self._apply_unmatched()
        self.assertEqual(self._line(self.board).qty, 6.5)
        self.assertEqual(self._line(self.edge).qty, 40)
        loose = self.request.piece_ids.filtered(lambda p: not p.task_id)
        self.assertEqual(loose.piece_ref, 'P4')
        versus = self.as_manager.get_versus()
        self.assertEqual(versus['match'], '2 de 3 muebles calzan con el plan')
        closet = self._space('Dpto 301', 'Closet')
        self.assertFalse(self.as_manager.get_versus([closet.id])['own_real'])
        kitchen = self.as_manager.get_versus([self._space('Dpto 302').id])
        self.assertTrue(kitchen['own_real'])
        # Cocina 302: 1 m² de 4 m² del tablero.
        self.assertAlmostEqual(_row(kitchen, self.board)['real'], 6.5 / 4, places=4)

    def test_file_errors_still_stop(self):
        self._setup_breakdown()
        rows = self._piece_rows()
        rows[0][6] = None
        step = self.as_manager.breakdown_read('d.xlsx', self._xlsx(pieces=rows))
        self.assertFalse(step['can_next'])

    def test_cost_in_proportion_to_the_plan(self):
        self._apply_unmatched()
        self.as_manager.action_request_cut()
        self.assertEqual(self.request.cut_rule, 'area')
        cut = self.request.global_cut_id
        cut.construction_exceed_state = 'ok'
        delivery = self._delivery().with_user(self.keeper)
        for row in delivery.get_prepare_data()['rows']:
            delivery.action_prepare_move(row['id'], True)
        delivery.action_deliver_to_cut()
        self.as_manager.action_cut_start()
        self.as_manager.action_cut_finish()
        total = abs(sum(cut.move_raw_ids.mapped('value'))) + sum(
            wo._cal_cost() for wo in cut.workorder_ids)
        units = self.request.unit_ids
        self.assertAlmostEqual(sum(units.mapped('cost')), total, 1)
        board = abs(sum(cut.move_raw_ids.filtered(lambda m: m.product_id == self.board).mapped('value')))
        edge = abs(sum(cut.move_raw_ids.filtered(lambda m: m.product_id == self.edge).mapped('value')))
        # Tablero: 4 m² cortados, 1 m² sin mueble que va 3/7, 3/7 y 1/7 por el
        # plan. Canto: 3 m, 1 m sin mueble; el plan no lo trae: partes iguales.
        self.assertAlmostEqual(self._unit('Closet', 'Dpto 301').cost,
                               board / 4 / 7 + edge / 3 / 3, 1)
        self.assertAlmostEqual(self._unit('Cocina', 'Dpto 302').cost,
                               board / 4 + board / 4 * 3 / 7 + edge / 3 / 3, 1)
        pieces = self.as_manager.get_pieces([self._space('Dpto 302').id])
        self.assertEqual(pieces['rule_extra'], 'En proporción al plan')


@tagged('post_install', '-at_install')
class TestScreens127Manual(HttpCase, TestPackage127Manual):
    browser_size = '1280x800'

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.manager.password = cls.manager.login

    def test_tour_manual(self):
        self.start_tour('/odoo', 'al_construction_package127_manual', login='m126_planta')
        self.assertEqual(self.request.real_source, 'manual')
        self.assertEqual(self._line(self.board).qty, 8)


for _cls, _base in ((TestScreens127Manual, TestPackage127Manual),):
    for _name in dir(_base):
        if _name.startswith('test_') and callable(getattr(_base, _name, None)) \
                and _name not in vars(_cls):
            setattr(_cls, _name, None)
