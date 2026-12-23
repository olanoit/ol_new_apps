# -*- coding: utf-8 -*-
"""Paquete 9, entrega 2, CR-87: cierre de costos del mes con un contador sin
derechos de administrador. Datos ficticios."""
from datetime import date
from unittest.mock import patch

from freezegun import freeze_time

from odoo import Command
from odoo.exceptions import UserError
from odoo.tests import tagged

from .common import AccrualCommon


@tagged('post_install', '-at_install')
class TestCostClosing(AccrualCommon):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        env = cls.env
        cls.site, cls.p = cls._make_site('ZZ-01 (test)', [('Tabique tipo 1', 150000.0, 1000.0)],
                                         user=cls.coordinator)
        Account = env['account.account']
        cls.expense = Account.create({'name': 'Seguros de obra ZZ (test)', 'code': '6599901',
                                      'account_type': 'expense'})
        cls.journal = env['account.journal'].create({
            'name': 'Cierre ZZ (test)', 'code': 'ZZCC', 'type': 'general',
            'company_id': cls.company.id})
        cls.company.write({
            'construction_accrual_journal_id': cls.journal.id,
            'construction_accrual_other_credit_id': Account.create({
                'name': 'Costos estimados por pagar ZZ (test)', 'code': '4699902',
                'account_type': 'liability_current'}).id,
            'construction_accrual_deferral_account_id': Account.create({
                'name': 'Gastos por devengar ZZ (test)', 'code': '1899902',
                'account_type': 'asset_current'}).id,
        })
        admin_plan = env['account.analytic.plan'].create({'name': 'Centros ZZ (test)'})
        cls.admin_account = env['account.analytic.account'].create({
            'name': 'Administración ZZ (test)', 'plan_id': admin_plan.id})
        cls.period = env['construction.accrual.period']._accrual_new(cls.company,
                                                                      date(2026, 11, 1))

    def _entry(self, day, amount, distribution):
        move = self.env['account.move'].create({
            'move_type': 'entry', 'journal_id': self.journal.id, 'date': day,
            'line_ids': [
                Command.create({'name': 'Gasto (test)', 'account_id': self.expense.id,
                                'debit': amount, 'analytic_distribution': distribution}),
                Command.create({'name': 'Contra (test)', 'account_id':
                                self.company.construction_accrual_other_credit_id.id,
                                'credit': amount})]})
        move.action_post()
        return move

    # La reversión del 01/12 queda programada: la prueba no depende del día
    # en que se corre.
    @freeze_time('2026-11-30')
    def test_cr87_reclass_other_and_deferral(self):
        # Un apunte de S/ 2,000 del seguro de la obra con «Administración».
        insurance = self._entry(date(2026, 11, 15), 2000.0, {str(self.admin_account.id): 100})
        analytic = insurance.line_ids.analytic_line_ids
        closing = self.period._accrual_cost_closing()
        closing.with_user(self.accountant).write({'other_ids': [
            Command.create({'kind': 'reclass', 'name': 'Seguro de la obra',
                            'project_id': self.site.id, 'analytic_line_id': analytic.id,
                            'percent': 100.0}),
            Command.create({'kind': 'add', 'name': 'Vigilancia estimada',
                            'project_id': self.site.id, 'account_id': self.expense.id,
                            'amount': 500.0})]})
        # Una factura del 30/11 (después del corte del 28/11) se difiere.
        later = self._entry(date(2026, 11, 30), 300.0, {str(self.site.account_id.id): 100})
        closing.with_user(self.accountant).action_bring_costs()
        site = closing.site_ids.filtered(lambda s: s.project_id == self.site)
        self.assertEqual(site.amount_other, 2500.0)
        self.assertEqual(site.amount_calculated, 500.0)
        deferral = closing.deferral_ids.filtered(lambda d: d.move_id == later)
        self.assertEqual(deferral.amount, 300.0)
        closing.with_user(self.accountant).action_generate()
        self.assertEqual(closing.state, 'generated')
        reclass = closing.move_ids.filtered(
            lambda m: not m.reversal_move_ids and m.construction_accrual_source == 'cost_closing')
        lines = reclass.line_ids.filtered(lambda l: l.account_id == self.expense)
        self.assertAlmostEqual(sum(lines.mapped('debit')) - sum(lines.mapped('credit')), 0.0)
        deferred = closing.move_ids.filtered(lambda m: m.construction_accrual_source == 'deferral')
        self.assertEqual(deferred.date, date(2026, 11, 30))
        self.assertEqual(deferred.reversal_move_ids.date, date(2026, 12, 1))
        # Nadie cambia el cierre a mano.
        with self.assertRaises(UserError):
            closing.with_user(self.accountant).write({'state': 'closed'})
        closing.with_user(self.accountant).action_to_income()
        self.assertEqual(closing.state, 'closed')
        step = self.period.step_ids.filtered(lambda s: s.code == 'cost_closing')
        self.assertEqual(step.state, 'done')

    # La reversión del 01/12 queda programada: la prueba no depende del día
    # en que se corre.
    @freeze_time('2026-11-30')
    def test_cr87_indicators_ignore_reversals(self):
        closing = self.period._accrual_cost_closing()
        closing.with_user(self.accountant).write({'other_ids': [Command.create({
            'kind': 'add', 'name': 'Estimado (test)', 'project_id': self.site.id,
            'account_id': self.expense.id, 'amount': 1000.0})]})
        closing.with_user(self.accountant).action_bring_costs()
        closing.with_user(self.accountant).action_generate()
        estimate = closing.move_ids.filtered(lambda m: m.construction_accrual_source == 'cost_closing')
        reversal = estimate.reversal_move_ids
        self.assertTrue(reversal.construction_accrual_reversal)
        # La reversión programada se contabiliza sola el 01/12 (como la tarea
        # programada de Odoo).
        self.assertEqual(reversal.auto_post, 'at_date')
        reversal.auto_post = 'no'
        reversal._post(soft=False)
        cost = self.site._construction_accounting_amounts(date_to=date(2026, 12, 5))['cost']
        self.assertAlmostEqual(cost, 1000.0)

    @freeze_time('2026-12-22')
    def test_cr213_curve_keeps_the_accrual(self):
        """Paquete 29, CR-213: la curva S usa el costo del CPI; el devengado de
        noviembre se conserva hasta el devengado de diciembre, también con
        diciembre cerrado, y la pérdida del contrato no cuenta."""
        key = {str(self.site.account_id.id): 100}
        self._entry(date(2026, 11, 26), 1000.0, key)
        loss = self._entry(date(2026, 11, 28), 9000.0, key)
        loss.sudo().construction_accrual_source = 'income'
        closing = self.period._accrual_cost_closing()
        closing.with_user(self.accountant).write({'other_ids': [Command.create({
            'kind': 'add', 'name': 'Estimado (test)', 'project_id': self.site.id,
            'account_id': self.expense.id, 'amount': 500.0})]})
        closing.with_user(self.accountant).action_bring_costs()
        closing.with_user(self.accountant).action_generate()
        dates = [date(2026, 11, 25), date(2026, 12, 2), date(2026, 12, 9), date(2026, 12, 22)]
        self.assertEqual(self.site._construction_cost_points(dates), [0.0, 1500.0, 1500.0, 1500.0])
        cost = lambda day: self.site._construction_accounting_amounts(date_to=day)['cost']
        self.assertAlmostEqual(cost(dates[-1]), 1500.0)
        entries = self.env['account.analytic.line'].search(
            self.site.action_construction_cost_entries()['domain'])
        self.assertNotIn(loss, entries.move_line_id.move_id)
        self.assertAlmostEqual(sum(entries.mapped('amount')), -1000.0)
        # Cierre de diciembre hecho: la curva y el costo a hoy cambian juntos
        # desde su devengado; los puntos anteriores quedan.
        following = self.env['construction.accrual.period']._accrual_new(
            self.company, date(2026, 12, 1))
        following._accrual_cost_closing().sudo().state = 'closed'
        after = following.cutoff_date
        self.assertEqual(self.site._construction_cost_points(dates + [after]),
                         [0.0, 1500.0, 1500.0, 1500.0, 1000.0])
        self.assertAlmostEqual(cost(after), 1000.0)
        # Sin la función del cierre, los apuntes tal cual.
        with patch.object(type(self.site), '_construction_accrual_active', return_value=False):
            self.assertEqual(self.site._construction_cost_points(dates[1:2]), [10000.0])

    def test_cr97_equipment_and_postsale(self):
        """Paquete 10, CR-97 (criterios 1 y 5 del CR-87): el uso de equipos
        propios del periodo y los apuntes de «Postventa y garantía» entran al
        cierre de costos con su fuente."""
        plan = self.site._construction_current_plan()
        product = self.env['product.product'].create({
            'name': 'Mezcladora propia ZZ (test)', 'type': 'service'})
        from odoo.addons.al_construction_planner.models.common import PLAN_FORCE
        line = self.env['construction.resource.plan.line'].with_context(
            construction_plan_force=PLAN_FORCE).create({
                'plan_id': plan.id, 'task_id': self.p['Tabique tipo 1'][0].id,
                'resource_type': 'equipment' if 'equipment' in dict(
                    self.env['construction.resource.plan.line']._fields['resource_type']
                    .selection) else 'material',
                'stage': 'installation', 'product_id': product.id,
                'product_uom_id': self.env.ref('uom.product_uom_hour').id,
                'qty_planned': 100, 'price_unit_planned': 12.5})
        self.env['construction.equipment.usage'].create({
            'plan_line_id': line.id, 'date': date(2026, 11, 10), 'qty': 8})
        postsale_plan = self.env['account.analytic.plan'].create({'name': 'Postventa ZZ (test)'})
        postsale = self.env['account.analytic.account'].create({
            'name': 'Postventa y garantía ZZ (test)', 'plan_id': postsale_plan.id})
        self.company.construction_postsale_analytic_id = postsale
        key = '%s,%s' % (self.site.account_id.id, postsale.id)
        self._entry(date(2026, 11, 12), 350.0, {key: 100})
        closing = self.period._accrual_cost_closing()
        closing.with_user(self.accountant).action_bring_costs()
        lines = closing.line_ids.filtered(lambda l: l.project_id == self.site)
        equipment = lines.filtered(lambda l: l.source == 'equipment')
        self.assertAlmostEqual(sum(equipment.mapped('amount')), 100.0, places=2)
        self.assertEqual(equipment.task_id, self.p['Tabique tipo 1'][0])
        postsale_lines = lines.filtered(lambda l: l.source == 'postsale')
        self.assertAlmostEqual(sum(postsale_lines.mapped('amount')), 350.0, places=2)
