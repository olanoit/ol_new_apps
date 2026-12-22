# -*- coding: utf-8 -*-
"""Paquete 1.27, entrega 4: tablero de requerimientos de fabricación en bloque
(M127-06).

Cadena de test_package_126_stage2 (corte y armado en dos plantas; dos cocinas
que se arman y un closet de solo corte). Jefe de planta, jefatura de proyectos
y un jefe de planta sin «Ve montos»; sin administrador."""
from odoo.tests import HttpCase, new_test_user, tagged

from .test_package_126_stage2 import Package126Flow

AMOUNTS = 'al_construction_planner.group_planner_amounts'
BOARD = 'al_construction_planner_mrp_furniture.action_construction_request_board'
PLANNER_BOARD = BOARD + '_planner'


class Package127Board(Package126Flow):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.company.construction_block_analysis = True
        cls.company.construction_block_board = True
        cls.company.construction_approval_engine = 'tier'
        cls.site.user_id = cls.project_head
        cls.manager.group_ids |= cls.env.ref(AMOUNTS)
        cls.project_head.group_ids |= cls.env.ref(AMOUNTS)
        cls.blind = new_test_user(
            cls.env, 'm127_tablero_sin_montos',
            groups='al_construction_planner_mrp_furniture.group_plant_manager')

    def setUp(self):
        super().setUp()
        self.plan_126.sudo().write({'exceed_tolerance': 5.0, 'exceed_policy_production': 'warn'})

    def _board(self, user=None):
        Request = self.env['construction.manufacturing.request'].with_user(user or self.manager)
        return Request.browse(self.request.id)

    def _units(self, **vals):
        self.request.sudo().unit_ids.write(vals)


@tagged('post_install', '-at_install')
class TestPackage127Board(Package127Board):

    def test_stage_follows_the_documents(self):
        request = self.request
        self.assertEqual(request.board_stage, 'analysis')
        self.as_manager.action_analysis_approve()
        self.assertEqual(request.board_stage, 'cut')
        self._cut()
        self.assertEqual(request.board_stage, 'cut_packing')
        self._dispatch()
        self.assertEqual(request.board_stage, 'transfer', 'piezas en camino al armado')
        self._arrive()
        self.assertEqual(request.board_stage, 'assembly', 'la llegada al armado lo mueve sola')
        self._assemble_all()
        self.assertEqual(request.board_stage, 'assembly_packing')
        self._finish()
        self.assertEqual(request.board_stage, 'assembly_packing', 'falta despachar')

    def test_cut_only_skips_assembly(self):
        self.as_manager.action_analysis_approve()
        self._cut()
        self._units(needs_assembly=False, state='received')
        self.assertEqual(self.request.board_stage, 'cut_packing')
        self._units(state='stock')
        self.assertEqual(self.request.board_stage, 'assembly_packing')

    def test_installation(self):
        self.as_manager.action_analysis_approve()
        self._cut()
        spaces = self.request.space_task_ids
        # Sin etapas programadas la obra no registra su avance.
        spaces.construction_stage_ids.unlink()
        self._units(state='site')
        self.assertEqual(self.request.board_stage, 'closed',
                         'la obra no registra instalación: se cierra al despachar')
        spaces.write({'construction_unit_state': 'on_site'})
        self.assertEqual(self.request.board_stage, 'site')
        card = self._board()
        self.assertEqual(card.board_progress_text, '0 de 3 muebles con instalación')
        self.assertEqual(card.board_next, 'Instalación · obra')
        # Paquete 1.34: instalado, sigue la próxima etapa de obra del catálogo.
        first = self.request.board_stage_id
        spaces.write({'construction_unit_state': 'installed'})
        self.assertEqual(self.request.board_stage, 'site')
        self.assertGreater(self.request.board_stage_id.sequence, first.sequence)
        spaces.write({'construction_unit_state': 'delivered'})
        self.assertEqual(self.request.board_stage, 'closed')

    def test_card(self):
        card = self._board()
        self.assertEqual(card.board_status, 'analysis')
        self.assertFalse(card.board_has_real, 'sin despiece ni registro: «Sin real»')
        self.assertEqual(card.board_next, 'Aprobar requerimiento · planta')
        self.assertIn('3 muebles', card.board_detail)
        self.as_manager.action_manual_start()
        self.as_manager.action_material_set(self._line(self.board).id, 8)
        self.as_manager.action_manual_finish()
        card = self._board()
        card.invalidate_recordset()
        self.assertTrue(card.board_has_real)
        self.assertEqual((card.board_plan_qty, card.board_real_qty), (7, 8))
        self.assertAlmostEqual(card.board_pct_qty, 100 / 7, 2)
        self.assertGreater(card.board_real, card.board_plan)
        self.assertTrue(card.board_see_amounts)
        self.assertEqual(card.board_over_count, 1)
        self.as_manager.action_analysis_approve()
        card.invalidate_recordset()
        self.assertEqual(card.board_status, 'alert', '«Solo alerta» con desvío')
        self.assertEqual(card.board_next, 'Pedir para corte · planta')

    def test_without_amounts(self):
        card = self._board(self.blind)
        self.assertFalse(card.board_see_amounts)
        self.assertEqual((card.board_plan, card.board_real), (0, 0))
        self.assertEqual(card.board_plan_qty, 7)
        columns = self.request.with_user(self.blind).get_board_columns()
        self.assertFalse(columns['see_amounts'])

    def test_filters(self):
        Request = self.env['construction.manufacturing.request'].with_user(self.manager)
        self.assertNotIn(self.request, Request.search([('board_over', '=', True)]))
        self.as_manager.action_manual_start()
        self.as_manager.action_material_set(self._line(self.board).id, 8)
        self.as_manager.action_manual_finish()
        self.assertIn(self.request, Request.search([('board_over', '=', True)]))
        self.plan_126.sudo().exceed_policy_production = 'approval'
        self.as_manager.action_analysis_approve()
        self.assertIn(self.request, Request.search([('analysis_state', '=', 'pending')]))
        heads = Request.with_user(self.project_head)
        self.assertIn(self.request, heads.search([('board_mine', '=', True)]))
        self.assertNotIn(self.request, Request.with_user(self.blind).search(
            [('board_mine', '=', True)]))

    def test_columns_and_open(self):
        data = self.request.with_user(self.manager).get_board_columns()
        Stage = self.env['construction.request.stage']
        rows = self.env['construction.manufacturing.request']._expand_board_stages(
            Stage, [])
        plant = rows.filtered(lambda r: r.key != 'site')
        self.assertEqual(plant.mapped('key'), [
            'analysis', 'cut', 'cut_packing', 'transfer', 'assembly', 'assembly_packing',
            'site_dispatch'])
        columns = {row.key: data['columns'][row.id] for row in plant}
        self.assertIn(self.request._warehouse_name(self.wh_cut), columns['cut']['subtitle'])
        self.assertIn(self.request._warehouse_name(self.wh_asm), columns['assembly']['subtitle'])
        self.assertEqual((columns['cut']['kind'], columns['transfer']['kind'],
                          columns['analysis']['kind']), ('production', 'logistics', 'control'))
        action = self.as_manager.action_open_board_work()
        self.assertEqual(action['tag'], 'al_construction_request_work')
        # Paquete 1.33, M133-01: desde el tablero se opera.
        self.assertNotIn('readonly', action['params'])

    def test_menu_opens_the_board(self):
        self.manager.group_ids |= self.env.ref('al_construction_planner.group_planner_user')
        menus = self.env['ir.ui.menu'].with_user(self.manager).load_web_menus(False)
        menu = self.env.ref('al_construction_planner_mrp.menu_planner_manufacturing_requests')
        self.assertEqual(menus[menu.id]['actionID'], self.env.ref(PLANNER_BOARD).id)
        self.company.construction_block_board = False
        menus = self.env['ir.ui.menu'].with_user(self.manager).load_web_menus(False)
        self.assertNotEqual(menus[menu.id]['actionID'], self.env.ref(PLANNER_BOARD).id)

    def test_home_band_over_without_notice(self):
        """Sobre la tolerancia sin aviso (aprobado antes del paso de análisis):
        ámbar, sin «(se informó)»."""
        self.as_manager.action_manual_start()
        self.as_manager.action_material_set(self._line(self.board).id, 8)
        self.as_manager.action_manual_finish()
        self.request.sudo().write({'analysis_state': 'approved', 'analysis_alert': False})
        Home = self.env['construction.planner.home'].with_user(self.project_head)
        band = next(b for b in Home._work_bands(self.site, self.plan_126)
                    if b['key'] == 'production')
        self.assertEqual(band['tone'], 'amber')
        self.assertTrue(band['text'].endswith('sobre el plan'), band['text'])

    def test_home_band(self):
        Home = self.env['construction.planner.home'].with_user(self.project_head)
        band = next(b for b in Home._work_bands(self.site, self.plan_126)
                    if b['key'] == 'production')
        self.assertEqual(band['chips'], ['1 Por aprobar'])
        self.assertEqual((band['tone'], band['text']), ('green', 'Sin desvíos'))
        self.as_manager.action_material_set(self._line(self.board).id, 8)
        self.as_manager.action_analysis_approve()
        band = next(b for b in Home._work_bands(self.site, self.plan_126)
                    if b['key'] == 'production')
        self.assertEqual(band['tone'], 'amber')
        self.assertIn('sobre el plan (se informó)', band['text'])
        self.assertEqual(band['chips'], ['1 Corte'])
        self.assertEqual(band['action']['context']['search_default_project_id'], self.site.id)
        blind = self.env['construction.planner.home'].with_user(self.blind)
        self.blind.group_ids |= self.env.ref('al_construction_planner.group_planner_user')
        band = next(b for b in blind._work_bands(self.site, self.plan_126)
                    if b['key'] == 'production')
        self.assertEqual(band['text'], '1 material sobre la tolerancia')
        works = Home.get_home_data()['works']
        self.assertTrue(any(w.get('bands') for w in works if w['project_id'] == self.site.id))


@tagged('post_install', '-at_install')
class TestScreens127Board(HttpCase, Package127Board):
    browser_size = '1280x800'

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.manager.password = cls.manager.login
        cls.manager.group_ids |= cls.env.ref('al_construction_planner.group_planner_user')

    def test_tour_board(self):
        self.start_tour('/odoo/action-%s' % BOARD, 'al_construction_package127_board',
                        login='m126_planta')
