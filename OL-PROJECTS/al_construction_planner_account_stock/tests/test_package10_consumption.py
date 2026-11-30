# -*- coding: utf-8 -*-
"""Paquete 10 de CREVAL, CR-92: el cambio de material con los niveles del
consumo y el consumo al costo de la ubicación de la obra, con un coordinador
y un gerente de operaciones sin derechos de administrador. Datos [E]: 100
placas a S/ 30.00 y 50 a S/ 33.00 en la ubicación; hoy el costo es S/ 35.00."""
from datetime import date, datetime

from odoo import Command
from odoo.exceptions import AccessError, UserError
from odoo.tests import new_test_user, tagged

from .test_consumption import ConsumptionCommon

MANAGEMENT = 'al_construction_planner_account_stock.tier_consumption_management'


@tagged('post_install', '-at_install')
class TestPackage10Consumption(ConsumptionCommon):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        env = cls.env
        group = env.ref(MANAGEMENT).reviewer_group_id
        # Gerente de operaciones sin la jefatura de proyectos.
        cls.operations = new_test_user(env, 'zz_gerente_operaciones',
                                       name='Gerencia de operaciones (test)',
                                       groups='base.group_user')
        cls.operations.group_ids = [Command.link(group.id)]
        cls.gypsum = env['product.product'].create({
            'name': 'Placa de yeso ST (test)', 'type': 'consu', 'is_storable': True,
            'standard_price': 30.0, 'categ_id': cls.category.id})

    def _transfer(self, product, qty, when):
        """Transferencia interna del central a la obra en la fecha ``when``."""
        warehouse = self.env['stock.warehouse'].search(
            [('company_id', '=', self.company.id)], limit=1)
        self.env['stock.quant']._update_available_quantity(product, warehouse.lot_stock_id, qty)
        move = self.env['stock.move'].create({
            'product_id': product.id, 'product_uom': product.uom_id.id,
            'product_uom_qty': qty, 'location_id': warehouse.lot_stock_id.id,
            'location_dest_id': self.site.construction_location_id.id,
            'company_id': self.company.id})
        move._action_confirm()
        move.quantity = qty
        move.picked = True
        move._action_done()
        move.date = when
        return move

    def test_cr92_location_cost(self):
        """Criterios 1 y 2: promedio de la ubicación y, sin entradas, el
        costo de la compañía."""
        # Historial de costos del producto: 30 desde el 01/11, 33 desde el
        # 05/11 y 35 desde el 20/11 (la base fecha cada cambio hoy).
        Value = self.env['product.value']
        for price, day in ((33.0, datetime(2026, 11, 5)), (35.0, datetime(2026, 11, 20))):
            self.gypsum.standard_price = price
            Value.search([('product_id', '=', self.gypsum.id), ('move_id', '=', False)],
                         order='id desc', limit=1).date = day
        first = Value.search([('product_id', '=', self.gypsum.id), ('move_id', '=', False)],
                             order='id', limit=1)
        if first and first.date > datetime(2026, 11, 5):
            first.date = datetime(2026, 11, 1)
        self._transfer(self.gypsum, 100, datetime(2026, 11, 3))
        self._transfer(self.gypsum, 50, datetime(2026, 11, 10))
        report = self._consumption(self._period(), self.site)
        costs = report._accrual_location_costs()
        self.assertAlmostEqual(costs[self.gypsum], 31.0, places=4)
        values = report._accrual_cost_values(self.gypsum, costs)
        self.assertEqual(values, {'cost': costs[self.gypsum], 'cost_source': 'location'})
        line = report.line_ids.filtered(lambda l: l.product_id == self.gypsum)
        self.assertEqual(line.cost_source, 'location')
        line.sudo().qty_reported = 20
        self.assertAlmostEqual(line.amount_reported, 620.0, places=2)
        never = report._accrual_cost_values(self.paint, {})
        self.assertEqual(never['cost_source'], 'company')
        self.assertAlmostEqual(never['cost'], 45.0)

    def _replacement(self):
        self._report(self.p['Pintura látex'], 720, date(2026, 11, 10))
        report = self._consumption(self._period(), self.site)
        carpet = report.line_ids.filtered(lambda l: l.product_id == self.carpet_light)
        carpet.with_user(self.resident)._accrual_report({
            'treatment': 'replace', 'task_id': self.p['Pintura látex'][0].id,
            'replaced_plan_line_id': self.carpet_line.id, 'qty_reported': 40,
            'reason': 'El cliente pidió el tono claro'})
        report.line_ids.filtered(lambda l: l.unplanned and not l.treatment).sudo().write(
            {'treatment': 'foreign', 'reason': 'Devolución'})
        report.with_user(self.resident).action_send()
        return report, carpet

    def test_cr92_two_levels_and_return(self):
        report, carpet = self._replacement()
        change = carpet.change_id
        # Criterio 3: aprobado por el coordinador, espera a la gerencia.
        report.with_user(self.coordinator).action_approve()
        self.assertEqual(report.state, 'to_approve')
        self.assertEqual(change.state, 'draft')
        # Criterio 4: el cambio no se aprueba aparte.
        with self.assertRaises(UserError):
            change.with_user(self.manager).action_approve()
        report.with_user(self.operations).action_approve()
        self.assertEqual(report.state, 'approved')
        self.assertEqual(change.state, 'approved')
        # Criterio 7: el coordinador no devuelve lo aprobado; la gerencia de
        # operaciones, sin la jefatura de proyectos, sí.
        with self.assertRaises(AccessError):
            report.with_user(self.coordinator).action_return('No me toca')
        report.with_user(self.operations).action_return('Cantidad mal reportada')
        self.assertEqual(report.state, 'draft')

    def test_cr92_return_cancels_change(self):
        """Criterio 6: al devolver, el cambio se anula y el material vuelve a
        «sin partida»; al reclasificar y reenviar hay un cambio nuevo."""
        report, carpet = self._replacement()
        change = carpet.change_id
        report.with_user(self.coordinator).action_return('Revise el tono')
        self.assertEqual(change.state, 'cancel')
        self.assertFalse(carpet.change_id)
        self.assertFalse(carpet.treatment)
        carpet.with_user(self.resident)._accrual_report({
            'treatment': 'replace', 'task_id': self.p['Pintura látex'][0].id,
            'replaced_plan_line_id': self.carpet_line.id, 'qty_reported': 40,
            'reason': 'Tono claro confirmado'})
        report.with_user(self.resident).action_send()
        self.assertTrue(carpet.change_id)
        self.assertNotEqual(carpet.change_id, change)

    def test_cr92_single_level(self):
        """Criterio 5: con el nivel de gerencia archivado, el coordinador
        aprueba el consumo y su cambio."""
        self.env.ref(MANAGEMENT).active = False
        report, carpet = self._replacement()
        report.with_user(self.coordinator).action_approve()
        self.assertEqual(report.state, 'approved')
        self.assertEqual(carpet.change_id.state, 'approved')

    def test_cr94_consumption_screen(self):
        """CR-94: sin franja de OCA, turno con el usuario, avance con un
        decimal y filtro «Solo con movimiento»."""
        Consumption = self.env['construction.accrual.consumption'].with_user(self.coordinator)
        arch = Consumption.get_views([(False, 'form')])['views']['form']['arch']
        for oca in ('validate_tier', 'reject_tier', 'request_validation'):
            self.assertNotIn(oca, arch)
        self.assertIn('digits="[16, 1]"', arch)
        report, _carpet = self._replacement()
        report.invalidate_recordset(['approval_turn'])
        self.assertEqual(report.approval_turn,
                         'Por aprobar: coordinador de la obra · %s' % self.coordinator.name)
        without = report.line_ids.filtered(lambda l: not l.has_movement)
        self.assertTrue(all(l.has_movement for l in report.line_move_ids))
        self.assertEqual(len(report.line_move_ids) + len(without), len(report.line_ids))
        report.with_user(self.coordinator).action_toggle_lines()
        self.assertTrue(report.show_all_lines)

    def test_audit_average_cost_and_context(self):
        """Revisión del 30-nov: un producto de costo promedio no rompe el
        costo de la ubicación, y un contexto enviado por el cliente no aprueba
        el cambio de material."""
        category = self.env['product.category'].create({
            'name': 'Promedio ZZ (test)', 'property_cost_method': 'average'})
        average = self.env['product.product'].create({
            'name': 'Cemento promedio (test)', 'type': 'consu', 'is_storable': True,
            'standard_price': 22.0, 'categ_id': category.id})
        self._transfer(average, 10, datetime(2026, 11, 5))
        report, carpet = self._replacement()
        self.assertAlmostEqual(report._accrual_location_costs()[average], 22.0, places=2)
        with self.assertRaises(UserError):
            carpet.change_id.with_user(self.manager).with_context(
                construction_consumption_approving=True).action_approve()
        self.assertEqual(carpet.change_id.state, 'draft')
