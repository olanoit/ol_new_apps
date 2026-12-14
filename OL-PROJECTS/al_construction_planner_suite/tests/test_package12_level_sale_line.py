# -*- coding: utf-8 -*-
"""Paquete 12 de CREVAL: los nodos de nivel no heredan la línea de venta de
la obra (CR-101) y el precio de las capas se redondea a «Product Price»
(CR-102). Datos ficticios."""
from odoo import Command
from odoo.tests import TransactionCase, new_test_user, tagged
from odoo.tools import float_round


@tagged('post_install', '-at_install')
class TestPackage12LevelSaleLine(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        # Paquete 15, CR-126: la obra que nace de una venta lleva gerente.
        cls.env.company.construction_default_manager_id = cls.env.ref('base.user_admin')
        env = cls.env
        env.company.construction_code_from_name = False
        cls.partner = env['res.partner'].create({'name': 'Cliente P12 (test)', 'is_company': True})
        cls.partida = env['product.product'].create({
            'name': 'Partida de presupuesto P12 (test)', 'type': 'service',
            'service_tracking': 'project_only', 'construction_creates_site': True,
            'invoice_policy': 'delivery'})
        # Ventas y Planificación, sin derechos de administrador.
        grp = 'al_construction_planner.group_planner_'
        cls.user = new_test_user(
            env, 'p12_vendedor_planificador', name='Vendedor planificador P12 (test)',
            groups='base.group_user,sales_team.group_sale_salesman,'
                   f'{grp}planner,{grp}amounts')
        cls.any_level = env['construction.level.template'].create({
            'name': 'PROF 4 P12 (test)', 'apu_any_level': True, 'line_ids': [
                Command.create({'sequence': 10, 'name': 'Especialidad', 'role': 'group'}),
                Command.create({'sequence': 20, 'name': 'Sub-especialidad', 'role': 'group'}),
                Command.create({'sequence': 30, 'name': 'Partida', 'role': 'space'})]})
        cls.fixed = env['construction.level.template'].create({
            'name': 'Tres niveles fijos P12 (test)', 'line_ids': [
                Command.create({'sequence': 10, 'name': 'Sección', 'role': 'group'}),
                Command.create({'sequence': 20, 'name': 'Subsección', 'role': 'group'}),
                Command.create({'sequence': 30, 'name': 'Partida', 'role': 'space'})]})

    # Utilidades ---------------------------------------------------------
    def _order(self, code, lines, **vals):
        values = dict({
            'partner_id': self.partner.id, 'client_order_ref': code,
            'construction_site_name': 'Obra %s' % code,
            'order_line': [Command.create(dict({
                'product_id': self.partida.id, 'product_uom_qty': 1.0,
                'price_unit': 100.0}, **line)) for line in lines]}, **vals)
        return self.env['sale.order'].with_user(self.user).create(values)

    @staticmethod
    def _path_lines(prefix):
        """Dos partidas bajo 01 › 01.01 y una bajo 01 › 01.02."""
        return [{'name': '%s %s' % (item, name), 'construction_budget_item': item,
                 'construction_budget_path': [['01', '01 OBRAS PROVISIONALES'],
                                              [sub, '%s %s' % (sub, prefix)]]}
                for item, sub, name in (('01.01.01', '01.01', 'Cartel de obra'),
                                        ('01.01.02', '01.01', 'Caseta'),
                                        ('01.02.01', '01.02', 'Trazo'))]

    def _site_from_sale(self, code, template, lines):
        order = self._order(code, lines)
        order.action_confirm()
        site = order.order_line.project_id
        self.assertEqual(len(site), 1)
        site.sudo().construction_level_template_id = template
        return order, site

    def _tasks(self, site):
        return self.env['project.task'].search([('project_id', '=', site.id)])

    def _assert_nodes(self, order, site):
        """Criterio 2: ningún nodo de nivel tiene línea de venta; cada
        partida tiene la suya."""
        tasks = self._tasks(site)
        partidas = tasks.filtered('construction_has_apu')
        self.assertEqual(len(partidas), len(order.order_line))
        self.assertFalse((tasks - partidas).sale_line_id)
        self.assertEqual(partidas.sale_line_id, order.order_line)
        for partida in partidas:
            self.assertIn(partida.sale_line_id.construction_budget_item or
                          partida.sale_line_id.name, partida.name)
        by_line = self.env['project.task']._construction_partida_by_line(
            site, order.order_line)
        self.assertEqual(set(by_line.values()), set(partidas))

    # CR-101 -------------------------------------------------------------
    def test_any_level_sale_creates_site(self):
        """Venta nueva con «Crea una obra» y plantilla con «APU en cualquier
        nivel»: la obra lleva la línea de venta de la primera partida, pero
        sus niveles no la heredan y el envío no choca con el anidamiento."""
        order, site = self._site_from_sale('P12-01-26', self.any_level,
                                           self._path_lines('A'))
        self.assertTrue(site.sale_line_id, 'precondición: la obra tiene línea de venta')
        order.with_user(self.user).action_construction_create_levels()
        self._assert_nodes(order, site)
        self.assertEqual(len(self._tasks(site)), 3 + 3, '01, 01.01, 01.02 y tres partidas')
        # Volver a enviar no duplica.
        order.with_user(self.user).action_construction_create_levels()
        self.assertEqual(len(self._tasks(site)), 6)

    def test_fixed_levels(self):
        """Plantilla de tres niveles fijos: secciones y subsecciones sin
        línea de venta."""
        order = self._order('P12-02-26', [
            {'display_type': 'line_section', 'name': 'Estructuras', 'product_id': False,
             'product_uom_qty': 0, 'price_unit': 0},
            {'display_type': 'line_subsection', 'name': 'Concreto', 'product_id': False,
             'product_uom_qty': 0, 'price_unit': 0},
            {'name': 'Zapatas'}, {'name': 'Columnas'}])
        order.action_confirm()
        site = order.order_line.project_id
        site.sudo().construction_level_template_id = self.fixed
        order.with_user(self.user).action_construction_create_levels()
        tasks = self._tasks(site)
        partidas = tasks.filtered('sale_line_id')
        self.assertEqual(set(partidas.mapped('name')), {'Zapatas', 'Columnas'})
        self.assertEqual(len(tasks - partidas), 2)
        self.assertTrue(all(t.construction_level_line_id == self.fixed.line_ids.sorted(
            'sequence')[2] for t in partidas))

    def test_linked_sale_to_existing_site(self):
        """Venta adicional enlazada a una obra ya creada (CR-99): sus
        partidas se agregan sin dar línea a los niveles."""
        order, site = self._site_from_sale('P12-03-26', self.any_level,
                                           self._path_lines('A'))
        order.with_user(self.user).action_construction_create_levels()
        extra = self.env['sale.order'].with_user(self.user).create({
            'partner_id': self.partner.id, 'project_id': site.id,
            'order_line': [Command.create({
                'product_id': self.partida.id, 'product_uom_qty': 1.0, 'price_unit': 50.0,
                'name': '01.01.03 Cerco', 'construction_budget_item': '01.01.03',
                'construction_budget_path': [['01', '01 OBRAS PROVISIONALES'],
                                             ['01.01', '01.01 A']]})]})
        extra.action_confirm()
        extra.with_user(self.user).action_construction_create_levels()
        tasks = self._tasks(site)
        self.assertEqual(len(tasks), 7)
        levels = tasks.filtered(lambda t: not t.construction_has_apu)
        self.assertFalse(levels.sale_line_id)
        self.assertEqual(tasks.filtered('construction_has_apu').sale_line_id,
                         order.order_line | extra.order_line)

    def test_site_loaded_before_package(self):
        """Criterio 4: una obra cargada antes del paquete, con la línea de la
        obra en sus niveles, vuelve a importar sin duplicar y sus niveles
        sueltan la línea; la partida se busca entre los nodos con APU."""
        order, site = self._site_from_sale('P12-04-26', self.any_level,
                                           self._path_lines('A'))
        order.with_user(self.user).action_construction_create_levels()
        tasks = self._tasks(site)
        levels = tasks.filtered(lambda t: not t.construction_has_apu)
        # Como quedaban antes del paquete 12.
        levels.sale_line_id = site.sale_line_id
        by_line = self.env['project.task']._construction_partida_by_line(
            site, order.order_line)
        self.assertTrue(by_line[site.sale_line_id].construction_has_apu,
                        'el nodo de nivel con la línea no se toma por la partida')
        order.with_user(self.user).action_construction_create_levels()
        self.assertEqual(self._tasks(site), tasks)
        self.assertFalse(levels.sale_line_id)
        self._assert_nodes(order, site)

    def test_manual_level_node(self):
        """Un nodo de nivel creado a mano en la obra tampoco hereda la línea
        de venta; un nodo con APU sí, como en Odoo."""
        order, site = self._site_from_sale('P12-06-26', self.any_level,
                                           self._path_lines('A'))
        levels = self.any_level.line_ids.sorted('sequence')
        Task = self.env['project.task'].with_user(self.user)
        group = Task.create({'name': '02 ESTRUCTURAS', 'project_id': site.id,
                             'construction_level_line_id': levels[0].id})
        self.assertFalse(group.sale_line_id)
        apu = Task.create({'name': '02.01 Zapata', 'project_id': site.id,
                           'parent_id': group.id, 'construction_level_line_id': levels[1].id,
                           'construction_has_apu': True})
        self.assertEqual(apu.sale_line_id, site.sale_line_id)

    def test_subpartida_keeps_parent_line(self):
        """Lo que no cambia: la subpartida hereda la línea de su partida."""
        order, site = self._site_from_sale('P12-05-26', self.any_level,
                                           self._path_lines('A'))
        order.with_user(self.user).action_construction_create_levels()
        partida = self._tasks(site).filtered('construction_has_apu')[:1]
        child = self.env['project.task'].create({
            'name': 'Subpartida', 'project_id': site.id, 'parent_id': partida.id})
        self.assertEqual(child.sale_line_id, partida.sale_line_id)
        by_line = self.env['project.task']._construction_partida_by_line(
            site, partida.sale_line_id)
        self.assertEqual(by_line[partida.sale_line_id], partida)

    # CR-102 -------------------------------------------------------------
    def _layer_order(self, rounding, currency=None):
        self.env.company.tax_calculation_rounding_method = rounding
        tax = self.env['account.tax'].create({
            'name': 'IGV 18 P12 (test)', 'amount': 18.0, 'type_tax_use': 'sale',
            'company_id': self.env.company.id})
        vals = {}
        if currency:
            currency.sudo().active = True
            vals['pricelist_id'] = self.env['product.pricelist'].create({
                'name': 'Lista P12 %s (test)' % currency.name, 'currency_id': currency.id}).id
        # 123.4567 × 1.25 = 154.320875 y 2.5555 × 1.25 = 3.194375.
        lines = [{'name': 'Partida %s' % index, 'construction_qty_real': qty,
                  'construction_cost_apu': cost, 'construction_margin_pct': 25.0,
                  'tax_ids': [Command.set(tax.ids)]}
                 for index, (qty, cost) in enumerate(
                     ((37.13, 123.4567), (12.57, 2.5555), (3.0, 0.3333), (101.29, 47.0113)))]
        return self._order('P12-10-26', lines, **vals)

    def _assert_rounded(self, order, digits):
        """Criterio 3: ninguna línea con más decimales que «Product Price».
        El total sin impuestos sigue la regla de Odoo: por línea, la suma de
        los subtotales; globalmente, la suma de cantidad × precio (ya
        redondeado) redondeada una vez."""
        for line in order.order_line:
            self.assertEqual(line.price_unit,
                             float_round(line.price_unit, precision_digits=digits))
            if 'purchase_price' in line._fields:
                self.assertEqual(line.purchase_price,
                                 float_round(line.purchase_price, precision_digits=digits))
        if self.env.company.tax_calculation_rounding_method == 'round_per_line':
            expected = sum(order.order_line.mapped('price_subtotal'))
        else:
            expected = order.currency_id.round(sum(
                line.product_uom_qty * line.price_unit for line in order.order_line))
        self.assertAlmostEqual(order.amount_untaxed, expected, places=2)

    def test_price_four_digits_round_globally(self):
        self.env.ref('product.decimal_price').digits = 4
        order = self._layer_order('round_globally')
        self.assertEqual(order.order_line[0].price_unit, 154.3209)
        self.assertEqual(order.order_line[1].price_unit, 3.1944)
        self._assert_rounded(order, 4)

    def test_price_two_digits_round_per_line_usd(self):
        self.env.ref('product.decimal_price').digits = 2
        order = self._layer_order('round_per_line', self.env.ref('base.USD'))
        # El costo del APU también se guarda a 2 decimales: 123.46 × 1.25.
        self.assertEqual(order.order_line[0].price_unit, 154.33)
        self._assert_rounded(order, 2)

    def test_price_four_digits_usd_round_globally(self):
        self.env.ref('product.decimal_price').digits = 4
        order = self._layer_order('round_globally', self.env.ref('base.USD'))
        self._assert_rounded(order, 4)
        # Editar una capa recalcula con el redondeo.
        order.order_line[0].construction_margin_pct = 10.0
        self.assertEqual(order.order_line[0].price_unit,
                         float_round(123.4567 * 1.1, precision_digits=4))
