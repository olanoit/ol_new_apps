# -*- coding: utf-8 -*-
"""Paquete 32 de CREVAL, CR-236: el catálogo de APU, quién lo ve y cómo se
guarda una ficha de la hoja como un APU nuevo."""
from lxml import etree

from odoo.exceptions import AccessError, UserError
from odoo.tests import Form, HttpCase, no_retry, tagged

from .test_creval_package32_book import BookCommon

MENU = 'al_construction_planner.menu_planner_recipes'
SALE_MENU = 'al_construction_planner_spreadsheet.menu_sale_apu_catalog'
ACTION = 'al_construction_planner_sale.action_construction_apu_catalog'


class CatalogCommon(BookCommon):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        env = cls.env
        cls.Template = env['construction.execution.template']
        cls.profile = env['construction.vertical.profile'].create({
            'name': 'Construcción ZZ (test)', 'code': 'ZZ-CAT32',
            'level_template_id': env['construction.level.template'].search([], limit=1).id,
            'construction_spreadsheet_kind': 'budget'})
        cls.company = env.company
        cls.company.construction_profile_id = cls.profile
        cls.old = cls.Template.create({
            'name': 'APU anterior ZZ (test)', 'code': 'APU-006', 'company_id': cls.company.id})
        cls.partida = env['construction.partida'].create({
            'name': 'Losas ZZ (test)', 'code': 'ZZL-0001', 'uom_id': cls.base.uom_id.id, 'recipe_id': cls.base.id,
            'company_id': cls.company.id})
        # El catálogo va sin precio: usa el costo vigente.
        cls.base.line_ids.price_unit = 0


@tagged('post_install', '-at_install')
class TestCrevalPackage32Catalog(CatalogCommon):

    def _menus(self, user):
        return self.env['ir.ui.menu'].with_user(user).load_web_menus(False)

    def test_cr236_two_routes(self):
        """El Planificador entra por Configuración y el Presupuestador por
        Ventas; con la función «Recetas» apagada, ninguno."""
        menu, sale_menu = self.env.ref(MENU), self.env.ref(SALE_MENU)
        action = self.env.ref(ACTION)
        planner = self._menus(self.site_user)
        self.assertEqual((planner[menu.id]['name'], planner[menu.id]['actionID']),
                         ('Catálogo de APU', action.id))
        self.assertNotIn(sale_menu.id, planner)
        budgeter = self._menus(self.budgeter)
        self.assertEqual(budgeter[sale_menu.id]['actionID'], action.id)
        self.assertIn(sale_menu.id, budgeter[self.env.ref('sale.product_menu_catalog').id]['children'])
        self.assertNotIn(menu.id, budgeter)
        feature = self.env.ref('al_construction_planner.group_planner_feature_recipes')
        self.env.ref('base.group_user').implied_ids -= feature
        (self.site_user | self.budgeter).group_ids -= feature
        self.env.registry.clear_all_caches()
        self.assertNotIn(menu.id, self._menus(self.site_user))
        self.assertNotIn(sale_menu.id, self._menus(self.budgeter))

    def test_cr236_furniture_keeps_recipes(self):
        """Una compañía que abre el maestro de muebles sigue con «Recetas»."""
        self.profile.construction_spreadsheet_kind = 'furniture'
        planner = self._menus(self.site_user)
        entry = planner[self.env.ref(MENU).id]
        self.assertEqual((entry['name'], entry['actionID']), (
            'Recetas', self.env.ref(
                'al_construction_planner.action_construction_execution_template').id))
        self.assertNotIn(self.env.ref(SALE_MENU).id, self._menus(self.budgeter))
        self.assertNotEqual(self.base.get_formview_id(), self.env.ref(
            'al_construction_planner_sale.construction_apu_catalog_view_form').id)
        self.base.unlink()

    def test_cr236_list(self):
        """Rendimientos, costo de hoy, origen y partida; se busca por insumo."""
        self.assertEqual((self.base.labor_productivity, self.base.equipment_productivity,
                          self.base.labor_hours_unit, self.base.construction_origin,
                          self.base.construction_partida_id),
                         (8, 100, 1, 'Catálogo', self.partida))
        self.assertAlmostEqual(self.base.amount_unit, 32)
        sold = self.base.copy({
            'code': 'ZZ-VEND', 'construction_sale_order_id': self.order.id})
        sold.line_ids.filtered(lambda line: line.product_id == self.cement).price_unit = 20
        site = self.base.copy({'code': 'ZZ-OBRA', 'project_id': self.project.id})
        self.assertEqual(sold.construction_origin, self.order.name)
        self.assertEqual(site.construction_origin,
                         self.project._construction_own_code() or self.project.name)
        self.cement.standard_price = 30
        self.assertAlmostEqual(self.base.amount_unit, 37, msg='El catálogo sigue al costo.')
        self.assertAlmostEqual(sold.amount_unit, 32, msg='La cotización pasada, no.')

        Budgeter = self.Template.with_user(self.budgeter)
        views = Budgeter.get_views([(self.env.ref(
            'al_construction_planner_sale.construction_apu_catalog_view_%s' % kind).id, kind)
            for kind in ('list', 'form', 'search')])['views']
        self.assertIn('name="amount_unit"', views['list']['arch'], 'Quien presupuesta ve costos.')
        search = etree.fromstring(views['search']['arch'])
        ask = search.xpath("//field[@name='line_ids']")[0].get('filter_domain')
        domain = [(term[0], term[1], 'cemento zz') if isinstance(term, tuple) else term
                  for term in eval(ask, {'self': None})]  # noqa: S307 (arch propio)
        self.assertIn(self.base, Budgeter.search(domain))
        filters = {node.get('name'): eval(node.get('domain'))  # noqa: S307
                   for node in search.xpath('//filter[@domain]')}
        found = {name: Budgeter.search(filters[name] + [('code', '=like', 'ZZ-%')])
                 for name in ('catalog', 'from_orders', 'from_sites')}
        self.assertEqual((found['catalog'] & (self.base | sold | site), found['from_orders'],
                          found['from_sites']), (self.base, sold, site))
        groups = Budgeter.web_read_group(
            [('code', 'in', ('ZZ-LOSA', 'APU-006'))], ['construction_partida_id'], [])['groups']
        self.assertEqual([group['construction_partida_id'] and group['construction_partida_id'][0]
                          for group in groups], [self.partida.id, False], '«Sin partida», al final.')

    def test_cr236_form_edits_by_line(self):
        """La ficha se edita línea por línea y recalcula rendimiento y costo."""
        view = 'al_construction_planner_sale.construction_apu_catalog_view_form'
        with Form(self.base.with_user(self.site_user), view=view) as form:
            with form.line_ids.edit(0) as line:
                line.productivity = 16
                line.qty = 0.5
        self.assertEqual(self.base.labor_productivity, 16)
        self.assertAlmostEqual(self.base.amount_unit, 22)
        self.assertEqual(self.base.line_ids.mapped('apu_group'), ['mo', 'mat', 'eq'])

    def test_cr236_permissions(self):
        """El Presupuestador ve y no cambia nada; no ve los APU de una
        cotización ajena. Un APU en uso se archiva."""
        base = self.base.with_user(self.budgeter)
        self.assertTrue(base.name)
        for change in (lambda: base.write({'name': 'X'}), base.action_archive, base.unlink,
                       lambda: base.copy({'code': 'ZZ-X'})):
            with self.assertRaises(AccessError):
                change()
        theirs = self.order.copy({'user_id': self.env.ref('base.user_admin').id})
        hidden = self.base.copy({'code': 'ZZ-AJENA', 'construction_sale_order_id': theirs.id})
        mine = self.base.copy({'code': 'ZZ-MIA', 'construction_sale_order_id': self.order.id})
        self.order.user_id = self.budgeter
        self.assertFalse(theirs.with_user(self.budgeter).has_access('read'))
        found = self.Template.with_user(self.budgeter).search([('code', 'in', ('ZZ-AJENA', 'ZZ-MIA'))])
        self.assertEqual(found, mine)
        self.assertFalse(self.env['construction.execution.template.line'].with_user(
            self.budgeter).search([('template_id', '=', hidden.id)]))
        with self.assertRaisesRegex(UserError, 'archívelos'):
            self.base.with_user(self.site_user).unlink()
        self.base.with_user(self.site_user).action_archive()
        self.assertFalse(self.base.active)
        self.old.with_user(self.site_user).unlink()

    def test_cr236_next_code(self):
        self.assertEqual(self.Template._construction_next_code(self.company, 'APU-001'), 'APU-007')
        self.old.active = False
        self.assertEqual(self.Template._construction_next_code(self.company), 'APU-007')
        self.assertEqual(self.Template._construction_next_code(self.company, 'EST-09'), 'EST-01')


@tagged('post_install', '-at_install')
class TestCrevalPackage32CatalogScreen(CatalogCommon, HttpCase):

    def _check_sheet(self, name, login):
        self.browser_js(
            '/web/tests?headless&loglevel=2&preset=desktop&timeout=120000'
            '&filter=@al_construction_planner_spreadsheet/sheet/%s' % name,
            '', '', login=login, timeout=300, success_signal='[HOOT] Test suite succeeded')

    @no_retry
    def test_cr236_card_groups(self):
        """La ficha del catálogo, con sus cuatro grupos y sus subtotales."""
        self.browser_js(
            '/web/tests?headless&loglevel=2&preset=desktop&timeout=60000'
            '&filter=@al_construction_planner_sale/apu_lines',
            '', '', login=self.budgeter.login, timeout=120,
            success_signal='[HOOT] Test suite succeeded')

    @no_retry
    def test_cr236_save_from_the_sheet(self):
        """La ficha se guarda como APU nuevo, el base no cambia y el nuevo
        queda para la siguiente hoja."""
        self.order.with_user(self.budgeter).construction_book_load('libro.xlsx', self._book())
        self._document('sale').name = 'Catálogo ZZ presupuesto'
        self._check_sheet('apu_catalog', self.budgeter.login)
        saved = self.Template.search([('code', '=', 'APU-007'), ('company_id', '=', self.company.id)])
        self.assertEqual((saved.construction_base_id, saved.construction_partida_id,
                          saved.create_uid), (self.base, self.partida, self.budgeter))
        self.assertFalse(any(saved.line_ids.mapped('price_unit')), 'Usa el costo vigente.')
        self.assertEqual((saved.labor_productivity, saved.equipment_productivity), (10, 100))
        self.assertEqual((self.base.labor_productivity, self.partida.recipe_id), (8, self.base))
        self.assertFalse(self.order.order_line)
        rows = self.env['project.project'].with_context(
            construction_with_library=True)._construction_budget_rows(self.order, self.project)
        self.assertTrue(any('APU-007' in row for row in rows['APU']), 'Está en «APU base».')
