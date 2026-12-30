# -*- coding: utf-8 -*-
"""Paquete 1.34: del corte a la obra por etapas (M134-01 a M134-07).

Cadena de dos plantas de test_package_126_stage2 con despiece: 4 laterales
iguales (dos por cocina), una base y la puerta del closet, que es de solo
corte. Cada paso con su usuario; ningún administrador."""
from odoo import Command, fields
from odoo.exceptions import AccessError, UserError
from odoo.tests import Form, tagged

from .test_package_126_stage2 import Package126Flow

REQUEST = 'construction.manufacturing.request'


class Package134(Package126Flow):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.company.construction_packing_by = 'type'
        cls.site.user_id = cls.project_head

    def setUp(self):
        super().setUp()
        self.as_pieces = self.request.with_user(self.pieces_keeper)
        self.as_asm = self.request.with_user(self.keeper_asm)
        self.as_assembler = self.request.with_user(self.assembler)

    def _cut_with_breakdown(self):
        self._setup_breakdown()
        self._apply_breakdown()
        self._request_assembly()
        self.as_manager.action_request_cut()
        cut = self.request.global_cut_id
        cut.construction_exceed_state = 'ok'
        delivery = self._delivery().with_user(self.keeper)
        for row in delivery.get_prepare_data()['rows']:
            delivery.action_prepare_move(row['id'], True)
        delivery.action_deliver_to_cut()
        self.as_manager.action_cut_start()
        self.as_manager.action_cut_finish()

    def _packing(self):
        return self.as_pieces.get_pieces_screen()['packing']

    def _group(self, name):
        return next(g for g in self._packing()['groups'] if g['name'] == name)

    def _count_all(self, missing=0):
        """Todo completo, menos ``missing`` laterales."""
        for group in self._packing()['groups']:
            self.as_pieces.action_packing_all(group['id'])
        if missing:
            line = self._group('Lateral')['lines'][0]
            self.as_pieces.action_packing_count(line['id'], line['order'] - missing)

    def _packs(self, *names):
        return [p['id'] for g in self._packing()['groups'] if not names or g['name'] in names
                for p in g['packs']]

    def _send(self, missing=0):
        self._count_all(missing)
        self.as_pieces.action_packing_close()
        self.as_pieces.action_dispatch_packs(self._packs(), {'vehicle': 'ABC-123'})

    def _guide(self):
        return self.as_asm.get_arrival_screen()['packing']['guides'][0]

    def _confirm(self, **lines):
        """Recibe la guía; ``lines``: {tipo: {state, arrived…}}."""
        guide = self._guide()
        self.as_asm.action_confirm_packs(guide['id'], [
            dict({'pack_id': pack['id'], 'state': 'ok'}, **lines.get(group['name'], {}))
            for group in guide['groups'] for pack in group['packs']])

    def _row(self, unit):
        return next(r for r in self.as_assembler.get_assembly_screen()['units']
                    if r['id'] == unit.id)

    @property
    def kitchens(self):
        return self.request.unit_ids.filtered('needs_assembly')

    @property
    def closet(self):
        return self.request.unit_ids - self.kitchens


@tagged('post_install', '-at_install')
class TestPackage134Types(Package134):

    def test_new_text_asks_once(self):
        self._setup_breakdown()
        rows = self._piece_rows()
        rows[1][4] = '7.TAPA RARA X9'
        content = self._xlsx(pieces=rows)
        step = self.as_manager.breakdown_read('d.xlsx', content)
        types = step['types']
        self.assertEqual((types['pending'], types['unknown']), (1, 1))
        self.assertEqual((types['rows'][0]['text'], types['rows'][0]['known']),
                         ('7.TAPA RARA X9', False), 'lo que falta va primero')
        for method in ('breakdown_match', 'breakdown_review', 'breakdown_apply'):
            with self.assertRaises(UserError):
                getattr(self.as_manager, method)(step['load_id'])
        with self.assertRaises(UserError):
            self.as_manager.breakdown_types(step['load_id'], {types['rows'][0]['key']: 999999})
        created = self.as_manager.breakdown_create_type(step['load_id'], 'Tapa rara')
        types = self.as_manager.breakdown_types(
            step['load_id'], {types['rows'][0]['key']: created['id']})
        self.assertFalse(types['pending'])
        for item in step['unmatched']:
            self.as_manager.breakdown_assign(
                step['load_id'], item['key'], self._space('Dpto 301', 'Closet').id)
        self.as_manager.breakdown_confirm(
            step['load_id'], {'MELBL': self.board.id, 'D.BL': self.edge.id})
        self.as_manager.breakdown_apply(step['load_id'])
        self.assertIn('Tapa rara', self.request.piece_ids.piece_type_id.mapped('name'))
        again = self.as_manager.breakdown_read('d.xlsx', content)
        self.assertFalse(again['types']['unknown'], 'la segunda carga ya no pregunta')

    def test_other_names(self):
        door = self.env['construction.piece.type'].search([
            ('company_id', '=', self.company.id), ('name', '=', 'Puerta')])
        self._setup_breakdown()
        rows = self._piece_rows()
        rows[3][4] = 'Púerta  corte 45'
        step = self.as_manager.breakdown_read('d.xlsx', self._xlsx(pieces=rows))
        key = next(r['key'] for r in step['types']['rows'] if not r['known'])
        self.as_manager.breakdown_types(step['load_id'], {key: door.id})
        with self.assertRaises(AccessError):
            self.request.with_user(self.keeper).breakdown_types(step['load_id'], {key: door.id})
        with self.assertRaises(AccessError):
            door.with_user(self.keeper).name = 'Otra'


@tagged('post_install', '-at_install')
class TestPackage134Packing(Package134):

    def test_count_against_the_order(self):
        self._cut_with_breakdown()
        data = self.as_pieces.get_pieces_screen()
        packing = data['packing']
        self.assertFalse(packing['manual'])
        self.assertEqual({g['name']: g['order'] for g in packing['groups']},
                         {'Lateral': 4, 'Base': 1, 'Puerta': 1})
        self.assertEqual((packing['order'], packing['counted']), (6, 0))
        self.assertEqual(packing['why'], 'Faltan 3 tipos por contar')
        self.assertFalse(packing['can_close'])
        with self.assertRaises(UserError):
            self.as_pieces.action_packing_close()
        for user in (self.manager, self.project_head, self.assembler):
            with self.assertRaises(AccessError):
                self.request.with_user(user).action_packing_all(packing['groups'][0]['id'])

    def test_missing_piece_and_who_waits(self):
        self._cut_with_breakdown()
        self._count_all(missing=1)
        group = self._group('Lateral')
        self.assertEqual((group['state'], group['state_label'], group['counted']),
                         ('missing', 'Falta 1', 3))
        pending = group['pendings'][0]
        self.assertIn('1 lateral 1000 × 500 × 18', pending['text'])
        self.assertEqual({o['id'] for o in pending['options']}, set(self.kitchens.ids),
                         'solo los que llevan esa pieza')
        other = next(o['id'] for o in pending['options'] if o['id'] != pending['unit_id'])
        self.as_pieces.action_packing_waiting(pending['id'], other)
        self.assertEqual(self.request.pending_piece_ids.unit_id.id, other)
        with self.assertRaises(UserError):
            self.as_pieces.action_packing_waiting(pending['id'], self.closet.id)
        # Aparece antes de cerrar: se cuenta y deja de faltar.
        self.as_pieces.action_packing_count(group['lines'][0]['id'], 4)
        self.assertFalse(self.request.pending_piece_ids)

    def test_packs_add_up(self):
        self._cut_with_breakdown()
        self._count_all()
        group = self._group('Lateral')
        self.as_pieces.action_packing_add_pack(group['id'])
        packs = self._group('Lateral')['packs']
        self.assertEqual([p['qty'] for p in packs], [2, 2])
        self.as_pieces.action_packing_set_pack(packs[0]['id'], 1)
        self.assertEqual(self._packing()['why'], 'Lateral: 1 pieza sin bulto')
        self.as_pieces.action_packing_set_pack(packs[1]['id'], 3)
        self.assertTrue(self._packing()['can_close'])
        self.as_pieces.action_packing_close()
        self.assertEqual(set(self.request.unit_ids.mapped('state')), {'received'})
        event = self.as_manager.get_work_data()['progress']['events']
        self.assertIn('Packing cerrado', [e['name'] for e in event])
        # Contenido por medida y mueble, y etiqueta con lo que pide el paquete.
        contents = self.request.packing_group_ids.pack_ids.content_ids
        self.assertEqual(sum(contents.mapped('qty')), 6)
        self.assertFalse(contents.filtered(lambda c: not c.unit_id))
        label = self.request.packing_group_ids.filtered(
            lambda g: g.piece_type_id.name == 'Lateral').pack_ids[1]._label_values()[0]
        self.assertEqual((label['content'], label['pieces'], label['package']),
                         ('Lateral', '3 piezas', '2 de 2'))
        self.assertTrue(label['code'])
        html = self.env['ir.actions.report']._render_qweb_html(
            'al_construction_planner_mrp_furniture.report_piece_pack',
            self.request.packing_group_ids.pack_ids.ids)[0]
        self.assertIn(label['code'].encode(), html)
        self.as_pieces.action_packing_reopen()
        self.assertEqual(set(self.request.unit_ids.mapped('state')), {'cut'})

    def test_site_pieces_apart(self):
        self._cut_with_breakdown()
        self.as_pieces.action_packing_destination(self.closet.id, 'site')
        groups = self._packing()['groups']
        self.assertEqual({g['name'] for g in groups if g['destination'] == 'site'}, {'Puerta'})
        self.assertNotIn('Puerta', {g['name'] for g in groups if g['destination'] == 'assembly'})
        self._send()
        self.assertIn(self.closet.state, ('site', 'to_site'))
        self.assertEqual(set(self.kitchens.mapped('state')), {'dispatched'})
        with self.assertRaises(UserError):
            self.as_pieces.action_packing_reopen()

    def test_without_breakdown(self):
        self._cut()
        packing = self._packing()
        self.assertTrue(packing['manual'])
        self.assertFalse(packing['can_close'])
        lateral = next(t for t in packing['types'] if t['name'] == 'Lateral')
        self.as_pieces.action_packing_manual(
            {'piece_type_id': lateral['id'], 'destination': 'assembly', 'packs': 2})
        self.assertEqual(self._packing()['why'], 'Falta 1 tipo por completar')
        group = self._group('Lateral')
        self.as_pieces.action_packing_manual({'group_id': group['id'], 'pieces': 9})
        self.as_pieces.action_packing_close()
        packs = self._packs()
        self.as_pieces.action_dispatch_packs(packs[:1])
        self.assertEqual(set(self.request.unit_ids.mapped('state')), {'received'},
                         'cada mueble pasa cuando salen todos los bultos')
        self.as_pieces.action_dispatch_packs(packs[1:])
        self.assertEqual(set(self.request.unit_ids.mapped('state')), {'dispatched'})

    def test_by_unit_is_the_screen_of_today(self):
        self.company.construction_packing_by = 'unit'
        self._cut()
        self.assertFalse(self.as_pieces.get_pieces_screen()['packing'])
        self._dispatch()
        self.assertFalse(self.as_asm.get_arrival_screen()['packing'])
        self._arrive()
        self.assertEqual(set(self.kitchens.mapped('state')), {'arrived'})


@tagged('post_install', '-at_install')
class TestPackage134Arrival(Package134):

    def test_everything_arrives(self):
        self._cut_with_breakdown()
        self._send()
        guide = self._guide()
        figures = self.as_asm.get_arrival_preview(guide['id'], [])['figures']
        self.assertEqual({f['key']: f['count'] for f in figures if f['count']},
                         {'ready': 2, 'solo': 1})
        self._confirm()
        self.assertEqual(set(self.kitchens.mapped('state')), {'arrived'})
        self.assertEqual(self.closet.state, 'packed')
        self.assertFalse(self.request.pending_piece_ids)

    def test_one_piece_less(self):
        self._cut_with_breakdown()
        self._send()
        guide = self._guide()
        pack = next(g for g in guide['groups'] if g['name'] == 'Lateral')['packs'][0]
        lines = [{'pack_id': pack['id'], 'state': 'missing', 'arrived': 3}]
        preview = self.as_asm.get_arrival_preview(guide['id'], lines)
        self.assertEqual({f['key']: f['count'] for f in preview['figures'] if f['count']},
                         {'ready': 1, 'waiting': 1, 'solo': 1})
        self.assertEqual((preview['got'], preview['sent']), (5, 6))
        self._confirm(Lateral={'state': 'missing', 'arrived': 3})
        self.assertEqual(sorted(self.kitchens.mapped('state')), ['arrived', 'incomplete'])
        waiting = self.kitchens.filtered(lambda u: u.state == 'incomplete')
        self.assertEqual(self.request.pending_piece_ids.unit_id, waiting)
        self.assertTrue(self.request.activity_ids.filtered(
            lambda a: a.activity_type_id == self.env.ref(
                'al_construction_planner_mrp_furniture.mail_activity_arrival_difference')))
        self.assertEqual(self.request.board_stage, 'assembly',
                         'con la incidencia registrada el traslado se cierra')

    def test_damaged_asks_photo_or_note(self):
        self._cut_with_breakdown()
        self._send()
        with self.assertRaises(UserError):
            self._confirm(Base={'state': 'damaged', 'arrived': 0})
        self._confirm(Base={'state': 'damaged', 'arrived': 0, 'note': 'Golpe'})
        self.assertEqual(self.request.pending_piece_ids.kind, 'damaged')

    def test_two_trips(self):
        self._cut_with_breakdown()
        self._count_all()
        self.as_pieces.action_packing_close()
        self.as_pieces.action_dispatch_packs(self._packs('Lateral', 'Puerta'))
        self._confirm()
        base = self._unit('Cocina', 'Dpto 301')
        self.assertEqual(self._unit('Cocina', 'Dpto 302').state, 'arrived')
        self.assertNotEqual(base.state, 'arrived', 'su base no ha salido')
        self.as_pieces.action_dispatch_packs(self._packs('Base'))
        self._confirm()
        self.assertEqual(base.state, 'arrived')

    def test_missing_at_the_packing_is_not_asked_again(self):
        self._cut_with_breakdown()
        self._send(missing=1)
        self._confirm()
        self.assertEqual(len(self.request.pending_piece_ids), 1)
        self.assertEqual(sorted(self.kitchens.mapped('state')), ['arrived', 'incomplete'])


@tagged('post_install', '-at_install')
class TestPackage134Pending(Package134):

    def _waiting_unit(self, missing=1):
        self._cut_with_breakdown()
        self._send()
        self._confirm(Lateral={'state': 'missing', 'arrived': 4 - missing})
        return self.request.pending_piece_ids[:1].unit_id

    def test_start_and_do_not_close(self):
        unit = self._waiting_unit()
        row = self._row(unit)
        self.assertTrue(row['waiting'])
        self.assertFalse(row['blocked'])
        self.assertEqual(row['pendings'][0]['supply_label'], 'Sin pedir')
        self.as_assembler.action_assembly_set(unit.id, 'doing')
        with self.assertRaisesRegex(UserError, 'espera una pieza'):
            self.as_assembler.action_assembly_set(unit.id, 'done')
        with self.assertRaisesRegex(UserError, 'espera una pieza'):
            unit.production_id.button_mark_done()

    def test_replacement_travels_alone(self):
        unit = self._waiting_unit()
        self.as_assembler.action_assembly_set(unit.id, 'doing')
        pending = self.request.pending_piece_ids
        data = self.as_assembler.get_replacement_data(pending.ids)
        self.assertEqual((data['unit_ids'], data['pending_ids']), (unit.ids, pending.ids))
        order = self.env['mrp.production'].browse(self.as_assembler.action_request_complement(
            data['reason'], data['unit_ids'],
            [{'product_id': self.board.id, 'qty': 0.2}], None, data['note'], pending.ids,
            self.complement_motive.id))
        self.assertEqual(self._row(unit)['pendings'][0]['supply'], 'accept')
        self.request.with_user(self.manager).action_accept_complement(order.id)
        self.assertEqual(self._row(unit)['pendings'][0]['supply'], 'cut')
        delivery = self.request._stage_pickings('cut').filtered(
            lambda p: p.state != 'done').with_user(self.keeper)
        delivery.action_prepare_move(delivery.get_prepare_data()['rows'][0]['id'], True)
        delivery.action_deliver_to_cut()
        self.as_manager.action_cut_finish(production_id=order.id)
        self.assertEqual(unit.state, 'assembling', 'no vuelve a piezas cortadas')
        self.assertTrue(unit.assembly_start)
        self.assertTrue(self.as_pieces.get_pieces_screen()['replacements'])
        self.as_pieces.action_dispatch_replacements(pending.ids)
        row = self._row(unit)['pendings'][0]
        self.assertEqual(row['supply'], 'transit')
        self.assertTrue(row['document'])
        with self.assertRaises(AccessError):
            self.as_assembler.action_receive_pending(pending.id)
        self.as_asm.action_receive_pending(pending.id)
        self.assertEqual(self._row(unit)['pendings'][0]['supply'], 'received')
        self.assertTrue(self.request.activity_ids.filtered(
            lambda a: a.activity_type_id == self.env.ref(
                'al_construction_planner_mrp_furniture.mail_activity_piece_ready')))
        self.as_assembler.action_assembly_set(unit.id, 'done')
        self.assertEqual(unit.state, 'assembled')

    def test_found_piece(self):
        unit = self._waiting_unit()
        pending = self.request.pending_piece_ids
        with self.assertRaises(AccessError):
            self.as_assembler.action_found_pending(pending.id)
        self.as_asm.action_found_pending(pending.id)
        self.assertTrue(pending.found)
        self.assertEqual(pending.received_user_id, self.keeper_asm)
        self.assertEqual(unit.state, 'arrived')

    def test_two_pieces(self):
        unit = self._waiting_unit(missing=2)
        self.request.pending_piece_ids.unit_id = unit
        self.as_assembler.action_assembly_set(unit.id, 'doing')
        first, second = self.request.pending_piece_ids
        self.as_asm.action_found_pending(first.id)
        with self.assertRaises(UserError):
            self.as_assembler.action_assembly_set(unit.id, 'done')
        self.as_asm.action_found_pending(second.id)
        self.as_assembler.action_assembly_set(unit.id, 'done')

    def test_the_others_do_not_wait(self):
        unit = self._waiting_unit()
        other = self.kitchens - unit
        self.assertEqual(other.production_id, unit.production_id, 'misma orden')
        self.as_assembler.action_assembly_set(unit.id, 'doing')
        self.as_assembler.action_assembly_set(other.id, 'done')
        self._finish(other)
        self.assertEqual(other.state, 'stock')
        self.assertEqual(unit.state, 'assembling')

    def test_switch_off(self):
        unit = self._waiting_unit()
        self.company.construction_assemble_pending = False
        self.assertTrue(self._row(unit)['blocked'])
        with self.assertRaises(UserError):
            self.as_assembler.action_assembly_set(unit.id, 'doing')


@tagged('post_install', '-at_install')
class TestPackage134Finished(Package134):

    def _assembled(self):
        self._cut_with_breakdown()
        self._send()
        self._confirm()
        self._assemble_all()

    def test_pack_then_conform(self):
        self._assembled()
        unit = self.kitchens[0]
        with self.assertRaises(AccessError):
            self.as_asm.action_pack_finished(unit.id, 2)
        self.as_assembler.action_pack_finished(unit.id, 2)
        self.assertEqual((unit.state, len(unit.finished_package_ids)), ('packed', 2))
        self.assertNotEqual(unit.production_id.state, 'done')
        with self.assertRaises(AccessError):
            self.as_assembler.action_conform_finished(unit.ids)
        rows = {r['id']: r for r in self.as_asm.get_finished_screen()['units']}
        self.assertTrue(rows[unit.id]['can_conform'])
        self.assertEqual(rows[self.closet.id]['stage'], 'conform', 'solo corte: ya embalado')
        self.as_asm.action_conform_finished(unit.ids + self.closet.ids)
        self.assertEqual((unit.state, self.closet.state), ('stock', 'stock'))
        self.assertEqual(unit.production_id.state, 'done')
        html = self.env['ir.actions.report']._render_qweb_html(
            'al_construction_planner_mrp_furniture.report_finished_pack', unit.ids)[0]
        self.assertIn('2 de 2', html.decode())

    def test_observe(self):
        self._assembled()
        unit = self.kitchens[0]
        self.as_assembler.action_pack_finished(unit.id, 1)
        with self.assertRaises(UserError):
            self.as_asm.action_observe_finished(unit.id, ' ')
        self.as_asm.action_observe_finished(unit.id, 'Falta un tirador')
        self.assertEqual((unit.state, unit.observation), ('assembled', 'Falta un tirador'))
        self.assertFalse(unit.finished_package_ids)

    def test_same_person(self):
        self._assembled()
        unit = self.kitchens[0]
        self.assembler.group_ids |= self.keeper_asm.group_ids
        self.wh_asm.construction_keeper_id = self.keeper_asm
        self.as_assembler.action_pack_finished(unit.id, 1)
        unit.packed_user_id = self.keeper_asm
        with self.assertRaises(AccessError):
            self.as_asm.action_conform_finished(unit.ids)
        self.wh_asm.construction_keeper_id = False
        self.assertTrue(self.as_asm._can_conform(unit), 'planta sin almacenero')

    def test_without_conformity(self):
        self._assembled()
        self.company.construction_finished_conformity = False
        unit = self.kitchens[0]
        self.as_assembler.action_pack_finished(unit.id, 1)
        self.assertEqual(unit.state, 'stock')


@tagged('post_install', '-at_install')
class TestPackage134Site(Package134):

    def setUp(self):
        super().setUp()
        self.site_location = self.request._site_location()
        self.site_transit = self.env['stock.location'].create({
            'name': 'Tránsito a obra (test)', 'usage': 'transit', 'company_id': self.company.id})
        receipt = self.env['stock.picking.type'].create({
            'name': 'Recepción en obra (test)', 'code': 'incoming', 'sequence_code': 'ROB',
            'warehouse_id': self.wh_asm.id, 'default_location_src_id': self.site_transit.id,
            'default_location_dest_id': self.site_location.id})
        dispatch = self.env['stock.picking.type'].create({
            'name': 'Despacho a obra (test)', 'code': 'outgoing', 'sequence_code': 'DOB',
            'warehouse_id': self.wh_asm.id,
            'default_location_src_id': self.wh_asm.lot_stock_id.id,
            'default_location_dest_id': self.site_transit.id})
        self.env['stock.route'].create({
            'name': 'Obra (test)', 'warehouse_selectable': True,
            'warehouse_ids': [Command.set((self.wh_asm | self.wh_cut).ids)],
            'rule_ids': [Command.create({
                'name': 'Tránsito → obra', 'action': 'push', 'auto': 'manual',
                'location_src_id': self.site_transit.id,
                'location_dest_id': self.site_location.id, 'picking_type_id': receipt.id})]})
        (self.wh_asm | self.wh_cut).construction_dispatch_type_id = dispatch

    def _receipt(self, picking):
        return picking.move_ids.move_dest_ids.picking_id

    def test_from_dispatch_to_reception(self):
        self._cut_with_breakdown()
        self._send()
        self._confirm()
        self._assemble_all()
        self._finish()
        self.assertEqual(self.request.board_stage, 'assembly_packing')
        rows = self.as_assembler.get_finished_screen()['site_dispatch']
        self.assertEqual({r['name']: r['units'] for r in rows}, {'Dpto 301': 2, 'Dpto 302': 1})
        with self.assertRaises(AccessError):
            self.request.with_user(self.keeper).action_dispatch_site(self.request.unit_ids.ids)
        pickings = self.env['stock.picking'].browse(self.as_assembler.action_dispatch_site(
            self.request.unit_ids.ids, {'vehicle': 'ABC-123'}))
        self.assertEqual(len(pickings), 2, 'uno por departamento')
        self.assertEqual(set(self.request.unit_ids.mapped('state')), {'to_site'})
        self.assertEqual(self.request.board_stage, 'site_dispatch')
        for picking in pickings:
            receipt = self._receipt(picking)
            self.assertEqual(len(receipt), 1)
            self.assertEqual(receipt.construction_apartment_task_id,
                             picking.construction_apartment_task_id)
            receipt.button_validate()
        self.assertEqual(set(self.request.unit_ids.mapped('state')), {'site'})
        self.assertIn(self.request.board_stage, ('site', 'closed'))

    def test_partial_reception(self):
        self._cut_with_breakdown()
        self._send()
        self._confirm()
        self._assemble_all()
        self._finish()
        own = self.request.unit_ids.filtered(
            lambda u: u.task_id.construction_apartment_task_id.name == 'Dpto 301')
        picking = self.env['stock.picking'].browse(
            self.as_assembler.action_dispatch_site(own.ids))
        receipt = self._receipt(picking)
        late = receipt.move_ids[:1]
        for move in receipt.move_ids:
            move.quantity = 0 if move == late else move.product_uom_qty
            move.picked = move != late
        Form.from_action(self.env, receipt.button_validate()).save().process()
        missing = late.construction_site_unit_id
        self.assertEqual(missing.state, 'to_site')
        self.assertEqual((own - missing).state, 'site')
        self.assertTrue(self.request.activity_ids.filtered(
            lambda a: a.activity_type_id == self.env.ref(
                'al_construction_planner_mrp_furniture.mail_activity_site_shortage')))
        self._receipt(picking).filtered(lambda p: p.state != 'done').button_validate()
        self.assertEqual(missing.state, 'site')
        self.assertFalse(self.request.activity_ids.filtered(
            lambda a: a.activity_type_id == self.env.ref(
                'al_construction_planner_mrp_furniture.mail_activity_site_shortage')),
            'llegó todo: el aviso termina')


@tagged('post_install', '-at_install')
class TestPackage134Stages(Package134):

    def _stage(self, key):
        return self.env['construction.request.stage'].search([
            ('company_id', '=', self.company.id), ('key', '=', key)], limit=1)

    def test_every_stage_by_the_slowest_unit(self):
        """Una fila de la tabla de etapas por caso."""
        self.company.construction_packing_by = 'unit'
        self._cut()
        cases = [('cut', 'cut_packing'), ('received', 'cut_packing'), ('dispatched', 'transfer'),
                 ('arrived', 'assembly'), ('incomplete', 'assembly'), ('damaged', 'assembly'),
                 ('assembling', 'assembly'), ('assembled', 'assembly_packing'),
                 ('packed', 'assembly_packing'), ('stock', 'assembly_packing'),
                 ('to_site', 'site_dispatch')]
        slow, others = self.kitchens[0], self.request.unit_ids - self.kitchens[0]
        for state, key in cases:
            others.state = 'site'
            slow.state = state
            self.assertEqual(self.request.board_stage, key, state)
            self.assertEqual(self.request.board_stage_id.key, key, state)
        slow.state = 'dispatched'
        others[0].state = 'arrived'
        card = self.request.with_user(self.manager)
        card.invalidate_recordset()
        self.assertEqual(card.board_passed, '2 de 3 muebles recibidos')

    def test_rename_everywhere(self):
        self._stage('cut').name = 'Habilitado'
        self.as_manager.action_request_cut()
        self.assertEqual(self.request.board_stage_id.name, 'Habilitado')
        stages = self.as_manager.get_cut_data()['stages']
        self.assertIn('Habilitado', [s['name'] for s in stages])
        self.assertEqual([s['state'] for s in stages].count('current'), 1)
        titles = self.as_manager.get_home_data()['titles']
        self.assertIn('Habilitado · por pedir', [t['label'] for t in titles])

    def test_turn_off_a_packing(self):
        self._cut()
        self._stage('cut_packing').enabled = False
        self.assertEqual(self.request.board_stage_id.key, 'cut')
        with self.assertRaises(UserError):
            self._stage('cut').enabled = False
        with self.assertRaises(AccessError):
            self._stage('cut').with_user(self.keeper).name = 'Otra'

    def test_single_plant(self):
        for code in ('production', 'assembly'):
            stage = self.env['construction.stage']._by_code([code]).with_company(self.company)
            stage.production_picking_type_id = self.wh_cut.manu_type_id
        keys = self.env['construction.request.stage']._board_rows(self.company).mapped('key')
        self.assertNotIn('transfer', keys)
        self.assertEqual(len([k for k in keys if k.endswith('_packing')]), 1)

    def test_site_columns_fold(self):
        site = self._stage('site')
        self.assertTrue(site, 'las etapas de obra salen del catálogo')
        self.assertTrue(site.board_folded)
        self.assertFalse(site.with_context(construction_board_site=1).board_folded)

    def test_main_button_follows_the_stage(self):
        """El botón principal abre la pantalla de la etapa en que está."""
        self._cut()
        self.assertEqual(self.request._stage_screen(), ('Ver packing', 'pieces'))
        for state, label, screen in [
                ('dispatched', 'Recibir piezas', 'arrival'), ('arrived', 'Ver armado', 'assembly'),
                ('assembled', 'Ver packing', 'finished'), ('to_site', 'Ver despacho', 'finished')]:
            self.request.unit_ids.state = state
            main = self.as_manager.get_work_data()['work']['stages']['cut']['main']
            if state != 'to_site':
                self.assertEqual((main['label'], main['tag']),
                                 (label, 'al_construction_request_%s' % screen), state)
            card = self.request.with_user(self.manager)._home_card(self.request._step())
            self.assertEqual((card['button'], card['screen']), (label, screen), state)

    def test_received_request_waits_for_the_scheduled_stages(self):
        """Obra con etapas programadas: al recibir pasa a la primera de obra,
        no se cierra; sin programar, se cierra (M134-06, regla 4)."""
        self._cut()
        self.request.unit_ids.state = 'site'
        spaces, stages = self.request.space_task_ids, self.request._board_site_stages()
        spaces.construction_stage_ids.unlink()
        self.assertEqual(self.request.board_stage, 'closed')
        first, second = stages[0], stages[1]
        today = fields.Date.today()
        self.env['construction.space.stage'].create([{
            'space_task_id': space.id, 'stage': stage.code, 'date_start': today,
            'date_end': today} for space in spaces for stage in first | second])
        self.assertEqual(self.request.board_stage_id.stage_id, first)
        modules = self.env['project.task'].create([{
            'name': 'Módulo', 'project_id': self.request.project_id.id, 'parent_id': space.id,
            'construction_level': 'module', 'construction_unit_state': 'on_site'}
            for space in spaces])
        self.assertEqual(modules.construction_space_task_id, spaces)
        modules = modules.search([('construction_space_task_id', 'in', spaces.ids),
                                  ('construction_level', '=', 'module')])
        modules.filtered(lambda m: m.construction_space_task_id == spaces[0]) \
            .construction_unit_state = 'installed'
        self.assertEqual(self.request.board_stage_id.stage_id, first, 'falta instalar otros')
        text, done, total = self.request._board_passed()
        self.assertEqual((done, total), (1, len(spaces)), text)
        modules.construction_unit_state = 'installed'
        self.assertEqual(self.request.board_stage_id.stage_id, second)
        modules.construction_unit_state = 'delivered'
        self.assertEqual(self.request.board_stage, 'closed')

    def test_delivery_column(self):
        """La etapa de control del perfil: ejecutado todo y sin entregar."""
        profile = self.request.project_id.construction_profile_id or self.company.construction_profile_id
        delivery = self.env['construction.stage'].create({
            'name': 'Entrega (test)', 'code': 'handover_test', 'kind': 'control', 'sequence': 900})
        if profile:
            profile.stage_ids = [Command.link(delivery.id)]
        row = self.env['construction.request.stage'].search([
            ('company_id', '=', self.company.id), ('stage_id', '=', delivery.id)])
        self.assertEqual((row.key, row.kind), ('site', 'control'))
        self._cut()
        self.request.unit_ids.state = 'site'
        spaces = self.request.space_task_ids
        previous = self.request._board_site_stages()[-2]
        spaces.with_context(construction_current_stage_refresh=True).write({
            'construction_unit_state': 'installed', 'construction_current_stage': previous.code,
            'construction_current_stage_progress': 100})
        self.assertEqual(self.request.board_stage_id, row)
        spaces.with_context(construction_current_stage_refresh=True).write(
            {'construction_unit_state': 'delivered'})
        self.assertEqual(self.request.board_stage, 'closed')
