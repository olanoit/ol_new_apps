# -*- coding: utf-8 -*-
"""Paquete 11 de CREVAL: la venta crea la obra sin obras duplicadas (CR-99) y
con código y nombre obligatorios y únicos (CR-100). Datos ficticios."""
from odoo.exceptions import UserError
from odoo.tests import TransactionCase, new_test_user, tagged


@tagged('post_install', '-at_install')
class TestPackage11SaleCreatesSite(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        # Paquete 15, CR-126: la obra que nace de una venta lleva gerente.
        cls.env.company.construction_default_manager_id = cls.env.ref('base.user_admin')
        env = cls.env
        env.company.construction_code_from_name = False
        cls.partner = env['res.partner'].create({'name': 'Cliente P11 (test)', 'is_company': True})
        cls.partida = env['product.product'].create({
            'name': 'Partida de presupuesto P11 (test)', 'type': 'service',
            'service_tracking': 'project_only', 'construction_creates_site': True,
            'invoice_policy': 'delivery'})
        template = env['project.project'].create({'name': 'Plantilla Arquitectura P11 (test)'})
        cls.architecture = env['product.product'].create({
            'name': 'Diseño de arquitectura P11 (test)', 'type': 'service',
            'service_tracking': 'project_only', 'project_template_id': template.id})
        # Vendedor sin derechos de administrador ni permisos de Proyecto o
        # Inventario.
        cls.seller = new_test_user(env, 'p11_vendedor', name='Vendedor P11 (test)',
                                   groups='base.group_user,sales_team.group_sale_salesman')
        cls.site = cls._new_order('P11-01-26', 'Obra existente', lines=1).with_user(
            cls.seller)
        cls.site.action_confirm()
        cls.site_project = cls.site.order_line.project_id

    @classmethod
    def _new_order(cls, code=None, name=None, lines=1, product=None, **vals):
        values = dict({
            'partner_id': cls.partner.id, 'client_order_ref': code or False,
            'construction_site_name': name or False,
            'order_line': [(0, 0, {'product_id': (product or cls.partida).id,
                                   'name': 'Partida %s' % index, 'price_unit': 100.0})
                           for index in range(lines)]}, **vals)
        return cls.env['sale.order'].with_user(cls.seller).create(values)

    def _counts(self):
        locations = self.env['stock.location'].search_count([]) \
            if 'stock.location' in self.env else 0
        return self.env['project.project'].search_count([]), locations

    # CR-99 ------------------------------------------------------------
    def test_new_site_from_three_partidas(self):
        """Criterio 1: una venta nueva con tres partidas crea una sola obra
        con su código, cuenta, ubicación y contrato en borrador; las tres
        líneas quedan en ella."""
        order = self._new_order('P11-05-26', 'Oficinas', lines=3)
        order.action_confirm()
        project = order.order_line.project_id
        self.assertEqual(len(project), 1)
        self.assertTrue(project.is_construction_site)
        self.assertEqual(project.name, 'P11-05-26 Oficinas')
        self.assertEqual(project.construction_sale_order_id, order)
        if 'construction_code' in project._fields:
            self.assertEqual(project.construction_code, 'P11-05-26')
        if 'construction_location_id' in project._fields:
            self.assertEqual(project.sudo().construction_location_id.name, 'P11-05-26')
        self.assertEqual(project.sudo().account_id.code, 'P11-05-26')
        contract = self.env['construction.contract'].search([('sale_order_id', '=', order.id)])
        self.assertEqual(contract.state, 'draft')

    def test_linked_sale_does_not_create_site(self):
        """Criterio 2 (falla con 6c7c64a): una venta con «Proyecto» = la obra
        no crea proyecto ni ubicación; la línea queda en la obra."""
        before = self._counts()
        order = self._new_order(project_id=self.site_project.id)
        order.action_confirm()
        self.assertEqual(self._counts(), before)
        self.assertEqual(order.order_line.project_id, self.site_project)
        self.assertEqual(order.sudo().project_count, 1)

    def test_reconfirm_does_not_create_site(self):
        """Criterio 3: la orden del contrato, a borrador y confirmada otra
        vez, no crea otra obra."""
        order = self.site.sudo()
        order._action_cancel()
        order.action_draft()
        before = self._counts()
        order.with_user(self.seller).action_confirm()
        self.assertEqual(self._counts(), before)
        self.assertEqual(order.order_line.project_id, self.site_project)

    def test_architecture_creates_its_project(self):
        """Criterio 4 y CR-100, criterio 5: un servicio con plantilla crea su
        proyecto, sin código ni aviso."""
        order = self._new_order(product=self.architecture)
        order.action_confirm()
        project = order.order_line.project_id
        self.assertTrue(project)
        self.assertFalse(project.is_construction_site)

    # CR-100 -----------------------------------------------------------
    def test_without_reference(self):
        """Criterio 1: sin «Referencia del cliente» no confirma."""
        order = self._new_order(name='Sin código')
        with self.assertRaises(UserError) as error:
            order.action_confirm()
        self.assertIn('No se puede crear la obra de %s:' % order.name, str(error.exception))
        self.assertIn('Complete la Referencia del cliente (código de obra).', str(error.exception))
        self.assertEqual(order.state, 'draft')
        # Tampoco al «Solicitar aprobación» (gancho de al_sale_approval).
        with self.assertRaises(UserError):
            order._sale_approval_check_request()

    def test_repeated_code(self):
        """Criterio 2: el código repetido nombra la obra, también con
        mayúsculas distintas y espacios."""
        if 'construction_code' not in self.env['project.project']._fields:
            self.skipTest('Sin el código de obra (al_construction_material_request).')
        for code in ('P11-01-26', '  p11-01-26 '):
            order = self._new_order(code, 'Otra obra')
            with self.assertRaises(UserError) as error:
                order.action_confirm()
            self.assertIn('ya lo usa la obra «%s»' % self.site_project.display_name,
                          str(error.exception))

    def test_two_problems_one_warning(self):
        """Criterio 3: sin nombre y con código repetido, un solo aviso."""
        if 'construction_code' not in self.env['project.project']._fields:
            self.skipTest('Sin el código de obra (al_construction_material_request).')
        order = self._new_order('P11-01-26')
        with self.assertRaises(UserError) as error:
            order.action_confirm()
        message = str(error.exception)
        self.assertIn('Complete el Nombre de la obra.', message)
        self.assertIn('ya lo usa la obra', message)

    def test_linked_sale_without_reference(self):
        """Criterio 4: una venta enlazada a la obra y sin referencia se
        confirma sin aviso."""
        order = self._new_order(project_id=self.site_project.id)
        order.action_confirm()
        self.assertEqual(order.state, 'sale')

    def test_seller_opens_quotation_with_code_of_another_seller(self):
        """Odoo avisa las órdenes con la misma Referencia del cliente; el
        vendedor que solo ve lo suyo abre su cotización aunque el código esté
        en la venta de otro vendedor (antes, error de acceso)."""
        other = new_test_user(self.env, 'p11_otro_vendedor', name='Otro vendedor P11 (test)',
                              groups='base.group_user,sales_team.group_sale_salesman')
        self.env['sale.order'].with_user(other).create({
            'partner_id': self.partner.id, 'client_order_ref': 'P11-09-26'})
        mine = self._new_order('P11-09-26', 'Mía')
        mine.invalidate_recordset(['duplicated_order_ids'])
        self.assertFalse(mine.duplicated_order_ids)
        mine.read(['duplicated_order_ids', 'name'])
