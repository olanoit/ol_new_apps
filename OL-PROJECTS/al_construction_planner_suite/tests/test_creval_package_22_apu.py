# -*- coding: utf-8 -*-
"""Paquete 22 de CREVAL, CR-174: análisis de precios unitarios impreso, desde
la receta y desde la cotización. Datos ficticios."""
from lxml import html

from odoo import Command
from odoo.exceptions import AccessError
from odoo.tests import Form, new_test_user, tagged
from odoo.tests.common import TransactionCase

ACTION_TEMPLATE = 'al_construction_planner.action_construction_apu_print_template'
ACTION_SALE = 'al_construction_planner_sale.action_construction_apu_print_sale'
REPORT = 'al_construction_planner.report_construction_apu'


@tagged('post_install', '-at_install')
class TestCrevalPackage22Apu(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        grp = 'al_construction_planner.group_planner_'
        sales = 'sales_team.group_sale_salesman_all_leads'
        cls.budgeter = new_test_user(cls.env, 'apu_presupuestos', name='Presupuestos (test)',
                                     groups=f'{grp}plan_planner,{grp}amounts,{sales}')
        cls.no_costs = new_test_user(cls.env, 'apu_sin_costos', name='Sin costos (test)',
                                     groups=f'{grp}plan_planner,{sales}')
        cls.unit = cls.env.ref('uom.product_uom_unit')
        cls.hour = cls.env.ref('uom.product_uom_hour')
        cls.product = cls.env['product.product'].create(
            {'name': 'Partida (test 22)', 'type': 'service'})
        cls.customer = cls.env['res.partner'].create({'name': 'ZZ CLIENTE S.A.C.'})
        cls.order = cls.env['sale.order'].create({
            'partner_id': cls.customer.id, 'construction_site_name': 'ZZ TIENDA'})
        cls.recipe = cls._recipe('2.0101')

    @classmethod
    def _line(cls, behavior, name, qty, price, **vals):
        product = cls.env['product.product'].create({
            'name': name, 'type': 'consu' if behavior == 'material' else 'service'})
        values = {'resource_type': behavior, 'product_id': product.id, 'qty': qty,
                  'price_unit': price, 'product_uom_id': cls.unit.id}
        if behavior in ('labor', 'contract'):
            values['activity_id'] = cls.env['construction.labor.activity'].create({
                'code': 'APU22-%s' % name, 'name': name, 'uom_id': cls.hour.id,
                'stage': 'installation'}).id
            values['product_uom_id'] = cls.hour.id
        return Command.create(dict(values, **vals))

    @classmethod
    def _recipe(cls, code):
        """Los recursos de la maqueta: 28.80 + 93.16 + 1.44 = 123.40."""
        return cls.env['construction.execution.template'].create({
            'code': code, 'name': 'Tabique de drywall, 2 caras', 'uom_id': cls.unit.id,
            'construction_sale_order_id': cls.order.id,
            'line_ids': [
                cls._line('labor', 'Operario %s' % code, 0.8, 26.5, crew_size=2, productivity=20),
                cls._line('labor', 'Peón %s' % code, 0.4, 19.0, crew_size=1, productivity=20),
                cls._line('material', 'Plancha de yeso', 2.1, 18.5),
                cls._line('material', 'Parante metálico', 2.2, 8.4),
                cls._line('material', 'Riel metálico', 0.9, 7.8),
                cls._line('material', 'Lana de vidrio', 1.05, 18.2),
                cls._line('material', 'Tornillos, cinta y masilla', 1.0, 9.7),
                cls._line('equipment', 'Herramientas manuales', 0, 0, calc_method='pct_labor',
                          calc_pct=5.0)]})

    def _quote(self, with_apu=1, without=0):
        """Sección, subsección y partidas; el costo ofertado lleva holgura."""
        commands = [
            Command.create({'display_type': 'line_section', 'name': 'ARQUITECTURA', 'sequence': 1}),
            Command.create({'display_type': 'line_subsection', 'name': 'TABIQUERÍA',
                            'sequence': 2})]
        for index in range(with_apu + without):
            item = '2.01%02d' % (index + 1)
            vals = {'product_id': self.product.id, 'name': '%s Tabique %s' % (item, index + 1),
                    'sequence': 10 + index, 'construction_budget_item': item,
                    'construction_line_role': 'partida', 'construction_qty_real': 10.0}
            if index < with_apu:
                vals.update(construction_execution_template_id=self.recipe.id,
                            construction_cost_apu=123.40, construction_cost_slack_pct=10.0,
                            construction_margin_pct=20.0)
            commands.append(Command.create(vals))
        commands.append(Command.create({
            'product_id': self.product.id, 'name': 'Gastos generales 10 %', 'sequence': 90,
            'price_unit': 100.0}))
        self.order.order_line = commands
        return self.order

    def _wizard(self, record, user=None, **vals):
        return self.env['construction.apu.print.wizard'].with_user(
            user or self.budgeter).with_context(
            active_model=record._name, active_id=record.id, active_ids=record.ids).create(vals)

    def _html(self, wizard):
        body, _kind = self.env['ir.actions.report'].with_user(self.budgeter)._render_qweb_html(
            REPORT, wizard.ids)
        return html.fromstring(body)

    def _sheets(self, tree):
        return tree.xpath("//div[@name='apu_sheet']")

    def test_cr174_recipe_groups_and_unit_cost(self):
        sheet = self.recipe.with_user(self.budgeter)._construction_apu_sheet()
        self.assertEqual([(g['name'], g['subtotal']) for g in sheet['groups']], [
            ('Mano de obra', 28.8), ('Materiales', 93.16), ('Equipos y herramientas', 1.44)])
        self.assertEqual(sheet['unit_cost'], 123.4)
        self.assertEqual(sheet['productivity'], 20)
        tools = sheet['groups'][-1]['rows'][0]
        self.assertEqual((tools['uom'], tools['qty']), ('% MO', 5.0))
        self.assertAlmostEqual(tools['price'], 28.8)
        text = self._html(self._wizard(self.recipe)).text_content()
        self.assertNotIn('Subcontratas', text)
        self.assertIn('0.8000', text)

    def test_cr174_quote_with_and_without_apu(self):
        order = self._quote(with_apu=5, without=3)
        for layout, breaks in (('page', 5), ('flow', 0)):
            tree = self._html(self._wizard(order, layout=layout))
            self.assertEqual(len(self._sheets(tree)), 5)
            missing = tree.xpath("//div[@name='apu_missing']//tbody/tr")
            self.assertEqual([row[0].text_content().strip() for row in missing],
                             ['2.0106', '2.0107', '2.0108'])
            self.assertEqual(len(tree.xpath("//div[contains(@style, 'page-break-before')]")),
                             breaks)
        text = ' '.join(tree.text_content().split())
        self.assertIn('Partidas sin análisis de precios', text)
        self.assertIn('2 ARQUITECTURA › 2.01 TABIQUERÍA', text)
        self.assertIn('ZZ TIENDA', text)
        self.assertIn('Cotización %s' % order.name, text)
        self.assertNotIn('Gastos generales', text)

    def test_cr174_unit_cost_is_the_one_of_the_line(self):
        order = self._quote()
        wizard = self._wizard(order)
        self.assertFalse(wizard.warning)
        sheets, _missing = wizard._construction_apu_content()
        # Sin la holgura de costo ni el margen de la línea.
        self.assertEqual(sheets[0]['unit_cost'], 123.4)
        order.order_line.filtered('construction_execution_template_id').construction_cost_apu = 130
        wizard = self._wizard(order)
        self.assertEqual(wizard._construction_apu_content()[0][0]['unit_cost'], 130.0)
        self.assertIn('2.0101', wizard.warning)

    def test_cr174_only_for_who_sees_costs(self):
        # La página filtra el menú «Imprimir» con el grupo de cada acción.
        for xmlid, model in ((ACTION_TEMPLATE, 'construction.execution.template'),
                             (ACTION_SALE, 'sale.order')):
            action = self.env.ref(xmlid)
            for user, visible in ((self.budgeter, True), (self.no_costs, False)):
                views = self.env[model].with_user(user).get_views(
                    [(False, 'form')], {'toolbar': True})
                printed = views['views']['form'].get('toolbar', {}).get('print', [])
                self.assertEqual(action.id in [item['id'] for item in printed], visible)
        with self.assertRaises(AccessError):
            self._wizard(self.recipe, user=self.no_costs)
        portal = new_test_user(self.env, 'apu_cliente', groups='base.group_portal')
        with self.assertRaises(AccessError):
            self._wizard(self.recipe, user=portal)

    def test_cr174_quote_print_and_mail_are_unchanged(self):
        order = self._quote()
        body, _kind = self.env['ir.actions.report']._render_qweb_html(
            'sale.report_saleorder', order.ids)
        self.assertNotIn('Análisis de precios unitarios', body.decode())
        template = self.env.ref('sale.email_template_edi_sale')
        self.assertNotIn(self.env.ref('al_construction_planner.action_report_construction_apu'),
                         template.report_template_ids)

    def test_cr174_form_choice_opens_the_report(self):
        order = self._quote()
        with Form(self.env['construction.apu.print.wizard'].with_user(
                self.budgeter).with_context(active_model='sale.order', active_id=order.id,
                                            active_ids=order.ids)) as form:
            self.assertEqual(form.sale_order_id, order)
            form.layout = 'flow'
        action = form.save().action_print()
        self.assertEqual(action['report_name'], REPORT)
