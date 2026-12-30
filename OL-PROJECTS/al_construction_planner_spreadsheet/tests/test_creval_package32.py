# -*- coding: utf-8 -*-
"""Paquete 32 de CREVAL, CR-233: la ficha de APU con dos rendimientos y
simulador, igual en la hoja de presupuesto y en la de planificación. Lo que se
calcula en la hoja se prueba en ``static/tests/sheet/cards.test.js``."""
from odoo import Command
from odoo.tests import HttpCase, new_test_user, no_retry, tagged

from .test_creval_package14_levels import LevelSheetCommon

HOURS = 8.0


class CardsCommon(LevelSheetCommon):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        env = cls.env
        company = env.company
        company.construction_workday_hours = HOURS
        company.construction_worksheet_rows = 60
        cls.order.company_id = company
        cls.site_user = new_test_user(
            env, 'zz_planificador', password='zz_planificador', name='Planificador ZZ (test)',
            groups='al_construction_planner.group_planner_planner,'
                   'al_construction_planner.group_planner_amounts,documents.group_documents_user')
        cls.budgeter.write({'password': 'p14_presupuesto'})
        uom = env.ref('uom.product_uom_unit')
        hour = env.ref('uom.product_uom_hour')
        products = env['product.product'].create([
            {'name': name, 'default_code': code, 'standard_price': cost, 'type': kind,
             'uom_id': unit.id}
            for name, code, cost, kind, unit in (
                ('Cemento ZZ (test)', 'ZZ-CEM', 20, 'consu', uom),
                ('Alambre ZZ (test)', 'ZZ-ALA', 5, 'consu', uom),
                ('Mezcladora ZZ (test)', 'ZZ-MEZ', 25, 'service', hour),
                ('Operario ZZ (test)', 'ZZ-OPE', 20, 'service', hour))])
        cls.cement, cls.wire, cls.mixer, worker = products
        cls.activity = env['construction.labor.activity'].create({
            'name': 'Operario ZZ (test)', 'code': 'ZZ-OPE', 'uom_id': hour.id,
            'stage': 'p14_sheet_stage', 'product_id': worker.id, 'company_id': company.id})
        kinds = env['construction.resource.type']
        line = lambda kind, **vals: Command.create(dict(  # noqa: E731
            {'resource_type': kind, 'resource_type_id': kinds._default_for(kind).id}, **vals))
        cls.base = env['construction.execution.template'].create({
            'name': 'Losa ZZ (test)', 'code': 'ZZ-LOSA', 'company_id': company.id,
            'uom_id': uom.id, 'line_ids': [
                line('labor', activity_id=cls.activity.id, product_id=worker.id,
                     product_uom_id=hour.id, crew_size=1, productivity=8, qty=1, price_unit=20),
                line('material', product_id=cls.cement.id, product_uom_id=uom.id, qty=0.5,
                     price_unit=20),
                line('equipment', product_id=cls.mixer.id, product_uom_id=hour.id, crew_size=1,
                     productivity=100, qty=0.08, price_unit=25)]})

    def _last_wizard(self):
        return self.env['construction.budget.book.wizard'].search([], order='id desc', limit=1)


@tagged('post_install', '-at_install')
class TestCrevalPackage32Cards(CardsCommon):

    def test_cr233_two_rates_from_the_recipe(self):
        """Los dos rendimientos salen de las líneas; una línea con otro ajusta
        su cuadrilla y no cambia de cantidad."""
        rate, machines, crews = self.base._construction_recipe_rates(HOURS)
        self.assertEqual((rate, machines), (8, 100))
        self.assertEqual([crew for crew, _note in crews.values()], [1, 1])
        labor = self.base.line_ids[0]
        self.base.line_ids = [Command.create({
            'resource_type': 'labor', 'activity_id': self.activity.id,
            'resource_type_id': labor.resource_type_id.id, 'product_id': labor.product_id.id,
            'product_uom_id': labor.product_uom_id.id, 'crew_size': 1, 'productivity': 16,
            'qty': 0.5, 'price_unit': 20})]
        _rate, _machines, crews = self.base._construction_recipe_rates(HOURS)
        crew, note = crews[self.base.line_ids[-1]]
        self.assertEqual(crew, 0.5)
        self.assertIn('Cuadrilla ajustada', note)

    def test_cr233_rate_with_many_decimals(self):
        """Un rendimiento con más decimales de los que se guardan (el libro
        deduce 8.58184939 de sus horas) no se pierde."""
        labor = self.base.line_ids[0]
        labor.write({'crew_size': 1.15736966, 'productivity': 8.58184939, 'qty': 1.0789})
        self.env.invalidate_all()
        rate, machines, crews = self.base._construction_recipe_rates(HOURS)
        self.assertEqual((rate, machines), (8.5818, 100))
        self.assertIn(labor, crews)
        # Una cantidad escrita a mano sigue sin cuadrilla.
        labor.qty = 1.08
        self.assertNotIn(labor, self.base._construction_recipe_rates(HOURS)[2])

    def test_cr233_rows_keep_the_equipment_rate(self):
        """De la receta a las filas de la hoja no se pierde el de equipos."""
        project = self.project.with_user(self.site_user)
        rows = project.with_context(construction_with_library=True)._construction_budget_rows(
            self.order.with_user(self.site_user), project)
        from ..models.project_project import ROW_KEYS
        apu = next(dict(zip(ROW_KEYS['APU'], row)) for row in rows['APU'] if 'ZZ-LOSA' in row)
        self.assertEqual((float(apu['productivity']), float(apu['equipment_productivity'])),
                         (8, 100))
        lines = [dict(zip(ROW_KEYS['APU_DETALLE'], row)) for row in rows['APU_DETALLE']
                 if 'ZZ-LOSA' in row]
        mixer = next(row for row in lines if row['code'] == 'ZZ-MEZ')
        self.assertEqual(float(mixer['equip_crew']), 1)
        self.assertFalse(mixer['crew'])


@tagged('post_install', '-at_install')
class TestCrevalPackage32CardsScreen(CardsCommon, HttpCase):

    def _check_sheet(self, name, login):
        self.browser_js(
            '/web/tests?headless&loglevel=2&preset=desktop&timeout=120000'
            '&filter=@al_construction_planner_spreadsheet/sheet/%s' % name,
            '', '', login=login, timeout=300, success_signal='[HOOT] Test suite succeeded')

    @no_retry
    def test_cr233_card_in_both_sheets(self):
        """El Presupuestador arma la ficha y la pasa a la cotización; el
        Planificador la encuentra igual en la hoja de la obra y la envía."""
        self.order.with_user(self.budgeter).action_construction_open_budget_sheet()
        self._document('sale').name = 'Fichas ZZ presupuesto'
        self._check_sheet('cards_budget', self.budgeter.login)
        wizard = self._last_wizard().with_user(self.budgeter)
        self.assertTrue(wizard.can_send, wizard.preview_html)
        wizard.accept_warnings = True
        wizard.action_import()
        recipe = self.env['construction.execution.template'].search([
            ('construction_sale_order_id', '=', self.order.id)]) or \
            self.env['construction.execution.template'].search([
                ('project_id', '=', self.project.id)])
        self.assertEqual(recipe.construction_base_id, self.base)
        rates = {
            line.product_id.default_code: (line.crew_size, line.productivity, round(line.qty, 4))
            for line in recipe.line_ids}
        self.assertEqual(rates['ZZ-MEZ'], (1, 100, 0.08), 'El de equipos no cambia.')
        self.assertEqual(rates['ZZ-OPE'], (1, 10, 0.8), 'El rendimiento simulado en uso.')
        self.assertEqual(rates['ZZ-ALA'][2], 0.05)
        self.assertAlmostEqual(recipe.amount_unit, 28.25)
        self.assertEqual(self.base.line_ids[0].productivity, 8, 'El catálogo no cambia.')

        self.order.action_confirm()
        self.project.construction_sale_order_id = self.order
        self.project.with_user(self.site_user).action_construction_open_plan_sheet()
        self._document('plan').name = 'Fichas ZZ obra'
        self._check_sheet('cards_plan', self.site_user.login)
        wizard = self._last_wizard().with_user(self.site_user)
        self.assertTrue(wizard.can_send, wizard.preview_html)
        wizard.accept_warnings = True
        wizard.action_import()
        recipe = self.env['construction.execution.template'].search([
            ('project_id', '=', self.project.id), ('construction_sold_copy', '=', False)])
        mixer = recipe.line_ids.filtered(lambda line: line.product_id == self.mixer)
        self.assertEqual((mixer.crew_size, mixer.productivity), (1, 100))
