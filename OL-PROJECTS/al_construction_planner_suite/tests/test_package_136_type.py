# -*- coding: utf-8 -*-
"""Paquete 1.36, M136-02: requerimiento de fabricación de tipo «Reposición».
Lo pide la jefatura de proyectos y lo trabaja el encargado de la planta de las
reposiciones; ninguno es administrador."""
from odoo.exceptions import UserError
from odoo.tests import Form, HttpCase, tagged

from . import test_package_136
from .test_package_130_e3 import WithoutPlan


class Type136(test_package_136.Package136):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.company.construction_replacement_type_id = cls.urgent
        cls.urgent.construction_cuts_pieces = True
        cls.wh_asm.construction_pieces_keeper_id = cls.keeper_asm

    def _wizard(self, spaces, **vals):
        return self.env['construction.plan.production.wizard'].with_user(
            self.project_head).with_context(
            default_plan_id=self.plan_126.id, default_project_id=self.site.id,
            construction_selection_task_ids=spaces.ids).create(vals)

    def _replacement(self):
        space = self._space('Dpto 301')
        wizard = self._wizard(space, request_type='replacement', reason_id=self.failure.id)
        self.assertFalse(wizard.nothing_new)
        self.assertEqual(wizard.replacement_plant, self.wh_asm.name)
        return self.env['construction.manufacturing.request'].browse(
            wizard.action_create()['res_id']), space


@tagged('post_install', '-at_install')
class TestPackage136Type(Type136):

    def test_same_space_again(self):
        """Criterios 1, 2, 3 y 5."""
        states = {t.id: t.construction_unit_state for t in self.request.unit_ids._module_tasks()}
        request, space = self._replacement()
        self.assertEqual((request.request_type, request.reason_id), ('replacement', self.failure))
        self.assertEqual(request.space_task_ids, space)
        self.assertFalse(request.plan_id)
        self.assertEqual(request._stage_warehouse('cut'), self.wh_asm)
        orders = request._assembly_orders()
        self.assertTrue(orders)
        self.assertEqual(orders.picking_type_id, self.urgent)
        self.assertEqual(orders.construction_reason_id, self.failure)
        self.assertFalse(orders.construction_plan_id)
        self.assertEqual(request._plan_status(), 'replacement')
        self.assertEqual(request.board_plan_status, 'replacement')
        self.assertIn(self.failure.name, request.board_content)
        self.assertEqual(request.material_ids.filtered(
            lambda m: m.product_id == self.board and m.stage == 'cut').qty, 3,
            'empieza con lo que el plan tiene para la cocina')
        # Los módulos de la obra siguen siendo los del original.
        self.assertEqual({t.id: t.construction_unit_state
                          for t in self.request.unit_ids._module_tasks()}, states)
        self.assertFalse(request.unit_ids._module_tasks())
        # Con «Fabricación» el ambiente sigue ocupado.
        wizard = self._wizard(space)
        self.assertTrue(wizard.nothing_new)
        self.assertFalse(wizard.line_ids)

    def test_reason_is_required(self):
        with self.assertRaisesRegex(UserError, 'motivo de la reposición'):
            self._wizard(self._space('Dpto 301'), request_type='replacement').action_create()
        with self.assertRaises(UserError):
            self.request.with_user(self.project_head).request_type = 'replacement'

    def test_wizard_form(self):
        with Form(self._wizard(self._space('Dpto 301'))) as form:
            self.assertEqual(form.request_type, 'production')
            self.assertEqual(len(form.line_ids), 0)
            form.request_type = 'replacement'
            self.assertEqual(len(form.line_ids), 1)
            form.reason_id = self.failure

    def test_plant_works_it(self):
        """Criterios 2 y 3: sin aprobación de desvío, con el motivo en el corte."""
        request, _space = self._replacement()
        self.env['stock.quant']._update_available_quantity(
            self.board, self.wh_asm.lot_stock_id, 50)
        original, self.request = self.request, request
        as_head = request.with_user(self.asm_head)
        self.as_manager = as_head
        self._request_assembly_of(as_head)
        as_head.action_request_cut()
        self.assertFalse(request.activity_ids.filtered(
            lambda a: a.activity_type_id == self.env.ref(test_package_136.EXCESS)))
        cut = request.global_cut_id
        self.assertEqual((cut.picking_type_id, cut.construction_reason_id),
                         (self.urgent, self.failure))
        self.assertTrue(cut.move_raw_ids)
        delivery = self._delivery().with_user(self.keeper_asm)
        for row in delivery.get_prepare_data()['rows']:
            delivery.action_prepare_move(row['id'], True)
        delivery.action_deliver_to_cut()
        as_head.action_cut_start()
        as_head.action_cut_finish()
        self.assertEqual(cut.state, 'done')
        amount = request._replacement_cost_amount()
        self.assertAlmostEqual(amount, sum(cut.move_raw_ids.mapped('value')))
        self.assertNotEqual(original, request)
        # Recibida en obra se cierra: no espera la instalación del original.
        request.unit_ids.sudo().write({'state': 'site'})
        self.assertEqual(request._board_stage_value()[0], 'closed')
        self.assertFalse(request._board_site_stages())

    def _request_assembly_of(self, as_head):
        as_head.action_request_assembly(None, [{
            'partner_id': self.contract_partner.id, 'space_ids': as_head._assembly_spaces().ids}])

    def test_type_filter_and_split(self):
        """Criterio 4."""
        request, _space = self._replacement()
        Request = self.env['construction.manufacturing.request'].with_user(self.asm_head)
        own = [('project_id', '=', self.site.id)]
        self.assertEqual(Request.search(own + [('request_type', '=', 'replacement')]), request)
        self.assertIn(self.request, Request.search(own + [('request_type', '=', 'production')]))
        labels = request.with_user(self.asm_head).get_work_data()['work']['header']['labels']
        self.assertEqual(labels[0]['text'], 'Reposición')
        self.assertNotIn(self.request, request._merge_candidates())
        for view_type in ('kanban', 'list', 'search', 'form'):
            self.assertIn('request_type', request.with_user(self.asm_head).get_view(
                view_type=view_type)['arch'], view_type)

    def test_the_company_configures_the_plant(self):
        self.company.construction_replacement_type_id = False
        wizard = self._wizard(self._space('Dpto 301'), request_type='replacement',
                              reason_id=self.failure.id)
        self.assertIn('Falta la planta de las reposiciones', wizard.note)


@tagged('post_install', '-at_install')
class TestScreens136Type(HttpCase, Type136):
    browser_size = '1280x720'

    def test_tour_wizard(self):
        action = self.env['ir.actions.act_window'].create({
            'name': 'Crear requerimiento (test)', 'target': 'new', 'view_mode': 'form',
            'res_model': 'construction.plan.production.wizard',
            'context': {'default_plan_id': self.plan_126.id,
                        'construction_selection_task_ids': self._space('Dpto 301').ids}})
        self.project_head.password = self.project_head.login
        self.start_tour('/odoo/action-%s' % action.id, 'package136_type',
                        login=self.project_head.login)
        request = self.env['construction.manufacturing.request'].search([
            ('project_id', '=', self.site.id), ('request_type', '=', 'replacement')])
        self.assertEqual(request.reason_id, self.failure)


@tagged('post_install', '-at_install')
class TestPackage136TypeWithoutPlan(WithoutPlan):

    def test_replacement_from_the_scope(self):
        """Criterio 6."""
        first = self.env['construction.manufacturing.request'].browse(
            self._wizard().action_create()['res_id'])
        self.assertTrue(self._wizard().nothing_new)
        reason = self.env['construction.production.reason'].create({
            'name': 'Daño en obra (test v136)', 'company_id': self.bare.company_id.id})
        space = first.space_task_ids[:1]
        wizard = self.env['construction.plan.production.wizard'].with_user(
            self.head).with_context(
            default_project_id=self.bare.id,
            construction_selection_task_ids=space.ids).create(
            {'request_type': 'replacement', 'reason_id': reason.id})
        request = self.env['construction.manufacturing.request'].browse(
            wizard.action_create()['res_id'])
        self.assertNotEqual(request, first)
        self.assertEqual((request.request_type, request.space_task_ids), ('replacement', space))
        self.assertFalse(request.plan_id)


for _name in dir(test_package_136.Package136):
    if _name.startswith('test_') and callable(getattr(test_package_136.Package136, _name, None)):
        for _class in (Type136, TestPackage136Type, TestScreens136Type):
            if _name not in vars(_class):
                setattr(_class, _name, None)
for _name in dir(WithoutPlan):
    if _name.startswith('test_') and callable(getattr(WithoutPlan, _name, None)) \
            and _name not in vars(TestPackage136TypeWithoutPlan):
        setattr(TestPackage136TypeWithoutPlan, _name, None)
