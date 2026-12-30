# -*- coding: utf-8 -*-
"""Paquete 1.31, entrega 3 (M131-01): un encargado de producción por planta.

Obra de test_package_131_e1. El encargado de corte (m126_planta) y el de armado
son del grupo «Jefe de planta de producción», sin administrador."""
from odoo import Command
from odoo.exceptions import AccessError, UserError
from odoo.tests import HttpCase, new_test_user, tagged

from .test_package_131_e1 import Split131

PLANT_MANAGER = 'al_construction_planner_mrp_furniture.group_plant_manager'
REVIEW = 'al_construction_planner_mrp.mail_activity_manufacturing_request_review'


class Heads131(Split131):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.company.construction_block_analysis = True
        cls.boss = new_test_user(cls.env, 'm131_jefe', name='Jefe de producción (test)',
                                 groups=PLANT_MANAGER)
        cls.company.construction_production_head_id = cls.boss
        cls.manager.name = 'Encargado de corte (test)'
        cls.asm_head = new_test_user(cls.env, 'm131_armado', name='Encargado de armado (test)',
                                     groups=PLANT_MANAGER)
        cls.wh_cut.construction_production_manager_id = cls.manager
        cls.wh_asm.construction_production_manager_id = cls.asm_head

    def setUp(self):
        super().setUp()
        self.plan_126.sudo().exceed_policy_production = 'warn'
        self.as_asm = self.request.with_user(self.asm_head)

    def _review(self, user):
        kind = self.env.ref(REVIEW)
        return self.request.activity_ids.filtered(
            lambda a: a.activity_type_id == kind and a.user_id == user)


@tagged('post_install', '-at_install')
class TestPackage131Heads(Heads131):

    def test_each_part_to_its_head(self):
        self.assertEqual(self.request.cut_head_id, self.manager)
        self.assertEqual(self.request.assembly_head_id, self.asm_head)
        self.assertEqual(self.request.production_head_ids, self.manager | self.asm_head)
        self.assertEqual(len(self._review(self.manager)), 1)
        self.assertIn('Para armado', self._review(self.asm_head).note)
        self.assertFalse(self._review(self.boss))

    def test_each_head_works_only_its_part(self):
        for call in (lambda r: r.action_analysis_approve(), lambda r: r.action_manual_start(),
                     lambda r: r.action_material_set(self._line(self.board).id, 9),
                     lambda r: r.get_cut_dialog_data(), lambda r: r.action_request_cut()):
            with self.assertRaisesRegex(AccessError, 'Esta parte la trabaja'):
                call(self.as_asm)
        with self.assertRaisesRegex(AccessError, 'Esta parte la trabaja'):
            self.as_manager.action_request_assembly(None, self._contracts())
        # Paquete 1.33: el armado se pide después de aprobar; antes o después del corte.
        with self.assertRaisesRegex(UserError, 'Primero se aprueba'):
            self.as_asm.action_request_assembly(None, self._contracts())
        self.as_manager.action_analysis_approve()
        self.as_asm.action_request_assembly(None, self._contracts())
        self.assertFalse(self._review(self.asm_head))
        self.assertTrue(self._review(self.manager))
        self.as_manager.action_request_cut()
        self.assertFalse(self._review(self.manager))

    def test_assembly_notice_survives_the_cut(self):
        self.as_manager.action_analysis_approve()
        self.as_manager.action_request_cut()
        self.assertFalse(self._review(self.manager))
        self.assertEqual(len(self._review(self.asm_head)), 1)
        with self.assertRaises(AccessError):
            self.as_asm.action_cancel_cut()
        self.as_manager.action_cancel_cut()
        self.assertEqual(len(self._review(self.manager)), 1)
        self.assertEqual(len(self._review(self.asm_head)), 1)

    def test_screens(self):
        data = self.as_asm.get_work_data()
        cut, assembly = data['stages']['cut'], data['stages']['assembly']
        self.assertTrue(cut['foreign'])
        self.assertIn('Esta parte la trabaja el encargado de producción de', cut['foreign_text'])
        self.assertFalse(assembly['foreign'])
        self.assertEqual(assembly['head'], 'A cargo de Encargado de armado (test)')
        self.assertFalse(data['analysis']['can_approve'])
        heads = [item[3] for item in data['header']['meta'] if len(item) > 3]
        self.assertEqual(heads, ['Encargado de corte (test)', 'Encargado de armado (test)'])
        for user, part in ((self.manager, 'Tu parte: Corte'), (self.asm_head, 'Tu parte: Armado')):
            home = self.env['construction.manufacturing.request'].with_user(user).get_home_data()
            cards = [c for cards in home['columns'].values() for c in cards
                     if c['id'] == self.request.id]
            self.assertEqual([c['part'] for c in cards], [part])

    def test_backups_work_both(self):
        admin = new_test_user(self.env, 'm131_admin', groups='%s,mrp.group_mrp_manager'
                              % PLANT_MANAGER)
        self.request.with_user(admin).action_analysis_approve()
        as_boss = self.request.with_user(self.boss)
        self.assertFalse(as_boss.get_work_data()['stages']['cut']['foreign'])
        as_boss.action_request_cut()
        as_boss.action_request_assembly(None, self._contracts())
        self.assertIn(self.boss, self.request.event_ids.user_id)

    def test_plant_without_head_goes_to_the_company(self):
        self.wh_asm.construction_production_manager_id = False
        self.assertFalse(self.request.assembly_head_id)
        self.assertEqual(self.request._plant_managers('assembly'), self.boss)
        self.assertEqual(self.request.production_head_ids, self.manager | self.boss)
        with self.assertRaises(AccessError):
            self.as_asm.action_request_assembly(None, self._contracts())

    def test_without_heads_as_before(self):
        (self.wh_cut | self.wh_asm).construction_production_manager_id = False
        self.assertEqual(self.request.production_head_ids, self.boss)
        data = self.as_asm.get_work_data()
        self.assertFalse(data['stages']['cut']['foreign'])
        self.assertFalse(data['stages']['cut']['head'])
        self.as_asm.action_analysis_approve()
        self.as_asm.action_request_cut()

    def test_same_head_in_both_plants(self):
        self.wh_asm.construction_production_manager_id = self.manager
        self.assertFalse(self.request._stages_split())
        self.assertEqual(self.request.production_head_ids, self.manager)
        self.as_manager.action_analysis_approve()
        self.as_manager.action_request_cut()
        self.as_manager.action_request_assembly(None, self._contracts())

    def test_new_head_in_open_requests(self):
        other = new_test_user(self.env, 'm131_otro', groups=PLANT_MANAGER)
        self.wh_cut.construction_production_manager_id = other
        self.assertEqual(self.request.cut_head_id, other)
        self.assertEqual(self.request._plant_managers('cut'), other)

    # ------------------------------------------------------------------
    # Configuración
    # ------------------------------------------------------------------
    def test_plants_list(self):
        admin = new_test_user(self.env, 'm131_conf', groups='mrp.group_mrp_manager')
        Warehouse = self.env['stock.warehouse'].with_user(admin)
        plants = Warehouse.search([('construction_is_plant', '=', True)])
        self.assertLessEqual(self.wh_cut | self.wh_asm, plants)
        self.assertTrue(plants.filtered(lambda w: w == self.wh_cut).construction_plant_work)
        plant = Warehouse.browse(self.wh_asm.id)
        plant.write({'construction_production_manager_id': self.boss.id})
        self.assertEqual(self.wh_asm.construction_production_manager_id, self.boss)
        with self.assertRaises(AccessError):
            plant.write({'name': 'Otro nombre'})
        with self.assertRaises(AccessError):
            self.env['stock.warehouse'].with_user(self.manager).browse(self.wh_asm.id).write(
                {'construction_production_manager_id': self.boss.id})

    def test_loose_order_review(self):
        """«Revisar y confirmar fecha» al encargado de la planta de la orden."""
        order = self.env['mrp.production'].create({
            'product_id': self.hinge.id, 'product_qty': 1,
            'picking_type_id': self.wh_asm.manu_type_id.id})
        order._construction_schedule_date_review()
        self.assertEqual(order.activity_ids.user_id, self.asm_head)
        self.wh_asm.construction_production_manager_id = False
        other = order.copy()
        other._construction_schedule_date_review()
        self.assertEqual(other.activity_ids.user_id, self.boss)

    def test_replacement_review(self):
        kind = self.wh_asm.manu_type_id.copy({
            'name': 'Reposición (test v131)', 'sequence_code': 'RPA',
            'construction_reason_required': True})
        self.company.construction_replacement_type_id = kind
        reason = self.env['construction.production.reason'].create({'name': 'Falla (test v131)'})
        self.env['mrp.bom'].create({
            'product_tmpl_id': self.hinge.product_tmpl_id.id, 'consumption': 'flexible',
            'bom_line_ids': [Command.create({'product_id': self.screw.id, 'product_qty': 1})]})
        replacement = self.env['construction.replacement.request'].create({
            'project_id': self.site.id, 'product_id': self.hinge.id, 'product_qty': 1,
            'reason_id': reason.id, 'reason_note': 'Se rayó.'})
        replacement.action_submit()
        self.assertEqual(replacement.sudo().activity_ids.user_id, self.asm_head)
        replacement.with_user(self.asm_head).action_approve()
        self.assertEqual(replacement.sudo().production_id.user_id, self.asm_head)


@tagged('post_install', '-at_install')
class TestScreens131Heads(HttpCase, Heads131):
    browser_size = '1280x720'

    def test_tour_assembly_head(self):
        self.asm_head.password = self.asm_head.login
        self.start_tour('/odoo', 'al_construction_package131_heads', login='m131_armado')
        self.assertTrue(self.request.assembly_requested_date)


for _class in (TestPackage131Heads, TestScreens131Heads):
    for _name in [n for n in dir(_class) if n.startswith('test_') and n not in vars(_class)
                  and callable(getattr(_class, n))]:
        setattr(_class, _name, None)
