# -*- coding: utf-8 -*-
"""Paquete 10, CR-91: el cierre de ingresos toma el costo del mes.

Con un contador (hace el cierre) y un jefe de la línea (revisa el cierre de
ingresos), ninguno con derechos de administrador. El asiento del cierre de
costos se simula con un asiento de S/ 1,000 a la obra con fecha de corte,
contabilizado después de calcular el avance al corte (paso 1): con el código
del paquete 9 el cierre de ingresos leía el costo guardado en el paso 1 y
salía en cero."""
from datetime import date
from unittest.mock import patch

from odoo import Command
from odoo.exceptions import AccessError, UserError
from odoo.tests import HttpCase, new_test_user, tagged

from odoo.addons.al_construction_planner.models.common import PLAN_FORCE

from .common import AccrualFixture
from .test_delivery3 import INCOME, IncomeCommon, billing


@tagged('post_install', '-at_install')
class TestPackage10Income(IncomeCommon):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        Account = cls.env['account.account']
        cls.expense = Account.create({'code': '6391902', 'name': 'Costo de obra (test)',
                                      'account_type': 'expense'})
        cls.payable = Account.create({'code': '4691902', 'name': 'Por pagar obra (test)',
                                      'account_type': 'liability_current'})

    def _cost_entry(self, amount, day):
        """Asiento del cierre de costos a la obra (calculado por el sistema)."""
        move = self.env['account.move'].create({
            'move_type': 'entry', 'date': day,
            'journal_id': self.company.construction_accrual_journal_id.id,
            'line_ids': [
                Command.create({'name': 'Costo calculado (test)', 'account_id': self.expense.id,
                                'debit': amount,
                                'analytic_distribution': {str(self.site.account_id.id): 100}}),
                Command.create({'name': 'Contrapartida (test)', 'account_id': self.payable.id,
                                'credit': amount}),
            ]})
        move.action_post()
        return move

    def _activities(self, period):
        return {(a.summary, a.user_id) for a in period.sudo().activity_ids}

    def _patches(self):
        return (patch(INCOME + '._accrual_invoicing', billing(380000.0)),
                patch(INCOME + '._accrual_conformed', lambda self: 450000.0))

    def test_cr91_cost_of_the_month_and_handoffs(self):
        self._execute()
        period = self.Period._accrual_new(self.company, date(2026, 11, 1))
        # Paso 1 antes de que el cierre de costos contabilice nada.
        period.with_user(self.accountant).action_compute_progress()
        closing = period._accrual_cost_closing()
        income = self.env['construction.accrual.income']._accrual_get_or_create(period, self.site)
        invoicing, conformed = self._patches()
        with invoicing, conformed:
            # Criterio 5: vista previa con el cierre de costos en borrador.
            income.with_user(self.accountant).action_compute()
            self.assertEqual(income.control, 'blocked')
            self.assertIn('cierre de costos del mes no está cerrado', income.control_note)
            self.assertFalse(income.cost_cumulative)
            with self.assertRaises(UserError):
                income.with_user(self.head).action_review()
            # El cierre de costos contabiliza S/ 1,000 y pasa al cierre de
            # ingresos: los indicadores guardados ya tienen el costo del mes.
            self._cost_entry(1000.0, period.cutoff_date)
            closing.sudo().state = 'generated'
            closing.with_user(self.accountant).action_to_income()
            progress = period.progress_ids.filtered(lambda p: p.project_id == self.site)
            self.assertAlmostEqual(progress.indicators['executed']['cost'], 1000.0, places=2)
            summary = 'Calcular los cierres de ingresos de %s' % period.name
            self.assertEqual(self._activities(period), {(summary, self.accountant)})
            # Calcular el periodo: costo del mes, CPI distinto de 0 y la
            # actividad de revisar para el jefe de la línea.
            income.with_user(self.accountant).action_compute()
            self.assertAlmostEqual(income.cost_cumulative, 1000.0, places=2)
            self.assertTrue(income.cpi)
            # Valor ganado = CPI × AC (el CPI de la ficha va con dos decimales).
            indicators = period.progress_ids.filtered(lambda p: p.project_id == self.site).indicators
            self.assertAlmostEqual(income.cost_target, indicators['cpi'] * 1000.0, delta=0.01)
            self.assertTrue(income.cost_target)
            self.assertAlmostEqual(income.cost_estimated, progress.indicators['eac'], places=2)
            self.assertEqual(self._activities(period), {
                ('Revisar los cierres de ingresos de %s' % period.name, self.head)})
            # Un asiento tardío: «Marcar como revisado» recalcula con permisos
            # del sistema (el jefe no hace el cierre) y revisa el costo final.
            self._cost_entry(200.0, period.cutoff_date)
            self.assertFalse(self.env['construction.accrual.scope'].with_user(self.head)
                             ._accrual_flags().get('approve_closing'))
            income.with_user(self.head).action_review()
            self.assertEqual(income.state, 'reviewed')
            self.assertAlmostEqual(income.cost_cumulative, 1200.0, places=2)
            self.assertEqual(income.reviewed_by_id, self.head)
            self.assertEqual(self._activities(period), {
                ('Contabilizar los cierres de ingresos de %s' % period.name, self.accountant)})
            income.with_user(self.accountant).action_post()
        self.assertEqual(income.state, 'posted')
        self.assertFalse(period.sudo().activity_ids)
        # El jefe de la línea abre la ficha contabilizada sin error de acceso.
        Income_head = self.env['construction.accrual.income'].with_user(self.head)
        spec = {name: {} for name in Income_head.get_views([(False, 'form')])['models'][
            Income_head._name]['fields']}
        for name, field in Income_head._fields.items():
            if name in spec and field.type == 'many2one':
                spec[name] = {'fields': {'display_name': {}}}
        income.with_user(self.head).web_read(spec)
        # CR-97, punto 5: «Por especialidad» suma el costo acumulado; los
        # asientos solo con la obra van en «Sin especialidad».
        rows = income._accrual_specialty_rows()
        self.assertAlmostEqual(sum(r[1] for r in rows), income.cost_cumulative, places=2)
        self.assertIn('Sin especialidad', [r[0] for r in rows])
        self.assertIn('Sin asignación de la venta', str(income.specialty_html))
        # CR-79, punto 4: con la venta asignada, el ingreso acumulado se
        # reparte por especialidad y la tabla muestra ingreso y margen.
        none = self.env['account.analytic.account']
        with patch.object(type(income), '_accrual_revenue_shares', lambda self: {none: 1.0}):
            assigned = income._accrual_specialty_rows()
            self.assertAlmostEqual(sum(r[3] for r in assigned), income.income_cumulative,
                                   places=2)
            income.invalidate_recordset(['specialty_html'])
            self.assertNotIn('Sin asignación de la venta', str(income.specialty_html))
        income.invalidate_recordset(['specialty_html'])
        # CR-79, punto 4: margen por partida con la venta asignada.
        if 'construction.partida' in self.env:
            specialty = self.env['account.analytic.account'].create({
                'name': 'Especialidad (test)', 'construction_prefix': 'ZZE',
                'plan_id': self.env['account.analytic.plan'].create({'name': 'Esp. (test)'}).id})
            partida = self.env['construction.partida'].create({
                'name': 'Partida ZZ (test)', 'uom_id': self.env.ref('uom.product_uom_unit').id,
                'specialty_account_id': specialty.id})

            def shares(self, by='specialty'):
                return {partida: 1.0} if by == 'partida' else {}
            with patch.object(type(income), '_accrual_revenue_shares', shares):
                rows = income._accrual_partida_rows()
                self.assertEqual(rows[0][0], partida)
                self.assertAlmostEqual(rows[0][1], income.income_cumulative, places=2)
                income.invalidate_recordset(['partida_html'])
                self.assertIn('Partida ZZ (test)', str(income.partida_html))
            income.invalidate_recordset(['partida_html'])
            self.assertFalse(income.partida_html)
        # Una sola cifra: la Cuenta del contrato lee el mismo costo.
        action = self.site.with_user(self.accountant).action_construction_accrual_sheet()
        sheet = self.env[action['res_model']].browse(action['res_id'])
        self.assertAlmostEqual(sheet.cost_total, 1200.0, places=2)

    def test_cr91_cost_closing_back_to_draft(self):
        self._execute()
        period, income = self._ready()
        closing = period._accrual_cost_closing(create=False)
        invoicing, conformed = self._patches()
        with invoicing, conformed:
            income.with_user(self.accountant).action_compute()
            income.with_user(self.head).action_review()
            # Con cierres solo revisados: diálogo con lo que se anula y los
            # revisados vuelven a borrador.
            action = closing.with_user(self.accountant).action_draft()
            self.assertEqual(action['res_model'], 'construction.accrual.confirm.wizard')
            self.assertEqual(closing.state, 'closed')
            wizard = self.env[action['res_model']].browse(action['res_id'])
            self.assertIn('ZZ-01 (test)', wizard.message)
            wizard.with_user(self.accountant).action_confirm()
            self.assertEqual(closing.state, 'draft')
            self.assertEqual(income.state, 'draft')
            self.assertFalse(income.reviewed_by_id)
            # Con un cierre contabilizado no procede y nombra la obra.
            closing.sudo().state = 'closed'
            income.with_user(self.accountant).action_compute()
            income.with_user(self.head).action_review()
            income.with_user(self.accountant).action_post()
        with self.assertRaises(UserError) as error:
            closing.with_user(self.accountant).action_draft()
        self.assertIn('Vuelva a borrador primero los cierres de ingresos contabilizados',
                      str(error.exception))
        self.assertIn('ZZ-01 (test)', str(error.exception))

    def test_cr91_reviewer_scope(self):
        """Criterio 8: la jefatura de proyectos sin la columna no revisa ni
        recibe la actividad."""
        other = new_test_user(
            self.env, 'zz_jefe_sin_columna', name='Jefe sin columna (test)',
            groups='base.group_user,al_construction_planner.group_planner_project_head')
        job = self.env['hr.job'].create({'name': 'Jefe sin columna ZZ (test)',
                                         'company_id': self.company.id})
        self.env['hr.employee'].create({'name': other.name, 'user_id': other.id,
                                        'job_id': job.id, 'company_id': self.company.id})
        self.env['construction.accrual.scope'].create({
            'job_id': job.id, 'sites': 'all', 'see_qty': True, 'see_cost': True})
        self._execute()
        period, income = self._ready()
        invoicing, conformed = self._patches()
        with invoicing, conformed:
            income.with_user(self.accountant).action_compute()
            self.assertTrue(income.with_user(self.head).can_review)
            self.assertFalse(income.with_user(other).can_review)
            self.assertNotIn(other, period.sudo().activity_ids.user_id)
            self.assertIn(self.head, period.sudo().activity_ids.user_id)
            with self.assertRaises(AccessError):
                income.with_user(other).action_review()
            # El jefe de la línea abre el periodo (sin acceso a Contabilidad)
            # y el paso 7 sin «Hace el cierre».
            Period_head = self.env['construction.accrual.period'].with_user(self.head)
            views = Period_head.get_views([(False, 'form')])
            period.with_user(self.head).read(list(views['models'][Period_head._name]['fields']))
            step = period.with_user(self.head)._accrual_step_income()
            self.assertTrue(step['context']['accrual_can_review'])
            income.with_user(self.head).action_review()
        self.assertEqual(income.state, 'reviewed')

    def test_cr95_cards_report_and_status(self):
        """CR-95: la tarjeta de importe sigue la búsqueda activa (f); el
        reporte tiene las tres series (h); la celda de «Estado por obra» abre
        el cierre de ingresos de la obra (d); el avance no se suma (e)."""
        self._execute()
        period, income = self._ready()
        invoicing, conformed = self._patches()
        with invoicing, conformed:
            income.with_user(self.accountant).action_compute()
        Income = self.env['construction.accrual.income'].with_user(self.accountant)
        base = [('id', '=', income.id)]
        cards = {c['key']: c for c in Income.retrieve_accrual_dashboard(
            base, base + [('id', '=', 0)])}
        self.assertEqual(cards['sites']['value'], 1)       # conteo: sin el filtro
        self.assertFalse(cards['income']['value'])         # importe: la lista filtrada
        cards = {c['key']: c for c in Income.retrieve_accrual_dashboard(base, base)}
        self.assertAlmostEqual(cards['income']['value'], income.income_period, places=2)
        Billing = self.env['construction.accrual.income.billing'].with_user(self.accountant)
        rows = Billing.search([('income_id', '=', income.id)])
        self.assertEqual(sorted(rows.mapped('kind')), ['1_income', '2_invoiced', '3_collected'])
        self.assertAlmostEqual(rows.filtered(lambda r: r.kind == '1_income').amount,
                               income.income_cumulative, places=2)
        period._accrual_refresh_status()
        status = period.site_status_ids.filtered(lambda s: s.project_id == self.site)
        action = status.with_user(self.accountant).action_open_income()
        self.assertEqual((action['res_model'], action['res_id']), (income._name, income.id))
        self.assertFalse(self.env['construction.accrual.progress']._fields['progress'].aggregator)

    def test_cost_closing_opens_without_accounting(self):
        """El administrador del planificador, sin acceso a Contabilidad, abre
        el cierre de costos del mes (la pestaña «Asientos» es de quien tiene
        Contabilidad)."""
        manager = new_test_user(
            self.env, 'zz_admin_planificador', name='Administrador del planificador (test)',
            groups='base.group_user,al_construction_planner.group_planner_manager')
        period, _income = self._ready()
        closing = period._accrual_cost_closing()
        self._cost_entry(100.0, period.cutoff_date)
        closing.sudo().move_ids = [(6, 0, self.env['account.move'].search(
            [('journal_id', '=', self.company.construction_accrual_journal_id.id)], limit=1).ids)]
        Closing = self.env[closing._name].with_user(manager)
        import re
        arch = Closing.get_views([(False, 'form')])['views']['form']['arch']
        self.assertNotIn('name="move_ids"', arch)
        # Los campos de la ficha (los de las listas internas no son del cierre).
        names = {name for name in re.findall(r'<field name="(\w+)"', arch)
                 if name in Closing._fields}
        closing.with_user(manager).read(sorted(names))

    def test_onerous_provision_is_not_site_cost(self):
        """La pérdida por contrato oneroso del cierre de ingresos va a la
        analítica de la obra, pero no es costo: no entra al costo contable ni a
        la pestaña «Por especialidad»."""
        before = self.site._construction_accounting_amounts(date_to=date(2026, 11, 30))['cost']
        move = self._cost_entry(21000.0, date(2026, 11, 28))
        move.sudo().construction_accrual_source = 'income'
        after = self.site._construction_accounting_amounts(date_to=date(2026, 11, 30))['cost']
        self.assertAlmostEqual(after, before, places=2)

    def test_cr91_accounting_actual_rounding(self):
        """Criterio 4: el real contable repartido entre varias líneas del
        plan suma el costo contable al céntimo (S/ 100 entre tres líneas
        iguales daba S/ 99.99)."""
        plan_extra = self.env['account.analytic.plan'].create({'name': 'Partida ZZ-R (test)'})
        account = self.env['account.analytic.account'].create({
            'name': 'Tabique ZZ-R (test)', 'plan_id': plan_extra.id})
        plan = self.site._construction_current_plan()
        product = self.env['product.product'].create({'name': 'Placa ZZ-R (test)',
                                                      'type': 'consu'})
        key = {'%s,%s' % (self.site.account_id.id, account.id): 100}
        lines = self.env['construction.resource.plan.line'].with_context(
            construction_plan_force=PLAN_FORCE).create([{
                'plan_id': plan.id, 'task_id': self.p['Tabique tipo 1'][0].id,
                'resource_type': 'material', 'stage': 'installation', 'product_id': product.id,
                'product_uom_id': self.unit.id, 'qty_planned': 10, 'price_unit_planned': 1.0,
                'analytic_distribution': key} for _i in range(3)])
        self.env['account.analytic.line'].create({
            'name': 'Consumo (test)', 'account_id': self.site.account_id.id,
            plan_extra._column_name(): account.id, 'general_account_id': self.expense.id,
            'amount': -100.0, 'date': date(2026, 11, 20), 'company_id': self.company.id})
        lines._construction_refresh_accounting_actual()
        self.assertAlmostEqual(sum(lines.mapped('construction_accounting_actual')), 100.0,
                               places=2)


@tagged('post_install', '-at_install')
class TestPackage10IncomeTour(AccrualFixture, HttpCase):
    """Prueba de pantalla de la Cuenta del contrato con el costo del mes,
    con un contador sin derechos de administrador."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls._accrual_setup()

    def test_tour_settings_block(self):
        """CR-95, i: el menú «Parámetros del cierre» abre el bloque del
        cierre del devengado."""
        action = self.env.ref(
            'al_construction_planner_account.action_construction_accrual_settings_block')
        menu = self.env.ref('al_construction_planner_account.menu_accrual_settings')
        self.assertEqual(menu.action, action)
        self.start_tour(action.url, 'al_construction_planner_account_settings_block',
                        login='admin')

    def test_tour_contract_account_cost(self):
        site, partidas = self._make_site('ZZ-COSTO (test)', [('Tabique', 1000.0, 10.0)],
                                         overhead=200.0)
        self._report(partidas['Tabique'], 4, date(2026, 11, 10))
        period = self.env['construction.accrual.period']._accrual_current(self.company)
        period.with_user(self.accountant).action_compute_progress()
        Account = self.env['account.account']
        expense = Account.create({'code': '6391903', 'name': 'Costo tour (test)',
                                  'account_type': 'expense'})
        payable = Account.create({'code': '4691903', 'name': 'Por pagar tour (test)',
                                  'account_type': 'liability_current'})
        journal = self.env['account.journal'].create({
            'name': 'Cierre ZZ tour (test)', 'code': 'ZZCT', 'type': 'general',
            'company_id': self.company.id})
        move = self.env['account.move'].create({
            'move_type': 'entry', 'date': period.cutoff_date, 'journal_id': journal.id,
            'line_ids': [
                Command.create({'name': 'Costo (test)', 'account_id': expense.id, 'debit': 1000.0,
                                'analytic_distribution': {str(site.account_id.id): 100}}),
                Command.create({'name': 'Contrapartida (test)', 'account_id': payable.id,
                                'credit': 1000.0})]})
        move.action_post()
        closing = period._accrual_cost_closing()
        closing.sudo().state = 'generated'
        closing.with_user(self.accountant).action_to_income()
        self.start_tour('/odoo/action-al_construction_planner_account.'
                        'action_construction_accrual_contract_accounts',
                        'al_construction_planner_account_income_cost', login='zz_contador')


@tagged('post_install', '-at_install')
class TestPackage10HomeTime(IncomeCommon):
    """CR-97, punto 3: el Inicio con 50 obras ZZ abre en menos de 2 segundos
    (lee lo guardado, no recalcula)."""

    def test_cr97_home_with_50_sites(self):
        import time
        sites = self.site
        for index in range(49):
            site, _p = self._make_site('ZZ-%02d (test tiempo)' % (index + 2),
                                       [('Partida %s' % index, 10000.0, 10.0)],
                                       user=self.coordinator)
            sites |= site
        period = self.Period._accrual_new(self.company, date(2026, 11, 1))
        period.with_user(self.accountant).action_compute_progress()
        self.assertEqual(len(period._accrual_sites() & sites), 50)
        Home = self.env['construction.accrual.home'].with_user(self.accountant)
        Home.get_data()  # caché de vistas y permisos
        self.env.invalidate_all()
        start = time.perf_counter()
        data = Home.get_data()
        elapsed = time.perf_counter() - start
        self.assertGreaterEqual(len(data['works']), 50)
        self.assertLess(elapsed, 2.0, 'El Inicio tardó %.2f s con 50 obras' % elapsed)
