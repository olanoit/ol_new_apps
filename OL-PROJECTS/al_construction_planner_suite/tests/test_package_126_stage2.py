# -*- coding: utf-8 -*-
"""Paquete 1.26, entregas 2 y 3 (M126-06 a M126-14): del corte al almacén, el
despiece con su costo y los pedidos complementarios. Cadena de dos plantas con
tránsito (salida, recepción y entrega a producción), un usuario por rol."""
import base64
import io
import time

import openpyxl

from odoo import Command
from odoo.exceptions import AccessError, UserError
from odoo.tests import HttpCase, tagged

from .test_package_126_stage1 import TestPackage126Stage1


class Package126Flow(TestPackage126Stage1):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.company.internal_transit_location_id.active = True
        # El armado se abastece del corte por el tránsito.
        cls.wh_asm.resupply_wh_ids = [Command.link(cls.wh_cut.id)]
        route = cls.wh_asm.resupply_route_ids
        route.sequence = 0
        route.rule_ids.procure_method = 'make_to_order'
        cls.package_categ.route_ids = [Command.link(route.id)]
        cls.pieces_location = cls.env['stock.location'].create({
            'name': 'Piezas cortadas (test)', 'usage': 'internal',
            'location_id': cls.wh_cut.lot_stock_id.id})
        cls.wh_cut.construction_pieces_location_id = cls.pieces_location
        cls.pieces_keeper = cls.keeper.copy({'login': 'm126_piezas', 'name': 'Piezas (test)'})
        cls.wh_cut.construction_pieces_keeper_id = cls.pieces_keeper
        cls.assembler = cls.worker.copy({
            'login': 'm126_armado', 'name': 'Supervisor de armado (test)',
            'group_ids': [Command.set([cls.env.ref(
                'al_construction_planner_mrp_furniture.group_assembly_supervisor').id])]})
        for code, warehouse in (('production', cls.wh_cut), ('assembly', cls.wh_asm)):
            stage = cls.env['construction.stage']._by_code([code]).with_company(cls.company)
            stage.production_workcenter_id = cls.env['mrp.workcenter'].create(
                {'name': 'Centro %s (test)' % code, 'company_id': cls.company.id})
            stage.production_time_cycle = 30
        (cls.board | cls.screw | cls.hinge).categ_id.property_cost_method = 'average'
        cls.package_categ.property_cost_method = 'average'
        cls.complement_motive = cls.env['construction.production.reason'].create({
            'name': 'Falla de fabricación (test)', 'complement_reason': 'damaged', 'sequence': 0})

    def _order_cut(self):
        self.as_manager.action_request_cut()
        delivery = self._delivery().with_user(self.keeper)
        delivery.action_prepare_move(delivery.get_prepare_data()['rows'][0]['id'], True)
        delivery.action_deliver_to_cut()
        return self.request.global_cut_id

    def _cut(self, **kwargs):
        cut = self._order_cut()
        self.as_manager.action_cut_start()
        self.as_manager.action_cut_finish(**kwargs)
        return cut

    def _unit(self, name, apartment):
        return self.request.unit_ids.filtered(
            lambda u: u.task_id.name == name
            and u.task_id.construction_apartment_task_id.name == apartment)

    def _receive_all(self):
        as_keeper = self.request.with_user(self.pieces_keeper)
        for unit in self.request.unit_ids.filtered(lambda u: u.state == 'cut'):
            as_keeper.action_receive_piece(unit.id, 2)
        return as_keeper

    def _dispatch(self, site=True):
        as_keeper = self._receive_all()
        as_keeper.action_dispatch_pieces([
            {'unit_id': u.id, 'destination': 'assembly' if u.needs_assembly or not site
             else 'site'} for u in self.request.unit_ids if u.state == 'received'],
            {'vehicle': 'ABC-123'})

    def _arrive(self, **states):
        as_keeper = self.request.with_user(self.keeper_asm)
        units = self.request.unit_ids.filtered(lambda u: u.state == 'dispatched')
        as_keeper.action_confirm_arrival(units.out_picking_id[:1].id, [
            dict({'unit_id': u.id, 'state': 'ok'}, **states.get(str(u.id), {})) for u in units])
        return units

    def _assemble_all(self):
        as_assembler = self.request.with_user(self.assembler)
        for unit in self.request.unit_ids.filtered(lambda u: u.state == 'arrived'
                                                   and u.needs_assembly):
            as_assembler.action_assembly_set(unit.id, 'doing')
            as_assembler.action_assembly_set(unit.id, 'done')

    def _finish(self, units=None):
        """Embalar y dar la conformidad (paquete 1.34, M134-04)."""
        units = units or self.request.unit_ids.filtered(
            lambda u: u.state in ('assembled', 'packed'))
        for unit in units.filtered(lambda u: u.state == 'assembled'):
            self.request.with_user(self.assembler).action_pack_finished(unit.id, 1)
        self.request.with_user(self.keeper_asm).action_conform_finished(units.ids)

    def _request_assembly(self):
        self.as_manager.action_request_assembly(None, self._contracts())
        picking = self.request._stage_pickings('assembly')
        for move in picking.move_ids:
            move.quantity = move.product_uom_qty
            move.picked = True
        picking.button_validate()

    # ------------------------------------------------------------------
    # Despiece
    # ------------------------------------------------------------------
    def _xlsx(self, pieces=None, materials=None, drop=None):
        book = openpyxl.Workbook()
        sheet = book.active
        sheet.title = 'PIEZAS'
        sheet.append([c for c in ['Departamento', 'mueble', 'id_pieza', 'cantidad', 'tipo_pieza',
                                  'largo_mm', 'ancho_mm', 'espesor_mm', 'material_codigo',
                                  'canto_largo_1', 'area_m2'] if c != drop])
        for row in pieces if pieces is not None else self._piece_rows():
            sheet.append(row)
        other = book.create_sheet('materiales')
        other.append(['tipo', 'codigo', 'cantidad', 'unidad', 'descripcion', 'espesor_mm',
                      'merma_pct'])
        for row in materials if materials is not None else self._material_rows():
            other.append(row)
        stream = io.BytesIO()
        book.save(stream)
        return base64.b64encode(stream.getvalue()).decode()

    def _piece_rows(self):
        return [
            ['DPTO-0301', 'COCINA', 'P1', 2, 'Lateral', 1000, 500, 18, 'MELBL', 'D.BL', 0.5],
            ['301', 'C07', 'P2', 1, 'Base', 1000, 1000, 18, 'MELBL', '', 2.0],
            ['302', 'Cocina', 'P3', 2, 'Lateral', 1000, 500, 18, 'MELBL', '', 0.5],
            ['301', 'CL-04B', 'P4', 1, 'Puerta', 1000, 1000, 18, 'MELBL', 'D.BL', 1.0],
        ]

    def _material_rows(self):
        return [['Tablero', 'MELBL', 6.5, 'plancha', 'Melamina blanca v110', None, 7.04],
                ['Tapacanto', 'D.BL', 40, 'm', 'Canto blanco delgado 0.45', 0.45, None],
                ['Retazo', 'MELBL', 1, 'un', '', None, None]]

    def _setup_breakdown(self):
        self.company.construction_use_breakdown = True
        meter = self.env.ref('uom.product_uom_meter')
        self.edge = self.env['product.product'].create({
            'name': 'Canto blanco delgado 0.45x22 (test)', 'type': 'consu', 'is_storable': True,
            'uom_id': meter.id, 'standard_price': 0.5})
        self.edge.categ_id = self.board.categ_id
        self.env['stock.quant']._update_available_quantity(
            self.edge, self.wh_cut.lot_stock_id, 500)

    def _apply_breakdown(self, content=None):
        step = self.as_manager.breakdown_read('despiece.xlsx', content or self._xlsx())
        closet = self._space('Dpto 301', 'Closet')
        for item in step['unmatched']:
            step = self.as_manager.breakdown_assign(step['load_id'], item['key'], closet.id)
        self.assertTrue(step['can_next'], step)
        self.as_manager.breakdown_confirm(
            step['load_id'], {'MELBL': self.board.id, 'D.BL': self.edge.id})
        return self.as_manager.breakdown_apply(step['load_id'])


@tagged('post_install', '-at_install')
class TestPackage126Flow(Package126Flow):

    def test_pieces_leave_from_where_the_cut_leaves_them(self):
        """«Piezas cortadas» fuera de Existencias y ruta «de existencias o,
        si no hay, otra regla»: nada sale de otra ubicación ni en negativo."""
        self.pieces_location.location_id = self.wh_cut.view_location_id
        rules = self.wh_asm.resupply_route_ids.rule_ids
        rules.filtered(lambda r: r.location_src_id == self.wh_cut.lot_stock_id
                       ).procure_method = 'mts_else_mto'
        self._cut()
        self._dispatch()
        products = self.request.global_cut_id.move_finished_ids.product_id
        quants = self.env['stock.quant'].search([('product_id', 'in', products.ids)])
        self.assertFalse(quants.filtered(
            lambda q: q.quantity < 0 and q.location_id.usage in ('internal', 'transit')))
        self.assertFalse(quants.filtered(
            lambda q: q.location_id == self.pieces_location and q.quantity))
        self._arrive()
        self._request_assembly()
        self._assemble_all()
        self.assertEqual(set(self.request.unit_ids.filtered('needs_assembly').mapped('state')),
                         {'assembled'})

    # ------------------------------------------------------------------
    # M126-06
    # ------------------------------------------------------------------
    def test_cut_one_workorder_with_its_time(self):
        cut = self._order_cut()
        self.assertEqual(len(cut.workorder_ids), 1)
        self.assertEqual(cut.workorder_ids.duration_expected, 90)
        with self.assertRaises(AccessError):
            self.request.with_user(self.keeper).action_cut_start()
        self.as_manager.action_cut_start()
        data = self.as_manager.get_cut_data()
        self.assertTrue(data['running'])
        self.as_manager.action_cut_pause()
        self.assertFalse(self.as_manager.get_cut_data()['running'])
        self.as_manager.action_cut_start()
        self.assertEqual(len(cut.workorder_ids.time_ids), 2)
        self.as_manager.action_cut_finish()
        self.assertEqual(cut.state, 'done')
        self.assertTrue(all(cut.workorder_ids.time_ids.mapped('date_end')))
        self.assertEqual(set(self.request.unit_ids.mapped('state')), {'cut'})
        self.assertEqual(cut.move_finished_ids.location_dest_id, self.pieces_location)
        self.assertEqual(self.request.activity_ids.filtered(
            lambda a: a.summary == 'Recibir piezas').user_id, self.pieces_keeper)
        self.assertFalse(self.request.activity_ids.filtered(
            lambda a: a.summary == 'Iniciar corte'))
        self.assertEqual(self.request._step(), 3)

    def test_excess_pending_cuts_but_does_not_finish(self):
        self.company.construction_approval_engine = 'approvals'
        self.env['construction.approval.route'].search([]).active = False
        self.as_manager.action_material_set(self._line(self.board).id, 20)
        cut = self._order_cut()
        self.assertEqual(cut.construction_exceed_state, 'exceeded')
        self.as_manager.action_cut_start()
        self.assertTrue(self.as_manager.get_cut_data()['running'])
        with self.assertRaisesRegex(UserError, 'espera la aprobación'):
            self.as_manager.action_cut_finish()
        cut._construction_excess_approved('Merma alta', approver=self.project_head)
        self.as_manager.action_cut_finish()
        self.assertEqual(cut.state, 'done')

    def test_finish_with_remnants(self):
        self.board.uom_id = self.env['uom.uom'].create({
            'name': 'Plancha 2.15x2.44 (test126)', 'relative_factor': 5.246,
            'relative_uom_id': self.env.ref('uom.product_uom_square_meter').id,
            'construction_whole_sheet': True})
        location = self.env['stock.location'].create({
            'name': 'Retazos (test)', 'usage': 'internal',
            'location_id': self.wh_cut.lot_stock_id.id})
        self.wh_cut.construction_remnant_location_id = location
        self.as_manager.action_material_set(self._line(self.board).id, 6.4)
        cut = self._order_cut()
        cut.construction_exceed_state = 'ok'
        self.as_manager.action_cut_start()
        self.as_manager.action_cut_finish(remnants=[{'product_id': self.board.id, 'length_mm': 2000,
                                   'width_mm': 1000, 'qty': 1}])
        remnant = cut.move_finished_ids.filtered('construction_fixed_cost')
        self.assertEqual(remnant.location_dest_id, location)
        self.assertEqual(remnant.lot_ids.construction_length_mm, 2000)
        self.assertEqual(cut.state, 'done')

    # ------------------------------------------------------------------
    # M126-07 a M126-11
    # ------------------------------------------------------------------
    def test_dispatch_by_destination(self):
        self._cut()
        closet = self._unit('Closet', 'Dpto 301')
        kitchens = self.request.unit_ids - closet
        as_keeper = self.request.with_user(self.pieces_keeper)
        with self.assertRaises(UserError):
            as_keeper.action_dispatch_pieces([])
        with self.assertRaises(AccessError):
            self.as_manager.action_receive_piece(closet.id, 1)
        self._receive_all()
        with self.assertRaises(UserError):
            as_keeper.action_dispatch_pieces([{'unit_id': kitchens[0].id, 'destination': 'site'}])
        # Por partes: una cocina queda.
        as_keeper.action_dispatch_pieces([
            {'unit_id': kitchens[0].id, 'destination': 'assembly'},
            {'unit_id': closet.id, 'destination': 'site'}])
        self.assertEqual(kitchens[0].state, 'dispatched')
        self.assertEqual(closet.state, 'site')
        self.assertEqual(kitchens[1].state, 'received')
        self.assertNotEqual(kitchens[0].out_picking_id, closet.out_picking_id)
        self.assertEqual(closet.site_picking_id.state, 'done')
        self.assertEqual(closet.site_picking_id.move_ids.product_id, closet.production_id.product_id)
        self.assertEqual(kitchens[0].out_picking_id.location_dest_id.usage, 'transit')
        self.assertEqual(kitchens[0].out_picking_id.move_ids.quantity, 1)
        as_keeper.action_dispatch_pieces([
            {'unit_id': kitchens[1].id, 'destination': 'assembly'}])
        self.assertTrue(self.request.activity_ids.filtered(
            lambda a: a.summary == 'Muebles en camino a obra'))

    def test_whole_flow(self):
        self._request_assembly()
        cut = self._cut()
        self._dispatch(site=False)
        closet = self._unit('Closet', 'Dpto 301')
        self.assertEqual(len(self.request.unit_ids.out_picking_id), 1, 'una salida por destino')
        self.assertEqual(self.request._step(), 3)
        screen = self.request.with_user(self.keeper_asm).get_arrival_screen()
        self.assertEqual(len(screen['guides']), 1)
        self._arrive()
        # Paquete 1.34, M134-04: el de solo corte espera la conformidad.
        self.assertEqual(closet.state, 'packed')
        self.assertEqual(set((self.request.unit_ids - closet).mapped('state')), {'arrived'})
        self.assertEqual(self.request._step(), 4)
        self.assertEqual(self.env['stock.quant']._get_available_quantity(
            closet.production_id.product_id, self.wh_asm.lot_stock_id), 1)
        with self.assertRaises(AccessError):
            self.request.with_user(self.keeper).action_assembly_set(
                self._unit('Cocina', 'Dpto 301').id, 'doing')
        unit = self._unit('Cocina', 'Dpto 301')
        as_assembler = self.request.with_user(self.assembler)
        as_assembler.action_assembly_set(unit.id, 'doing')
        order = unit.production_id
        if order.workorder_ids:
            self.assertTrue(order.workorder_ids.time_ids)
        as_assembler.action_assembly_set(unit.id, 'done')
        # Se deshace antes de entrar al almacén.
        as_assembler.action_assembly_set(unit.id, 'doing')
        self.assertEqual(unit.state, 'assembling')
        as_assembler.action_assembly_set(unit.id, 'done')
        data = as_assembler.get_assembly_screen()
        self.assertEqual(data['contracts'][0]['name'], 'Contrata A (test)')
        self.assertTrue(data['accessories'][data['contracts'][0]['id']])
        # Una cocina primero: la orden de dos se parte.
        as_keeper = self.request.with_user(self.keeper_asm)
        with self.assertRaises(UserError):
            as_keeper.action_conform_finished([self._unit('Cocina', 'Dpto 302').id])
        self._finish(unit | closet)
        self.assertEqual(unit.state, 'stock')
        self.assertEqual(order.state, 'done')
        other = self._unit('Cocina', 'Dpto 302')
        self.assertNotEqual(other.production_id, order)
        self.assertEqual(other.production_id.construction_mrp_request_id, self.request)
        with self.assertRaises(UserError):
            as_assembler.action_assembly_set(unit.id, 'todo')
        as_assembler.action_assembly_set(other.id, 'doing')
        as_assembler.action_assembly_set(other.id, 'done')
        self._finish(other)
        self.assertEqual(self.request._step(), 5)
        self.assertEqual(other.production_id.state, 'done')
        self.assertEqual(self.request.state, 'done')
        self.assertTrue(self.request.activity_ids.filtered(
            lambda a: a.summary == 'Programar despacho a obra'))
        progress = self.request.with_user(self.project_head).get_work_data()['progress']
        self.assertIn(['En almacén u obra', '3 / 3'], progress['figures'])
        self.assertIn('Corte terminado', [e['name'] for e in progress['events']])
        # Nada queda en el tránsito ni en piezas cortadas.
        package = cut.product_id | cut.move_byproduct_ids.product_id
        for product in package:
            for location in (self.pieces_location, self.company.internal_transit_location_id):
                self.assertEqual(sum(self.env['stock.quant'].search([
                    ('product_id', '=', product.id), ('location_id', '=', location.id)]).mapped(
                        'quantity')), 0)

    def test_arrival_incidents(self):
        self._cut()
        self._dispatch()
        kitchen = self._unit('Cocina', 'Dpto 301')
        other = self._unit('Cocina', 'Dpto 302')
        with self.assertRaises(UserError):
            self._arrive(**{str(kitchen.id): {'state': 'damaged'}})
        self._arrive(**{str(kitchen.id): {'state': 'missing', 'counted': 1},
                        str(other.id): {'state': 'damaged', 'note': 'Esquina rota'}})
        self.assertEqual(kitchen.state, 'incomplete')
        self.assertEqual(kitchen.counted_count, 1)
        self.assertEqual(other.state, 'damaged')
        incidents = self.request.activity_ids.filtered(
            lambda a: a.summary == 'Piezas con incidencia')
        self.assertEqual(len(incidents), 2)
        self.assertEqual(incidents.user_id, self.manager)
        # Paquete 1.34, M134-07: se empieza con la pieza pendiente, no se cierra.
        as_assembler = self.request.with_user(self.assembler)
        as_assembler.action_assembly_set(kitchen.id, 'doing')
        with self.assertRaisesRegex(UserError, 'espera una pieza'):
            as_assembler.action_assembly_set(kitchen.id, 'done')
        self.company.construction_assemble_pending = False
        with self.assertRaisesRegex(UserError, 'todavía no se puede armar'):
            as_assembler.action_assembly_set(other.id, 'doing')

    # ------------------------------------------------------------------
    # M126-12
    # ------------------------------------------------------------------
    def test_breakdown_file_checks(self):
        self._setup_breakdown()
        read = self.as_manager.breakdown_read
        with self.assertRaisesRegex(UserError, 'debe ser Excel'):
            read('despiece.csv', self._xlsx())
        with self.assertRaisesRegex(UserError, 'ancho_mm'):
            read('d.xlsx', self._xlsx(pieces=[], drop='ancho_mm'))
        with self.assertRaises(AccessError):
            self.request.with_user(self.project_head).breakdown_read('d.xlsx', self._xlsx())
        rows = self._piece_rows()
        rows[0][6] = None
        step = read('d.xlsx', self._xlsx(pieces=rows))
        self.assertIn('Fila 2: falta ancho_mm', [e['text'] for e in step['errors']])
        self.assertFalse(step['can_next'])
        rows = self._piece_rows()
        rows[1][2] = 'P1'
        rows[2][8] = 'OTRO'
        texts = ' '.join(e['text'] for e in read('d.xlsx', self._xlsx(pieces=rows))['errors'])
        self.assertIn('ya está en la fila 2', texts)
        self.assertIn('OTRO', texts)
        step = read('d.xlsx', self._xlsx())
        self.assertTrue([w for w in step['warnings'] if '2 %' in w['text'] and w['rows'] == [3]])
        self.assertEqual([u['name'] for u in step['unmatched']], ['301 CL-04B'])
        # Paquete 1.27, M127-04: el mueble que no calza no detiene la carga.
        self.assertTrue(step['can_next'])
        step = self.as_manager.breakdown_assign(
            step['load_id'], step['unmatched'][0]['key'], self._space('Dpto 301', 'Closet').id)
        self.assertTrue(step['can_next'])
        self.assertEqual(step['spaces'], 3)
        self.assertFalse(self.request.piece_ids, 'nada se guarda hasta aplicar')

    def test_breakdown_matching_and_memory(self):
        self._setup_breakdown()
        step = self.as_manager.breakdown_read('d.xlsx', self._xlsx(materials=[
            *self._material_rows(), ['Tapacanto', 'G.HIG GLO', 14, 'm', 'zzqhigh gglozz', 1, 0]]))
        rows = {r['code']: r for r in self.as_manager.breakdown_match(step['load_id'])['rows']}
        self.assertEqual(rows['G.HIG GLO']['state'], 'none')
        self.assertEqual(self.as_manager.breakdown_match(step['load_id'])['rows'][0]['code'],
                         'G.HIG GLO')
        self.assertTrue(rows['D.BL']['options'])
        with self.assertRaises(UserError):
            self.as_manager.breakdown_review(step['load_id'])
        self._apply_breakdown()
        step = self.as_manager.breakdown_read('d.xlsx', self._xlsx())
        self.assertFalse(step['unmatched'], 'la asignación se recuerda en la obra')
        self.assertEqual({r['state'] for r in self.as_manager.breakdown_match(
            step['load_id'])['rows']}, {'confirmed'})

    def test_breakdown_apply(self):
        self._setup_breakdown()
        self.company.construction_breakdown_required = True
        with self.assertRaisesRegex(UserError, 'Falta cargar el despiece'):
            self.as_manager.action_request_cut()
        result = self._apply_breakdown()
        self.assertEqual(result, {'extra': [], 'less': []})
        self.assertEqual(self._line(self.board).qty, 6.5)
        self.assertEqual(self._line(self.edge).qty, 40)
        self.assertEqual(sum(self.request.piece_ids.mapped('qty')), 6)
        kitchen = self._space('Dpto 301')
        pieces = self.as_manager.get_pieces([kitchen.id])
        self.assertEqual(pieces['count'], 3)
        self.assertEqual(sum(r['area'] for r in pieces['rows']), 2.0)
        self.assertEqual(self.request.breakdown_remnants, 1)
        self.assertTrue(self.request.message_ids.attachment_ids)
        root = self.as_manager.get_work_data()
        self.assertEqual(root['breakdown']['pieces'], 6)
        self.as_manager.action_request_cut()
        self.assertEqual(self.request.cut_rule, 'area')

    def test_cost_by_area(self):
        self._setup_breakdown()
        self._apply_breakdown()
        closet = self._unit_product_average()
        self.as_manager.action_request_cut()
        cut = self.request.global_cut_id
        cut.construction_exceed_state = 'ok'
        delivery = self._delivery().with_user(self.keeper)
        for row in delivery.get_prepare_data()['rows']:
            delivery.action_prepare_move(row['id'], True)
        delivery.action_deliver_to_cut()
        self.as_manager.action_cut_start()
        self.as_manager.action_cut_finish()
        total = sum(cut.move_raw_ids.mapped('value')) + sum(
            wo._cal_cost() for wo in cut.workorder_ids)
        units = self.request.unit_ids
        self.assertAlmostEqual(sum(units.mapped('cost')), total, 1)
        self.assertEqual(set(units.mapped('cost_rule')), {'area'})
        # Áreas: cocina 301 = 2, cocina 302 = 1, closet = 1; canto: 2 m y 1 m.
        board = sum(cut.move_raw_ids.filtered(lambda m: m.product_id == self.board).mapped('value'))
        edge = sum(cut.move_raw_ids.filtered(lambda m: m.product_id == self.edge).mapped('value'))
        self.assertAlmostEqual(self._unit('Cocina', 'Dpto 302').cost, board / 4, 1)
        self.assertAlmostEqual(self._unit('Cocina', 'Dpto 301').cost, board / 2 + edge * 2 / 3, 1)
        closet_move = cut.move_finished_ids.filtered(lambda m: m.product_id == closet)
        self.assertAlmostEqual(closet_move.value, self._unit('Closet', 'Dpto 301').cost, 1)
        self.assertAlmostEqual(sum(cut.move_finished_ids.mapped('value')), total, 1)

    def _unit_product_average(self):
        closet = self.request._cut_only_orders().product_id
        closet.is_storable = True
        closet.categ_id = self.package_categ.copy({'name': 'Muebles (test)', 'route_ids': [Command.clear()]})
        closet.categ_id.property_cost_method = 'average'
        for product in self.request._assembly_orders().move_raw_ids.filtered(
                'bom_line_id.construction_intermediate').product_id:
            product.is_storable = True
        return closet

    def test_measured_spaces_ask_for_the_breakdown(self):
        self.company.construction_use_breakdown = True
        spaces = self.request.space_task_ids
        spaces[0].construction_measured = True
        self.assertFalse(self.request.activity_ids.filtered(
            lambda a: a.summary == 'Cargar despiece'))
        spaces.construction_measured = True
        self.assertEqual(self.request.activity_ids.filtered(
            lambda a: a.summary == 'Cargar despiece').user_id, self.manager)

    def test_second_breakdown_after_the_order(self):
        self._setup_breakdown()
        self._apply_breakdown()
        self.as_manager.action_request_cut()
        result = self._apply_breakdown(self._xlsx(materials=[
            ['Tablero', 'MELBL', 8.5, 'plancha', '', None, 0],
            ['Tapacanto', 'D.BL', 30, 'm', '', 0.45, 0]]))
        self.assertEqual([(r['product_id'], r['qty']) for r in result['extra']],
                         [(self.board.id, 2.0)])
        self.assertEqual([(r['product_id'], r['qty'], r['returned']) for r in result['less']],
                         [(self.edge.id, 10.0, False)])
        self.assertEqual(self._delivery().move_ids.filtered(
            lambda m: m.product_id == self.edge).product_uom_qty, 30)

    def test_two_thousand_pieces(self):
        self._setup_breakdown()
        self._apply_breakdown()
        kitchen = self._space('Dpto 301')
        self.env['construction.breakdown.piece'].create([{
            'request_id': self.request.id, 'task_id': kitchen.id, 'piece_ref': 'V%s' % n,
            'piece_type': 'Lateral', 'length_mm': 500 + n % 300, 'width_mm': 400,
            'thickness_mm': 18, 'product_id': self.board.id, 'area_m2': 0.2} for n in range(2000)])
        self.env.flush_all()
        self.env.invalidate_all()
        start = time.monotonic()
        self.as_manager.get_work_data()
        self.as_manager.get_pieces([kitchen.id])
        self.assertLess(time.monotonic() - start, 2.0)

    # ------------------------------------------------------------------
    # M126-14
    # ------------------------------------------------------------------
    def test_complement_needs_its_data(self):
        self._order_cut()
        unit = self._unit('Cocina', 'Dpto 302')
        material = [{'product_id': self.board.id, 'qty': 0.2}]
        for args in (('', unit.ids, material), ('damaged', [], material),
                     ('damaged', unit.ids, []), ('other', unit.ids, material)):
            with self.assertRaises(UserError):
                self.as_manager.action_request_complement(
                    *args, reason_id=self.complement_motive.id)
        with self.assertRaisesRegex(UserError, 'motivo de fabricación'):
            self.as_manager.action_request_complement('damaged', unit.ids, material)
        with self.assertRaises(AccessError):
            self.request.with_user(self.keeper).action_request_complement(
                'damaged', unit.ids, material)

    def test_complement_for_an_assembly_unit(self):
        self._request_assembly()
        self._cut()
        self._dispatch()
        unit = self._unit('Cocina', 'Dpto 302')
        self._arrive(**{str(unit.id): {'state': 'damaged', 'note': 'Golpe'}})
        order = self.env['mrp.production'].browse(self.as_manager.action_request_complement(
            'damaged', unit.ids, [{'product_id': self.board.id, 'qty': 0.2}], note='Urgente',
            reason_id=self.complement_motive.id))
        self.assertEqual(order.construction_mrp_request_id, self.request)
        self.assertEqual(order.construction_exceed_state, 'ok', 'paquete 1.36, M136-03')
        self.assertFalse(self.request.activity_ids.filtered(
            lambda a: a.summary == 'Piezas con incidencia'))
        delivery = self.request._stage_pickings('cut').filtered(lambda p: p.state != 'done')
        self.assertEqual(len(delivery), 1)
        self.assertEqual(delivery.activity_ids.user_id, self.keeper)
        as_keeper = delivery.with_user(self.keeper)
        as_keeper.action_prepare_move(as_keeper.get_prepare_data()['rows'][0]['id'], True)
        as_keeper.action_deliver_to_cut()
        self.as_manager.action_cut_finish(production_id=order.id)
        self.assertEqual(order.state, 'done')
        self.assertTrue(unit.cost_complement)
        # Paquete 1.34, M134-07: la pieza viaja aparte, el mueble no retrocede.
        self.assertEqual(unit.state, 'damaged')
        pending = unit.request_id.pending_piece_ids
        self.request.with_user(self.pieces_keeper).action_dispatch_replacements(pending.ids)
        self.assertEqual(pending._supply(), 'transit')
        self.request.with_user(self.keeper_asm).action_receive_pending(pending[:1].id)
        self.assertEqual(unit.state, 'arrived')
        self._assemble_all()
        self._finish()
        self.assertEqual(unit.state, 'stock')
        # El paquete repuesto se consumió con su mueble.
        package = order.product_id
        self.assertEqual(sum(self.env['stock.quant'].search([
            ('product_id', '=', package.id),
            ('location_id.usage', 'in', ('internal', 'transit'))]).mapped('quantity')), 0)

    def test_complement_for_a_cut_only_unit(self):
        closet_product = self.request._cut_only_orders().product_id
        closet_product.is_storable = True
        self._cut()
        unit = self._unit('Closet', 'Dpto 301')
        order = self.env['mrp.production'].browse(self.as_manager.action_request_complement(
            'customer', unit.ids, [{'product_id': self.board.id, 'qty': 1}],
            reason_id=self.complement_motive.id))
        delivery = self.request._stage_pickings('cut').filtered(
            lambda p: p.state != 'done').with_user(self.keeper)
        delivery.action_prepare_move(delivery.get_prepare_data()['rows'][0]['id'], True)
        delivery.action_deliver_to_cut()
        self.as_manager.action_cut_finish(production_id=order.id)
        self.assertAlmostEqual(unit.cost_complement, sum(order.move_raw_ids.mapped('value'))
                               + sum(w._cal_cost() for w in order.workorder_ids), 2)
        self.assertEqual(self.env['stock.quant']._get_available_quantity(
            closet_product, self.pieces_location), 1)

    # ------------------------------------------------------------------
    # Etiquetas y hojas
    # ------------------------------------------------------------------
    def test_prints(self):
        self._request_assembly()
        self._cut()
        self._receive_all()
        labels = self.request.unit_ids._label_values()
        self.assertEqual(len(labels), 6)
        self.assertIn('bulto 1 de 2', [label['package'] for label in labels])
        Report = self.env['ir.actions.report']
        html = Report._render_qweb_html(
            'al_construction_planner_mrp_furniture.report_package_label', self.request.unit_ids.ids)[0]
        self.assertIn(b'bulto 2 de 2', html)
        html = Report._render_qweb_html(
            'al_construction_planner_mrp_furniture.report_contract_sheet', self.request.contract_ids.ids)[0]
        self.assertIn('Contrata A (test)'.encode(), html)
        html = Report._render_qweb_html(
            'al_construction_planner_mrp_furniture.report_prepare_list', self._delivery().ids)[0]
        self.assertNotIn(b'V110-MEL', html)

    def test_piece_costing(self):
        if 'piece_costing_default' not in self.env['stock.picking.type']._fields:
            self.skipTest('sin al_mrp_piece_costing')
        self._setup_breakdown()
        self.wh_cut.manu_type_id.piece_costing_default = True
        # Categoría sin rutas: la pieza toma las de su paquete.
        categ = self.package_categ.copy({'name': 'Piezas (test)', 'route_ids': False})
        self.company.construction_breakdown_categ_id = categ
        self._apply_breakdown()
        pieces = self.request.piece_ids.piece_product_id
        self.assertEqual(len(pieces), 4)
        self.assertTrue(all(p.default_code.endswith(('P1', 'P2', 'P3', 'P4')) for p in pieces))
        self._request_assembly()
        self.as_manager.action_request_cut()
        cut = self.request.global_cut_id
        self.assertEqual(self.request.cut_rule, 'piece')
        self.assertEqual(cut.move_finished_ids.product_id, pieces)
        cut.construction_exceed_state = 'ok'
        delivery = self._delivery().with_user(self.keeper)
        for row in delivery.get_prepare_data()['rows']:
            delivery.action_prepare_move(row['id'], True)
        delivery.action_deliver_to_cut()
        self.as_manager.action_cut_finish()
        total = sum(cut.move_raw_ids.mapped('value')) + sum(
            wo._cal_cost() for wo in cut.workorder_ids)
        self.assertAlmostEqual(sum(self.request.unit_ids.mapped('cost')), total, 1)
        chain = self.request._levels(self.request._piece_moves(
            self.request._assembly_orders()[:1])[:1])
        self.assertEqual(len(chain), 3, 'salida, recepción y entrega a producción')
        self._dispatch(site=False)
        self._arrive()
        self._assemble_all()
        self._finish()
        self.assertEqual(self.request.state, 'done')


@tagged('post_install', '-at_install')
class TestScreens126Flow(HttpCase, Package126Flow):
    """Pantallas 7 a 19, cada una con su rol, en la tablet del almacén."""
    browser_size = '1280x800'

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        for user in (cls.manager | cls.keeper | cls.keeper_asm | cls.pieces_keeper
                     | cls.assembler | cls.project_head):
            user.password = user.login

    def _tour(self, name, login):
        self.start_tour('/odoo', 'al_construction_package126_%s' % name, login=login)

    def test_tour_flow(self):
        self._request_assembly()
        self._order_cut()
        self._tour('cut', 'm126_planta')
        self._tour('pieces', 'm126_piezas')
        self._tour('arrival', 'm126_almacen_b')
        self._tour('assembly', 'm126_armado')
        # Sin conformidad: quien embala no puede darla y el recorrido es de una persona.
        self.company.construction_finished_conformity = False
        self._tour('finished', 'm126_almacen_b')
        self.assertEqual(set(self.request.unit_ids.filtered('needs_assembly').mapped('state')),
                         {'stock'})
        self._tour('progress', 'm126_jefatura')

    def test_tour_breakdown(self):
        self._setup_breakdown()
        self.company.construction_breakdown_required = True
        self.env['ir.attachment'].create({
            'name': 'm126_tour.xlsx', 'datas': self._xlsx(), 'public': True})
        self._tour('breakdown', 'm126_planta')
        self.assertEqual(sum(self.request.piece_ids.mapped('qty')), 6)

    def test_tour_complement(self):
        self._order_cut()
        self._tour('complement', 'm126_planta')
        self.assertEqual(len(self.request.complement_ids), 1)
        self.assertEqual(self.request.complement_ids.construction_complement_reason, 'damaged')


for _cls, _base in ((Package126Flow, TestPackage126Stage1), (TestPackage126Flow, Package126Flow),
                    (TestScreens126Flow, Package126Flow)):
    for _name in dir(_base):
        if _name.startswith('test_') and callable(getattr(_base, _name, None)) \
                and _name not in vars(_cls):
            setattr(_cls, _name, None)
