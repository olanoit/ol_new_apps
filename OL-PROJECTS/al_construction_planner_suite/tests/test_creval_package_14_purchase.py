# -*- coding: utf-8 -*-
"""Paquete 14 de CREVAL, entrega 1 · compras de la obra.

- CR-114: lo que una orden no compró vuelve a «Por ordenar»; tablero con «Por
  ordenar» y «A comprar» por separado, y horizonte «Todo el plan».
- CR-115: la compra masiva «Directo a la obra» entra en la obra, o en el
  central con su traslado encadenado.
- CR-116: aprobador, costo estimado, partida y fechas de la compra masiva.
- CR-117: botones por estado, cierre con saldo y cierre automático.
- CR-123: logística trabaja todos, el residente consulta los suyos."""
from datetime import timedelta

from odoo import Command, fields
from odoo.exceptions import AccessError, UserError
from odoo.tests import Form, TransactionCase, new_test_user, tagged

MR = 'al_construction_material_request.'
CLOSE = MR + 'group_purchase_request_close'


class CrevalPurchaseCommon(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        env = cls.env
        cls.company = env.company
        cls.company._al_construction_ensure_setup()
        cls.company.construction_direct_purchase_in_warehouse = False
        env['tier.definition'].search([('model', 'in', (
            'construction.resource.plan', 'construction.material.request',
            'purchase.order'))]).active = False
        buyer = MR + 'group_construction_logistics,purchase.group_purchase_user'
        cls.logistics_a = new_test_user(env, 'p14_log_a', groups=buyer, name='Logística A (test)')
        cls.logistics_b = new_test_user(env, 'p14_log_b', groups=buyer, name='Logística B (test)')
        cls.resident = new_test_user(env, 'p14_res', groups=MR + 'group_construction_requester',
                                     name='Residente (test)')
        cls.other = new_test_user(env, 'p14_otro', groups='base.group_user', name='Otra área (test)')
        cls.manager = new_test_user(
            env, 'p14_ger', name='Gerencia (test)',
            groups=MR + 'group_construction_operations_manager,'
                        'purchase_request.group_purchase_request_manager')
        cls.vendor = env['res.partner'].create({'name': 'Proveedor (test)'})
        cls.site = env['project.project'].create({
            'name': 'Obra compras (test)', 'is_construction_site': True, 'user_id': cls.resident.id,
            'construction_purchase_destination': 'project'})
        cls.site.message_subscribe(cls.resident.partner_id.ids)
        cls.board, cls.rail = env['product.product'].create([
            {'name': 'Placa (test)', 'type': 'consu', 'is_storable': True, 'supplier_taxes_id': False},
            {'name': 'Riel (test)', 'type': 'consu', 'is_storable': True, 'supplier_taxes_id': False}])
        cls.today = fields.Date.context_today(cls.site)

    def _plan(self, board=126.0, rail=54.0, date=None):
        task = self.env['project.task'].create(
            {'name': '01.01.01 Muro (test)', 'project_id': self.site.id})
        plan = self.env['construction.resource.plan'].create({'project_id': self.site.id})
        for product, qty, price in ((self.board, board, 6.5), (self.rail, rail, 4.0)):
            self.env['construction.resource.plan.line'].create({
                'plan_id': plan.id, 'task_id': task.id, 'resource_type': 'material',
                'product_id': product.id, 'product_uom_id': product.uom_id.id,
                'qty_planned': qty, 'price_unit_planned': price,
                'date_needed': date or self.today,
                'analytic_distribution': {str(self.site.account_id.id): 100.0}})
        plan.write({'state': 'approved'})
        return plan, task

    def _mass(self, plan, user=None):
        """Compra masiva de toda la obra, aprobada."""
        wizard = self.env['construction.plan.purchase.wizard'].with_context(
            default_plan_id=plan.id, construction_selection_project=True).create({})
        return self.env['purchase.request'].browse(wizard.action_create()['res_id'])

    def _order(self, request, quantities=None, user=None, confirm=True):
        maker = self.env['purchase.request.line.make.purchase.order'].with_user(
            user or self.logistics_a).with_context(
                active_model='purchase.request', active_ids=request.ids).create(
                    {'supplier_id': self.vendor.id})
        for item in maker.item_ids:
            qty = (quantities or {}).get(item.product_id, item.product_qty)
            if qty:
                item.product_qty = qty
            else:
                item.unlink()
        action = maker.make_purchase_order()
        order = self.env['purchase.order'].browse(set(action['domain'][0][2]))
        if confirm:
            order.button_confirm()
        return order

    def _line(self, request, product):
        return request.line_ids.filtered(lambda line: line.product_id == product)

    def _request(self, qty=10.0):
        """Requerimiento de obra del residente, aprobado."""
        with Form(self.env['construction.material.request'].with_user(self.resident)) as form:
            form.project_id = self.site
            form.date_required = self.today + timedelta(days=3)
            with form.line_ids.new() as line:
                line.product_id = self.board
                line.product_qty = qty
        request = form.record
        request.sudo().write({'state': 'approved'})
        return request


@tagged('post_install', '-at_install')
class TestCrevalPackage14Purchase(CrevalPurchaseCommon):

    # ------------------------------------------------------------------
    # CR-114
    # ------------------------------------------------------------------
    def test_what_the_order_left_out_can_be_ordered(self):
        plan, _task = self._plan()
        request = self._mass(plan)
        request.with_user(self.manager).sudo().button_approved()
        # La orden compra lo que se escribe en el asistente, no el total.
        order = self._order(request, {self.board: 50, self.rail: 20})
        self.assertEqual(sorted(order.order_line.mapped('product_qty')), [20, 50])
        board, rail = self._line(request, self.board), self._line(request, self.rail)
        self.assertEqual((board.al_qty_to_order, rail.al_qty_to_order), (76, 34))
        maker = self.env['purchase.request.line.make.purchase.order'].with_user(
            self.logistics_b).with_context(
                active_model='purchase.request', active_ids=request.ids).create(
                    {'supplier_id': self.vendor.id})
        self.assertEqual(sorted(maker.item_ids.mapped('product_qty')), [34, 76])
        # Bajar la orden.
        order.order_line.filtered(lambda l: l.product_id == self.board).product_qty = 40
        self.assertEqual(board.al_qty_to_order, 86)
        # Borrar una orden en borrador.
        second = self._order(request, {self.board: 86, self.rail: 34}, confirm=False)
        self.assertEqual((board.al_qty_to_order, rail.al_qty_to_order), (0, 0))
        # Todo en solicitudes sin confirmar: se puede cotizar a otro proveedor,
        # pero la cantidad la escribe quien compra.
        self.assertFalse(request.al_has_to_order)
        self.assertTrue(request.al_can_quote)
        other = self.env['purchase.request.line.make.purchase.order'].with_context(
            active_model='purchase.request', active_ids=request.ids).create(
                {'supplier_id': self.vendor.id})
        self.assertEqual(other.item_ids.mapped('product_qty'), [0, 0])
        with self.assertRaises(UserError):
            other.make_purchase_order()
        second.button_cancel()
        self.assertEqual(rail.al_qty_to_order, 34)
        second.unlink()
        self.assertEqual((board.al_qty_to_order, rail.al_qty_to_order), (86, 34))
        # Cancelar.
        order.button_cancel()
        self.assertEqual((board.al_qty_to_order, rail.al_qty_to_order), (126, 54))

    def test_two_requests_in_one_order_line(self):
        plan, _task = self._plan(board=100, rail=0.001)
        first = self._mass(plan)
        first.button_approved()
        line = self._line(first, self.board)
        second = first.copy()
        second.line_ids.filtered(lambda l: l.product_id == self.board).product_qty = 50
        second.line_ids.filtered(lambda l: l.product_id == self.rail).unlink()
        second.button_approved()
        second.line_ids.construction_plan_mode = 'project'
        second.construction_plan_id = plan
        maker = self.env['purchase.request.line.make.purchase.order'].with_context(
            active_model='purchase.request.line', active_ids=(line | second.line_ids).ids,
        ).create({'supplier_id': self.vendor.id})
        order = self.env['purchase.order'].browse(
            set(maker.make_purchase_order()['domain'][0][2]))
        po_line = order.order_line
        self.assertEqual((len(po_line), po_line.product_qty), (1, 150))
        self.assertEqual((line.al_qty_to_order, second.line_ids.al_qty_to_order), (0, 0))
        # Se compra 120 de 150: cada solicitud conserva su parte (2/3 y 1/3).
        po_line.product_qty = 120
        self.assertAlmostEqual(line.al_qty_to_order, 20)
        self.assertAlmostEqual(second.line_ids.al_qty_to_order, 10)

    def test_balance_added_to_the_same_order(self):
        plan, _task = self._plan()
        request = self._mass(plan)
        request.button_approved()
        order = self._order(request, {self.board: 50}, confirm=False)
        self.assertEqual(order.order_line.filtered(
            lambda l: l.product_id == self.board).product_qty, 50)
        maker = self.env['purchase.request.line.make.purchase.order'].with_context(
            active_model='purchase.request.line',
            active_ids=self._line(request, self.board).ids,
        ).create({'supplier_id': self.vendor.id, 'purchase_order_id': order.id})
        self.assertEqual(maker.item_ids.product_qty, 76)
        maker.make_purchase_order()
        line = order.order_line.filtered(lambda l: l.product_id == self.board)
        self.assertEqual((len(line), line.product_qty), (1, 126))
        self.assertEqual(self._line(request, self.board).al_qty_to_order, 0)

    def test_board_splits_to_order_from_to_buy(self):
        plan, _task = self._plan()
        Board = self.env['construction.supply.board'].with_user(self.logistics_a).sudo()
        row = {r['product_id']: r for r in Board.get_board(self.site.id)['rows']}[self.board.id]
        self.assertEqual((row['to_order'], row['to_buy']), (0, 126))
        request = self._mass(plan)
        request.button_approved()
        self._order(request, {self.board: 50, self.rail: 20})
        data = Board.get_board(self.site.id)
        row = {r['product_id']: r for r in data['rows']}[self.board.id]
        self.assertEqual((row['on_order'], row['to_order'], row['to_buy']), (50, 76, 0))
        self.assertEqual(row['requests'], [{'id': request.id, 'name': request.name}])
        # La compra masiva no propone lo que ya está pedido.
        wizard = self.env['construction.plan.purchase.wizard'].with_context(
            default_plan_id=plan.id, construction_selection_project=True).create({})
        self.assertFalse(wizard.line_ids)
        # Una cotización no confirmada no es OC ni vuelve a comprarse.
        self._order(request, {self.board: 76, self.rail: 34}, confirm=False)
        row = {r['product_id']: r
               for r in Board.get_board(self.site.id)['rows']}[self.board.id]
        self.assertEqual((row['on_order'], row['quoted'], row['to_order'], row['to_buy']),
                         (50, 76, 0, 0))

    def test_board_opens_on_the_whole_plan(self):
        self._plan(date=self.today + timedelta(weeks=9))
        Board = self.env['construction.supply.board']
        data = Board.get_board(self.site.id)
        self.assertEqual(data['weeks_option'], 0)
        row = {r['product_id']: r for r in data['rows']}[self.board.id]
        self.assertEqual(row['to_buy'], 126)
        self.assertEqual(Board.get_board(self.site.id, {'weeks': 4})['weeks_option'], 4)
        action = Board.action_open_purchase(self.site.id, [self.board.id], {'weeks': 0})
        self.assertFalse(action['context']['default_date_to'])

    # ------------------------------------------------------------------
    # CR-115
    # ------------------------------------------------------------------
    def test_direct_purchase_is_received_on_site(self):
        plan, task = self._plan()
        request = self._mass(plan)
        request.button_approved()
        order = self._order(request)
        self.assertEqual(order.project_id, self.site)
        self.assertEqual(order.order_line.construction_request_task_ids, task)
        receipt = order.picking_ids
        site = self.site.construction_location_id
        self.assertEqual(receipt.location_dest_id, site)
        self.assertEqual(receipt.move_ids.location_dest_id, site)
        self.assertEqual(receipt.project_id, self.site)
        self.assertEqual(order.order_line[0].analytic_distribution,
                         {str(self.site.account_id.id): 100.0})
        keeper = new_test_user(self.env, 'p14_alm', groups='stock.group_stock_user')
        receipt.move_ids.picked = True
        receipt.with_user(keeper).button_validate()
        self.assertEqual(self.board.with_context(location=site.id).qty_available, 126)
        body = request.message_ids.filtered(lambda m: 'Recepción hecha' in (m.body or ''))
        self.assertTrue(body)
        self.assertIn(request.name, body[0].body)
        self.assertNotIn('Receipt', body[0].body)

    def test_direct_purchase_through_the_warehouse(self):
        self.company.construction_direct_purchase_in_warehouse = True
        plan, _task = self._plan()
        request = self._mass(plan)
        request.button_approved()
        order = self._order(request)
        site = self.site.construction_location_id
        receipt = order.picking_ids.filtered(lambda p: p.picking_type_code == 'incoming')
        self.assertNotIn(site, receipt.move_ids.location_dest_id)
        transfer = receipt.move_ids.move_dest_ids.picking_id
        self.assertEqual(len(transfer), 1)
        self.assertEqual(transfer.state, 'waiting')
        self.assertEqual(transfer.project_id, self.site)
        self.assertEqual(transfer.move_ids.location_final_id or transfer.location_dest_id, site)
        receipt.move_ids.picked = True
        receipt.button_validate()
        self.assertEqual(transfer.state, 'assigned')
        # El costo entró con la orden: el traslado no lo repite.
        self.assertEqual(transfer.move_ids[0]._get_analytic_distribution(), {})

    def test_general_stock_still_goes_to_the_warehouse(self):
        self.site.construction_purchase_destination = 'general'
        plan, _task = self._plan()
        request = self._mass(plan)
        request.button_approved()
        order = self._order(request)
        self.assertEqual(order.picking_ids.move_ids.location_dest_id,
                         order.picking_type_id.default_location_dest_id)
        self.assertFalse(any(order.order_line.mapped('analytic_distribution')))

    # ------------------------------------------------------------------
    # CR-116
    # ------------------------------------------------------------------
    def test_mass_purchase_request_is_complete(self):
        self.company.construction_purchase_approver_id = self.manager
        plan, task = self._plan(board=153, date=self.today - timedelta(days=5))
        request = self._mass(plan)
        self.assertEqual(request.assigned_to, self.manager)
        board = self._line(request, self.board)
        self.assertEqual(board.estimated_cost, 994.5)
        self.assertEqual(board.construction_task_ids, task)
        self.assertEqual(set(request.line_ids.mapped('date_required')), {self.today})
        request.with_user(self.logistics_a).button_to_approve()
        activity = request.activity_ids.filtered(lambda a: a.user_id == self.manager)
        self.assertEqual(len(activity), 1)
        request.with_user(self.manager).button_approved()
        self.assertEqual(request.state, 'approved')
        self.assertFalse(request.activity_ids.filtered(lambda a: a.user_id == self.manager))

    def test_mass_purchase_without_approver(self):
        self.company.construction_purchase_approver_id = False
        plan, _task = self._plan()
        request = self._mass(plan)
        self.assertFalse(request.assigned_to)
        request.button_to_approve()
        self.assertFalse(request.activity_ids)

    # ------------------------------------------------------------------
    # CR-117
    # ------------------------------------------------------------------
    def _buttons(self, request, user):
        """Textos de los botones que ese usuario ve en la cabecera."""
        from lxml import etree
        from odoo.tools.safe_eval import safe_eval
        record = request.with_user(user)
        arch = etree.fromstring(record.get_view(view_type='form')['arch'])
        values = {name: record[name] for name in record._fields
                  if any(name in (button.get('invisible') or '')
                         for button in arch.xpath('//header/button'))}
        return [button.get('string') for button in arch.xpath('//header/button')
                if not safe_eval(button.get('invisible') or 'False', values)]

    def test_buttons_by_state(self):
        plan, _task = self._plan()
        request = self._mass(plan)
        self.assertEqual(self._buttons(request, self.logistics_a),
                         ['Solicitar aprobación', 'Cancelar'])
        request.button_to_approve()
        self.assertEqual(self._buttons(request, self.manager),
                         ['Aprobar', 'Rechazar', 'Volver a borrador'])
        self.assertFalse(self._buttons(request, self.logistics_a))
        request.button_rejected()
        self.assertEqual(self._buttons(request, self.manager), ['Volver a borrador'])
        request.button_draft()
        request.button_approved()
        self.assertEqual(self._buttons(request, self.logistics_a),
                         ['Crear solicitud de presupuesto'])
        self.logistics_b.group_ids |= self.env.ref(CLOSE)
        self.assertEqual(self._buttons(request, self.logistics_b),
                         ['Crear solicitud de presupuesto', 'Cerrar requerimiento'])
        self._order(request, {self.board: 50, self.rail: 20})
        self.assertEqual(request.state, 'in_progress')
        self.assertEqual(self._buttons(request, self.logistics_b),
                         ['Crear solicitud de presupuesto', 'Cerrar requerimiento'])
        self._order(request)
        self.assertFalse(self._buttons(request, self.logistics_b))

    def test_close_with_balance(self):
        plan, _task = self._plan()
        request = self._mass(plan)
        request.write({'requested_by': self.resident.id,
                       'construction_buyer_id': self.logistics_a.id})
        request.button_approved()
        self._order(request, {self.board: 50, self.rail: 20})
        Wizard = self.env['al.purchase.request.close.wizard']
        with self.assertRaises(AccessError):
            Wizard.with_user(self.logistics_b).create(
                {'request_id': request.id, 'reason': 'No corresponde'})
        with self.assertRaises(AccessError):
            request.with_user(self.logistics_b).button_done()
        self.manager.group_ids |= self.env.ref(CLOSE)
        wizard = Wizard.with_user(self.manager).create(
            {'request_id': request.id, 'reason': 'Se compra en otra obra'})
        self.assertEqual(sorted(wizard.line_ids.mapped('al_qty_to_order')), [34, 76])
        wizard.action_close()
        self.assertEqual(request.state, 'done')
        message = request.message_ids.filtered(lambda m: 'Se compra en otra obra' in (m.body or ''))
        self.assertTrue(message)
        self.assertIn('76.00', message[0].body)
        self.assertEqual(set(request.activity_ids.user_id), {self.resident, self.logistics_a})
        # Lo que no se ordenó vuelve a la necesidad del plan.
        wizard = self.env['construction.plan.purchase.wizard'].with_context(
            default_plan_id=plan.id, construction_selection_project=True).create({})
        self.assertEqual(sorted(wizard.line_ids.mapped('qty_need')), [34, 76])
        # Lo cerró una persona: cambiar una orden no lo reabre.
        request.line_ids.purchase_lines[0].product_qty -= 1
        self.assertEqual(request.state, 'done')

    def test_closes_by_itself_and_reopens(self):
        plan, _task = self._plan()
        request = self._mass(plan)
        request.button_approved()
        first = self._order(request, {self.board: 50, self.rail: 20})
        self.assertEqual(request.state, 'in_progress')
        second = self._order(request, confirm=False)
        self.assertEqual(request.state, 'in_progress', 'falta confirmar la segunda orden')
        second.with_user(self.logistics_a).button_confirm()
        self.assertEqual(request.state, 'done')
        first.button_cancel()
        self.assertEqual(request.state, 'in_progress')
        self.assertEqual(self._line(request, self.board).al_qty_to_order, 50)

    def test_logistics_does_not_approve(self):
        plan, _task = self._plan()
        request = self._mass(plan)
        request.button_to_approve()
        for method in ('button_approved', 'button_rejected', 'button_draft'):
            with self.assertRaises(AccessError):
                getattr(request.with_user(self.logistics_a), method)()
        request.button_approved()
        with self.assertRaises(UserError):
            request.with_user(self.manager).button_rejected()

    def test_one_name_in_spanish(self):
        self.env['res.lang']._activate_lang('es_PE')
        self.env['ir.module.module'].search(
            [('name', '=', 'purchase_request')])._update_translations(['es_PE'])
        request = self.env['purchase.request'].with_context(lang='es_PE')
        self.assertEqual(self.env['ir.model'].with_context(lang='es_PE')._get(
            'purchase.request').name, 'Requerimiento de compra')
        states = dict(request._fields['state']._description_selection(request.env))
        self.assertEqual(states, {
            'draft': 'Borrador', 'to_approve': 'Por aprobar', 'approved': 'Aprobado',
            'in_progress': 'En progreso', 'done': 'Hecho', 'rejected': 'Rechazado'})
        menus = self.env['ir.ui.menu'].with_context(lang='es_PE', **{'ir.ui.menu.full_list': True})
        for xmlid in ('menu_purchase_request_pro_mgt', 'parent_menu_purchase_request',
                      'menu_purchase_request_act'):
            menu = menus.browse(self.env.ref('purchase_request.%s' % xmlid).id)
            self.assertEqual(menu.name, 'Requerimientos de compra')
        for view_type in ('form', 'list', 'search'):
            arch = request.get_view(view_type=view_type)['arch'].lower()
            for wrong in ('solicitud de compra', 'solicitudes de compra', 'petición de compra'):
                self.assertNotIn(wrong, arch)

    # ------------------------------------------------------------------
    # CR-123
    # ------------------------------------------------------------------
    def test_two_buyers_and_the_resident(self):
        request = self._request()
        request.with_user(self.logistics_a).action_process()
        purchase = request.sudo().purchase_request_ids.sudo(False)
        self.assertEqual(purchase.sudo().state, 'approved')
        self.assertEqual(purchase.requested_by, self.resident)
        self.assertEqual(purchase.construction_buyer_id, self.logistics_a)
        self.assertEqual(purchase.construction_project_id, self.site)
        # B compra lo que procesó A.
        order = self._order(purchase.with_env(self.env), user=self.logistics_b)
        self.assertTrue(order)
        self.assertEqual(purchase.construction_buyer_id, self.logistics_a)
        # El residente lo lee completo, sin botones y sin poder editarlo.
        as_resident = purchase.with_user(self.resident)
        self.assertFalse(self._buttons(purchase, self.resident))
        with Form(as_resident) as form:
            self.assertEqual(form.requested_by, self.resident)
        self.assertEqual(as_resident.purchase_count, 1)
        for vals in ({'origin': 'x'}, {'line_ids': [Command.update(
                purchase.line_ids.id, {'product_qty': 1})]}):
            with self.assertRaises(AccessError):
                as_resident.write(vals)
        # Con el grupo de OCA tampoco lo edita, aunque figure como solicitante.
        self.resident.group_ids |= self.env.ref('purchase_request.group_purchase_request_user')
        with self.assertRaises(AccessError):
            as_resident.write({'origin': 'x'})

    def test_other_area_sees_nothing(self):
        plan, _task = self._plan()
        request = self._mass(plan)
        self.assertTrue(self.env['purchase.request'].with_user(
            self.logistics_b).search([('id', '=', request.id)]))
        with self.assertRaises(AccessError):
            self.env['purchase.request'].with_user(self.other).search([('id', '=', request.id)])
        self.other.group_ids |= self.env.ref('purchase_request.group_purchase_request_user')
        self.assertFalse(self.env['purchase.request'].with_user(
            self.other).search([('id', '=', request.id)]))

    def test_work_list(self):
        plan, _task = self._plan()
        request = self._mass(plan)
        request.button_approved()
        request.construction_buyer_id = self.logistics_a
        self.assertEqual(request.al_to_order_label, '2 productos')
        Request = self.env['purchase.request'].with_user(self.logistics_a)
        view = Request.get_view(view_type='list')['arch']
        for name in ('origin', 'construction_project_id', 'requested_by', 'construction_buyer_id',
                     'construction_approver_label', 'state', 'al_to_order_label'):
            self.assertIn('name="%s"' % name, view)
        search = Request.get_view(view_type='search')['arch']
        for name in ('al_to_order', 'al_my_purchases', 'al_by_site'):
            self.assertIn('name="%s"' % name, search)
        self.assertIn(request, Request.search([('construction_buyer_id', '=', self.logistics_a.id)]))
