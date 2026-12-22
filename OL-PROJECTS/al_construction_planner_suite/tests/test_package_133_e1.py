# -*- coding: utf-8 -*-
"""Paquete 1.33, entrega 1: vista de trabajo de una sola tabla (M133-08),
buscador (M133-02), consumibles (M133-03), material que falta (M133-04) y
preparación de los accesorios (M133-05).

Obra de test_package_131_e3: corte y armado en dos plantas, cada una con su
encargado y su almacenero, sin administrador."""
from odoo import Command
from odoo.exceptions import AccessError, UserError
from odoo.tests import HttpCase, new_test_user, tagged

from . import test_package_131_e3
from .test_package_126_stage1 import PLAN_FORCE

REQUEST = 'construction.manufacturing.request'


class Package133(test_package_131_e3.Heads131):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.company.construction_approval_engine = 'tier'
        cls.site.user_id = cls.project_head
        # La planta de corte se abastece de la de armado, y al revés.
        cls.wh_cut.resupply_wh_ids = [Command.link(cls.wh_asm.id)]
        cls.wh_asm.resupply_wh_ids = [Command.link(cls.wh_cut.id)]

    def setUp(self):
        super().setUp()
        self.as_head = self.request.with_user(self.project_head)
        self.plan_126.sudo().write(
            {'exceed_tolerance': 5.0, 'exceed_policy_production': 'approval'})

    def _stock(self, product, warehouse, qty):
        Quant = self.env['stock.quant']
        location = warehouse.lot_stock_id
        Quant._update_available_quantity(
            product, location, qty - Quant._get_available_quantity(product, location))

    def _row(self, product, stage='cut', user=None):
        data = self.request.with_user(user or (
            self.manager if stage == 'cut' else self.asm_head)).get_work_refresh()
        return next((row for family in data['stages'][stage]['families'] for row in family['rows']
                     if row['product_id'] == product.id), None)

    def _main(self, stage='cut', user=None):
        data = self.request.with_user(user or (
            self.manager if stage == 'cut' else self.asm_head)).get_work_refresh()
        return data['stages'][stage]['main']

    def _pick_all(self, picking, user):
        picking = picking.with_user(user)
        for row in picking.get_prepare_data()['rows']:
            if row['enough']:
                picking.action_prepare_move(row['id'], True)
        return picking

    def _transfer(self, stage='cut'):
        return self.env['stock.picking'].search([
            ('reference_ids', 'in', self.request.reference_id.ids), ('state', '!=', 'cancel'),
            ('move_ids.construction_shortage_stage', '=', stage)], order='id')

    def _receive(self, picking):
        for move in picking.move_ids:
            move.quantity = move.product_uom_qty
            move.picked = True
        picking.with_context(skip_backorder=True).button_validate()
        self.assertEqual(picking.state, 'done')

    def _order(self, request):
        """La orden de compra del requerimiento de compra."""
        wizard = self.env['purchase.request.line.make.purchase.order'].with_context(
            active_model='purchase.request.line', active_ids=request.line_ids.ids).create(
                {'supplier_id': self.contract_partner.id})
        wizard.make_purchase_order()
        order = request.line_ids.purchase_lines.order_id
        order.order_line.write({'price_unit': 10})
        order.button_confirm()
        if order.state == 'to approve':
            order.button_approve()
        return order


@tagged('post_install', '-at_install')
class TestPackage133Work(Package133):

    # ------------------------------------------------------------------
    # M133-08 · la tabla
    # ------------------------------------------------------------------
    def test_the_board_starts_in_whole_sheets(self):
        self.request.material_ids.sudo().unlink()
        self.env['construction.resource.plan.line'].search([
            ('plan_id', '=', self.plan_126.id), ('product_id', '=', self.board.id)]).filtered(
            lambda l: l.space_task_id in self.request.space_task_ids)[:1].with_context(
            construction_plan_force=PLAN_FORCE).qty_planned = 1.4
        self.request.sudo()._load_plan_material()
        line = self._line(self.board)
        self.assertEqual(line.qty, int(line.qty))
        row = self._row(self.board)
        self.assertEqual(row['plan'], row['qty'])
        self.assertFalse(row['diff'])
        exact = line.qty_plan
        self.assertLess(exact, line.qty)
        self.as_manager.action_approve_and_request()
        # Lo que se necesita es el plan exacto; el almacén entrega planchas.
        self.assertEqual(self.request.global_cut_id.move_raw_ids.construction_need_qty, exact)
        self.assertEqual(self._delivery().move_ids.product_uom_qty, line.qty)
        self.assertNotEqual(self.request.global_cut_id.construction_exceed_state, 'exceeded')

    def test_what_is_written_is_real(self):
        self.assertEqual(self._main()['label'], 'Aprobar y pedir')
        self.assertEqual(self.request._plan_status(), 'in')
        self.as_manager.action_row_set('cut', self.board.id, 8, 7)
        row = self._row(self.board)
        self.assertEqual((row['plan'], row['qty'], row['diff']), (7, 8, 1))
        self.assertTrue(row['over'])
        self.assertEqual(self.request.real_source, 'manual')
        self.assertEqual(self._main()['label'], 'Enviar a aprobación')
        self.assertEqual(self.request._plan_status(), 'over')
        self.assertTrue(self.request._board_is_over())
        result = self.as_manager.action_row_plan('cut', self.board.id)
        self.assertFalse(result['changed_at'])
        self.assertEqual(self._row(self.board)['qty'], 7)
        self.assertEqual(self._main()['label'], 'Aprobar y pedir')

    def test_another_person_changed_it(self):
        self.as_manager.action_row_set('cut', self.board.id, 8, 7)
        result = self.as_manager.action_row_set('cut', self.board.id, 9, 7)
        self.assertTrue(result['changed_at'])
        self.assertEqual(self._row(self.board)['qty'], 8)

    def test_whole_sheets_only(self):
        self.as_manager.action_row_set('cut', self.board.id, 7.2)
        self.assertEqual(self._row(self.board)['qty'], 8)

    def test_level_adds_to_the_total(self):
        kitchen = self._space('Dpto 301')
        self.as_manager.action_row_add('cut', self.board.id, 2, kitchen.id)
        self.assertEqual(self._row(self.board)['qty'], 9)
        shares = self.as_manager.get_work_refresh()['stages']['cut']['shares']
        self.assertEqual(shares[kitchen.id][self.board.id], [3, 5])
        self.assertAlmostEqual(sum(s[self.board.id][1] for s in shares.values()), 9)
        # Bajar el total descuenta primero lo de todo el requerimiento.
        self.as_manager.action_row_set('cut', self.board.id, 1)
        self.assertEqual(self._row(self.board)['qty'], 1)
        self.assertFalse(self.request.material_ids.filtered(lambda m: m.qty < 0))

    def test_remove_and_undo(self):
        kitchen = self._space('Dpto 301')
        self.as_manager.action_row_add('cut', self.board.id, 2, kitchen.id)
        result = self.as_manager.action_row_remove('cut', self.board.id)
        self.assertIsNone(self._row(self.board))
        self.as_manager.action_stage_restore('cut', result['undo'])
        self.assertEqual(self._row(self.board)['qty'], 9)
        self.assertEqual(self.request.material_ids.filtered('task_id').task_id, kitchen)

    def test_copy_from_another(self):
        other = self.env[REQUEST].sudo().create({
            'project_id': self.request.project_id.id, 'plan_id': self.plan_126.id,
            'company_id': self.company.id, 'is_global': True, 'material_ids': [
                Command.create({'stage': 'cut', 'product_id': self.board.id, 'qty': 4})]})
        sources = self.as_manager.get_copy_sources('cut')
        self.assertEqual([s['id'] for s in sources], [other.id])
        result = self.as_manager.action_copy_from('cut', other.id)
        row = self._row(self.board)
        self.assertEqual((row['plan'], row['qty']), (7, 4))
        self.as_manager.action_stage_restore('cut', result['undo'])
        self.assertEqual(self._row(self.board)['qty'], 7)

    # ------------------------------------------------------------------
    # M133-08 · aprobar y pedir
    # ------------------------------------------------------------------
    def test_approve_and_request_in_one_step(self):
        self.as_manager.action_approve_and_request('2026-12-30')
        self.assertEqual(self.request.analysis_state, 'approved')
        self.assertEqual(self.request.analysis_approved_by, self.manager)
        self.assertEqual(self.request.global_cut_id.state, 'confirmed')
        self.assertEqual(str(self.request.date_cut), '2026-12-30')
        self.assertEqual(self._main()['label'], 'Ver entrega')
        self.assertEqual(self._main()['delivery_id'], self._delivery().id)

    def test_excess_goes_out_when_the_head_approves(self):
        self.as_manager.action_row_set('cut', self.board.id, 10)
        panel = self.as_manager.get_request_panel('cut')
        self.assertEqual(panel['title'], 'Enviar a aprobación')
        self.assertEqual([row['qty'] for row in panel['excess']], ['+3 planchas'])
        self.assertTrue(panel['reason_required'])
        with self.assertRaisesRegex(UserError, 'motivo'):
            self.as_manager.action_approve_and_request('2026-12-30')
        self.as_manager.action_approve_and_request('2026-12-30', 'Merma alta')
        self.assertEqual(self.request.analysis_state, 'pending')
        self.assertFalse(self.request.global_cut_id)
        self.assertEqual(self._main()['label'], 'Ver solicitud')
        self.assertEqual(self._main(user=self.project_head)['label'], 'Aprobar exceso')
        self.assertFalse(self._row(self.board, user=self.manager)['qty'] != 10)
        self.as_head.action_analysis_approve_deviation()
        self.assertEqual(self.request.global_cut_id.state, 'confirmed')
        self.assertEqual(self.request.cut_requested_by, self.manager)
        self.assertEqual(str(self.request.date_cut), '2026-12-30')
        self.assertFalse(self.request.cut_pending_request)

    def test_excess_with_the_approvals_engine(self):
        self.company.construction_approval_engine = 'approvals'
        self.env['construction.approval.route'].search([]).active = False
        self.env['construction.approval.route'].create({
            'name': 'Producción (test 1.33)', 'company_id': self.company.id,
            'document_type': 'production', 'change_type': 'all',
            'approver_ids': [Command.create({'user_id': self.project_head.id})]})
        self.as_manager.action_row_set('cut', self.board.id, 10)
        self.as_manager.action_approve_and_request('2026-12-30', 'Merma alta')
        approval = self.request.construction_approval_id
        self.assertTrue(approval)
        main = self._main()
        self.assertEqual((main['label'], main['approval_id']), ('Ver solicitud', approval.id))
        approval.with_user(self.project_head).action_approve()
        self.assertEqual(self.request.analysis_state, 'approved')
        self.assertEqual(self.request.global_cut_id.state, 'confirmed')
        self.assertEqual(self.request.cut_requested_by, self.manager)

    def test_refused_request_does_not_wait(self):
        self.as_manager.action_row_set('cut', self.board.id, 10)
        self.as_manager.action_approve_and_request('2026-12-30', 'Merma alta')
        self.as_manager.action_analysis_reopen()
        self.assertFalse(self.request.cut_pending_request)
        self.assertEqual(self._main()['label'], 'Enviar a aprobación')

    def test_failed_order_keeps_the_approval(self):
        self.as_manager.action_row_set('cut', self.board.id, 10)
        self.as_manager.action_approve_and_request('2026-12-30', 'Merma alta')
        # La planta deja de poder cortar entre el envío y la aprobación.
        self.manager.group_ids = [Command.unlink(self.env.ref(
            'al_construction_planner_mrp_furniture.group_plant_manager').id)]
        self.as_head.action_analysis_approve_deviation()
        self.assertEqual(self.request.analysis_state, 'approved')
        self.assertFalse(self.request.global_cut_id)
        self.assertTrue(self.request.activity_ids.filtered(
            lambda a: a.summary == 'Pedir material para corte'))

    def test_assembly_waits_for_the_approval(self):
        main = self._main('assembly')
        self.assertTrue(main['disabled'])
        self.assertEqual(main['why'], 'Primero se aprueba el requerimiento')
        with self.assertRaisesRegex(UserError, 'Primero se aprueba'):
            self.as_asm.action_request_assembly(None, self._contracts())
        self.as_manager.action_approve_and_request()
        self.assertFalse(self._main('assembly')['disabled'])
        self.as_asm.action_request_assembly(None, self._contracts())
        self.assertEqual(self._main('assembly')['label'], 'Ver entrega')

    def test_each_head_reads_the_other_part(self):
        for user, own, other in ((self.manager, 'cut', 'assembly'),
                                 (self.asm_head, 'assembly', 'cut')):
            stages = self.request.with_user(user).get_work_refresh()['stages']
            self.assertTrue(stages[own]['editable'])
            self.assertFalse(stages[other]['editable'])
            self.assertFalse(stages[other]['main'])
            self.assertIn('Esta parte la trabaja', stages[other]['readonly_text'])
        with self.assertRaises(AccessError):
            self.as_asm.action_row_set('cut', self.board.id, 9)
        with self.assertRaises(AccessError):
            self.as_asm.action_approve_and_request()

    def test_priority(self):
        for user in (self.project_head, self.manager, self.asm_head):
            self.request.with_user(user).action_set_priority('2')
            self.request.with_user(user).action_set_priority('3')
        self.assertEqual(self.request.priority, '3')
        with self.assertRaises(AccessError):
            self.request.with_user(self.keeper).action_set_priority('1')
        with self.assertRaises(UserError):
            self.request.with_user(self.manager).write({'priority': '0'})

    # ------------------------------------------------------------------
    # M133-02 y M133-03
    # ------------------------------------------------------------------
    def _family(self, name, **values):
        categ = self.env['product.category'].create({'name': '%s (test v133)' % name})
        return self.env['construction.material.family'].create(dict(
            {'name': name, 'categ_ids': [Command.set(categ.ids)]}, **values))

    def test_search_filters_the_family_in_the_query(self):
        family = self._family('Tableros v133', kind='board')
        self.env['product.product'].create([{
            'name': 'Accesorio xq133 %03d' % index, 'type': 'consu'} for index in range(90)])
        boards = self.env['product.product'].create([{
            'name': 'Tablero xq133 %03d' % index, 'type': 'consu', 'is_storable': True,
            'categ_id': family.categ_ids.id} for index in range(35)])
        self._stock(boards[34], self.wh_cut, 12)
        found = self.as_manager.search_material('cut', 'xq133')
        rows = [row for group in found['groups'] for row in group['rows']]
        self.assertEqual((found['total'], len(rows)), (35, 30))
        self.assertEqual(found['text'], 'Se muestran 30 de 35: escribe otra palabra')
        # Primero lo que hay en la planta; luego por nombre.
        self.assertEqual([row['product_id'] for row in rows[:2]], [boards[34].id, boards[0].id])
        self.assertEqual(rows[0]['stock'], '12 planchas en planta')
        self.company.construction_material_search_limit = 40
        self.assertEqual(self.as_manager.search_material('cut', 'xq133')['text'], '35 resultados')
        found = self.as_asm.search_material('assembly', 'xq133')
        self.assertEqual(found['total'], 90)

    def test_consumables(self):
        family = self._family('Consumibles de corte', kind='consumable', sequence=30)
        self.assertEqual(family.stage_use, 'cut')
        waype = self.env['product.product'].create({
            'name': 'Waype xq', 'type': 'consu', 'is_storable': True, 'standard_price': 5,
            'uom_id': self.env.ref('uom.product_uom_kgm').id, 'categ_id': family.categ_ids.id})
        self._stock(waype, self.wh_cut, 64)
        found = self.as_manager.search_material('cut', 'waype')
        self.assertEqual(found['groups'][0]['name'], 'Consumibles de corte')
        self.assertEqual(found['groups'][0]['rows'][0]['stock'], '64 kg en planta')
        self.assertFalse(self.as_asm.search_material('assembly', 'waype')['groups'])
        family.stage_use = 'both'
        self.assertTrue(self.as_asm.search_material('assembly', 'waype')['groups'])
        self.as_manager.action_row_add('cut', waype.id, 2)
        row = self._row(waype)
        self.assertEqual((row['qty'], row['unit'], row['out'], row['kind']),
                         (2, 'kg', True, 'consumable'))
        self.plan_126.sudo().exceed_policy_production = 'warn'
        self.as_manager.action_approve_and_request()
        delivery = self._delivery()
        self.assertEqual({m.product_id: m.product_uom_qty for m in delivery.move_ids},
                         {self.board: 7, waype: 2})
        families = delivery.with_user(self.keeper).get_prepare_data()['families']
        self.assertIn('Consumibles de corte', [f['name'] for f in families])


@tagged('post_install', '-at_install')
class TestPackage133Shortage(Package133):
    """M133-04: 7 planchas pedidas."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.buyer = new_test_user(cls.env, 'm133_compras',
                                  groups='purchase.group_purchase_user,'
                                         'purchase_request.group_purchase_request_user')

    def setUp(self):
        super().setUp()
        self._stock(self.board, self.wh_cut, 2.5)
        self._stock(self.board, self.wh_asm, 3.5)

    def test_coverage_before_asking(self):
        cover = self._row(self.board)['cover']
        # Media plancha no cubre nada: 2 en la planta, 3 de la otra, 2 por comprar.
        self.assertEqual((cover['plant'], cover['transfer'], cover['buy'], cover['missing']),
                         (2, 3, 2, 0))
        panel = self.as_manager.get_request_panel('cut')
        self.assertEqual([row['count'] for row in panel['coverage']], [0, 1, 1])
        self.assertEqual(panel['effect'],
                         'Se crean la entrega, el traslado y el requerimiento de compra.')
        self.assertIn('Ninguna planta tiene 1 material', panel['notice'])
        self.as_manager.action_row_cover('cut', self.board.id, 'buy')
        cover = self._row(self.board)['cover']
        self.assertEqual((cover['plant'], cover['transfer'], cover['buy']), (2, 0, 5))
        self.as_manager.action_row_cover('cut', self.board.id, 'skip')
        cover = self._row(self.board)['cover']
        self.assertEqual((cover['transfer'], cover['buy'], cover['missing']), (0, 0, 5))

    def test_request_creates_the_three_documents(self):
        self.as_manager.action_approve_and_request('2026-12-30')
        delivery = self._delivery()
        self.assertEqual(len(delivery), 1)
        self.assertEqual(sorted(delivery.move_ids.mapped('product_uom_qty')), [2, 2, 3])
        out, incoming = self._transfer()
        self.assertEqual(out.picking_type_id.warehouse_id, self.wh_asm)
        self.assertEqual(out.move_ids.product_uom_qty, 3)
        self.assertEqual(incoming.picking_type_id.warehouse_id, self.wh_cut)
        purchase = self.request.shortage_purchase_ids
        self.assertEqual((purchase.state, purchase.requested_by), ('approved', self.manager))
        self.assertEqual(purchase.picking_type_id, self.wh_cut.in_type_id)
        self.assertEqual(purchase.construction_project_id, self.request.project_id)
        self.assertEqual(purchase.line_ids.product_qty, 2)
        self.assertEqual(purchase.line_ids.analytic_distribution or {},
                         self.request.project_id._get_analytic_distribution() or {})
        # Cada almacenero, su aviso.
        self.assertEqual(out.activity_ids.user_id, self.keeper_asm)
        self.assertIn('Despachar traslado a', out.activity_ids.summary)
        self.assertEqual(incoming.activity_ids.user_id, self.keeper)
        self.assertIn('Recibir traslado de', incoming.activity_ids.summary)
        # La cobertura pedida se sigue viendo.
        cover = self._row(self.board)['cover']
        self.assertEqual((cover['plant'], cover['transfer'], cover['buy']), (2, 3, 2))

    def test_prepare_and_arrivals(self):
        self.as_manager.action_approve_and_request('2026-12-30')
        delivery, purchase = self._delivery(), self.request.shortage_purchase_ids
        data = delivery.with_user(self.keeper).get_prepare_data()
        self.assertEqual(len(data['rows']), 1)
        row = data['rows'][0]
        self.assertEqual((row['demand'], row['deliver'], row['missing']), (7, 2, 0))
        self.assertEqual({tag['kind'] for tag in row['tags']}, {'transfer', 'buy'})
        self.assertTrue(any('por ordenar' in tag['text'] for tag in row['tags']))
        # Lo disponible sale sin esperar lo demás.
        self._pick_all(delivery, self.keeper).action_deliver_to_cut()
        self.assertEqual(delivery.state, 'done')
        self.assertEqual(delivery.move_ids.quantity, 2)
        rest = self._delivery() - delivery
        self.assertEqual(sum(rest.move_ids.mapped('product_uom_qty')), 5)
        out, incoming = self._transfer()
        self._receive(out)
        self.assertFalse(out.activity_ids)
        self.assertTrue(incoming.activity_ids)
        self._receive(incoming)
        self.assertFalse(incoming.activity_ids)
        row = rest.with_user(self.keeper).get_prepare_data()['rows'][0]
        self.assertEqual((row['deliver'], [t['kind'] for t in row['tags']]), (3, ['buy']))
        order = self._order(purchase)
        row = rest.with_user(self.keeper).get_prepare_data()['rows'][0]
        self.assertIn('llega el', row['tags'][0]['text'])
        self._receive(order.picking_ids)
        row = rest.with_user(self.keeper).get_prepare_data()['rows'][0]
        self.assertEqual((row['deliver'], row['tags'], row['enough']), (5, [], True))
        self._pick_all(rest, self.keeper).action_deliver_to_cut()
        self.assertEqual(rest.state, 'done')
        self.assertEqual(sum(self.request.global_cut_id.move_raw_ids.mapped('quantity')), 7)

    def test_ask_for_what_is_missing_later(self):
        self.as_manager.action_row_cover('cut', self.board.id, 'skip')
        self.as_manager.action_approve_and_request('2026-12-30')
        self.assertFalse(self.request.shortage_purchase_ids)
        self.assertFalse(self._transfer())
        delivery = self._delivery().with_user(self.keeper)
        data = delivery.get_prepare_data()
        self.assertEqual(data['rows'][0]['missing'], 4.5)
        self.assertTrue(data['can_request'])
        delivery.action_request_missing()
        self.assertEqual(len(self._transfer()), 2)
        self.assertEqual(self.request.shortage_purchase_ids.line_ids.product_qty, 2)
        self.assertFalse(delivery.get_prepare_data()['can_request'])
        delivery.action_request_missing()
        self.assertEqual(len(self._transfer()), 2)
        self.assertEqual(len(self.request.shortage_purchase_ids), 1)
        with self.assertRaises(AccessError):
            delivery.with_user(self.keeper_asm).action_request_missing()

    def test_settings_off_as_before(self):
        self.company.write({'construction_shortage_transfer': False,
                            'construction_shortage_purchase': False})
        self.assertEqual(self._row(self.board)['cover']['missing'], 5)
        self.as_manager.action_approve_and_request('2026-12-30')
        self.assertEqual(self._delivery().move_ids.product_uom_qty, 7)
        self.assertFalse(self._transfer())
        self.assertFalse(self.request.shortage_purchase_ids)

    def test_cancel_cut(self):
        self.as_manager.action_approve_and_request('2026-12-30')
        purchase, transfers = self.request.shortage_purchase_ids, self._transfer()
        self.as_manager.action_cancel_cut()
        self.assertEqual(set(transfers.mapped('state')), {'cancel'})
        self.assertTrue(all(purchase.line_ids.mapped('cancelled')))
        self.assertFalse(transfers.activity_ids)
        # Se puede volver a pedir.
        self.as_manager.action_request_cut('2026-12-30')
        self.assertEqual(len(self.request.shortage_purchase_ids), 2)
        self.assertEqual(sorted(self._delivery().move_ids.mapped('product_uom_qty')), [2, 2, 3])

    def test_cancel_with_an_order_warns_the_buyer(self):
        self._stock(self.board, self.wh_asm, 0)
        self.as_manager.action_approve_and_request('2026-12-30')
        purchase = self.request.shortage_purchase_ids
        order = self._order(purchase)
        order.user_id = self.buyer
        self.as_manager.action_cancel_cut()
        self.assertFalse(purchase.line_ids.cancelled)
        self.assertIn(self.buyer, purchase.activity_ids.user_id)

    # ------------------------------------------------------------------
    # Armado y M133-05
    # ------------------------------------------------------------------
    def test_assembly_shortage_and_delivery(self):
        self._stock(self.hinge, self.wh_asm, 6)
        self.as_manager.action_approve_and_request('2026-12-30')
        needed = self._row(self.hinge, 'assembly')['qty']
        self.assertEqual(self._row(self.hinge, 'assembly')['cover']['buy'], needed - 6)
        self.as_asm.action_request_assembly('2026-12-31', self._contracts())
        purchase = self.request.shortage_purchase_ids.filtered(
            lambda p: p.picking_type_id == self.wh_asm.in_type_id)
        self.assertEqual(purchase.line_ids.product_qty, needed - 6)
        delivery = self.request._stage_pickings('assembly')
        self.assertTrue(delivery.construction_is_stage_delivery)
        data = delivery.with_user(self.keeper_asm).get_prepare_data()
        self.assertEqual(data['stage'], 'assembly')
        self.assertIn('va a Armado', data['context'])
        # Quien pide no se entrega a sí mismo: lo hace el almacén.
        with self.assertRaises(AccessError):
            delivery.with_user(self.asm_head).action_deliver_to_cut()
        self._pick_all(delivery, self.keeper_asm).action_deliver_to_cut()
        self.assertEqual(delivery.state, 'done')
        self.assertFalse(delivery.activity_ids)
        self.assertIn('Entregó los accesorios.', self.request.event_ids.mapped('name'))

    def test_validating_the_form_closes_the_notice(self):
        self._stock(self.board, self.wh_cut, 50)
        self.as_manager.action_approve_and_request('2026-12-30')
        self.as_asm.action_request_assembly('2026-12-31', self._contracts())
        for stage, text in (('cut', 'Entregó el material para corte.'),
                            ('assembly', 'Entregó los accesorios.')):
            delivery = self.request._stage_pickings(stage)
            self.assertTrue(delivery.activity_ids)
            self._receive(delivery)
            self.assertFalse(delivery.activity_ids)
            self.assertEqual(self.request.event_ids.mapped('name').count(text), 1)


@tagged('post_install', '-at_install')
class TestPackage133Split(Package133):
    """M133-06: lo que se cuenta se reparte entero."""

    def test_step_by_unit(self):
        Uom = self.env['uom.uom']
        units = {name: Uom.create({'name': '%s (test v133)' % name}) for name in (
            'Juego', 'Par', 'Rollo')}
        Product = self.env['product.product']
        for uom in units.values():
            product = Product.new({'name': 'Corredera', 'uom_id': uom.id})
            parts = self.request._split_qty(product, 20, [1] * 14)
            self.assertEqual((parts.count(2), parts.count(1), sum(parts)), (6, 8, 20))
        product = Product.new({'uom_id': self.env.ref('uom.product_uom_unit').id})
        parts = self.request._split_qty(product, 80, [1] * 14)
        self.assertEqual((parts.count(6), parts.count(5)), (10, 4))
        product = Product.new({'uom_id': self.env.ref('uom.product_uom_meter').id})
        parts = self.request._split_qty(product, 20, [1] * 14)
        self.assertAlmostEqual(sum(parts), 20)
        self.assertTrue(any(part != int(part) for part in parts))


@tagged('post_install', '-at_install')
class TestPackage133Board(Package133):
    """M133-01 y M133-07."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.company.construction_block_board = True

    def _card(self, user=None):
        card = self.request.with_user(user or self.manager)
        card.invalidate_recordset()
        return card

    def test_card(self):
        card = self._card()
        self.assertEqual(card.board_site, self.request._site_label())
        self.assertEqual(card.board_content, 'Piso 3 · 3 muebles')
        self.assertEqual((card.board_plan_status, card.board_approval), ('in', 'pending'))
        self.assertEqual(card.board_plant, self.request._warehouse_name(self.wh_cut))
        self.assertEqual(card.board_head_id, self.manager)
        self.assertEqual(card.board_step, 'Aprobar requerimiento')
        self.as_manager.action_row_set('cut', self.board.id, 9)
        card = self._card()
        self.assertEqual(card.board_plan_status, 'over', 'cuenta venga de donde venga')
        self.assertIn(self.request, card.search([('board_over', '=', True)]))
        self.request.sudo().board_stage = 'assembly'
        card = self._card()
        self.assertEqual(card.board_plant, self.request._warehouse_name(self.wh_asm))
        self.assertEqual(card.board_head_id, self.asm_head)

    def test_late_and_on_time(self):
        self.request.sudo().date_cut = '2020-08-14'
        card = self._card()
        self.assertEqual((card.board_date_text, card.board_late), ('venció el 14/08', True))
        self.request.sudo().date_cut = '2090-12-23'
        card = self._card()
        self.assertEqual((card.board_date_text, card.board_late), ('para el 23/12', False))

    def test_without_plan(self):
        self.request.sudo().plan_id = False
        self.assertEqual(self._card().board_plan_status, 'none')

    def test_open_from_the_board(self):
        action = self.as_asm.action_open_board_work()
        self.assertEqual(action['tag'], 'al_construction_request_work')
        self.assertNotIn('construction_board_readonly', action['context'])
        self.assertEqual(self.as_manager.action_board_step()['params']['tab'], 'cut')
        self.assertEqual(self.as_manager.action_board_form()['res_model'], REQUEST)

    def test_priority_orders_the_column(self):
        self.assertTrue(self._card(self.project_head).board_can_priority)
        self.assertFalse(self._card(self.keeper).board_can_priority)
        # Lo creado en esta misma transacción no se registra.
        self.env.flush_all()
        self.env.cr.precommit.run()
        self.as_head.with_context(tracking_disable=False).action_set_priority('3')
        self.env.flush_all()
        self.env.cr.precommit.run()
        self.env.invalidate_all()
        self.assertTrue(self.request.message_ids.tracking_value_ids.filtered(
            lambda v: v.field_id.name == 'priority'))

    def test_home_card(self):
        for user, part in ((self.manager, 'Tu parte: Corte'), (self.asm_head, 'Tu parte: Armado')):
            home = self.env[REQUEST].with_user(user).get_home_data()
            card = next(c for cards in home['columns'].values() for c in cards
                        if c['id'] == self.request.id)
            self.assertEqual((card['number'], card['part']), (self.request.name, part))
            self.assertNotIn('Armado', card['detail'])

    def test_menu(self):
        names = {name: self.env.ref('al_construction_planner_mrp_furniture.' + name).id for name in (
            'menu_mrp_requests', 'menu_mrp_requests_mine', 'menu_mrp_requests_board')}
        Menu = self.env['ir.ui.menu']
        menus = Menu.with_user(self.manager).load_web_menus(False)
        self.assertLessEqual(set(names.values()), set(menus))
        menus = Menu.with_user(self.worker).load_web_menus(False)
        self.assertNotIn(names['menu_mrp_requests_mine'], menus)
        self.assertIn(names['menu_mrp_requests_board'], menus)
        self.company.construction_global_order = False
        menus = Menu.with_user(self.manager).load_web_menus(False)
        self.assertFalse(set(names.values()) & set(menus))

    def test_board_reads_the_plan_once(self):
        """Más requerimientos no multiplican las lecturas del plan, y la
        memoria del tablero no cambia lo que muestra."""
        fields_ = ['board_plan_status', 'board_next', 'board_over_count', 'board_pct_qty',
                   'board_plan_qty', 'board_real_qty', 'board_content', 'board_plan']
        requests = self.request
        for _index in range(24):
            requests |= self.env[REQUEST].sudo().create({
                'project_id': self.request.project_id.id, 'plan_id': self.plan_126.id,
                'company_id': self.company.id, 'is_global': True,
                'space_task_ids': [Command.set(self.request.space_task_ids.ids)]})
        requests[1:]._load_plan_material()
        self.env.flush_all()
        self.env.invalidate_all()
        requests.with_user(self.manager).read(fields_)
        reads = []
        Line = type(self.env['construction.resource.plan.line'])
        search = Line.search

        def counted(model, *args, **kwargs):
            reads.append(1)
            return search(model, *args, **kwargs)
        self.env.invalidate_all()
        self.patch(Line, 'search', counted)
        values = requests.with_user(self.manager).read(fields_)
        self.assertLessEqual(len(reads), 4)
        self.assertEqual({v['board_plan_qty'] for v in values}, {7.0})


@tagged('post_install', '-at_install')
class TestPackage133Restructure(Package133):
    """M133-09: el piso 3 tiene el Dpto 301 (cocina y closet) y el 302 (cocina)."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        # Quien pidió (la jefatura de proyectos) tiene departamento y jefe.
        cls.chief = new_test_user(cls.env, 'm133_jefe', name='Gerencia (test)',
                                  groups='base.group_user')
        Employee = cls.env['hr.employee']
        boss = Employee.create({'name': 'Gerencia (test)', 'user_id': cls.chief.id,
                                'company_id': cls.company.id})
        area = cls.env['hr.department'].create({'name': 'Proyectos (test v133)',
                                                'manager_id': boss.id})
        Employee.create({'name': 'Jefatura (test)', 'user_id': cls.project_head.id,
                         'department_id': area.id, 'company_id': cls.company.id})

    def _plan_total(self, requests, stage='cut'):
        total = {}
        for request in requests.sudo():
            for by_product in request._plan_qty(stage).values():
                for product, qty in by_product.items():
                    total[product] = total.get(product, 0.0) + qty
        return total

    def _notices(self, request, text):
        # ``message_ids`` deja fuera las notificaciones.
        return self.env['mail.message'].search([
            ('model', '=', REQUEST), ('res_id', 'in', request.ids),
            ('message_type', '=', 'user_notification'), ('subject', 'ilike', text)])

    def _split(self, apartment='Dpto 302', user=None):
        spaces = self.request.space_task_ids.filtered(
            lambda s: s.construction_apartment_task_id.name == apartment)
        result = self.request.with_user(user or self.manager).action_split(
            spaces.ids, '2090-01-08', 'El metrado cambió')
        return self.env[REQUEST].browse(result['id'])

    def test_split(self):
        before = {stage: self._plan_total(self.request, stage) for stage in ('cut', 'assembly')}
        self.as_manager.action_row_set('cut', self.board.id, 9)
        self.request.sudo().priority = '2'
        level = self._space('Dpto 302')
        self.as_manager.action_row_add('cut', self.board.id, 1, level.id)
        orders = self.request.production_ids
        new = self._split()
        self.assertNotEqual(new.name, self.request.name)
        self.assertEqual((len(self.request.space_task_ids), len(new.space_task_ids)), (2, 1))
        self.assertEqual((new.user_id, new.priority, str(new.date_cut)),
                         (self.request.user_id, '2', '2090-01-08'))
        self.assertEqual(new.split_from_id, self.request)
        self.assertEqual(new.production_ids | self.request.production_ids, orders | new.production_ids)
        self.assertEqual(new.production_ids.construction_space_task_ids, new.space_task_ids)
        self.assertEqual(self.request.production_ids.construction_space_task_ids,
                         self.request.space_task_ids)
        self.assertEqual(new.production_ids.reference_ids.filtered(
            lambda r: r.name.startswith('RQF')), new.reference_id)
        for stage, total in before.items():
            self.assertEqual(self._plan_total(self.request | new, stage), total)
        # 7 del plan + 2 a mano: el 302 lleva sus 3 y lo de su nivel; lo demás se queda.
        self.assertEqual(new._stage_totals('cut'), {self.board: 4})
        self.assertEqual(self.request._stage_totals('cut'), {self.board: 6})
        self.assertEqual({self.request.analysis_state, new.analysis_state}, {'analysis'})
        self.assertEqual((new.cut_head_id, new.assembly_head_id), (self.manager, self.asm_head))

    def test_split_an_order_with_two_apartments(self):
        """Las cocinas iguales van en una orden: se divide."""
        kitchens = self.request._assembly_orders()
        kitchens[0].sudo().write({
            'construction_space_task_ids': [Command.set(
                kitchens.construction_space_task_ids.ids)], 'product_qty': 2})
        kitchens[1:].sudo().action_cancel()
        new = self._split()
        order = new.production_ids
        self.assertEqual((order.product_qty, kitchens[0].product_qty), (1, 1))
        self.assertEqual(order.construction_space_task_ids, new.space_task_ids)
        self.assertEqual(order.state, 'draft')
        self.assertEqual(sum(order.move_raw_ids.filtered(
            lambda m: m.product_id == self.screw).mapped('product_uom_qty')), 4)
        self.assertEqual(sum(kitchens[0].move_raw_ids.filtered(
            lambda m: m.product_id == self.screw).mapped('product_uom_qty')), 4)

    def test_both_go_on_after_splitting(self):
        new = self._split()
        for request in (self.request, new):
            request.with_user(self.manager).action_approve_and_request('2026-12-30')
            self.assertEqual(request.global_cut_id.state, 'confirmed')
            self.assertEqual(request.global_cut_id.construction_space_task_ids,
                             request.space_task_ids)

    def test_split_needs_a_part_and_a_reason(self):
        spaces = self.request.space_task_ids
        for ids, reason in (([], 'x'), (spaces.ids, 'x'), (spaces[:1].ids, ' ')):
            with self.assertRaises(UserError):
                self.as_manager.action_split(ids, '2090-01-08', reason)

    def test_who_and_when(self):
        for user, expected in ((self.manager, True), (self.project_head, True),
                               (self.asm_head, False), (self.keeper, False)):
            menu = self.request.with_user(user)._work_menu()
            self.assertEqual((menu['split'], menu['merge']), (expected, expected))
        with self.assertRaises(AccessError):
            self._split(user=self.asm_head)
        self.as_manager.action_approve_and_request('2026-12-30')
        self.assertFalse(self.as_manager._work_menu()['split'])
        with self.assertRaisesRegex(UserError, 'anula el pedido'):
            self._split()

    def test_open_request_is_withdrawn(self):
        self.as_manager.action_row_set('cut', self.board.id, 12)
        self.as_manager.action_approve_and_request('2026-12-30', 'Merma alta')
        self.assertEqual(self.request.analysis_state, 'pending')
        self._split()
        self.assertEqual(self.request.analysis_state, 'analysis')
        self.assertFalse(self.request.cut_pending_request)
        self.assertFalse(self.request.activity_ids.filtered(
            lambda a: a.user_id == self.project_head))

    def test_merge(self):
        total = self._plan_total(self.request)
        self.request.sudo().date_cut = '2090-02-01'
        new = self._split()
        new.sudo().priority = '3'
        panel = self.as_manager.get_merge_panel()
        self.assertEqual([o['id'] for o in panel['options']], [new.id])
        self.assertIn('3 muebles · fecha 08/01, la más próxima', panel['options'][0]['result'])
        name = new.name
        self.as_manager.action_merge(new.id, 'Se cortan juntos')
        self.assertEqual(len(self.request.space_task_ids), 3)
        self.assertEqual((new.state, new.board_stage, new.merged_into_id, new.name),
                         ('cancel', 'closed', self.request, name))
        self.assertEqual((str(self.request.date_cut), self.request.priority), ('2090-01-08', '3'))
        self.assertEqual(self._plan_total(self.request), total)
        self.assertEqual(self.request._stage_totals('cut'), {self.board: 7})
        self.assertEqual(self.request.production_ids.construction_space_task_ids,
                         self.request.space_task_ids)
        self.assertFalse(new.activity_ids)
        self.as_manager.action_approve_and_request('2026-12-30')
        self.assertEqual(self.request.global_cut_id.state, 'confirmed')
        self.assertFalse(self.as_manager.get_merge_panel()['options'])

    def test_notices(self):
        new = self._split()
        notice = self._notices(self.request, 'se partió')
        self.assertEqual(notice.subject, '%s · se partió' % self.request.name)
        self.assertEqual(notice.notified_partner_ids,
                         (self.project_head | self.chief).partner_id)
        for text in ('1 mueble del Dpto 302 pasa a %s, para el ' % new.name, '08/01/2090', 'Quedan 2',
                     'Motivo: El metrado cambió', 'Abrir %s' % new.name,
                     'request_id=%s' % new.id):
            self.assertIn(text, notice.body)
        self.as_head.action_merge(new.id, 'Se cortan juntos')
        notice = self._notices(new, 'se fusionó')
        self.assertEqual(notice.notified_partner_ids, self.chief.partner_id,
                         'quien hace la acción no recibe su aviso')
        self.assertIn('%s queda cancelado' % new.name, notice.body)

    def test_without_boss(self):
        self.env['hr.employee'].search([('user_id', '=', self.project_head.id)]).department_id = False
        self._split()
        self.assertEqual(self._notices(self.request, 'se partió').notified_partner_ids,
                         self.project_head.partner_id)
        self.assertTrue(self.request.message_ids.filtered(
            lambda m: 'Sin jefe registrado: solo se avisó a quien pidió.' in (m.body or '')))

    def test_settings_off(self):
        self.company.write({'construction_split_notify': False,
                            'construction_shortage_notify': False})
        self._stock(self.board, self.wh_cut, 0)
        new = self._split()
        self.as_manager.action_approve_and_request('2026-12-30')
        self.assertFalse(self._notices(self.request | new, '·'))
        self.assertTrue(self.request.event_ids.filtered(lambda e: e.name.startswith('Se partió')))

    def test_shortage_notice(self):
        self._stock(self.board, self.wh_cut, 0)
        self._stock(self.board, self.wh_asm, 50)
        self.as_manager.action_approve_and_request('2026-12-30')
        self.assertFalse(self._notices(self.request, 'falta material'),
                         'lo que cubre la otra planta no avisa')
        self.as_manager.action_cancel_cut()
        self._stock(self.board, self.wh_asm, 0)
        self.as_manager.action_request_cut('2026-12-30')
        notice = self._notices(self.request, 'falta material')
        self.assertEqual(notice.notified_partner_ids, (self.project_head | self.chief).partner_id)
        self.assertIn('Ninguna planta tiene 1 material y se pidió a Compras (%s):'
                      % self.request.shortage_purchase_ids[-1:].name, notice.body)
        self.assertIn(', 7 planchas', notice.body)


@tagged('post_install', '-at_install')
class TestScreens133(HttpCase, Package133):
    browser_size = '1366x768'

    def test_tour_restructure(self):
        self.manager.password = self.manager.login
        self.start_tour('/odoo', 'al_construction_package133_restructure',
                        login=self.manager.login)
        merged = self.env[REQUEST].search([('merged_into_id', '=', self.request.id)])
        self.assertEqual(merged.state, 'cancel')
        self.assertEqual(len(self.request.space_task_ids), 3)


# Las pruebas de los paquetes anteriores corren en sus propias clases.
for _class in (Package133, TestPackage133Work, TestPackage133Shortage, TestPackage133Split,
               TestPackage133Board, TestPackage133Restructure,
               TestScreens133):
    for _name in dir(test_package_131_e3.Heads131):
        if _name.startswith('test_') and callable(getattr(test_package_131_e3.Heads131, _name)):
            setattr(_class, _name, None)
