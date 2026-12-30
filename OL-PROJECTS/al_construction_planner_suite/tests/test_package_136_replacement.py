# -*- coding: utf-8 -*-
"""Paquete 1.36, M136-01: reposición de piezas desde la obra con la aprobación
del encargado de la planta. La pide el supervisor de obra, sin Fabricación; los
encargados no son administradores."""
from odoo import Command
from odoo.exceptions import AccessError, UserError
from odoo.tests import Form, HttpCase, new_test_user, tagged

from . import test_package_136

REQUESTER = 'al_construction_material_request.group_construction_requester'
REVIEW = 'al_construction_planner_mrp_request.mail_activity_replacement_review'
PREPARE = 'al_construction_planner_mrp_furniture.mail_activity_prepare_material'


class Replacement136(test_package_136.Package136):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.asker = new_test_user(
            cls.env, 'm136_residente', name='Residente (test)', groups=REQUESTER)
        cls.site.user_id = cls.project_head
        cls.wh_asm.manufacture_steps = 'pbm'
        cls.urgent.write({
            'default_location_src_id': cls.wh_asm.pbm_loc_id.id or cls.urgent.default_location_src_id.id})
        cls.company.construction_replacement_type_id = cls.urgent
        cls.edge = cls.env['product.product'].create({
            'name': 'Canto delgado (test v136)', 'is_storable': True,
            'uom_id': cls.env.ref('uom.product_uom_meter').id})

    def _new(self, **vals):
        return self.env['construction.replacement.request'].with_user(self.asker).create(dict({
            'project_id': self.site.id, 'reason_id': self.failure.id,
            'reason_note': 'Se rajó al descargar.'}, **vals))

    def _with_pieces(self):
        self._setup_breakdown()
        self._apply_breakdown()
        self._request_assembly()
        self.as_manager.action_request_cut()
        unit = self.kitchens[:1]
        self.assertTrue(unit)
        replacement = self._new(task_id=unit.task_id.id)
        rows = replacement.get_breakdown_rows()['rows']
        # Marcadas al revés: quedan en el orden del despiece.
        replacement.action_add_breakdown_pieces({str(row['id']): 1 for row in rows[1::-1]})
        return replacement, unit, rows

    def _posted(self, replacement, text):
        messages = replacement.sudo().message_ids.filtered(lambda m: text in (m.body or ''))
        self.assertTrue(messages, text)
        return messages[:1].notified_partner_ids


@tagged('post_install', '-at_install')
class TestPackage136Replacement(Replacement136):

    def test_pieces_from_the_breakdown(self):
        """Criterio 1."""
        replacement, unit, rows = self._with_pieces()
        self.assertFalse(self.asker.has_group('mrp.group_mrp_user'))
        self.assertEqual(replacement.mode, 'pieces')
        self.assertEqual(replacement.manufacturing_request_name, self.request.name)
        own = self.request.piece_ids.filtered(lambda p: p.task_id == unit.task_id)
        self.assertEqual(sum(row['qty'] for row in rows), sum(own.mapped('qty')))
        self.assertEqual(replacement.piece_ids.mapped('name'), [r['name'] for r in rows[:2]])
        self.assertEqual(replacement.piece_ids.mapped('size'), [r['size'] for r in rows[:2]])
        self.assertEqual(set(replacement.piece_ids.mapped('from_breakdown')), {True})
        self.assertTrue(all(replacement.piece_ids.mapped('product_id')))
        with self.assertRaisesRegex(UserError, 'el mueble tiene'):
            replacement.action_add_breakdown_pieces({str(rows[0]['id']): 999})
        foreign = self.request.piece_ids.filtered(lambda p: p.task_id != unit.task_id)[:1]
        with self.assertRaisesRegex(UserError, 'no es de este mueble'):
            replacement.action_add_breakdown_pieces({str(foreign.id): 1})

    def test_required_level(self):
        """Criterio 2."""
        space = self._space('Dpto 301')
        self.assertEqual(self.site.construction_replacement_level, 'furniture')
        self.assertEqual(self._new(task_id=space.id).task_levels, ['furniture', 'space'],
                         'sin muebles en el alcance, el ambiente ocupa su lugar')
        furniture = self.env['project.task'].create({
            'name': 'Mueble (test v136)', 'project_id': self.site.id,
            'construction_level': 'furniture', 'parent_id': space.id})
        with self.assertRaisesRegex(UserError, 'se pide por'):
            self._new(task_id=space.id)
        self.assertEqual(self._new(task_id=furniture.id).task_levels, ['furniture'])
        self.site.construction_replacement_level = 'space'
        self.assertEqual(self._new(task_id=space.id).task_levels, ['space', 'furniture'])
        module = self.env['project.task'].create({
            'name': 'Módulo (test v136)', 'project_id': self.site.id,
            'construction_level': 'module', 'parent_id': furniture.id})
        for level in ('furniture', 'space', 'apartment'):
            self.site.construction_replacement_level = level
            with self.assertRaises(UserError):
                self._new(task_id=module.id)
        self.assertEqual(self._new(
            task_id=space.construction_apartment_task_id.id).task_levels[0], 'apartment')
        options = dict(self.site.construction_replacement_level_options)
        self.assertIn('furniture', options)
        self.assertNotIn('module', options)

    def test_submit_approve_and_dispatch(self):
        """Criterios 3 a 6."""
        replacement, unit, _rows = self._with_pieces()
        notified = (self.project_head | self.supervisor).partner_id
        replacement.action_submit()
        self.assertEqual(replacement.state, 'to_approve')
        self.assertFalse(replacement.sudo().production_id)
        review = replacement.sudo().activity_ids
        self.assertEqual((review.activity_type_id, review.user_id),
                         (self.env.ref(REVIEW), self.asm_head))
        self.assertLessEqual(notified, self._posted(replacement, 'Enviada a la planta'))
        self.assertIn(self.wh_asm.name, replacement.approval_text)
        with self.assertRaisesRegex(UserError, 'no se cambia'):
            replacement.reason_note = 'Otra cosa'
        with self.assertRaisesRegex(UserError, 'no se cambian'):
            replacement.piece_ids[:1].qty = 5
        # El encargado de la otra planta y quien pidió no la aprueban.
        materials = [{'product_id': self.board.id, 'qty': 1}, {'product_id': self.edge.id, 'qty': 6}]
        for user in (self.manager, self.asker):
            with self.assertRaises(AccessError):
                replacement.with_user(user).action_approve(materials)
            with self.assertRaises(AccessError):
                replacement.with_user(user).action_reject('No')
        self.assertFalse(replacement.with_user(self.manager).can_approve)
        as_head = replacement.with_user(self.asm_head)
        self.assertTrue(as_head.can_approve)
        data = as_head.get_approval_data()
        self.assertTrue(data['needs_material'])
        self.assertEqual(data['plant'], self.wh_asm.name)
        self.assertIn(self.board.id, [row['product_id'] for row in data['materials']])
        self.assertTrue(as_head.search_replacement_material('melamina'))
        with self.assertRaisesRegex(UserError, 'material'):
            as_head.action_approve([])
        as_head.action_approve(materials, '2027-01-05', 'Con filo rosado')
        order = replacement.sudo().production_id
        self.assertEqual((order.state, order.picking_type_id, order.user_id),
                         ('confirmed', self.urgent, self.asm_head))
        self.assertEqual((order.construction_reason_id, order.project_id),
                         (self.failure, self.site))
        self.assertEqual(order.product_id, self.request._unit_base_product(unit))
        self.assertEqual({m.product_id: m.product_uom_qty for m in order.move_raw_ids},
                         {self.board: 1, self.edge: 6})
        delivery = order.picking_ids
        self.assertEqual(delivery.picking_type_id.warehouse_id, self.wh_asm)
        self.assertEqual(delivery.activity_ids.activity_type_id, self.env.ref(PREPARE))
        self.assertEqual(delivery.activity_ids.user_id, self.keeper_asm)
        self.assertEqual(replacement.state, 'requested')
        self.assertFalse(replacement.sudo().activity_ids)
        self.assertLessEqual(notified | self.asker.partner_id,
                             self._posted(replacement, 'Aprobada por'))
        with self.assertRaisesRegex(UserError, 'ya se resolvió'):
            as_head.action_approve(materials)
        with self.assertRaisesRegex(UserError, 'ya la aprobó'):
            replacement.action_cancel()
        for product in (self.board, self.edge):
            self.env['stock.quant']._update_available_quantity(
                product, self.wh_asm.lot_stock_id, 10)
        delivery.action_assign()
        delivery.button_validate()
        order.qty_producing = 1
        order.move_raw_ids.picked = True
        order.button_mark_done()
        picking = replacement.sudo().picking_id
        self.assertEqual(replacement.state, 'dispatched')
        self.assertEqual(picking.move_ids.product_id, order.product_id)
        self.assertLessEqual(notified, self._posted(replacement, 'sale a la obra'))
        picking.move_ids.picked = True
        picking.button_validate()
        self.assertEqual(replacement.state, 'done')
        self.assertLessEqual(notified, self._posted(replacement, 'Recibida en obra'))

    def test_reject_and_cancel(self):
        """Criterio 7."""
        replacement = self._with_pieces()[0]
        replacement.action_submit()
        as_head = replacement.with_user(self.asm_head)
        with self.assertRaisesRegex(UserError, 'motivo'):
            as_head.action_reject('  ')
        as_head.action_reject('Se repara en obra')
        self.assertEqual((replacement.state, replacement.reject_reason),
                         ('rejected', 'Se repara en obra'))
        self.assertFalse(replacement.sudo().activity_ids)
        self.assertIn(self.asker.partner_id, self._posted(replacement, 'Se repara en obra'))
        other = self._new(task_id=self._space('Dpto 301').id)
        other.piece_ids = [Command.create({'name': 'Zócalo', 'qty': 2})]
        other.action_submit()
        other.action_cancel()
        self.assertEqual(other.state, 'cancel')
        self.assertFalse(other.sudo().activity_ids)

    def test_without_site_team(self):
        """Sin jefe de proyecto activo ni supervisores, el mensaje queda y no
        falla."""
        self.site.construction_supervisor_ids = [Command.clear()]
        self.project_head.active = False
        replacement = self._with_pieces()[0]
        replacement.action_submit()
        self.assertFalse(self._posted(replacement, 'Enviada a la planta'))
        self.wh_asm.construction_production_manager_id = False
        self.assertEqual(replacement._construction_replacement_heads(), self.boss)

    def test_full_mode_with_its_bom(self):
        """Criterio 8: la lista del producto, como siempre."""
        door = self.env['product.product'].create({'name': 'Puerta (test)', 'is_storable': True})
        bom = self.env['mrp.bom'].create({
            'product_tmpl_id': door.product_tmpl_id.id, 'consumption': 'flexible',
            'bom_line_ids': [Command.create({'product_id': self.board.id, 'product_qty': 2})]})
        replacement = self._new(product_id=door.id, product_qty=3)
        self.assertEqual(replacement.mode, 'full')
        replacement.action_submit()
        as_head = replacement.with_user(self.asm_head)
        self.assertFalse(as_head.get_approval_data()['needs_material'])
        as_head.action_approve(date='2027-01-05')
        order = replacement.sudo().production_id
        self.assertEqual((order.bom_id, order.product_qty, order.state), (bom, 3, 'confirmed'))
        self.assertEqual(order.move_raw_ids.product_uom_qty, 6)

    def test_scope_only(self):
        """Criterio 11: la receta sin componentes pide el material; sin
        requerimiento, las piezas usan el producto de Ajustes."""
        closet = self.env['product.product'].create({'name': 'CLOSET (test)', 'is_storable': True})
        self.env['mrp.bom'].create({'product_tmpl_id': closet.product_tmpl_id.id})
        replacement = self._new(product_id=closet.id)
        replacement.action_submit()
        as_head = replacement.with_user(self.asm_head)
        self.assertTrue(as_head.get_approval_data()['needs_material'])
        with self.assertRaisesRegex(UserError, 'material'):
            as_head.action_approve()
        as_head.action_approve([{'product_id': self.board.id, 'qty': 2}])
        order = replacement.sudo().production_id
        self.assertEqual((order.product_id, order.move_raw_ids.product_id, order.state),
                         (closet, self.board, 'confirmed'))
        apartment = self._space('Dpto 301').construction_apartment_task_id
        space = self.env['project.task'].create({
            'name': 'Estudio (test)', 'project_id': self.site.id, 'construction_level': 'space',
            'parent_id': apartment.id})
        pieces = self._new(task_id=space.id, mode='pieces')
        self.assertFalse(pieces.has_breakdown)
        pieces.piece_ids = [Command.create({'name': 'Repisa', 'length_mm': 600, 'qty': 1})]
        with self.assertRaisesRegex(UserError, 'Piezas de reposición'):
            pieces.action_submit()
        kit = self.env['product.product'].create({
            'name': 'Piezas de reposición (test)', 'is_storable': True})
        self.company.construction_replacement_product_id = kit
        pieces.action_submit()
        pieces.with_user(self.asm_head).action_approve([{'product_id': self.board.id, 'qty': 1}])
        self.assertEqual(pieces.sudo().production_id.product_id, kit)

    def test_form_from_the_request(self):
        """Quien pide completa la ficha sin permisos de Fabricación."""
        self._setup_breakdown()
        self._apply_breakdown()
        form = Form(self.env['construction.replacement.request'].with_user(self.asker))
        form.project_id = self.site
        self.assertTrue(form.level_label)
        form.task_id = self._space('Dpto 301')
        self.assertEqual(form.mode, 'pieces')
        self.assertTrue(form.has_breakdown)
        form.reason_id = self.failure
        with form.piece_ids.new() as piece:
            piece.name = 'Tapa'
        self.assertEqual(form.save().state, 'draft')


@tagged('post_install', '-at_install')
class TestScreens136Replacement(HttpCase, Replacement136):
    browser_size = '1280x720'

    def test_tours(self):
        self._setup_breakdown()
        self._apply_breakdown()
        self._request_assembly()
        self.as_manager.action_request_cut()
        self.env['stock.quant']._update_available_quantity(
            self.board, self.wh_asm.lot_stock_id, 12)
        replacement = self._new(task_id=self.kitchens[:1].task_id.id)
        action = self.env.ref(
            'al_construction_planner_mrp_request.action_construction_replacement_request')
        url = '/odoo/action-%s/%s' % (action.id, replacement.id)
        for user, tour in ((self.asker, 'ask'), (self.asm_head, 'approve')):
            user.password = user.login
            self.start_tour(url, 'package136_replacement_%s' % tour, login=user.login)
        self.assertEqual(replacement.state, 'requested')
        self.assertEqual(sum(replacement.piece_ids.mapped('qty')), 3)


for _name in dir(test_package_136.Package136):
    if _name.startswith('test_') and callable(getattr(test_package_136.Package136, _name, None)):
        for _class in (Replacement136, TestPackage136Replacement, TestScreens136Replacement):
            if _name not in vars(_class):
                setattr(_class, _name, None)
