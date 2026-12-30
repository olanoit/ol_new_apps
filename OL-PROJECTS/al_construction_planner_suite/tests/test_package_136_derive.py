# -*- coding: utf-8 -*-
"""Paquete 1.36: el corte derivado a otra planta (M136-05) y las correcciones
de 1.35 (M136-07). Deriva el jefe de producción; los encargados, con y sin el
permiso, no son administradores."""
from odoo import Command
from odoo.exceptions import AccessError, UserError
from odoo.tests import HttpCase, tagged

from . import test_package_136

DERIVE = 'al_construction_planner_mrp_furniture.group_derive_cut'
REVIEW = 'al_construction_planner_mrp.mail_activity_manufacturing_request_review'


@tagged('post_install', '-at_install')
class TestPackage136Derive(test_package_136.Package136):

    def setUp(self):
        super().setUp()
        self.as_boss = self.request.with_user(self.boss)

    def _derive(self, user=None):
        self.request.with_user(user or self.boss).action_derive_cut(
            self.wh_asm.id, 'Puente cargado')

    def _plants(self, user=None):
        return self.request.with_user(user or self.manager)._work_plants()

    def test_who_derives(self):
        """Criterios 1 y 5."""
        self.assertTrue(self.as_boss._work_menu()['derive'])
        self.assertFalse(self.as_manager._work_menu()['derive'])
        for call in (lambda r: r.get_derive_data(),
                     lambda r: r.action_derive_cut(self.wh_asm.id, 'Porque sí')):
            with self.assertRaises(AccessError):
                call(self.as_manager)
        with self.assertRaises(UserError):
            self.as_manager.write({'cut_picking_type_id': self.cut_asm.id})
        self.manager.group_ids = [Command.link(self.env.ref(DERIVE).id)]
        self.assertTrue(self.as_manager._work_menu()['derive'])
        data = self.as_manager.get_derive_data()
        self.assertEqual({p['id']: (p['current'], p['is_assembly']) for p in data['plants']},
                         {self.wh_cut.id: (True, False), self.wh_asm.id: (False, True)})
        with self.assertRaisesRegex(UserError, 'motivo'):
            self.as_manager.action_derive_cut(self.wh_asm.id, '  ')
        with self.assertRaisesRegex(UserError, 'otra planta'):
            self.as_manager.action_derive_cut(self.wh_cut.id, 'La misma')
        self._derive(self.manager)
        self.assertEqual(self.request._stage_warehouse('cut'), self.wh_asm)

    def test_header_and_notices(self):
        """Criterios 2 y 3."""
        self._derive()
        cut = self._plants()[0]
        self.assertEqual((cut['text'], cut['strong']),
                         ('Corte: ', self.request._warehouse_name(self.wh_asm)))
        self.assertEqual(cut['chip'], 'Derivado de %s' % self.request._warehouse_name(self.wh_cut))
        self.assertTrue(self._activities(self.asm_head, REVIEW))
        self.assertFalse(self._activities(self.manager, REVIEW))
        self.assertIn(self.manager.partner_id, self._notified('el corte ya no es de'))
        self.assertTrue(self.request.message_ids.filtered(
            lambda m: 'Puente cargado' in (m.body or '')))
        # De vuelta al catálogo: sin etiqueta.
        self.as_boss.action_derive_cut(self.wh_cut.id, 'Se liberó la máquina')
        self.assertFalse(self.request.cut_picking_type_id)
        self.assertFalse(self.request.cut_origin_type_id)
        self.assertNotIn('chip', self._plants()[0])

    def test_stages_without_transfer(self):
        """La ruta sigue a la planta de corte: sin traslado ni el nombre de la
        planta anterior."""
        rows = self.env['construction.request.stage']._board_rows(self.company)
        transfer = rows.filtered(lambda r: r.key == 'transfer').name
        packing = rows.filtered(lambda r: r.key == 'cut_packing').name

        def names():
            return [stage['name'] for stage in self.as_manager._work_stages()]
        before = names()
        self.assertLessEqual({transfer, packing}, set(before))
        self._derive()
        self.assertNotIn(transfer, names())
        self.assertNotIn(packing, names())
        self.assertEqual(names()[2], 'Packing de piezas')
        self.as_boss.action_derive_cut(self.wh_cut.id, 'Se liberó la máquina')
        self.assertEqual(names(), before)

    def test_material_and_pieces_stay(self):
        """Criterios 4 y 6: hasta el armado, sin traslado de piezas."""
        self.wh_asm.construction_pieces_keeper_id = self.keeper_asm
        self.env['stock.quant']._update_available_quantity(
            self.board, self.wh_asm.lot_stock_id, 50)
        self._derive()
        self._setup_breakdown()
        self.env['stock.quant']._update_available_quantity(
            self.edge, self.wh_asm.lot_stock_id, 500)
        self.as_manager = self.as_asm_head
        self._apply_breakdown()
        self._request_assembly()
        self.as_asm_head.action_request_cut()
        cut = self.request.global_cut_id
        cut.construction_exceed_state = 'ok'
        self.assertEqual(cut.picking_type_id, self.cut_asm)
        delivery = self._delivery()
        self.assertEqual(delivery.picking_type_id.warehouse_id, self.wh_asm)
        self.assertFalse(self.as_boss._work_menu()['derive'])
        with self.assertRaisesRegex(UserError, 'ya pidió el material'):
            self._derive()
        delivery = delivery.with_user(self.keeper_asm)
        for row in delivery.get_prepare_data()['rows']:
            delivery.action_prepare_move(row['id'], True)
        delivery.action_deliver_to_cut()
        self.as_asm_head.action_cut_start()
        self.as_asm_head.action_cut_finish()
        self.as_pieces = self.request.with_user(self.keeper_asm)
        self._count_all()
        self.as_pieces.action_packing_close()
        self.assertEqual(set(self.kitchens.mapped('state')), {'arrived'})
        transits = self.request._construction_pickings().filtered(
            lambda p: 'transit' in (p.location_id.usage, p.location_dest_id.usage)
            and p.state != 'cancel')
        self.assertFalse(transits, 'no hay traslado entre plantas')
        unit = self.kitchens[:1]
        self.as_assembler.action_assembly_set(unit.id, 'doing')
        self.as_assembler.action_assembly_set(unit.id, 'done')
        self.assertEqual(unit.state, 'assembled')

    def test_cancelled_cut_can_derive_again(self):
        self._derive()
        self.env['stock.quant']._update_available_quantity(
            self.board, self.wh_asm.lot_stock_id, 50)
        self.as_asm_head.action_request_cut()
        self.assertFalse(self.as_boss._work_menu()['derive'])
        self.as_asm_head.action_cancel_cut()
        self.assertTrue(self.as_boss._work_menu()['derive'])
        self.as_boss.action_derive_cut(self.wh_cut.id, 'Vuelve')
        self.as_manager.action_request_cut()
        self.assertEqual(self.request.global_cut_id.picking_type_id.warehouse_id, self.wh_cut)

    def test_without_derive_as_before(self):
        self.assertEqual(self.request._cut_picking_type(), self.request._catalog_cut_type())
        self.assertFalse(self.request._pieces_stay())


@tagged('post_install', '-at_install')
class TestPackage136Fixes(test_package_136.Package136):

    def test_cut_text(self):
        """M136-07, criterio 1."""
        self.assertIn('plan', self.request._cut_consumption_text(15, 14))
        self.assertNotEqual(self.request._cut_consumption_text(15, 14),
                            '15.00 planchas · obra sin plan')
        self.request.sudo().plan_id = False
        self.assertEqual(self.request._cut_consumption_text(15, 0),
                         '15.00 planchas · obra sin plan')

    def test_packing_keeps_both_values(self):
        """M136-07, criterio 2, en el servidor."""
        self._cut()
        lateral = next(t for t in self._packing()['types'] if t['name'] == 'Lateral')
        self.as_pieces.action_packing_manual(
            {'piece_type_id': lateral['id'], 'destination': 'assembly'})
        group = self._group('Lateral')
        self.as_pieces.action_packing_manual({'group_id': group['id'], 'packs': 3})
        self.as_pieces.action_packing_manual({'group_id': group['id'], 'pieces': 21})
        self.as_pieces.action_packing_close()
        packs = self._group('Lateral')['packs']
        self.assertEqual((len(packs), sum(p['qty'] for p in packs)), (3, 21))

    def test_level_is_found_by_its_short_route(self):
        """M136-07, criterio 3."""
        space = self._space('Dpto 301')
        Task = self.env['project.task'].with_context(construction_short_route=True)
        name = Task.browse(space.id).display_name
        for part in ('Piso 3', 'Dpto 301', space.name):
            self.assertIn(part, name)
        found = Task.name_search('301 %s' % space.name[:4], [('project_id', '=', self.site.id)])
        self.assertIn(space.id, [row[0] for row in found])


@tagged('post_install', '-at_install')
class TestScreens136Packing(HttpCase):

    def test_screens(self):
        self.browser_js(
            '/web/tests?headless&loglevel=2&preset=desktop&timeout=20000'
            '&filter=@%s/request_136' % test_package_136.MODULE, '', '',
            login='admin', timeout=240, success_signal='[HOOT] Test suite succeeded')


for _name in dir(test_package_136.Package136):
    if _name.startswith('test_') and callable(getattr(test_package_136.Package136, _name, None)):
        for _class in (TestPackage136Derive, TestPackage136Fixes):
            if _name not in vars(_class):
                setattr(_class, _name, None)
