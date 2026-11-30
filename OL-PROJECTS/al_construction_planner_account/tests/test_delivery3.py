# -*- coding: utf-8 -*-
"""Paquete 9, entrega 3: cierre de ingresos por obra (CR-77), cuenta del
contrato (CR-89), real contable en las líneas del plan (CR-82) e Inicio
(CR-90), con un contador y un jefe de la línea sin derechos de
administrador. Datos ficticios (los [E] del requerimiento).

Las facturas al cliente y las valorizaciones conformadas se fijan con las
cifras de los criterios (``_accrual_invoicing`` y ``_accrual_conformed``):
lo que se prueba es el método de producto, la posición del contrato y el
asiento por diferencia."""
from datetime import date
from unittest.mock import patch

from odoo import Command
from odoo.exceptions import AccessError, UserError
from odoo.tests import new_test_user, tagged

from odoo.addons.al_construction_planner.models.common import PLAN_FORCE

from .common import AccrualCommon

INCOME = 'odoo.addons.al_construction_planner_account.models.accrual_income.' \
         'ConstructionAccrualIncome'


def billing(invoiced, collected=0.0):
    return lambda self: {'invoiced': invoiced, 'collected': collected,
                         'advance_received': 125000.0, 'advance_amortized': 38000.0}


class IncomeCommon(AccrualCommon):
    """Obra ZZ-01, contador, jefe de la línea y cuentas del cierre de
    ingresos (también las usan las pruebas del paquete 10)."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        env = cls.env
        cls.site, cls.p = cls._make_site('ZZ-01 (test)', [
            ('Tabique tipo 1', 150000.0, 1000.0), ('Pintura látex', 80000.0, 2400.0),
            ('Puntos eléctricos', 60000.0, 100.0), ('Demás partidas', 710000.0, 710.0),
        ], overhead=250000.0, user=cls.coordinator)
        cls.head = new_test_user(
            env, 'zz_jefe_linea', name='Jefe de la línea (test)',
            groups='base.group_user,al_construction_planner.group_planner_project_head')
        # CR-91: revisa el puesto con «Revisa el cierre de ingresos».
        cls.job_head = env['hr.job'].create({'name': 'Jefe de la línea ZZ (test)',
                                             'company_id': cls.company.id})
        env['hr.employee'].create({'name': cls.head.name, 'user_id': cls.head.id,
                                   'job_id': cls.job_head.id, 'company_id': cls.company.id})
        cls.scope_head = env['construction.accrual.scope'].create({
            'job_id': cls.job_head.id, 'sites': 'all', 'see_qty': True, 'see_cost': True,
            'see_sale': True, 'review_income': True})
        Account = env['account.account']

        def account(code, name, kind):
            return Account.create({'code': code, 'name': name + ' (test)', 'account_type': kind})
        cls.company.write({
            'construction_accrual_journal_id': env['account.journal'].create({
                'name': 'Ajustes de ingresos ZZ (test)', 'code': 'ZZIN', 'type': 'general',
                'company_id': cls.company.id}).id,
            'construction_income_account_id': account('7031901', 'Ingreso por avance', 'income').id,
            'construction_contract_asset_account_id': account('1291901', 'Activo del contrato',
                                                              'asset_current').id,
            'construction_valued_to_bill_account_id': account('1231901', 'Valorizaciones por facturar',
                                                              'asset_current').id,
            'construction_contract_liability_account_id': account('4961901', 'Pasivo del contrato',
                                                                  'liability_current').id,
            'construction_onerous_expense_account_id': account('6891901', 'Pérdida contrato oneroso',
                                                               'expense').id,
            'construction_onerous_provision_account_id': account('4891901', 'Provisión oneroso',
                                                                 'liability_current').id,
        })
        cls.Period = env['construction.accrual.period']

    def _execute(self):
        self._report(self.p['Tabique tipo 1'], 400, date(2026, 11, 10))
        self._report(self.p['Pintura látex'], 720, date(2026, 11, 12))
        self._report(self.p['Puntos eléctricos'], 50, date(2026, 11, 13))
        self._report(self.p['Demás partidas'], 286, date(2026, 11, 14))

    def _ready(self, month=date(2026, 11, 1), previous=None):
        """Periodo con el avance calculado y el cierre de costos cerrado."""
        period = self.Period._accrual_new(self.company, month, previous)
        period.with_user(self.accountant).action_compute_progress()
        closing = period._accrual_cost_closing()
        closing.sudo().state = 'closed'
        income = self.env['construction.accrual.income']._accrual_get_or_create(period, self.site)
        return period, income

    def _post(self, income):
        income.with_user(self.accountant).action_compute()
        income.with_user(self.head).action_review()
        income.with_user(self.accountant).action_post()
        return income.move_id

    def _line(self, move, field):
        return move.line_ids.filtered(lambda l: l.account_id == self.company[field])


@tagged('post_install', '-at_install')
class TestDelivery3(IncomeCommon):

    def test_cr77_income_entry_and_next_period(self):
        self._execute()
        period, income = self._ready()
        with patch(INCOME + '._accrual_invoicing', billing(380000.0)), \
                patch(INCOME + '._accrual_conformed', lambda self: 450000.0):
            # El contador no revisa: lo hace el jefe de la línea.
            income.with_user(self.accountant).action_compute()
            with self.assertRaises(AccessError):
                income.with_user(self.accountant).action_review()
            move = self._post(income)
        self.assertAlmostEqual(income.income_cumulative, 500000.0, places=2)
        self.assertAlmostEqual(income.income_period, 120000.0, places=2)
        self.assertAlmostEqual(self._line(move, 'construction_income_account_id').credit, 120000.0)
        self.assertAlmostEqual(
            self._line(move, 'construction_valued_to_bill_account_id').debit, 70000.0)
        self.assertAlmostEqual(
            self._line(move, 'construction_contract_asset_account_id').debit, 50000.0)
        self.assertEqual(move.date, period.cutoff_date)
        self.assertEqual(income.progress_id.state, 'fixed')
        # Nadie cambia el cierre a mano.
        with self.assertRaises(UserError):
            income.with_user(self.accountant).write({'income_period': 1.0})
        # Diciembre: se factura la valorización de S/ 70,000 y el avance no
        # cambia: carga ingreso y abona valorizaciones por facturar.
        period.sudo().state = 'closed'
        december, income_dec = self._ready(date(2026, 12, 1), period)
        with patch(INCOME + '._accrual_invoicing', billing(450000.0)), \
                patch(INCOME + '._accrual_conformed', lambda self: 450000.0):
            move_dec = self._post(income_dec)
        self.assertAlmostEqual(income_dec.income_period, -70000.0, places=2)
        self.assertAlmostEqual(self._line(move_dec, 'construction_income_account_id').debit,
                               70000.0)
        self.assertAlmostEqual(
            self._line(move_dec, 'construction_valued_to_bill_account_id').credit, 70000.0)
        # CR-89: la cuenta del contrato de diciembre.
        action = self.site.with_user(self.accountant).action_construction_accrual_sheet()
        sheet = self.env[action['res_model']].browse(action['res_id'])
        self.assertAlmostEqual(sheet.unbilled, 50000.0, places=2)
        self.assertEqual(len(sheet.period_line_ids), 2)
        self.assertAlmostEqual(sheet.advance_pending, 87000.0, places=2)

    def test_cr77_onerous_and_liability(self):
        self._execute()
        period, income = self._ready()
        indicators = {'eac': 1271000.0, 'ev': 0.0, 'cpi': 0.89, 'executed': {'cost': 0.0}}
        # Facturado de más: S/ 520,000 frente a S/ 500,000 devengados.
        with patch(INCOME + '._accrual_invoicing', billing(520000.0)), \
                patch(INCOME + '._accrual_conformed', lambda self: 520000.0), \
                patch(INCOME + '._accrual_cost_indicators', lambda self, p: indicators):
            move = self._post(income)
        self.assertAlmostEqual(income.contract_liability, 20000.0, places=2)
        self.assertAlmostEqual(
            self._line(move, 'construction_contract_liability_account_id').credit, 20000.0)
        # Contrato oneroso: costo total estimado S/ 1,271,000 y precio S/ 1,250,000.
        self.assertAlmostEqual(income.onerous_provision, 21000.0, places=2)
        self.assertAlmostEqual(
            self._line(move, 'construction_onerous_provision_account_id').credit, 21000.0)
        # Tarjetas de la lista del cierre de ingresos (maqueta del CR-77).
        Income = self.env['construction.accrual.income'].with_user(self.accountant)
        cards = {c['key']: c for c in Income.retrieve_accrual_dashboard([('id', '=', income.id)])}
        self.assertEqual(cards['sites']['value'], 1)
        self.assertAlmostEqual(cards['liability']['value'], 20000.0, places=2)
        self.assertAlmostEqual(cards['onerous']['value'], 21000.0, places=2)
        self.assertEqual(cards['onerous']['filter'], 'onerous')
        # Sin importes para quien no ve la venta.
        no_sale = {c['key'] for c in Income._accrual_dashboard_cards([], {'see_sale': False})}
        self.assertEqual(no_sale, {'sites'})
        progress = self.env['construction.accrual.progress'].with_user(self.accountant)
        cards = {c['key']: c for c in progress.retrieve_accrual_dashboard(
            [('period_id', '=', period.id)])}
        self.assertEqual(cards['fixed']['value'], 1)
        # Inicio: la obra va en rojo con su alerta.
        data = self.env['construction.accrual.home'].with_user(self.accountant).get_data()
        work = next(w for w in data['works'] if w['name'] == 'ZZ-01 (test)')
        self.assertEqual(work['light'], 'red')
        self.assertIn('Contrato oneroso', work['alerts'])

    def test_cr77_controls_and_close(self):
        self._execute()
        period = self.Period._accrual_new(self.company, date(2026, 11, 1))
        period.with_user(self.accountant).action_compute_progress()
        income = self.env['construction.accrual.income']._accrual_get_or_create(period, self.site)
        with patch(INCOME + '._accrual_invoicing', billing(0.0)), \
                patch(INCOME + '._accrual_conformed', lambda self: 0.0):
            income.with_user(self.accountant).action_compute()
        # Sin el cierre de costos cerrado, el control lo dice y no se revisa.
        self.assertEqual(income.control, 'blocked')
        self.assertIn('cierre de costos', income.control_note)
        with self.assertRaises(UserError):
            income.with_user(self.head).action_review()
        # CR-85, criterio 4: sin cierre de ingresos, el periodo no se cierra.
        with self.assertRaises(UserError) as error:
            period.with_user(self.accountant).action_close()
        self.assertIn('cierre de ingresos', str(error.exception))
        income.with_user(self.accountant).action_exclude('Obra paralizada por el cliente')
        period.with_user(self.accountant).action_close()
        self.assertEqual(period.state, 'closed')

    def test_cr89_partida_to_value(self):
        self._execute()
        _period, income = self._ready()
        tabique = self.p['Tabique tipo 1'][2]
        Sheet = type(self.env['construction.accrual.site.sheet'])
        with patch(INCOME + '._accrual_invoicing', billing(380000.0)), \
                patch(INCOME + '._accrual_conformed', lambda self: 450000.0):
            income.with_user(self.accountant).action_compute()
        with patch.object(Sheet, '_accrual_valued_by_line',
                          lambda self, project: {tabique.id: 45000.0}):
            action = self.site.with_user(self.accountant).action_construction_accrual_sheet()
        sheet = self.env[action['res_model']].browse(action['res_id'])
        self.assertAlmostEqual(sheet.unbilled, 120000.0, places=2)
        self.assertAlmostEqual(sheet.unbilled_pct, 9.6, places=2)
        row = sheet.partida_line_ids.filtered(lambda r: r.name == 'Tabique tipo 1')
        self.assertAlmostEqual(row.to_value, 15000.0, places=2)
        # Un coordinador sin venta no ve la cuenta del contrato.
        action = self.site.with_user(self.coordinator).action_construction_accrual_sheet()
        sheet = self.env[action['res_model']].browse(action['res_id'])
        self.assertFalse(sheet.see_sale)
        self.assertFalse(sheet.unbilled)

    def test_cr82_accounting_actual(self):
        plan_extra = self.env['account.analytic.plan'].create({'name': 'Partida ZZ (test)'})
        account = self.env['account.analytic.account'].create({
            'name': 'Tabique ZZ (test)', 'plan_id': plan_extra.id})
        plan = self.site._construction_current_plan()
        product = self.env['product.product'].create({'name': 'Placa ZZ (test)', 'type': 'consu'})
        line = self.env['construction.resource.plan.line'].with_context(
            construction_plan_force=PLAN_FORCE).create({
                'plan_id': plan.id, 'task_id': self.p['Tabique tipo 1'][0].id,
                'resource_type': 'material', 'stage': 'installation', 'product_id': product.id,
                'product_uom_id': self.unit.id, 'qty_planned': 1000, 'price_unit_planned': 18.4,
                'analytic_distribution': {'%s,%s' % (self.site.account_id.id, account.id): 100}})
        expense = self.env['account.account'].create({
            'name': 'Consumo ZZ (test)', 'code': '6031901', 'account_type': 'expense'})
        self.env['account.analytic.line'].create({
            'name': 'Consumo contabilizado (test)', 'account_id': self.site.account_id.id,
            plan_extra._column_name(): account.id, 'general_account_id': expense.id,
            'amount': -17200.0, 'date': date(2026, 11, 20), 'company_id': self.company.id})
        line._construction_refresh_accounting_actual()
        self.assertAlmostEqual(line.construction_accounting_actual, 17200.0, places=2)
        self.assertAlmostEqual(line.construction_accounting_difference,
                               line.amount_actual - 17200.0, places=2)
        action = self.env['construction.accrual.progress'].with_user(
            self.coordinator).action_accrual_plan_lines()
        self.assertEqual(action['res_model'], 'construction.resource.plan.line')
        # El contador no ve la opción: es de los planificadores.
        menus = self.env['ir.ui.menu'].with_user(self.accountant).load_menus(debug=False)
        xmlids = {e.get('xmlid') for e in menus.values() if isinstance(e, dict)}
        self.assertNotIn('al_construction_planner_account.menu_accrual_plan_lines', xmlids)
        self.assertIn('al_construction_planner_account.menu_accrual_contract_account', xmlids)

    def test_cr90_kpis_and_charts(self):
        self._execute()
        period, income = self._ready()
        closing = period._accrual_cost_closing()
        closing.sudo().write({'line_ids': [
            Command.create({'project_id': self.site.id, 'source': 'labor', 'origin': 'approved',
                            'amount': 12000.0}),
            Command.create({'project_id': self.site.id, 'source': 'contracts',
                            'origin': 'calculated', 'amount': 3600.0})]})
        with patch(INCOME + '._accrual_invoicing', billing(380000.0)), \
                patch(INCOME + '._accrual_conformed', lambda self: 450000.0):
            self._post(income)
        data = self.env['construction.accrual.home'].with_user(self.accountant).get_data()
        self.assertAlmostEqual(data['kpis']['cost'], 15600.0, places=2)
        self.assertAlmostEqual(data['kpis']['income'], 120000.0, places=2)
        self.assertAlmostEqual(data['kpis']['unbilled'], 120000.0, places=2)
        chart = data['charts']['cost_by_source'][-1]
        self.assertEqual((chart['labor'], chart['contracts']), (12000.0, 3600.0))
        self.assertAlmostEqual(data['charts']['approved_vs_calculated']['pct'],
                               12000.0 / 15600.0, places=4)
        self.assertTrue(data['charts']['billing'])
        # El coordinador sin costos ni venta no ve indicadores ni gráficas.
        data = self.env['construction.accrual.home'].with_user(self.coordinator).get_data()
        self.assertIsNone(data['kpis']['cost'])
        self.assertIsNone(data['kpis']['income'])
        self.assertFalse(data['charts'])
