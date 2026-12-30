# -*- coding: utf-8 -*-
"""Paquete 1.36, M136-03: el pedido complementario con su planta, su motivo y
la aceptación del encargado.

Cadena de dos plantas del paquete 1.34, con un encargado por planta: ninguno de
los que trabajan es administrador."""
from odoo import Command
from odoo.exceptions import AccessError, UserError
from odoo.tests import HttpCase, new_test_user, tagged
from odoo.tools import file_open

from . import test_package_134

MODULE = 'al_construction_planner_mrp_furniture'
PLANT_MANAGER = MODULE + '.group_plant_manager'
ACCEPT = MODULE + '.mail_activity_accept_complement'
EXCESS = MODULE + '.mail_activity_request_excess'


class Package136(test_package_134.Package134):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.boss = new_test_user(
            cls.env, 'm136_jefe', name='Jefatura de producción (test)', groups=PLANT_MANAGER)
        cls.asm_head = new_test_user(
            cls.env, 'm136_armado', name='Encargado de armado (test)', groups=PLANT_MANAGER)
        cls.supervisor = new_test_user(
            cls.env, 'm136_supervisor', name='Supervisor de obra (test)', groups='base.group_user')
        cls.company.construction_production_head_id = cls.boss
        cls.wh_cut.construction_production_manager_id = cls.manager
        cls.wh_asm.construction_production_manager_id = cls.asm_head
        cls.site.construction_supervisor_ids = cls.supervisor
        # Las dos operaciones de la planta de armado: cortar y, para lo
        # urgente, la que pide motivo.
        cls.cut_asm = cls.wh_asm.manu_type_id.copy({
            'name': 'Corte en armado (test v136)', 'sequence_code': 'CPA',
            'construction_cuts_pieces': True})
        cls.urgent = cls.wh_asm.manu_type_id.copy({
            'name': 'Reposición y posventa (test v136)', 'sequence_code': 'RPU',
            'construction_reason_required': True})
        cls.rework = cls.env['account.analytic.account'].create({
            'name': 'Reproceso (test v136)', 'code': 'REP136', 'company_id': cls.company.id,
            'plan_id': cls.env['account.analytic.plan'].create({'name': 'Etapa (test v136)'}).id})
        cls.failure = cls.env['construction.production.reason'].create({
            'name': 'Falla de fabricación (test v136)', 'analytic_account_id': cls.rework.id,
            'complement_reason': 'damaged', 'sequence': 1, 'company_id': cls.company.id})

    def setUp(self):
        super().setUp()
        self.as_asm_head = self.request.with_user(self.asm_head)
        for user in (self.manager, self.asm_head, self.boss, self.supervisor, self.assembler):
            self.assertFalse(user.has_group('base.group_system'))

    def _request_assembly(self):
        """La parte de armado la pide su encargado."""
        manager, self.as_manager = self.as_manager, self.as_asm_head
        super()._request_assembly()
        self.as_manager = manager

    def _waiting_unit(self):
        self._cut_with_breakdown()
        self._send()
        self._confirm(Lateral={'state': 'missing', 'arrived': 3})
        return self.request.pending_piece_ids.unit_id

    def _ask(self, units, user=None, reason='damaged', **kwargs):
        kwargs.setdefault('reason_id', self.failure.id)
        return self.env['mrp.production'].browse(
            self.request.with_user(user or self.manager).action_request_complement(
                reason, units.ids, [{'product_id': self.board.id, 'qty': 0.2}], **kwargs))

    def _activities(self, user, kind=ACCEPT):
        return self.request.activity_ids.filtered(
            lambda a: a.activity_type_id == self.env.ref(kind) and a.user_id == user)

    def _notified(self, text):
        messages = self.env['mail.message'].search([
            ('model', '=', self.request._name), ('res_id', '=', self.request.id),
            ('message_type', '=', 'user_notification'), ('subject', 'ilike', text)])
        return messages.notified_partner_ids

    def _deliver_and_cut(self, order, keeper, head):
        delivery = self.request._stage_pickings('cut').filtered(
            lambda p: p.move_ids.construction_source_production_id == order).with_user(keeper)
        self.assertEqual(len(delivery), 1)
        self.env['stock.quant']._update_available_quantity(self.board, delivery.location_id, 5)
        delivery.action_prepare_move(delivery.get_prepare_data()['rows'][0]['id'], True)
        delivery.action_deliver_to_cut()
        as_head = self.request.with_user(head)
        as_head.action_cut_start(order.id)
        as_head.action_cut_finish(production_id=order.id)
        self.assertEqual(order.state, 'done')


@tagged('post_install', '-at_install')
class TestPackage136Complement(Package136):

    def test_proposed_plant(self):
        """Criterios 1 y 2: donde están las piezas."""
        self._setup_breakdown()
        self._apply_breakdown()
        self._request_assembly()
        self.as_manager.action_request_cut()
        unit = self.kitchens[:1]
        self.assertEqual(self.request._complement_plant(unit), self.wh_cut)
        order = self._ask(unit, reason='other', note='Cambió la medida')
        self.assertEqual(order.picking_type_id, self.request._cut_picking_type())
        self.assertEqual(order.state, 'confirmed', 'lo pide el encargado de esa planta')
        for state in ('dispatched', 'incomplete', 'damaged', 'arrived', 'assembling'):
            unit.state = state
            self.assertEqual(self.request._complement_plant(self.kitchens), self.wh_asm, state)

    def test_dialog_data(self):
        unit = self._waiting_unit()
        data = self.as_asm_head.get_complement_data()
        plants = {p['id']: p for p in data['plants']}
        self.assertEqual(set(plants), set((self.wh_cut | self.wh_asm).ids))
        self.assertTrue(plants[self.wh_asm.id]['accepts'])
        self.assertFalse(plants[self.wh_cut.id]['accepts'])
        self.assertTrue(plants[self.wh_cut.id]['is_cut'])
        motive = next(m for m in data['motives'] if m['id'] == self.failure.id)
        self.assertEqual(motive['proposed'], 'damaged')
        self.assertIn('Reproceso', motive['analytic'])
        row = next(u for u in data['units'] if u['id'] == unit.id)
        self.assertEqual((row['left'], row['state']), (True, 'Piezas incompletas'))
        found = self.as_asm_head.search_complement_material('melamina', self.wh_asm.id)
        self.assertTrue(found['total'])
        self.cut_asm.construction_cuts_pieces = False
        self.assertEqual([p['id'] for p in self.as_asm_head.get_complement_data()['plants']],
                         self.wh_cut.ids, 'sin «Corta piezas» esa planta no se ofrece')
        with self.assertRaisesRegex(UserError, 'no corta piezas'):
            self._ask(unit, warehouse_id=self.wh_asm.id)

    def test_reason_and_urgent_plant(self):
        """Criterio 4: la operación que pide motivo se confirma y su consumo
        va a la etapa del motivo."""
        self.company.construction_urgent_picking_type_id = self.urgent
        unit = self._waiting_unit()
        with self.assertRaisesRegex(UserError, 'motivo de fabricación'):
            self._ask(unit, self.asm_head, reason_id=None)
        order = self._ask(unit, self.asm_head)
        self.assertEqual(order.picking_type_id, self.urgent)
        self.assertEqual(order.construction_reason_id, self.failure)
        self.assertEqual(order.state, 'confirmed')
        distribution = order.move_raw_ids._get_analytic_distribution()
        self.assertTrue(distribution)
        for key in distribution:
            self.assertIn(str(self.rework.id), key.split(','))

    def test_asked_for_the_other_plant(self):
        """Criterio 5: espera, se acepta y avisa al almacenero de esa planta."""
        unit = self._waiting_unit()
        order = self._ask(unit, note='Llegó sin un lateral')
        self.assertEqual((order.state, order.picking_type_id), ('draft', self.cut_asm))
        self.assertEqual(len(self._activities(self.asm_head)), 1)
        self.assertIn(order.name, self._activities(self.asm_head).note)
        self.assertFalse(self.request._stage_pickings('cut').filtered(
            lambda p: p.move_ids.construction_source_production_id == order))
        self.assertEqual(unit.pending_ids._supply(), 'accept')
        for partner in (self.boss.partner_id, self.supervisor.partner_id):
            self.assertIn(partner, self._notified('pedido complementario'))
        strip = self.as_asm_head.get_work_data()['work']['complements']
        self.assertEqual([(s['id'], s['can_accept'], s['can_cancel']) for s in strip],
                         [(order.id, True, False)])
        for text in (unit.name, '1 plancha', self.failure.name):
            self.assertIn(text, strip[0]['text'])
        self.assertEqual(strip[0]['origin'], self.request._warehouse_name(self.wh_cut))
        own = self.as_manager.get_work_data()['work']['complements'][0]
        self.assertEqual((own['can_accept'], own['can_cancel']), (False, True))
        with self.assertRaises(AccessError):
            self.as_manager.action_accept_complement(order.id)
        with self.assertRaisesRegex(UserError, 'espera que lo acepten'):
            self.as_asm_head.action_cut_start(order.id)
        self.as_asm_head.action_accept_complement(order.id)
        self.assertEqual(order.state, 'confirmed')
        self.assertFalse(self._activities(self.asm_head))
        delivery = self.request._stage_pickings('cut').filtered(
            lambda p: p.move_ids.construction_source_production_id == order)
        self.assertEqual(delivery.picking_type_id.warehouse_id, self.wh_asm)
        self.assertEqual(delivery.activity_ids.user_id, self.keeper_asm)
        self.assertEqual(delivery.activity_ids.summary, 'Preparar material')
        self.assertIn(self.manager.partner_id, self._notified('complementario aceptado'))
        with self.assertRaisesRegex(UserError, 'ya se resolvió'):
            self.as_asm_head.action_accept_complement(order.id)

    def test_reject(self):
        """Criterio 5: rechazar exige motivo, cancela y avisa a quien pidió."""
        unit = self._waiting_unit()
        order = self._ask(unit)
        with self.assertRaises(UserError):
            self.as_asm_head.action_reject_complement(order.id, '  ')
        with self.assertRaises(AccessError):
            self.as_manager.action_reject_complement(order.id, 'No')
        self.as_asm_head.action_reject_complement(order.id, 'Hay un lateral en el almacén')
        self.assertEqual(order.state, 'cancel')
        self.assertFalse(self._activities(self.asm_head))
        self.assertEqual(unit.pending_ids._supply(), 'none', 'la pieza se puede volver a pedir')
        self.assertIn(self.manager.partner_id, self._notified('complementario rechazado'))
        self.assertEqual(self._ask(unit).state, 'draft')

    def test_the_asker_cancels(self):
        """Mientras no se acepta; el mueble queda como estaba."""
        self._cut_with_breakdown()
        self._send()
        self._confirm()
        unit = self.kitchens[:1]
        self.assertEqual(unit.state, 'arrived')
        order = self._ask(unit)
        self.assertEqual(unit.state, 'arrived')
        with self.assertRaises(AccessError):
            self.request.with_user(self.assembler).action_cancel_complement(order.id)
        self.as_manager.action_cancel_complement(order.id)
        self.assertEqual((order.state, unit.state), ('cancel', 'arrived'))
        self.assertFalse(unit.pending_ids)
        self.assertFalse(self._activities(self.asm_head))
        accepted = self._ask(unit)
        self.as_asm_head.action_accept_complement(accepted.id)
        self.assertEqual(unit.state, 'incomplete')
        with self.assertRaises(UserError):
            self.as_manager.action_cancel_complement(accepted.id)

    def test_own_plant_is_accepted_at_once(self):
        """Criterio 6, y los respaldos de las dos plantas."""
        unit = self._waiting_unit()
        order = self._ask(unit, self.asm_head)
        self.assertEqual((order.state, order.picking_type_id.warehouse_id),
                         ('confirmed', self.wh_asm))
        self.assertFalse(self._activities(self.asm_head))
        self.assertIn(self.boss.partner_id, self._notified('pedido complementario'))
        for warehouse in self.wh_cut | self.wh_asm:
            self.assertEqual(self._ask(
                unit, self.boss, warehouse_id=warehouse.id).state, 'confirmed')

    def test_cut_where_it_is_assembled(self):
        """La planta de armado corta la pieza y vuelve al mueble que espera,
        sin traslado."""
        unit = self._waiting_unit()
        pending = unit.pending_ids
        data = self.as_assembler.get_replacement_data(pending.ids)
        order = self._ask(unit, self.assembler, pending_ids=data['pending_ids'])
        self.assertEqual(order.state, 'draft', 'el supervisor de armado no la acepta')
        self.as_asm_head.action_accept_complement(order.id)
        self.assertEqual(pending.complement_id, order)
        kit = pending._kit_moves()
        self.assertEqual(len(kit), 1)
        self.assertEqual(kit.move_orig_ids, order.move_finished_ids)
        with self.assertRaises(AccessError):
            self.as_manager.action_cut_start(order.id)
        self._deliver_and_cut(order, self.keeper_asm, self.asm_head)
        self.assertFalse(pending._data()['dispatchable'], 'no viaja')
        self.assertEqual(pending._supply(), 'transit')
        self.as_asm.action_receive_pending(pending.id)
        self.assertEqual(unit.state, 'arrived')
        self.assertTrue(unit.cost_complement)
        for other in self.kitchens:
            self.as_assembler.action_assembly_set(other.id, 'doing')
            self.as_assembler.action_assembly_set(other.id, 'done')
        self._finish(self.kitchens)
        self.assertEqual(set(self.kitchens.mapped('state')), {'stock'})
        self.assertEqual(kit.state, 'done')
        self.assertEqual(sum(self.env['stock.quant'].search([
            ('product_id', '=', order.product_id.id),
            ('location_id.usage', 'in', ('internal', 'transit'))]).mapped('quantity')), 0)

    def test_no_project_head_approval(self):
        """Criterio 7, con los dos motores de aprobación."""
        unit = self._waiting_unit()
        self.plan_126.sudo().exceed_policy_production = 'approval'

        def waiting():
            return self.request.activity_ids.filtered(
                lambda a: a.activity_type_id == self.env.ref(EXCESS))
        before = waiting()
        engines = dict(self.company._fields[
            'construction_approval_engine']._description_selection(self.env))
        for engine in engines:
            self.company.construction_approval_engine = engine
            order = self._ask(unit, self.asm_head)
            self.assertEqual(order.construction_exceed_state, 'ok', engine)
            self.assertFalse(order._construction_global_excess_pending())
            if 'construction_approval_id' in order._fields:
                self.assertFalse(order.construction_approval_id, engine)
            self._deliver_and_cut(order, self.keeper_asm, self.asm_head)
            self.assertEqual(order.construction_exceed_state, 'ok', engine)
        self.assertEqual(waiting(), before, 'solo el del corte global, si lo hubo')

    def test_without_heads_as_before(self):
        """Sin encargados configurados, el jefe de planta que pide acepta."""
        (self.wh_cut | self.wh_asm).construction_production_manager_id = False
        unit = self._waiting_unit()
        self.assertEqual(self._ask(unit, self.asm_head).state, 'confirmed')

    def test_buttons(self):
        """Criterio 8."""
        arch = self.request.with_user(self.manager).get_view(view_type='form')['arch']
        self.assertIn('string="Pedido complementario"', arch)
        for name in ('request_work', 'packing', 'complement'):
            with file_open('%s/static/src/request_work/%s.xml' % (MODULE, name)) as source:
                self.assertNotIn('Pedir reposición', source.read())
        self.assertNotIn('Pedir reposición', arch)

    def test_plants_and_heads_are_configured(self):
        """La planta que corta piezas también tiene encargado."""
        other = self.env['stock.warehouse'].create({'name': 'Tercera planta (test)', 'code': 'T136'})
        self.assertFalse(other.construction_is_plant)
        other.manu_type_id.construction_cuts_pieces = True
        other.invalidate_recordset()
        self.assertTrue(other.construction_is_plant)


@tagged('post_install', '-at_install')
class TestScreens136(HttpCase):

    def test_complement_screens(self):
        self.browser_js(
            '/web/tests?headless&loglevel=2&preset=desktop&timeout=20000'
            '&filter=@%s/request_complement' % MODULE, '', '',
            login='admin', timeout=240, success_signal='[HOOT] Test suite succeeded')


for _name in dir(test_package_134.Package134):
    if _name.startswith('test_') and callable(getattr(test_package_134.Package134, _name, None)):
        for _class in (Package136, TestPackage136Complement):
            if _name not in vars(_class):
                setattr(_class, _name, None)
