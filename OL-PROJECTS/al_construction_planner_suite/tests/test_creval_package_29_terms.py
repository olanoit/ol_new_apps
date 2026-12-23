# -*- coding: utf-8 -*-
"""Paquete 29 de CREVAL, entrega 2: condiciones de cobro del contrato en la
obra (CR-210) y fechas de corte definidas en el contrato (CR-211)."""
import importlib.util
from datetime import date
from pathlib import Path

from freezegun import freeze_time

from odoo import Command
from odoo.exceptions import ValidationError
from odoo.tests import Form, tagged

from .cvs_common import CvsCommon
from .test_income import PHOTO, IncomeCommon

INCOME_FIELDS = ('construction_advance_pct', 'construction_guarantee_pct',
                 'construction_collection_days', 'construction_valuation_every')


def days(*pairs):
    return [date(2027, month, day) for day, month in pairs]


@tagged('post_install', '-at_install')
class TestCrevalPackage29Terms(CvsCommon):

    def _cutoffs(self):
        return self.site._construction_valuation_cutoffs()

    def _rows(self):
        return self.site._construction_get_valuation_forecast()['rows']

    def _state(self):
        self.site.invalidate_recordset()
        return self.site

    # CR-210 ------------------------------------------------------------
    def test_cr210_contract_rules(self):
        """Criterios 1, 2 y 5: condiciones y fechas del contrato."""
        contract = self._contract()
        site = self._state()
        self.assertTrue(site.construction_terms_from_contract)
        self.assertEqual(
            (site.construction_terms_advance_pct, site.construction_terms_amortization_pct,
             site.construction_terms_guarantee_pct, site.construction_terms_guarantee_days,
             site.construction_terms_collection_days),
            (10.0, 10.0, 5.0, 180, 15))
        self.assertIn('Mensual', site.construction_terms_frequency)
        self.assertIn('alert-info', site.construction_terms_notice_html)
        rows = self._rows()
        self.assertEqual([r['cutoff'] for r in rows], days((31, 1), (28, 2), (31, 3)))
        self.assertEqual([r['collection'] for r in rows], days((25, 2), (27, 3), (24, 4)))
        self.assertEqual([r['guarantee_date'] for r in rows], days((9, 8), (6, 9), (6, 10)))
        html = site.construction_valuation_forecast_html
        for text in ('Amortización', 'Devolución del fondo', 'Fondo 5', 'Adelanto:'):
            self.assertIn(text, html)
        self.assertNotIn('se cobra el', html)
        contract.collection_days = 30
        self.assertEqual(self._rows()[0]['collection'], date(2027, 3, 12))
        # Devolución en 0: la regla de la obra y el aviso.
        contract.guarantee_return_days = 0
        site = self._state()
        self.assertIn('no indica los días de devolución', site.construction_terms_notice_html)
        self.assertFalse(self._rows()[0]['guarantee_date'])
        self.assertTrue(site._construction_get_valuation_forecast()['total']['guarantee_date'])

    def test_cr210_which_contract(self):
        """La tabla del punto 3, criterios 3, 4 y 9."""
        contract = self._contract(activate=False)
        site = self._state()
        self.assertEqual(site.construction_terms_advance_pct, 10.0)
        self.assertIn('está en borrador', site.construction_terms_notice_html)
        self.assertIn('alert-warning', site.construction_terms_notice_html)
        contract.action_activate()
        before = [(r['cutoff'], r['amount'], r['net']) for r in self._rows()]
        contract.action_close()
        self.assertEqual([(r['cutoff'], r['amount'], r['net']) for r in self._rows()], before)
        self.assertTrue(self._state().construction_terms_from_contract)
        # Una obra terminada conserva las condiciones; anulado, las de la obra.
        contract.state = 'cancel'
        site = self._state()
        self.assertFalse(site.construction_terms_from_contract)
        self.assertFalse(site.construction_terms_notice_html)
        self.assertEqual([site[name] for name in INCOME_FIELDS], [0.0, 5.0, 30, 2])
        self.assertEqual(self._cutoffs()[:2], days((17, 1), (31, 1)))
        self.assertFalse(sum(r['amortization'] for r in self._rows()))
        # Varios vigentes sobre la misma venta.
        self._contract(name='Venta S00095 A')
        self._contract(name='Venta S00095 B')
        site = self._state()
        self.assertFalse(site.construction_terms_from_contract)
        self.assertIn('varios contratos o cobra por hitos', site.construction_terms_notice_html)
        self.assertEqual(self._cutoffs()[:2], days((17, 1), (31, 1)))

    def test_cr210_contract_of_another_sale(self):
        """Solo cuenta el contrato de la venta de la obra."""
        other = self.order.copy()
        self._contract(name='Otra venta', sale_order_id=other.id, advance_pct=30.0)
        self.assertFalse(self._state().construction_terms_from_contract)
        self._contract()
        site = self._state()
        self.assertEqual(site.construction_terms_contract_name, 'Venta S00095')
        self.assertEqual(site._construction_terms_contract().advance_pct, 10.0)

    def test_cr210_resident_reads_the_terms(self):
        """Criterio 7: sin acceso al contrato ve las condiciones, sin enlace."""
        contract = self._contract()
        viewer = self._user('p29_residente', ['group_planner_plan_viewer'])
        site = self.site.with_user(viewer)
        self.assertEqual(site.construction_terms_advance_pct, 10.0)
        self.assertEqual(site.construction_terms_contract_name, 'Venta S00095')
        self.assertFalse(site.construction_terms_can_open)
        self.assertNotIn('href', site.construction_terms_notice_html)
        # Ejecutar la obra tampoco abre la ficha: la abre quien ve montos.
        resident = self._user('p29_ejecuta', ['group_planner_user'])
        self.assertFalse(resident.has_group('al_construction_planner.group_planner_amounts'))
        self.assertFalse(self.site.with_user(resident).construction_terms_can_open)
        menu = self.env.ref('al_construction_planner_sale.menu_planner_contracts_income')
        self.assertNotIn(menu.id, self.env['ir.ui.menu'].with_user(resident)._visible_menu_ids())
        technical = self._user('p29_montos', ['group_planner_user', 'group_planner_amounts'])
        self.assertTrue(self.site.with_user(technical).construction_terms_can_open)
        head = self._user('p29_gerente_t', ['group_planner_operations_manager'])
        site = self.site.with_user(head)
        self.assertTrue(site.construction_terms_can_open)
        self.assertIn('/odoo/construction.contract/%s' % contract.id,
                      site.construction_terms_notice_html)
        action = site.action_construction_open_terms_contract()
        self.assertEqual(action['res_id'], contract.id)

    def test_cr210_new_contract_defaults(self):
        """Punto 6: valores de la compañía y plazo de la venta."""
        self.company.write({'construction_advance_pct': 20.0, 'construction_guarantee_pct': 7.0})
        base = {'name': 'Nuevo (test)', 'project_id': self.site.id,
                'partner_id': self.customer.id, 'sale_order_id': self.order.id}
        contract = self.env['construction.contract'].create(base)
        self.assertEqual((contract.advance_pct, contract.guarantee_pct, contract.collection_days,
                          contract.valuation_frequency, contract.valuation_weeks),
                         (20.0, 7.0, 30, 'weeks', 2))
        self.order.payment_term_id = self.env['account.payment.term'].create({
            'name': '45 días (test)', 'line_ids': [Command.create({
                'value': 'percent', 'value_amount': 100, 'nb_days': 45})]})
        contract = self.env['construction.contract'].create(base)
        self.assertEqual(contract.collection_days, 45)
        # Lo escrito manda, también el cero.
        contract = self.env['construction.contract'].create(dict(base, advance_pct=0.0))
        self.assertEqual(contract.advance_pct, 0.0)
        form = Form(self.env['construction.contract'])
        self.assertEqual((form.advance_pct, form.guarantee_pct), (20.0, 7.0))

    def test_cr210_planned_dates(self):
        """Criterios 6 y 10: la valorización usa el contrato; lo confirmado
        conserva sus fechas."""
        contract = self._contract()
        with freeze_time('2027-02-05'):
            self._validated('01.01.01', 50, date(2027, 1, 20))
            valuation = self.env['construction.valuation']._create_from_progress(
                self.site, date(2027, 1, 31))
        self.assertEqual(valuation.planned_collection_date, date(2027, 2, 25))
        self.assertEqual((valuation.advance_amortization_pct, valuation.guarantee_pct), (10.0, 5.0))
        contract.collection_days = 30
        self.assertEqual(valuation.planned_collection_date, date(2027, 3, 12))
        valuation.sudo().write({
            'state': 'confirmed', 'confirm_date': date(2027, 2, 8), 'confirm_name': 'ZZ Cliente',
            'confirm_role': 'Jefatura', 'confirm_attachment_ids': [Command.create({
                'name': 'conformidad.png', 'datas': PHOTO})]})
        contract.collection_days = 60
        self.assertEqual(valuation.planned_collection_date, date(2027, 3, 12))

    def test_cr210_change_marks_indicators(self):
        contract = self._contract()
        self.site.construction_indicators_stale = False
        contract.advance_pct = 15.0
        self.assertTrue(self.site.construction_indicators_stale)

    def test_cr210_home_uses_the_same_dates(self):
        """Criterio 11: el próximo hito de Inicio, con las fechas de la obra."""
        self._contract()
        candidates = self.env['construction.planner.home']._next_milestone_candidates(
            self.site, date(2027, 1, 10))
        found = {day for day, label in candidates if 'Valorización 1' in label}
        self.assertEqual(found, set(days((31, 1), (2, 2), (8, 2), (10, 2), (25, 2))))

    # CR-211 ------------------------------------------------------------
    def test_cr211_frequencies(self):
        """Criterios 1 a 4 y la semanal."""
        contract = self._contract()
        self.assertEqual(self._cutoffs(), days((31, 1), (28, 2), (31, 3)))
        contract.valuation_frequency = 'biweekly'
        self.assertEqual(self._cutoffs(), days((15, 1), (31, 1), (15, 2), (28, 2), (15, 3),
                                               (31, 3)))
        contract.write({'valuation_frequency': 'weeks', 'valuation_weeks': 2})
        self.assertEqual(self._cutoffs(), days((17, 1), (31, 1), (14, 2), (28, 2), (14, 3),
                                               (28, 3), (11, 4)))
        contract.write({'valuation_frequency': 'monthly', 'valuation_day': 25})
        self.assertEqual(self._cutoffs(), days((25, 1), (25, 2), (25, 3), (25, 4)))
        contract.valuation_frequency = 'weekly'
        self.assertEqual(self._cutoffs()[:3], days((10, 1), (17, 1), (24, 1)))
        self.assertEqual(self._cutoffs()[-1], date(2027, 4, 4))
        # Fechas fijas, con aviso si no cubren el fin de la obra.
        contract.write({'valuation_frequency': 'dates', 'valuation_date_ids': [
            Command.create({'date': day}) for day in days((20, 2), (20, 1))]})
        self.assertEqual(self._cutoffs(), days((20, 1), (20, 2)))
        with freeze_time('2027-01-05'):
            contract.invalidate_recordset(['next_cutoffs', 'cutoff_warning'])
            self.assertIn('anterior al fin de la obra', contract.cutoff_warning)
            self.assertEqual(contract.next_cutoffs.count('·'), 1)

    def test_cr211_month_edges(self):
        """Febrero, año bisiesto, inicio en un día de corte y dos días que
        caen en el mismo último día."""
        contract = self._contract(valuation_frequency='biweekly', valuation_first_day=30)
        self.site.write({'date_start': date(2028, 1, 30), 'date': date(2028, 3, 5)})
        self.assertEqual(self._cutoffs(), [date(2028, 1, 30), date(2028, 1, 31),
                                           date(2028, 2, 29), date(2028, 3, 30)])
        contract.valuation_frequency = 'monthly'
        self.site.date_start = date(2028, 1, 31)
        self.assertEqual(self._cutoffs(), [date(2028, 1, 31), date(2028, 2, 29),
                                           date(2028, 3, 31)])

    def test_cr211_invalid_days(self):
        """Criterio 5: el mensaje dice por qué."""
        contract = self._contract()
        for vals, text in (({'valuation_day': 0}, 'de 1 a 31'), ({'valuation_day': 32}, 'de 1 a 31'),
                           ({'valuation_first_day': 20, 'valuation_second_day': 10},
                            'mayor que el primero'),
                           ({'valuation_weeks': 0}, '1 o más')):
            with self.assertRaises(ValidationError) as error, self.cr.savepoint():
                contract.write(vals)
            self.assertIn(text, str(error.exception))

    @freeze_time('2027-02-05')
    def test_cr211_prepare_valuation(self):
        """Criterio 6: «Preparar valorización» propone el corte del contrato,
        con un usuario sin permisos de administrador."""
        self._contract()
        user = self._user('p29_ejecuta', ['group_planner_user', 'group_planner_revenue'])
        wizard = Form(self.env['construction.valuation.prepare.wizard'].with_user(
            user).with_context(default_project_id=self.site.id))
        self.assertEqual(wizard.cutoff_date, date(2027, 1, 31))

    @freeze_time('2027-02-05')
    def test_cr211_scheduled_action(self):
        self._contract()
        self._validated('01.01.01', 50, date(2027, 1, 20))
        self.env['construction.valuation']._prepare_valuations(projects=self.site)
        self.assertEqual(self.env['construction.valuation'].search(
            [('project_id', '=', self.site.id)]).cutoff_date, date(2027, 1, 31))

    def test_cr211_migration(self):
        """Criterio 7: «Semanal» sin elegir toma la frecuencia de la obra; la
        elegida se conserva."""
        contract = self._contract(valuation_frequency='weekly', valuation_weeks=1)
        path = Path(__file__).parents[2] / \
            'al_construction_planner_sale/migrations/20261225.7/post-migrate.py'
        spec = importlib.util.spec_from_file_location('p29_migrate', path)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        self.env.flush_all()
        self.site.construction_sale_order_id = self.order
        module.migrate(self.cr, '20261225.6')
        self.env.invalidate_all()
        self.assertEqual((contract.valuation_frequency, contract.valuation_weeks), ('weeks', 2))
        self.assertEqual(self._cutoffs()[:2], days((17, 1), (31, 1)))

    def test_forms_open(self):
        """Las dos pantallas abren con y sin contrato."""
        viewer = self._user('p29_mira', ['group_planner_user', 'group_planner_revenue'])
        for _step in range(2):
            form = Form(self.site.with_user(self.env.user))
            self.assertEqual(form.construction_client_confirm_days, 5)
            contract = self._contract()
        view = contract.with_user(viewer).get_view(view_type='form')['arch']
        for name in ('valuation_day', 'valuation_date_ids', 'next_cutoffs', 'penalties'):
            self.assertIn(name, view)


@tagged('post_install', '-at_install')
class TestCrevalPackage29MidWeek(IncomeCommon):

    def test_cr211_cutoff_in_the_middle_of_a_week(self):
        """Punto 7: con entregas semanales, un corte a mitad de semana toma
        las que terminaron hasta ese día."""
        first = self._execute_until_week()
        second = self.env['construction.weekly.delivery']._prepare_deliveries(
            today=date(2026, 11, 5), projects=self.project)
        self._confirm(first | second)
        self.env['construction.contract'].create({
            'name': 'Contrato mensual (test)', 'project_id': self.project.id,
            'partner_id': self.customer.id, 'sale_order_id': self.order.id,
            'valuation_frequency': 'monthly'}).action_activate()
        cutoff = date(2026, 10, 31)
        self.assertIn(cutoff, self.project._construction_valuation_cutoffs())
        valuation = self._prepare_valuation(cutoff)
        self.assertEqual(valuation.delivery_ids, first)
        self.assertEqual(second.state, 'confirmed')
