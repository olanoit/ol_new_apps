# -*- coding: utf-8 -*-
"""Paquete 15 de CREVAL · requerimiento de obra, compras y jefe de proyecto.

- CR-126: gerente de proyecto en toda obra.
- CR-127: el borrador del requerimiento sigue al plan vigente.
- CR-128: cantidad pedida y proveedor por línea en el asistente de compras.
- CR-129: texto del aviso «Exceso sobre el plan»."""
from odoo import Command
from odoo.exceptions import UserError
from odoo.tests import Form, HttpCase, new_test_user, tagged

from .test_creval_package_14_purchase import CrevalPurchaseCommon

PLANNER = 'al_construction_planner.'


@tagged('post_install', '-at_install')
class TestCrevalPackage15Manager(CrevalPurchaseCommon):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        env = cls.env
        cls.boss = new_test_user(env, 'p15_g', groups='base.group_user', name='Gerente G (test)')
        cls.chief = new_test_user(env, 'p15_c', groups='base.group_user', name='Gerente C (test)')
        cls.seller = new_test_user(env, 'p15_v', name='Vendedor (test)',
                                   groups='sales_team.group_sale_salesman_all_leads')
        cls.head = new_test_user(env, 'p15_j', name='Jefatura (test)',
                                 groups=PLANNER + 'group_planner_project_head,'
                                        'project.group_project_manager')
        cls.outsider = new_test_user(env, 'p15_f', name='Fuera del grupo (test)',
                                     groups='project.group_project_manager')
        cls.company.construction_default_manager_id = cls.boss
        cls.service = env['product.product'].create({
            'name': 'Obra nueva (test)', 'type': 'service', 'service_tracking': 'project_only',
            'construction_creates_site': True})
        cls.client = env['res.partner'].create({'name': 'Cliente (test)'})

    def _quotation(self, code, user=None, **vals):
        return self.env['sale.order'].with_user(user or self.seller).create({
            'partner_id': self.client.id, 'client_order_ref': code,
            'construction_site_name': 'Oficina', **vals,
            'order_line': [Command.create({'product_id': self.service.id})]})

    def _site_of(self, order):
        return self.env['project.project'].sudo().search(
            [('construction_sale_order_id', '=', order.id)])

    def test_site_is_born_with_the_quotation_manager(self):
        # Criterios 1 y 9: el vendedor confirma sin escribir nada.
        order = self._quotation('P15-01')
        self.assertTrue(order.construction_creates_site)
        self.assertEqual(order.construction_site_manager_id, self.boss)
        order.action_confirm()
        self.assertEqual(self._site_of(order).user_id, self.boss)
        # Criterio 2: con otro gerente, y sus requerimientos son suyos.
        order = self._quotation('P15-02')
        order.construction_site_manager_id = self.chief
        order.action_confirm()
        site = self._site_of(order)
        self.assertEqual(site.user_id, self.chief)
        request = self.env['construction.material.request'].create({
            'project_id': site.id, 'date_required': self.today})
        self.assertEqual(request.project_manager_id, self.chief)

    def test_confirm_without_manager(self):
        # Criterio 3.
        order = self._quotation('P15-03')
        order.construction_site_manager_id = False
        count = self.env['project.project'].search_count([])
        with self.assertRaisesRegex(UserError, 'Indique el gerente de proyecto de la obra antes '
                                               'de confirmar la cotización'):
            order.action_confirm()
        self.assertEqual(order.state, 'draft')
        self.assertEqual(self.env['project.project'].search_count([]), count)

    def test_linked_order_confirms_without_the_field(self):
        # Criterio 4.
        self.company.construction_default_manager_id = False
        order = self._quotation('P15-04', user=self.env.user)
        order.project_id = self.site
        self.assertFalse(order.construction_creates_site)
        order.action_confirm()
        self.assertEqual(order.state, 'sale')

    def test_manual_site(self):
        # Criterio 5.
        Project = self.env['project.project']
        site = Project.create({'name': 'Obra a mano (test)', 'is_construction_site': True,
                               'user_id': False})
        self.assertEqual(site.user_id, self.boss)
        self.assertEqual(Project.create({
            'name': 'Obra por carga (test)', 'is_construction_site': True}).user_id, self.boss)
        with Form(Project.with_context(default_is_construction_site=True)) as form:
            self.assertEqual(form.user_id, self.boss)
            form.name = 'Obra en pantalla (test)'
        self.assertFalse(Project.create({'name': 'Diseño (test)', 'user_id': False}).user_id)
        design = Project.create({'name': 'Pasa a obra (test)', 'user_id': False})
        design.is_construction_site = True
        self.assertEqual(design.user_id, self.boss)
        # Con el parámetro vacío, el alta lo pide.
        self.company.construction_default_manager_id = False
        with self.assertRaisesRegex(UserError, 'Indique el gerente de proyecto'):
            Project.create({'name': 'Sin gerente (test)', 'is_construction_site': True,
                            'user_id': False})

    def _orphan(self):
        """Obra anterior sin gerente: el dato viene de antes de la regla."""
        self.env.flush_all()
        self.env.cr.execute('UPDATE project_project SET user_id = NULL WHERE id = %s',
                            [self.site.id])
        self.env.invalidate_all()

    def _draft(self, **vals):
        return self.env['construction.material.request'].with_user(self.resident).create({
            'project_id': self.site.id, 'date_required': self.today, **vals,
            'line_ids': [Command.create({
                'product_id': self.board.id, 'product_qty': 3,
                'product_uom_id': self.board.uom_id.id})]})

    def test_old_site_is_stopped(self):
        # Criterios 6 y 7.
        request, ready = self._draft(), self._draft()
        ready.sudo().write({'state': 'approved'})
        self._orphan()
        self.site.construction_code = 'P15-OLD'
        message = 'La obra P15-OLD no tiene gerente de proyecto. Asígnelo en la obra para continuar'
        self.assertIn(self.site, self.env['project.project'].search([
            ('is_construction_site', '=', True), ('user_id', '=', False),
            ('is_template', '=', False)]))
        engines = ['tiers']
        if 'construction_approval_engine' in self.company._fields:
            engines = [key for key, _label in
                       self.company._fields['construction_approval_engine'].selection]
        for engine in engines:
            if 'construction_approval_engine' in self.company._fields:
                self.company.construction_approval_engine = engine
            with self.subTest(engine=engine), self.assertRaisesRegex(UserError, message), \
                    self.env.cr.savepoint():
                request.action_request_approval()
            self.env.invalidate_all()
            self.assertEqual(request.state, 'draft')
        with self.assertRaisesRegex(UserError, message):
            ready.sudo().action_process()
        plan = self.env['construction.resource.plan'].create({'project_id': self.site.id})
        with self.assertRaisesRegex(UserError, message):
            plan.action_request_approval()
        # Con gerente, la obra opera.
        self.site.with_user(self.head).user_id = self.chief
        if 'construction_approval_engine' in self.company._fields:
            self.company.construction_approval_engine = engines[0]
        request.action_request_approval()
        self.assertNotEqual(request.state, 'draft')

    def test_only_the_group_reassigns(self):
        # Criterio 8.
        site = self.site
        self.assertFalse(site.with_user(self.outsider).construction_can_assign_manager)
        with self.assertRaises(UserError):
            site.with_user(self.outsider).user_id = self.chief
        with Form(site.with_user(self.outsider)) as form, self.assertRaises(AssertionError):
            form.user_id = self.chief
        site.with_user(self.head).user_id = self.chief
        self.assertEqual(site.user_id, self.chief)
        self.env.flush_all()
        self.env.cr.precommit.run()
        self.assertIn('user_id', site.message_ids.sudo().tracking_value_ids.field_id.mapped('name'))
        with self.assertRaises(UserError):
            site.with_user(self.head).user_id = False
        # Un proyecto que no es obra sigue como siempre.
        design = self.env['project.project'].create({'name': 'Diseño (test)'})
        design.with_user(self.outsider).user_id = False


@tagged('post_install', '-at_install')
class TestCrevalPackage15Plan(CrevalPurchaseCommon):

    def _draft(self, **vals):
        return self.env['construction.material.request'].with_user(self.resident).create({
            'project_id': self.site.id, 'date_required': self.today, **vals})

    def _notes(self, request):
        return request.sudo().message_ids.filtered(
            lambda m: 'Plan de recursos vigente' in (m.body or ''))

    def test_draft_follows_the_open_plan(self):
        draft = self._draft()
        self.assertFalse(draft.construction_plan_id)
        self.assertFalse(self._notes(draft))
        waiting = self._draft(line_ids=[Command.create({
            'product_id': self.board.id, 'product_qty': 1,
            'product_uom_id': self.board.uom_id.id})])
        waiting.sudo().write({'state': 'to_approve'})
        plan, _task = self._plan()
        self.assertEqual(draft.construction_plan_id, plan)
        self.assertFalse(waiting.construction_plan_id)
        note = self._notes(draft)
        self.assertEqual(len(note), 1)
        self.assertIn('Ya puede traer los materiales del plan', note.body)
        # Lo que no cambia de plan no repite la nota.
        plan.write({'state': 'in_progress'})
        self.assertEqual(len(self._notes(draft)), 1)
        # Deja de estar vigente.
        plan.write({'state': 'cancel'})
        self.assertFalse(draft.construction_plan_id)

    def test_new_version(self):
        plan, _task = self._plan()
        draft, waiting = self._draft(), self._draft()
        waiting.sudo().write({'state': 'to_approve'})
        plan.write({'state': 'replaced'})
        second, _task = self._plan()
        self.assertEqual(draft.construction_plan_id, second)
        self.assertEqual(waiting.construction_plan_id, plan)
        # De vuelta a borrador, toma el vigente.
        waiting.sudo().action_draft()
        self.assertEqual(waiting.construction_plan_id, second)


@tagged('post_install', '-at_install')
class TestCrevalPackage15Purchase(CrevalPurchaseCommon):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.vendor_b = cls.env['res.partner'].create({'name': 'Proveedor B (test)'})
        cls.screw = cls.env['product.product'].create({
            'name': 'Tornillo (test)', 'type': 'consu', 'is_storable': True,
            'supplier_taxes_id': False,
            'seller_ids': [Command.create({'partner_id': cls.vendor.id})]})

    def _approved(self):
        request = self.env['purchase.request'].create({
            'line_ids': [Command.create({
                'product_id': product.id, 'product_qty': qty, 'name': product.name,
                'product_uom_id': product.uom_id.id})
                for product, qty in ((self.board, 126), (self.screw, 5400), (self.rail, 54))]})
        request.sudo().button_approved()
        return request

    def _wizard(self, request):
        return self.env['purchase.request.line.make.purchase.order'].with_user(
            self.logistics_a).with_context(
                active_model='purchase.request', active_ids=request.ids)

    def _items(self, wizard):
        return [wizard.item_ids.filtered(lambda i, p=p: i.product_id == p)
                for p in (self.board, self.screw, self.rail)]

    def test_one_rfq_per_vendor(self):
        request = self._approved()
        wizard = self._wizard(request).create({})
        board, screw, rail = self._items(wizard)
        self.assertEqual(
            [(i.al_qty_requested, i.al_qty_ordered, i.al_qty_pending, i.product_qty)
             for i in (board, screw, rail)],
            [(126, 0, 126, 126), (5400, 0, 5400, 5400), (54, 0, 54, 54)])
        # El preferido de cada línea.
        self.assertEqual(screw.al_supplier_id, self.vendor)
        self.assertFalse(board.al_supplier_id)
        board.write({'al_supplier_id': self.vendor.id, 'product_qty': 50})
        rail.write({'al_supplier_id': self.vendor_b.id, 'product_qty': 20})
        self.assertIn('2 solicitudes de presupuesto', wizard.al_summary)
        self.assertIn('Proveedor (test) con 2 líneas', wizard.al_summary)
        orders = self.env['purchase.order'].browse(
            wizard.make_purchase_order()['domain'][0][2])
        self.assertEqual(
            {o.partner_id: sorted(o.order_line.mapped('product_qty')) for o in orders},
            {self.vendor: [50, 5400], self.vendor_b: [20]})
        self.assertEqual(request.construction_buyer_id, self.logistics_a)
        orders.button_confirm()
        lines = [self._line(request, p) for p in (self.board, self.screw, self.rail)]
        self.assertEqual([line.purchased_qty for line in lines], [50, 5400, 20])
        self.assertEqual([line.al_qty_to_order for line in lines], [76, 0, 34])
        self.assertEqual([line.al_supplier_label for line in lines],
                         ['Proveedor (test)', 'Proveedor (test)', 'Proveedor B (test)'])
        link = lines[2].al_order_links[0]
        self.assertEqual((link['name'], link['label']),
                         (orders.filtered(lambda o: o.partner_id == self.vendor_b).name,
                          'Orden de compra'))
        # Reabierto: solo el saldo.
        again = self._wizard(request).create({})
        self.assertEqual({i.product_id: i.product_qty for i in again.item_ids},
                         {self.board: 76, self.rail: 34})

    def test_line_without_vendor(self):
        request = self._approved()
        wizard = self._wizard(request).create({})
        board, _screw, rail = self._items(wizard)
        board.al_supplier_id = self.vendor
        count = self.env['purchase.order'].search_count([])
        with self.assertRaisesRegex(UserError, r'Falta el proveedor en 1 línea con cantidad a '
                                               r'comprar: Riel \(test\)\. Elija el proveedor o '
                                               r'deje la cantidad en 0\.'):
            wizard.make_purchase_order()
        self.assertEqual(self.env['purchase.order'].search_count([]), count)
        # Con 0 queda fuera.
        rail.product_qty = 0
        action = wizard.make_purchase_order()
        order = self.env['purchase.order'].browse(action['domain'][0][2])
        self.assertEqual(order.order_line.product_id, self.board | self.screw)
        self.assertEqual(self._line(request, self.rail).al_qty_to_order, 54)

    def test_apply_vendor_to_marked_lines(self):
        wizard = self._wizard(self._approved()).create({})
        board, screw, rail = self._items(wizard)
        screw.al_selected = False
        with self.assertRaises(UserError):
            wizard.action_al_apply_supplier()
        wizard.al_apply_supplier_id = self.vendor_b
        action = wizard.action_al_apply_supplier()
        self.assertEqual((action['res_id'], action['target']), (wizard.id, 'new'))
        self.assertEqual((board | rail).al_supplier_id, self.vendor_b)
        self.assertEqual(screw.al_supplier_id, self.vendor)
        screw.product_qty = 0
        self.assertEqual(len(wizard.make_purchase_order()['domain'][0][2]), 1)

    def test_existing_rfq_takes_only_its_vendor(self):
        request = self._approved()
        existing = self.env['purchase.order'].create({'partner_id': self.vendor_b.id})
        with Form(self._wizard(request)) as form:
            for index in range(len(form.item_ids)):
                with form.item_ids.edit(index) as item:
                    if item.product_id == self.rail:
                        item.al_supplier_id = self.vendor_b
                    else:
                        item.al_supplier_id = self.vendor
            form.purchase_order_id = existing
            self.assertIn(existing.name, form.al_summary)
            self.assertIn('1 solicitud de presupuesto', form.al_summary)
        order_ids = form.record.make_purchase_order()['domain'][0][2]
        self.assertEqual(len(order_ids), 2)
        self.assertEqual(existing.order_line.product_id, self.rail)


@tagged('post_install', '-at_install')
class TestCrevalPackage15Exceed(CrevalPurchaseCommon):

    def test_text_of_each_document(self):
        Wizard = self.env['construction.plan.exceed.wizard']
        head = 'Se pide más de lo que queda en el plan. Justifique el exceso: '
        self.assertEqual(Wizard.new({}).approval_text, head + (
            'el documento recibirá la revisión adicional configurada en la empresa.'))
        request = self.env['construction.material.request'].create(
            {'project_id': self.site.id, 'date_required': self.today})
        self.assertEqual(Wizard.new({'material_request_id': request.id}).approval_text, head + (
            'quien aprueba el requerimiento de obra verá el exceso y su justificación.'))
        order = self.env['purchase.order'].create({'partner_id': self.vendor.id})
        if 'purchase_order_id' in Wizard._fields:
            self.assertEqual(Wizard.new({'purchase_order_id': order.id}).approval_text, head + (
                'la orden de compra espera la aprobación del exceso.'))
        if 'production_id' in Wizard._fields:
            production = self.env['mrp.production'].create({'product_id': self.board.id})
            self.assertEqual(Wizard.new({'production_id': production.id}).approval_text, head + (
                'la producción en taller espera la aprobación del exceso.'))


@tagged('post_install', '-at_install')
class TestCrevalPackage15Screens(CrevalPurchaseCommon, HttpCase):
    """Recorridos con las personas de cada proceso, sin derechos de
    administrador."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        env = cls.env
        # La prueba de pantalla recorre la obra sin las reglas de la base.
        if 'construction_approval_engine' in cls.company._fields:
            cls.company.construction_approval_engine = \
                cls.company._fields['construction_approval_engine'].selection[0][0]
        cls.vendor_b = env['res.partner'].create({'name': 'Aceros Beta (test)'})
        cls.boss = new_test_user(env, 'p15_g', groups='base.group_user', name='Gerente G (test)')

    def _form_url(self, record):
        return '/odoo/%s/%s' % (record._name, record.id)

    def test_seller_confirms_the_quotation(self):
        self.company.construction_default_manager_id = self.boss
        new_test_user(self.env, 'p15_v', name='Vendedor (test)',
                      groups='sales_team.group_sale_salesman_all_leads')
        service = self.env['product.product'].create({
            'name': 'Obra nueva (test)', 'type': 'service', 'service_tracking': 'project_only',
            'construction_creates_site': True})
        order = self.env['sale.order'].create({
            'partner_id': self.vendor.id, 'client_order_ref': 'P15-T1',
            'construction_site_name': 'Oficina',
            'order_line': [Command.create({'product_id': service.id})]})
        self.start_tour(self._form_url(order), 'al_planner_creval15_quotation', login='p15_v')
        self.assertEqual(order.order_line.project_id.user_id, self.boss)

    def test_resident_request(self):
        self.company.construction_exceed_policy_material = 'approval'
        draft = self.env['construction.material.request'].with_user(self.resident).create({
            'project_id': self.site.id, 'date_required': self.today,
            'line_ids': [Command.create({
                'product_id': self.board.id, 'product_qty': 3,
                'product_uom_id': self.board.uom_id.id})]})
        self.env.flush_all()
        self.env.cr.execute('UPDATE project_project SET user_id = NULL WHERE id = %s',
                            [self.site.id])
        self.env.invalidate_all()
        self.site.construction_code = 'P15-OLD'
        plan, _task = self._plan()
        plan.exceed_policy = 'approval'
        self.start_tour(self._form_url(draft), 'al_planner_creval15_stopped', login='p14_res')
        self.assertEqual(draft.state, 'draft')
        self.site.user_id = self.boss
        self.start_tour(self._form_url(draft), 'al_planner_creval15_exceed', login='p14_res')
        self.assertEqual(draft.construction_exceed_reason, 'Merma por cortes')

    def test_logistics_splits_by_vendor(self):
        request = self.env['purchase.request'].create({
            'line_ids': [Command.create({
                'product_id': product.id, 'product_qty': qty, 'name': product.name,
                'product_uom_id': product.uom_id.id})
                for product, qty in ((self.board, 126), (self.rail, 54))]})
        request.sudo().button_approved()
        self.start_tour(self._form_url(request), 'al_planner_creval15_rfq', login='p14_log_a')
        self.assertEqual(
            {line.order_id.partner_id: line.product_qty
             for line in request.line_ids.purchase_lines},
            {self.vendor: 50, self.vendor_b: 54})
        self.start_tour('/odoo/action-purchase_request.purchase_request_line_form_action',
                        'al_planner_creval15_lines', login='p14_log_a')

    def test_wizard_fits_a_small_screen(self):
        """CR-128: cinco líneas con nombre largo en 1280 × 720, sin desplazar
        la ventana y con el producto completo."""
        products = self.env['product.product'].create([{
            'name': 'Material de obra con nombre largo %s' % number, 'default_code': 'MAT-%s' % number,
            'is_storable': True, 'purchase_ok': True} for number in range(5)])
        request = self.env['purchase.request'].create({
            'line_ids': [Command.create({
                'product_id': product.id, 'product_qty': 10, 'name': product.name,
                'product_uom_id': product.uom_id.id}) for product in products]})
        request.sudo().button_approved()
        self.browser_size = '1280x720'
        self.start_tour(self._form_url(request), 'al_planner_creval15_rfq_size', login='p14_log_a')
