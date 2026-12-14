# -*- coding: utf-8 -*-
"""Paquete 9, entrega 2, CR-76: consumo de materiales en obra con un
residente del portal, un coordinador y un gerente sin derechos de
administrador. Datos ficticios (los [E] del requerimiento)."""
from datetime import date
from unittest.mock import patch

from odoo import Command
from odoo.exceptions import AccessError, UserError
from odoo.tests import new_test_user, tagged

from odoo.addons.al_construction_planner.models.common import PLAN_FORCE
from odoo.addons.al_construction_planner_account.tests.common import AccrualCommon


class ConsumptionCommon(AccrualCommon):
    """Obras, materiales, existencias y personas del consumo (también las
    usan las pruebas del paquete 10)."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        env = cls.env
        company = cls.company
        company.construction_consumption_tolerance = 5.0
        cls.site, cls.p = cls._make_site('ZZ-01 (test)', [
            ('Tabique tipo 1', 150000.0, 1000.0), ('Pintura látex', 80000.0, 2400.0)],
            user=cls.coordinator)
        cls.other, cls.q = cls._make_site('ZZ-02 (test)', [('Contrapiso', 50000.0, 100.0)],
                                          user=cls.coordinator)
        Location = env['stock.location']
        parent = env['stock.warehouse'].search([('company_id', '=', company.id)], limit=1).view_location_id
        valuation = env['account.account'].create({
            'name': 'Consumo de materiales ZZ (test)', 'code': '6099901',
            'account_type': 'expense'})
        cls.consumption_location = Location.create({
            'name': 'Consumo obras ZZ (test)', 'usage': 'inventory',
            'l10n_pe_is_consumption': True, 'valuation_account_id': valuation.id,
            'company_id': company.id})
        company.construction_consumption_location_id = cls.consumption_location
        for project in (cls.site, cls.other):
            if not project.construction_location_id:
                project.construction_location_id = Location.create({
                    'name': 'Obra %s (test)' % project.name, 'usage': 'internal',
                    'location_id': parent.id, 'company_id': company.id})
        Product = env['product.product']
        cls.category = env['product.category'].create({'name': 'Materiales de obra ZZ (test)'})

        def material(name, cost):
            return Product.create({'name': name, 'type': 'consu', 'is_storable': True,
                                   'standard_price': cost, 'categ_id': cls.category.id})
        cls.board = material('Placa de yeso (test)', 30.0)
        cls.profile_metal = material('Perfil metálico (test)', 14.0)
        cls.paint = material('Pintura látex galón (test)', 45.0)
        cls.client_material = material('Mampara del cliente (test)', 100.0)
        cls.carpet_red = material('Alfombra roja (test)', 50.0)
        cls.carpet_light = material('Alfombra roja tono claro (test)', 52.0)
        tab_task = cls.p['Tabique tipo 1'][0]
        paint_task = cls.p['Pintura látex'][0]
        plan = cls.site._construction_current_plan()
        Line = env['construction.resource.plan.line'].with_context(construction_plan_force=PLAN_FORCE)
        base = {'plan_id': plan.id, 'resource_type': 'material', 'stage': 'installation',
                'product_uom_id': env.ref('uom.product_uom_unit').id}
        cls.board_line = Line.create(dict(base, task_id=tab_task.id, product_id=cls.board.id,
                                          qty_planned=700, price_unit_planned=30.0))
        Line.create(dict(base, task_id=tab_task.id, product_id=cls.profile_metal.id,
                         qty_planned=900, price_unit_planned=14.0))
        cls.carpet_line = Line.create(dict(base, task_id=paint_task.id, product_id=cls.carpet_red.id,
                                           qty_planned=100, price_unit_planned=50.0,
                                           construction_client_agreed=True))
        Line.create(dict(base, task_id=paint_task.id, product_id=cls.paint.id, qty_planned=120,
                         price_unit_planned=45.0))
        Line.create(dict(base, task_id=tab_task.id, product_id=cls.client_material.id,
                         qty_planned=10, price_unit_planned=100.0, is_client_supply=True))
        Quant = env['stock.quant']
        site_location = cls.site.construction_location_id
        for product, qty in ((cls.board, 300), (cls.profile_metal, 600), (cls.paint, 80),
                             (cls.client_material, 5), (cls.carpet_light, 40)):
            Quant._update_available_quantity(product, site_location, qty)
        cls.damaged = cls.site._construction_damaged_location()
        cls.damaged_paint = material('Pintura dañada (test)', 45.0)
        Quant._update_available_quantity(cls.damaged_paint, cls.damaged, 3)
        # Personas.
        cls.resident = new_test_user(env, 'zz_residente_consumo', groups='base.group_portal',
                                     name='Residente (test)')
        env['construction.portal.member'].create({'project_id': cls.site.id,
                                                  'user_id': cls.resident.id, 'role': 'resident'})
        # Paquete 10, CR-92: el nivel de gerencia del consumo es el grupo de
        # su definición (con Requerimientos de obra, la gerencia de
        # operaciones).
        management = env.ref('al_construction_planner_account_stock.tier_consumption_management')
        cls.manager = new_test_user(
            env, 'zz_gerente', name='Gerencia (test)',
            groups='base.group_user,al_construction_planner.group_planner_project_head')
        cls.manager.group_ids = [Command.link(management.reviewer_group_id.id)]
        cls.Period = env['construction.accrual.period']

    def _period(self):
        return self.Period._accrual_new(self.company, date(2026, 11, 1))

    def _consumption(self, period, project):
        return self.env['construction.accrual.consumption']._accrual_get_or_create(period, project)

    def _previous_board(self):
        """175 placas ya consumidas en octubre (reporte aprobado)."""
        october = self.Period._accrual_new(self.company, date(2026, 10, 1))
        Consumption_sudo = self.env['construction.accrual.consumption'].sudo()
        Consumption_sudo.create({
            'period_id': october.id, 'project_id': self.site.id, 'state': 'approved',
            'line_ids': [Command.create({'task_id': self.p['Tabique tipo 1'][0].id,
                                         'product_id': self.board.id, 'qty_reported': 175})]})



@tagged('post_install', '-at_install')
class TestConsumption(ConsumptionCommon):

    def test_cr76_calculated_reasons_and_damaged(self):
        self._previous_board()
        self._report(self.p['Tabique tipo 1'], 400, date(2026, 11, 10))
        report = self._consumption(self._period(), self.site)
        board = report.line_ids.filtered(lambda l: l.product_id == self.board)
        self.assertAlmostEqual(board.progress, 0.4)
        self.assertAlmostEqual(board.qty_calculated, 105.0)
        self.assertAlmostEqual(board.amount_calculated, 3150.0)
        # CR-87: sin aprobar, el consumo llega calculado al cierre de costos.
        closing = report.period_id._accrual_cost_closing()
        closing.with_user(self.accountant).action_bring_costs()
        site = closing.site_ids.filtered(lambda s: s.project_id == self.site)
        self.assertAlmostEqual(site.amount_materials, report.amount_calculated, places=2)
        self.assertAlmostEqual(site.amount_calculated, report.amount_calculated, places=2)
        # El contador (sin acceso al planificador) genera el devengo del
        # consumo calculado, con reversión.
        Account = self.env['account.account']
        self.company.construction_accrual_journal_id = self.env['account.journal'].create({
            'name': 'Cierre ZZ (test)', 'code': 'ZZCM', 'type': 'general',
            'company_id': self.company.id})
        self.category.property_stock_valuation_account_id = Account.create({
            'name': 'Inventario ZZ (test)', 'code': '2099901', 'account_type': 'asset_current'})
        closing.with_user(self.accountant).action_generate()
        move = closing.move_ids.filtered(lambda m: m.construction_accrual_source == 'cost_closing')
        self.assertTrue(move.reversal_move_ids)
        # Fuera de la proyección: suministro del cliente y material dañado.
        self.assertFalse(report.line_ids.filtered(
            lambda l: l.product_id == self.client_material and not l.unplanned))
        self.assertFalse(report.line_ids.filtered(lambda l: l.product_id == self.damaged_paint))
        # El residente reporta 112: 6.7 % sobre la tolerancia de 5 % pide motivo.
        board.with_user(self.resident)._accrual_report({'qty_reported': 112})
        self.assertTrue(board.over_tolerance)
        Consumption = self.env['construction.accrual.consumption']
        self.assertEqual(Consumption.search([('id', '=', report.id), ('over_tolerance', '=', True)]),
                         report)
        self.assertFalse(Consumption.search([('id', '=', report.id),
                                             ('over_tolerance', '=', False)]))
        carpet = report.line_ids.filtered(lambda l: l.product_id == self.carpet_light)
        self.assertTrue(carpet.unplanned)
        carpet.with_user(self.resident)._accrual_report({
            'treatment': 'foreign', 'reason': 'Material de otra obra'})
        with self.assertRaises(UserError):
            report.with_user(self.resident).action_send()
        board.with_user(self.resident)._accrual_report({}, 'Merma por cortes')
        # Nadie que no sea el residente da la conformidad.
        with self.assertRaises(AccessError):
            report.with_user(self.coordinator).action_send()
        report.with_user(self.resident).action_send()
        self.assertEqual(report.state, 'to_approve')

    def test_cr76_group_approval_and_moves(self):
        self._report(self.p['Tabique tipo 1'], 400, date(2026, 11, 10))
        self._report(self.q['Contrapiso'], 50, date(2026, 11, 10))
        period = self._period()
        reports = self._consumption(period, self.site) | self._consumption(period, self.other)
        member = self.env['construction.portal.member']
        member.create({'project_id': self.other.id, 'user_id': self.resident.id,
                       'role': 'resident'})
        for report in reports:
            report.line_ids.filtered(lambda l: l.unplanned).sudo().write(
                {'treatment': 'foreign', 'reason': 'Devolución'})
            report.with_user(self.resident).action_send()
        # Tarjetas de la lista: los dos esperan al coordinador, no a la gerencia.
        Consumption = self.env['construction.accrual.consumption']
        domain = [('id', 'in', reports.ids)]
        cards = {c['key']: c for c in Consumption.with_user(self.coordinator)
                 ._accrual_dashboard_cards(domain, {'see_cost': True})}
        self.assertEqual(cards['mine']['value'], 2)
        self.assertIn('amount', cards)
        cards = {c['key']: c for c in Consumption.with_user(self.manager)
                 ._accrual_dashboard_cards(domain, {})}
        self.assertEqual(cards['mine']['value'], 0)
        self.assertNotIn('amount', cards)
        reports.invalidate_recordset(['approval_label'])
        self.assertEqual(set(reports.mapped('approval_label')),
                         {'Por aprobar: coordinador de la obra'})
        # Paquete 14, CR-124: cada uno con su actividad en su turno.
        def activities(user):
            self.env.flush_all()
            return self.env['mail.activity'].search([
                ('res_model', '=', reports._name), ('res_id', 'in', reports.ids),
                ('user_id', '=', user.id)])
        self.assertEqual(len(activities(self.coordinator)), 2)
        self.assertFalse(activities(self.manager))
        # El coordinador aprueba los dos a la vez: pasan a la gerencia.
        reports.with_user(self.coordinator).action_approve()
        self.assertFalse(activities(self.coordinator))
        self.assertEqual(len(activities(self.manager)), 2)
        self.assertEqual(set(reports.mapped('state')), {'to_approve'})
        with self.assertRaises(AccessError):
            reports.with_user(self.coordinator).action_approve()
        reports.with_user(self.manager).action_approve()
        self.assertEqual(set(reports.mapped('state')), {'approved'})
        server = self.env.ref(
            'al_construction_planner_account_stock.action_construction_accrual_consumption')
        self.assertEqual(server.with_user(self.coordinator).run()['res_model'],
                         'construction.accrual.consumption')
        report = reports.filtered(lambda r: r.project_id == self.site)
        moves = report.picking_id.move_ids
        self.assertTrue(moves)
        self.assertEqual(moves.location_dest_id, self.consumption_location)
        self.assertEqual(set(moves.mapped(lambda m: m.date.date())), {date(2026, 11, 28)})
        board_move = moves.filtered(lambda m: m.product_id == self.board)
        # La analítica de la partida (su línea del plan) o, sin ella, la obra.
        expected = self.board_line.analytic_distribution or {
            str(self.site.account_id.id): 100.0}
        self.assertEqual(board_move.analytic_distribution, expected)
        # Estado por obra y paso 3.
        period._accrual_refresh_status()
        status = period.site_status_ids.filtered(lambda s: s.project_id == self.site)
        self.assertEqual(status.consumption_state, 'approved')
        step = period.step_ids.filtered(lambda s: s.code == 'consumption')
        self.assertEqual(step.state, 'done')

    def test_cr76_replacement_without_conformity(self):
        self._report(self.p['Pintura látex'], 720, date(2026, 11, 10))
        report = self._consumption(self._period(), self.site)
        carpet = report.line_ids.filtered(lambda l: l.product_id == self.carpet_light)
        self.assertTrue(carpet.unplanned)
        carpet.with_user(self.resident)._accrual_report({
            'treatment': 'replace', 'task_id': self.p['Pintura látex'][0].id,
            'replaced_plan_line_id': self.carpet_line.id, 'qty_reported': 40,
            'reason': 'El cliente pidió el tono claro'})
        report.with_user(self.resident).action_send()
        change = carpet.change_id
        self.assertEqual(change.state, 'draft')
        self.assertEqual(len(change.line_ids), 2)
        self.assertEqual(sorted(change.line_ids.mapped('qty')), [-100.0, 40.0])
        self.assertTrue(change.construction_conformity_warning)
        self.assertTrue(report.conformity_warning)
        # Paquete 10, CR-92: el cambio se aprueba con los niveles del consumo.
        with self.assertRaises(UserError):
            change.with_user(self.manager).action_approve()
        report.with_user(self.coordinator).action_approve()
        report.with_user(self.manager).action_approve()
        self.assertEqual(change.state, 'approved')
        self.assertTrue(change.construction_without_conformity)
        self.assertTrue(change.activity_ids)

    def test_cr76_free_replacement_no_warning(self):
        self.carpet_line.with_context(construction_plan_force=PLAN_FORCE).sudo().write(
            {'construction_client_agreed': False})
        report = self._consumption(self._period(), self.site)
        carpet = report.line_ids.filtered(lambda l: l.product_id == self.carpet_light)
        carpet.with_user(self.resident)._accrual_report({
            'treatment': 'replace', 'task_id': self.p['Pintura látex'][0].id,
            'replaced_plan_line_id': self.carpet_line.id, 'qty_reported': 40,
            'reason': 'Tono disponible'})
        report.with_user(self.resident).action_send()
        self.assertFalse(carpet.change_id.construction_conformity_warning)

    def test_cr76_physical_count(self):
        """Conteo: saldo inicial 60 + ingresos 120 − contado 68 = 112."""
        report = self._consumption(self._period(), self.site)
        with self.assertRaises(AccessError):
            report.with_user(self.resident).action_request_count()
        report.with_user(self.coordinator).action_request_count()
        self.assertTrue(report.count_requested)
        board = report.line_ids.filtered(lambda l: l.product_id == self.board)
        Line = type(self.env['construction.accrual.consumption.line'])
        with patch.object(Line, '_accrual_flows', lambda self: (60.0, 120.0, 0.0)):
            board.with_user(self.resident)._accrual_report({'qty_counted': 68})
        self.assertAlmostEqual(board.qty_by_count, 112.0)
        quant = self.env['stock.quant'].search([
            ('location_id', '=', self.site.construction_location_id.id),
            ('product_id', '=', self.board.id)])
        self.assertTrue(quant.inventory_quantity_set)
        self.assertEqual(quant.inventory_quantity, 68.0)
