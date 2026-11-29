# -*- coding: utf-8 -*-
"""Paquete 9, entrega 1: CR-83 (aplicación y alcance), CR-85 (periodo de
cierre), CR-88 (avance al corte) y la base del CR-90 (Inicio). Todo con
usuarios sin derechos de administrador. Datos ficticios."""
from datetime import date

from odoo.exceptions import AccessError, UserError
from odoo.tests import HttpCase, tagged

from .common import FEATURE, AccrualCommon, AccrualFixture


@tagged('post_install', '-at_install')
class TestAccrualDelivery1(AccrualCommon):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        # CR-88, criterio 1: S/ 1,000,000 de partidas y S/ 250,000 de gastos
        # generales y utilidad.
        cls.site, cls.p = cls._make_site('ZZ-01 (test)', [
            ('Tabique tipo 1', 150000.0, 1000.0),
            ('Pintura látex', 80000.0, 2400.0),
            ('Puntos eléctricos', 60000.0, 100.0),
            ('Demás partidas', 710000.0, 710.0),
        ], overhead=250000.0, user=cls.coordinator)
        cls.other_site, cls.q = cls._make_site('ZZ-02 (test)', [
            ('Contrapiso', 100000.0, 100.0)])
        Period = cls.env['construction.accrual.period']
        cls.period = Period._accrual_new(cls.company, date(2026, 11, 1))

    def _execute_site(self):
        self._report(self.p['Tabique tipo 1'], 400, date(2026, 11, 10))
        self._report(self.p['Pintura látex'], 720, date(2026, 11, 12))
        self._report(self.p['Puntos eléctricos'], 50, date(2026, 11, 13))
        self._report(self.p['Demás partidas'], 286, date(2026, 11, 14))

    def _menus(self, user):
        menus = self.env['ir.ui.menu'].with_user(user).load_menus(debug=False)
        return {entry.get('xmlid') for entry in menus.values() if isinstance(entry, dict)}

    # ------------------------------------------------------------------
    # CR-85 · Periodo
    # ------------------------------------------------------------------
    def test_cr85_period_dates(self):
        self.assertEqual(self.period.name, 'nov-2026')
        self.assertEqual(self.period.cutoff_date, date(2026, 11, 28))
        self.assertEqual(self.period.date_from, date(2026, 10, 29))
        self.assertEqual(len(self.period.step_ids), 8)
        # Día 31 en febrero: el último día del mes.
        self.company.construction_accrual_cutoff_day = 31
        self.assertEqual(self.company._construction_accrual_cutoff(date(2027, 2, 1)),
                         date(2027, 2, 28))

    def test_cr85_site_without_company(self):
        """Una obra sin compañía (opcional en Odoo 19) entra con la de su
        orden de venta del contrato."""
        self.other_site.company_id = False
        self.assertIn(self.other_site, self.period._accrual_sites())

    def test_cr85_only_closers_act(self):
        with self.assertRaises(AccessError):
            self.period.with_user(self.coordinator).action_start_closing()
        with self.assertRaises(AccessError):
            self.period.with_user(self.planner).action_compute_progress()
        # Las personas no escriben el periodo directamente.
        with self.assertRaises(AccessError):
            self.period.with_user(self.accountant).write({'state': 'closed'})

    def test_cr85_cutoff_change_with_reason(self):
        action = self.period.with_user(self.accountant).action_change_cutoff()
        wizard = self.env[action['res_model']].with_user(self.accountant).browse(action['res_id'])
        wizard.write({'cutoff_date': date(2026, 11, 27), 'reason': 'Inventario adelantado'})
        wizard.action_confirm()
        self.assertEqual(self.period.cutoff_date, date(2026, 11, 27))
        self.assertIn('Inventario adelantado', self.period.message_ids[:1].body)

    def test_cr85_close_and_next_period(self):
        self._execute_site()
        late = self._report(self.p['Tabique tipo 1'], 100, date(2026, 11, 27), validate=False)
        period = self.period.with_user(self.accountant)
        # Sin avance al corte calculado, el periodo no se cierra y dice cuál.
        with self.assertRaises(UserError) as error:
            period.action_close()
        self.assertIn('ZZ-01', str(error.exception))
        period.action_start_closing()
        self.assertEqual(self.period.state, 'closing')
        progress = self.period.progress_ids.filtered(lambda r: r.project_id == self.site)
        self.assertEqual(progress.pending_count, 1)
        status = self.period.site_status_ids.filtered(lambda r: r.project_id == self.site)
        self.assertEqual(status.progress_state, 'calculated')
        # Entrega 3: cada obra lleva su cierre de ingresos (aquí, excluido).
        Income = self.env['construction.accrual.income']
        for project in self.period._accrual_sites():
            Income._accrual_get_or_create(self.period, project).with_user(
                self.accountant).action_exclude('Prueba del cierre del periodo')
        period.action_close()
        self.assertEqual(self.period.state, 'closed')
        self.assertEqual(progress.state, 'fixed')
        # CR-85, criterio 2: validado después de cerrar, entra en diciembre.
        late.with_user(self.validator).action_validate()
        nxt = self.env['construction.accrual.period']._accrual_current(self.company)
        self.assertEqual(nxt.name, 'dic-2026')
        self.assertEqual(nxt.date_from, date(2026, 11, 29))
        nxt.with_user(self.accountant).action_compute_progress()
        before = progress.line_ids.filtered(lambda l: l.name == 'Tabique tipo 1')
        after = nxt.progress_ids.filtered(lambda r: r.project_id == self.site).line_ids.filtered(
            lambda l: l.name == 'Tabique tipo 1')
        self.assertAlmostEqual(before.progress, 0.4)
        self.assertAlmostEqual(after.progress, 0.5)
        self.assertAlmostEqual(after.progress_previous, 0.4)
        # Reabrir: con contabilidad y motivo; un periodo posterior cerrado lo impide.
        with self.assertRaises(UserError):
            nxt.with_user(self.accountant)._accrual_reopen('No está cerrado')
        self.period.with_user(self.accountant)._accrual_reopen('Ajuste de la contadora')
        self.assertEqual(self.period.state, 'closing')
        self.assertEqual(progress.state, 'draft')

    # ------------------------------------------------------------------
    # CR-88 · Avance al corte
    # ------------------------------------------------------------------
    def test_cr88_progress_at_cutoff(self):
        self._execute_site()
        self._report(self.p['Pintura látex'], 50, date(2026, 11, 27), validate=False)
        # Fuera del periodo: después del corte no cuenta.
        self._report(self.p['Pintura látex'], 100, date(2026, 11, 29))
        self.site.construction_progress_source = 'qty'
        self.period.with_user(self.accountant).action_compute_progress()
        progress = self.period.progress_ids.filtered(lambda r: r.project_id == self.site)
        self.assertAlmostEqual(progress.progress, 0.40, places=6)
        self.assertAlmostEqual(progress.sale_total, 1250000.0, places=2)
        self.assertAlmostEqual(progress.income_cumulative, 500000.0, places=2)
        tabique = progress.line_ids.filtered(lambda l: l.name == 'Tabique tipo 1')
        self.assertEqual((tabique.qty_budgeted, tabique.qty_validated), (1000.0, 400.0))
        self.assertAlmostEqual(tabique.weight, 0.15)
        pintura = progress.line_ids.filtered(lambda l: l.name == 'Pintura látex')
        self.assertEqual((pintura.pending_count, pintura.pending_qty), (1, 50.0))
        action = pintura.with_user(self.accountant).action_open_reports()
        self.assertEqual(self.env['construction.task.progress'].search_count(action['domain']), 2)
        # CR-88, criterio 2: la regla de la obra no cambia el avance al corte.
        self.site.construction_progress_source = 'valued'
        progress.with_user(self.accountant).action_recompute()
        self.assertAlmostEqual(progress.progress, 0.40, places=6)
        self.assertEqual(self.site.construction_progress_source, 'valued')

    # ------------------------------------------------------------------
    # CR-83 · Aplicación, función y alcance
    # ------------------------------------------------------------------
    def test_cr83_menus_by_scope(self):
        accountant = self._menus(self.accountant)
        self.assertIn('al_construction_planner_account.menu_accrual_root', accountant)
        self.assertIn('al_construction_planner_account.menu_accrual_periods', accountant)
        self.assertIn('al_construction_planner_account.menu_accrual_progress', accountant)
        self.assertIn('al_construction_planner_account.menu_accrual_history', accountant)
        self.assertNotIn('al_construction_planner_account.menu_accrual_scope', accountant)
        coordinator = self._menus(self.coordinator)
        self.assertIn('al_construction_planner_account.menu_planner_costs_progress', coordinator)
        self.assertNotIn('al_construction_planner_account.menu_planner_costs_periods',
                         coordinator)
        # Sin fila para su puesto, no ve el módulo.
        planner = self._menus(self.planner)
        self.assertNotIn('al_construction_planner_account.menu_accrual_root', planner)
        self.assertNotIn('al_construction_planner_account.menu_planner_costs', planner)

    def test_cr83_feature_off_hides_everything(self):
        self.env.ref('base.group_user').sudo()._remove_group(self.env.ref(FEATURE))
        self.assertFalse(self.accountant.has_group(FEATURE))
        accountant = self._menus(self.accountant)
        self.assertNotIn('al_construction_planner_account.menu_accrual_root', accountant)
        self.assertNotIn('al_construction_planner_account.menu_planner_costs', accountant)
        self.assertIsNone(self.env['construction.accrual.scope'].with_user(
            self.accountant)._accrual_flags())

    def test_cr83_profile_feature_row(self):
        changes = self.profile._get_apply_changes()
        self.assertFalse([row for row in changes if row[0] == 'Cierre del devengado'])
        self.env.ref('base.group_user').sudo()._remove_group(self.env.ref(FEATURE))
        changes = self.profile._get_apply_changes()
        self.assertTrue([row for row in changes if row[0] == 'Cierre del devengado'])
        deviations = self.profile._get_deviations()
        self.assertTrue([row for row in deviations if row[0] == 'Cierre del devengado'])

    # ------------------------------------------------------------------
    # CR-90 · Inicio
    # ------------------------------------------------------------------
    def test_cr90_home_by_scope(self):
        self._execute_site()
        self._report(self.p['Pintura látex'], 10, date(2026, 11, 20), validate=False)
        self.period.with_user(self.accountant).action_start_closing()
        Home = self.env['construction.accrual.home']
        data = Home.with_user(self.accountant).get_data()
        self.assertEqual(data['period']['name'], 'nov-2026')
        self.assertEqual(data['period']['next_step']['sequence'], 2)
        names = {work['name'] for work in data['works']}
        self.assertTrue({'ZZ-01 (test)', 'ZZ-02 (test)'} <= names)
        # El contador no ve los avances por validar: no los puede abrir.
        self.assertNotIn('progress_pending', {row['key'] for row in data['todo']})
        zz01 = next(w for w in data['works'] if w['name'] == 'ZZ-01 (test)')
        self.assertAlmostEqual(zz01['income_cumulative'], 500000.0, places=2)
        # Coordinador: sus obras, sin venta ni ingreso.
        data = Home.with_user(self.coordinator).get_data()
        self.assertEqual([w['name'] for w in data['works']], ['ZZ-01 (test)'])
        self.assertIsNone(data['works'][0]['income_cumulative'])
        self.assertIsNone(data['works'][0]['margin_pct'])
        todo = {row['key']: row['count'] for row in data['todo']}
        self.assertEqual(todo.get('progress_pending'), 1)
        action = Home.with_user(self.coordinator).open_todo('progress_pending')
        self.assertEqual(self.env['construction.task.progress'].search_count(action['domain']), 1)
        with self.assertRaises(AccessError):
            Home.with_user(self.coordinator).open_work(self.other_site.id)
        with self.assertRaises(AccessError):
            Home.with_user(self.planner).get_data()

    def test_cr90_progress_list_scope(self):
        self.period.with_user(self.accountant).action_compute_progress()
        Progress = self.env['construction.accrual.progress']
        action = Progress.with_user(self.coordinator).action_accrual_open_list()
        visible = Progress.with_user(self.coordinator).search(action['domain'])
        self.assertEqual(visible.project_id, self.site)
        # El menú abre la acción de servidor con un usuario que solo lee.
        server = self.env.ref('al_construction_planner_account.action_construction_accrual_progress')
        result = server.with_user(self.coordinator).run()
        self.assertEqual(result['res_model'], 'construction.accrual.progress')


@tagged('post_install', '-at_install')
class TestAccrualIsolation(AccrualCommon):
    """Con la función apagada, el puente no cambia nada de lo compartido."""

    def test_isolation_feature_off(self):
        self.env.ref('base.group_user').sudo()._remove_group(self.env.ref(FEATURE))
        site, partidas = self._make_site('ZZ-AISL (test)', [('Tabique', 1000.0, 10.0)])
        site.construction_progress_source = 'valued'
        self._report(partidas['Tabique'], 5, date(2026, 11, 10))
        values = site._construction_physical_values(date(2026, 11, 28))
        # Avance valorizado de la obra (su regla), no el del devengado.
        self.assertAlmostEqual(values['progress'], 0.5, places=6)
        self.assertEqual(site.construction_progress_source, 'valued')
        menus = self.env['ir.ui.menu'].load_menus(debug=False)
        xmlids = {entry.get('xmlid') for entry in menus.values() if isinstance(entry, dict)}
        self.assertNotIn('al_construction_planner_account.menu_planner_costs', xmlids)


@tagged('post_install', '-at_install')
class TestAccrualTour(AccrualFixture, HttpCase):
    """Prueba de pantalla: Inicio (con una obra en ejecución) y periodo, con
    un contador sin derechos de administrador."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls._accrual_setup()

    def test_tour_home_and_period(self):
        site, partidas = self._make_site('ZZ-TOUR (test)', [('Tabique', 1000.0, 10.0)],
                                         overhead=200.0)
        self._report(partidas['Tabique'], 4, date(2026, 11, 10))
        period = self.env['construction.accrual.period']._accrual_current(self.company)
        period.with_user(self.accountant).action_compute_progress()
        self.start_tour('/odoo/action-al_construction_planner_account.action_construction_accrual_home',
                        'al_construction_planner_account_home', login='zz_contador')
