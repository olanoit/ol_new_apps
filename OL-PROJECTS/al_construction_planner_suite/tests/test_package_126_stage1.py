# -*- coding: utf-8 -*-
"""Paquete 1.26, entrega 1 (M126-00 a M126-05): material por etapa, pedido
para corte con una sola orden, pedido para armado y preparación del almacén.

Obra de dos plantas de test_stage_chain_v110: piso 3 con dos cocinas (corte y
armado) y un closet (solo corte). Cada rol con su usuario, sin administrador."""
from odoo.exceptions import AccessError, UserError
from odoo.tests import HttpCase, new_test_user, tagged

from odoo.addons.al_construction_planner.models.common import PLAN_FORCE

from .test_stage_chain_v110 import TestStageChainV110


@tagged('post_install', '-at_install')
class TestPackage126Stage1(TestStageChainV110):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.company.construction_global_order = True
        # Paquete 1.27: estas pruebas son del pedido sin el paso «Analizar y aprobar».
        cls.company.construction_block_analysis = False
        cls.project_head = new_test_user(
            cls.env, 'm126_jefatura', groups='al_construction_planner.group_planner_project_head')
        cls.manager = new_test_user(
            cls.env, 'm126_planta',
            groups='al_construction_planner_mrp_furniture.group_plant_manager')
        cls.worker = new_test_user(cls.env, 'm126_operario', groups='mrp.group_mrp_user')
        cls.keeper = new_test_user(cls.env, 'm126_almacen', groups='stock.group_stock_user')
        cls.keeper_asm = new_test_user(cls.env, 'm126_almacen_b', groups='stock.group_stock_user')
        cls.company.write({'construction_production_date_review': True,
                           'construction_production_head_id': cls.manager.id})
        (cls.wh_cut | cls.wh_asm).manufacture_steps = 'pbm'
        cls.wh_cut.construction_keeper_id = cls.keeper
        cls.wh_asm.construction_keeper_id = cls.keeper_asm
        (cls.board | cls.screw | cls.hinge).write({'is_storable': True})
        cls.board.construction_indivisible_mode = 'yes'
        cls.company.construction_whole_sheet = True
        for product, warehouse, qty in ((cls.board, cls.wh_cut, 50), (cls.screw, cls.wh_asm, 500),
                                        (cls.hinge, cls.wh_asm, 500)):
            cls.env['stock.quant']._update_available_quantity(
                product, warehouse.lot_stock_id, qty)
        cls.contract_partner = cls.env['res.partner'].create({'name': 'Contrata A (test)'})

    def setUp(self):
        super().setUp()
        self._import()
        self.plan_126 = self._site_plan()
        floor = self._space('Dpto 301').construction_floor_task_id
        wizard = self.env['construction.plan.production.wizard'].with_user(
            self.project_head).with_context(
            default_plan_id=self.plan_126.id,
            construction_selection_task_ids=floor.ids).create({})
        self.request = self.env['construction.manufacturing.request'].browse(
            wizard.action_create()['res_id'])
        self.as_manager = self.request.with_user(self.manager)

    def _line(self, product, stage='cut'):
        return self.request.material_ids.filtered(
            lambda m: m.product_id == product and m.stage == stage and not m.task_id)

    def _contracts(self):
        return [{'partner_id': self.contract_partner.id,
                 'space_ids': self.request._assembly_spaces().ids}]

    def _delivery(self):
        return self.request._stage_pickings('cut').filtered(lambda p: p.state != 'cancel')

    # ------------------------------------------------------------------
    # M126-01 y M126-02
    # ------------------------------------------------------------------
    def test_request_loads_the_plan_by_stage(self):
        self.assertTrue(self.request.is_global)
        self.assertEqual(self.request._stage_codes('cut')[-1], 'production')
        self.assertIn('assembly', self.request._stage_codes('assembly'))
        self.assertNotIn('assembly', self.request._stage_codes('cut'))
        # 2 cocinas × 3 planchas + 1 closet × 1.
        self.assertEqual(self._line(self.board).qty, 7)
        self.assertEqual(self._line(self.screw, 'assembly').qty, 8)
        self.assertEqual(self._line(self.hinge, 'assembly').qty, 8)
        data = self.as_manager.get_work_data()
        self.assertEqual(data['step'], 0)
        self.assertEqual(data['tree'][0]['name'], 'Piso 3')
        names = [(n['name'], n['level']) for n in data['tree']]
        self.assertIn(('Dpto 301', 2), names)
        self.assertIn(('Cocina', 3), names)
        closet = next(n for n in data['tree'] if n['name'] == 'Closet' and n['space'])
        self.assertIn('solo corte', closet['sub'])
        # Sin códigos de orden ni de producto.
        text = str(data['header']['title']) + str(data['tree'])
        for production in self.request.production_ids:
            self.assertNotIn(production.name, text)
        self.assertNotIn('V110-MEL', str(data['stages']))

    def test_multiple_floors_root(self):
        floors = self.env['project.task'].browse()
        for name in ('Piso 2', 'Piso 3', 'Piso 4'):
            floors |= self.env['project.task'].new({'name': name})
        self.assertEqual(self.request._floors_label(floors), 'Pisos 2 a 4')
        self.assertEqual(self.request._floors_label(floors[:2]), 'Pisos 2 y 3')

    def test_edit_block_and_conflict(self):
        line = self._line(self.board)
        self.assertEqual(self.as_manager.action_material_set(line.id, 7.5, 7), {'qty': 7.5})
        result = self.as_manager.action_material_set(line.id, 9, 7)
        self.assertEqual(result['qty'], 7.5)
        self.assertTrue(result['changed_at'])
        self.assertEqual(line.qty, 7.5)
        for user in (self.worker, self.keeper, self.project_head):
            with self.assertRaises(AccessError):
                self.request.with_user(user).action_material_set(line.id, 8)
            with self.assertRaises(AccessError):
                line.with_user(user).qty = 8
        # Paquete 1.33, M133-08: con plan también se agrega a un nivel y suma.
        self.as_manager.action_material_add('cut', self.board.id, 1, self._space('Dpto 301').id)
        self.assertEqual(self.request._stage_totals('cut'), {self.board: 8.5})

    def test_load_by_level_without_plan(self):
        self.request.material_ids.sudo().unlink()
        # Sin receta en el plan: la etapa no trae material.
        self.env['construction.resource.plan.line'].search([
            ('plan_id', '=', self.plan_126.id), ('resource_type', '=', 'material')]).with_context(
            construction_plan_force=PLAN_FORCE).stage = 'installation'
        self.assertFalse(self.request._stage_has_plan('cut'))
        apartment = self._space('Dpto 301').construction_apartment_task_id
        self.assertFalse(self.as_manager.action_material_add(
            'cut', self.board.id, 1.5, apartment.id)['added'])
        self.assertTrue(self.as_manager.action_material_add(
            'cut', self.board.id, 0.5, apartment.id)['added'])
        self.as_manager.action_material_add('cut', self.board.id, 1, self._space('Dpto 302').id)
        self.assertEqual(self.request._stage_totals('cut'), {self.board: 3.0})
        with self.assertRaises(UserError):
            other = self.env['project.task'].create({'name': 'Ajena (test)'})
            self.as_manager.action_material_add('cut', self.board.id, 1, other.id)
        # Costo: lo del departamento, en partes iguales entre sus muebles.
        costs, difference = self.request._cut_cost_by_space(300.0)
        self.assertAlmostEqual(sum(costs.values()), 300.0)
        self.assertFalse(difference)
        self.assertAlmostEqual(costs[self._space('Dpto 301')], 100.0)
        self.assertAlmostEqual(costs[self._space('Dpto 301', 'Closet')], 100.0)
        self.as_manager.action_request_cut()
        self.assertEqual(self.request.global_cut_id.state, 'confirmed')

    def test_search_material(self):
        self.board.construction_plant_name = 'Melamina blanca planta'
        self.assertFalse(self.as_manager.search_material('cut', 'me')['groups'])
        found = self.as_manager.search_material('cut', 'melamina blanca planta')
        self.assertEqual(found['groups'][0]['rows'][0]['product_id'], self.board.id)
        self.assertEqual(found['groups'][0]['rows'][0]['stock'], '50 planchas en planta')
        self.assertEqual(found['text'], '1 resultado')
        found = self.as_manager.search_material('assembly', 'melamina blanca planta')
        self.assertFalse(found['groups'])
        self.assertEqual(found['text'], 'Nada con “melamina blanca planta” en Para armado')

    # ------------------------------------------------------------------
    # M126-03
    # ------------------------------------------------------------------
    def test_one_cut_order_and_one_delivery(self):
        line = self._line(self.board)
        self.as_manager.action_material_set(line.id, 7.2)
        closet_order = self.request._cut_only_orders()
        self.assertEqual(len(closet_order), 1)
        kitchens = self.request._assembly_orders()
        self.as_manager.action_request_cut('2026-12-10')
        cut = self.request.global_cut_id
        self.assertEqual(cut.state, 'confirmed')
        self.assertTrue(cut.construction_is_global_cut)
        # Una sola orden de corte: el armado no tiene hijas.
        self.assertFalse(self.env['mrp.production'].search(
            [('construction_parent_id', 'in', kitchens.ids)]))
        self.assertEqual(closet_order.state, 'cancel')
        self.assertEqual(closet_order.construction_absorbed_by_id, cut)
        self.assertEqual(set(kitchens.mapped('state')), {'confirmed'})
        # Salidas: los paquetes de las cocinas y el closet, sin producto nuevo.
        outputs = {m.product_id: m.product_uom_qty for m in cut.move_finished_ids
                   if m.state != 'cancel'}
        package = kitchens.move_raw_ids.filtered('bom_line_id.construction_intermediate').product_id
        self.assertEqual(outputs, {package: 2, closet_order.product_id: 1})
        # El armado espera las piezas de la orden global.
        chain = kitchens.move_raw_ids.filtered(lambda m: m.product_id == package)
        self.assertEqual(chain.mapped('construction_supply_hold'), [False] * len(chain))
        level = chain
        while level.move_orig_ids:
            level = level.move_orig_ids
        self.assertEqual(level.production_id, cut)
        # Una entrega, redondeada sobre el total.
        delivery = self._delivery()
        self.assertEqual(len(delivery), 1)
        self.assertEqual(delivery.move_ids.product_uom_qty, 8)
        self.assertEqual(cut.move_raw_ids.construction_need_qty, 7.2)
        activity = delivery.activity_ids.filtered(lambda a: a.summary == 'Preparar material')
        self.assertEqual(activity.user_id, self.keeper)
        self.assertEqual(str(cut.construction_date_confirmed), '2026-12-10')
        self.assertEqual(set(kitchens.mapped(lambda p: str(p.construction_date_confirmed))),
                         {'2026-12-10'})
        # Los accesorios no se piden todavía.
        self.assertFalse(self.request._stage_pickings('assembly'))
        self.assertEqual(self.request._step(), 1)
        with self.assertRaises(UserError):
            self.as_manager.action_request_cut()

    def test_orders_are_not_confirmed_loose(self):
        with self.assertRaises(UserError):
            self.request.production_ids[:1].with_user(self.worker).action_confirm()
        with self.assertRaises(AccessError):
            self.request.with_user(self.worker).action_request_cut()
        with self.assertRaises(AccessError):
            self.request.with_user(self.project_head).action_request_cut()

    def test_excess_is_one_and_blocks_the_end(self):
        self.company.construction_approval_engine = 'tier'
        self.plan_126.sudo().exceed_policy = 'approval'
        self.as_manager.action_material_set(self._line(self.board).id, 20)
        self.assertEqual(len(self.as_manager.get_cut_dialog_data()['excess']), 1)
        self.as_manager.action_request_cut()
        cut = self.request.global_cut_id
        self.assertEqual(cut.construction_exceed_state, 'exceeded')
        self.assertEqual(len(self.request.activity_ids.filtered(
            lambda a: a.summary == 'Aprobar el exceso del corte')), 1)
        with self.assertRaises(UserError):
            cut.with_user(self.manager).button_mark_done()
        with self.assertRaises(UserError):
            self.as_manager.action_approve_cut_excess('No soy jefatura')
        self.request.with_user(self.project_head).action_approve_cut_excess('Merma alta')
        self.assertEqual(cut.construction_exceed_state, 'approved')

    def test_excess_with_the_approvals_engine(self):
        self.company.construction_approval_engine = 'approvals'
        self.env['construction.approval.route'].search([]).active = False
        self.as_manager.action_material_set(self._line(self.board).id, 20)
        self.as_manager.action_request_cut()
        cut = self.request.global_cut_id
        self.assertEqual(cut.construction_exceed_state, 'exceeded')
        # Sin ruta: el pedido sale y queda el aviso.
        self.assertFalse(cut.construction_approval_id)
        self.assertTrue(self.request.activity_ids.filtered(
            lambda a: a.summary == 'Aprobar el exceso del corte'))
        with self.assertRaises(UserError):
            cut.with_user(self.manager).button_mark_done()
        cut._construction_excess_approved('Merma alta', approver=self.project_head)
        self.assertFalse(cut._construction_global_excess_pending())

    def test_cancel_cut_request(self):
        kitchens = self.request._assembly_orders()
        closet = self.request._cut_only_orders().product_id
        self.as_manager.action_request_cut()
        cut = self.request.global_cut_id
        self.as_manager.action_cancel_cut()
        self.assertEqual(cut.state, 'cancel')
        self.assertFalse(self.request.global_cut_id)
        self.assertEqual(set(kitchens.mapped('state')), {'draft'})
        self.assertEqual(self.request._cut_only_orders().product_id, closet)
        self.assertFalse(self._delivery())
        self.assertEqual(self._line(self.board).qty, 7)
        self.assertEqual(self.request.state, 'draft')
        # Se puede volver a pedir.
        self.as_manager.action_request_cut()
        again = self.request.global_cut_id
        self.assertEqual(again.state, 'confirmed')
        self.assertEqual(len(self._delivery()), 1)
        package = kitchens.move_raw_ids.filtered('bom_line_id.construction_intermediate')
        level = package
        while level.move_orig_ids:
            level = level.move_orig_ids
        self.assertEqual(level.filtered(lambda m: m.state != 'cancel').production_id, again)

    # ------------------------------------------------------------------
    # M126-04
    # ------------------------------------------------------------------
    def test_assembly_before_the_cut(self):
        self.assertTrue(self._line(self.hinge, 'assembly'))
        with self.assertRaises(UserError):
            self.as_manager.action_request_assembly()
        self.as_manager.action_request_assembly('2026-12-12', self._contracts())
        delivery = self.request._stage_pickings('assembly')
        self.assertEqual(len(delivery), 1, 'una entrega para todas las órdenes')
        self.assertEqual({m.product_id: m.product_uom_qty for m in delivery.move_ids},
                         {self.screw: 8, self.hinge: 8})
        self.assertEqual(delivery.activity_ids.filtered(
            lambda a: a.summary == 'Preparar accesorios').user_id, self.keeper_asm)
        # No cambia nada del corte.
        self.assertFalse(self.request.global_cut_id)
        self.assertFalse(self._delivery())
        self.assertFalse(self.env['mrp.production'].search(
            [('construction_parent_id', 'in', self.request._assembly_orders().ids)]))
        self.as_manager.action_request_cut()
        self.assertEqual(len(self.request._stage_pickings('assembly')), 1)
        self.assertEqual(self.request.global_cut_id.state, 'confirmed')
        self.assertEqual(self.request.contract_ids.partner_id, self.contract_partner)

    def test_assembly_block_change_reaches_the_orders(self):
        self.as_manager.action_material_set(self._line(self.screw, 'assembly').id, 11)
        self.as_manager.action_request_assembly(None, self._contracts())
        delivery = self.request._stage_pickings('assembly')
        self.assertEqual(delivery.move_ids.filtered(
            lambda m: m.product_id == self.screw).product_uom_qty, 11)

    def test_contract_goes_back_to_the_plan(self):
        kitchen = self._space('Dpto 301')
        line = self.env['construction.resource.plan.line'].search([
            ('plan_id', '=', self.plan_126.id), ('space_task_id', '=', kitchen.id)], limit=1)
        line.with_context(construction_plan_force=PLAN_FORCE).write(
            {'resource_type': 'contract', 'stage': 'assembly', 'product_id': False,
             'activity_id': self.act_screw.id})
        self.as_manager.action_request_assembly(None, self._contracts())
        self.assertEqual(line.partner_id, self.contract_partner)
        self.assertTrue(self.plan_126.message_ids.filtered(
            lambda m: 'Contrata A' in (m.body or '')))

    # ------------------------------------------------------------------
    # M126-05
    # ------------------------------------------------------------------
    def test_prepare_and_deliver(self):
        self.as_manager.action_request_cut()
        delivery = self._delivery().with_user(self.keeper)
        data = delivery.get_prepare_data()
        self.assertEqual(len(data['rows']), 1)
        self.assertFalse(data['rows'][0]['done'])
        with self.assertRaises(UserError):
            delivery.action_deliver_to_cut()
        with self.assertRaises(AccessError):
            delivery.with_user(self.manager).action_deliver_to_cut()
        delivery.action_prepare_move(data['rows'][0]['id'], True)
        self.assertTrue(delivery.action_deliver_to_cut())
        self.assertEqual(delivery.state, 'done')
        self.assertEqual(self.request.global_cut_id.reservation_state, 'assigned')
        self.assertFalse(delivery.activity_ids)
        self.assertEqual(self.request.activity_ids.filtered(
            lambda a: a.summary == 'Iniciar corte').user_id, self.manager)
        self.assertEqual(self.request._step(), 2)
        with self.assertRaises(UserError):
            self.as_manager.action_cancel_cut()

    def test_short_delivery_leaves_the_rest_pending(self):
        self.as_manager.action_request_cut()
        delivery = self._delivery().with_user(self.keeper)
        row = delivery.get_prepare_data()['rows'][0]
        with self.assertRaises(UserError):
            delivery.action_prepare_move(row['id'], True, 99)
        delivery.action_prepare_move(row['id'], True, 5)
        delivery.action_deliver_to_cut()
        rest = self._delivery().filtered(lambda p: p.state != 'done')
        self.assertEqual(rest.move_ids.product_uom_qty, 2)
        self.assertTrue(self.request.activity_ids.filtered(
            lambda a: 'menos de lo pedido' in (a.summary or '')))
        self.assertEqual(self.request._stage_state('cut'), 'partial')

    # ------------------------------------------------------------------
    # Costo
    # ------------------------------------------------------------------
    def test_cost_by_plan_and_difference(self):
        kitchens = self.request._assembly_orders()
        package = kitchens.move_raw_ids.filtered('bom_line_id.construction_intermediate').product_id
        closet = self.request._cut_only_orders().product_id
        for product in package | closet:
            product.is_storable = True
            product.categ_id.property_cost_method = 'average'
        # El plan vale 7 planchas a su precio; se piden 8.
        self.as_manager.action_material_set(self._line(self.board).id, 8)
        self.as_manager.action_request_cut()
        cut = self.request.global_cut_id
        cut.construction_exceed_state = 'ok'
        delivery = self._delivery().with_user(self.keeper)
        delivery.action_prepare_move(delivery.get_prepare_data()['rows'][0]['id'], True)
        delivery.action_deliver_to_cut()
        cut.qty_producing = cut.product_qty
        cut._set_qty_producing()
        self.assertEqual(set(cut.move_byproduct_ids.mapped('quantity')), {1})
        cut.button_mark_done()
        self.assertEqual(cut.state, 'done')
        weights, by_plan = self.request._cut_cost_weights()
        self.assertTrue(by_plan)
        self.assertEqual({m.product_id: m.quantity for m in cut.move_finished_ids},
                         {package: 2, closet: 1})
        values = {m.product_id: m.quantity * m.price_unit for m in cut.move_finished_ids}
        plan_kitchens = sum(weights[s] for s in kitchens.construction_space_task_ids)
        self.assertAlmostEqual(values[package], plan_kitchens, 2)
        consumed = sum(cut.move_raw_ids.mapped('value'))
        self.assertAlmostEqual(
            self.request.cut_cost_difference, consumed - sum(weights.values()), 2)
        self.assertEqual(self.request._step(), 3)

    # ------------------------------------------------------------------
    # Convivencia y permisos
    # ------------------------------------------------------------------
    def test_requests_without_the_switch_do_not_change(self):
        self.company.construction_global_order = False
        wizard = self.env['construction.plan.production.wizard'].with_user(
            self.project_head).with_context(
            default_plan_id=self.plan_126.id, construction_selection_project=True).create({})
        request = self.env['construction.manufacturing.request'].browse(
            wizard.action_create()['res_id'])
        self.assertFalse(request.is_global)
        self.assertFalse(request.material_ids)
        order = request.production_ids[:1]
        order.with_user(self.manager).action_confirm()
        self.assertTrue(self.env['mrp.production'].search(
            [('construction_parent_id', '=', order.id)]))

    def test_home_and_menu(self):
        home = self.env['construction.manufacturing.request'].with_user(
            self.manager).get_home_data()
        cards = home['columns']['order']
        card = next(c for c in cards if c['id'] == self.request.id)
        self.assertEqual(card['button'], 'Pedir para corte')
        self.assertTrue(home['is_manager'])
        self.as_manager.action_request_cut()
        home = self.env['construction.manufacturing.request'].with_user(
            self.manager).get_home_data()
        self.assertIn(self.request.id, [c['id'] for c in home['columns']['wait']])
        root = self.env.ref('mrp.menu_mrp_root').id
        action = self.env.ref('al_construction_planner_mrp_furniture.action_construction_request_home')
        Menu = self.env['ir.ui.menu']
        # Sin caché: el usuario no puede leer las acciones de cliente.
        self.env.invalidate_all()
        self.assertEqual(
            Menu.with_user(self.manager).load_web_menus(False)[root]['actionID'], action.id)
        self.assertNotEqual(
            Menu.with_user(self.worker).load_web_menus(False)[root]['actionID'], action.id)

    def test_project_head_reads(self):
        data = self.request.with_user(self.project_head).get_work_data()
        self.assertFalse(data['can_edit'])
        with self.assertRaises(AccessError):
            self.request.with_user(self.project_head).get_cut_dialog_data()


@tagged('post_install', '-at_install')
class TestScreens126Stage1(HttpCase, TestPackage126Stage1):
    """Pantallas 1 a 6, cada una con su rol."""
    # La tablet del almacén.
    browser_size = '1280x800'

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        for user in cls.manager | cls.keeper:
            user.password = user.login

    def test_tour_manager_and_keeper(self):
        self.start_tour('/odoo', 'al_construction_package126_manager', login='m126_planta')
        self.assertEqual(self.request.global_cut_id.state, 'confirmed')
        self.assertTrue(self.request.assembly_requested_date)
        self.start_tour('/odoo', 'al_construction_package126_keeper', login='m126_almacen')
        self.assertEqual(self._delivery().state, 'done')

    def test_tour_load(self):
        self.request.material_ids.sudo().unlink()
        self.env['construction.resource.plan.line'].search([
            ('plan_id', '=', self.plan_126.id),
            ('resource_type', '=', 'material')]).with_context(
            construction_plan_force=PLAN_FORCE).stage = 'installation'
        self.start_tour('/odoo', 'al_construction_package126_load', login='m126_planta')
        self.assertFalse(self.request.material_ids)


for _cls, _base in ((TestPackage126Stage1, TestStageChainV110),
                    (TestScreens126Stage1, TestPackage126Stage1)):
    for _name in dir(_base):
        if _name.startswith('test_') and callable(getattr(_base, _name)) \
                and _name not in vars(_cls):
            setattr(_cls, _name, None)
