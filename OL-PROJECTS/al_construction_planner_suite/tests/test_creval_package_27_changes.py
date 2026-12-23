# -*- coding: utf-8 -*-
"""Paquete 27 de CREVAL: adicionales y deductivos en la valorización (CR-207),
atención y dirección (CR-208). Obra ZZ-FMC."""
from datetime import date

from odoo import Command
from odoo.exceptions import UserError, ValidationError
from odoo.tests import Form, tagged

from .fmc_common import CUTOFF_2, FmcCommon

DAY = date(2026, 12, 28)


@tagged('post_install', '-at_install')
class TestCrevalPackage27Changes(FmcCommon):

    def _amounts(self, valuation, field='amount_confirmed'):
        return [round(sum(valuation.line_ids.filtered(
            lambda l: l.sale_line_id == self.lines[role]).mapped(field)), 2)
            for role in ('overhead', 'profit', 'discount')]

    def test_cr207_figures_of_the_document(self):
        first = self._first()
        self.assertEqual(self._amounts(first), [737.6, 645.4, -212.06])
        self.assertAlmostEqual(first.amount_confirmed, 10390.94, 2)
        self.assertAlmostEqual(first.amount_amortization, 3117.28, 2)
        self.assertAlmostEqual(first.amount_guarantee, 519.55, 2)
        change = self._change()
        self.assertAlmostEqual(change.sale_line_id.price_subtotal, 3800.0, 2)
        second = self._second(change)
        self.assertEqual(self._amounts(second), [1148.0, 1004.5, -330.05])
        self.assertAlmostEqual(second.amount_confirmed, 16172.45 + 1900.0, 2)
        self.assertAlmostEqual(second.amount_amortization, 4851.73, 2)
        self.assertAlmostEqual(second.amount_guarantee, 903.62, delta=0.011)
        self.assertEqual(self._line(second, change.sale_line_id).amount_amortization, 0.0)

    def test_cr207_progress_goes_to_its_own_line(self):
        change = self._change()
        contract_line = change.plan_line_ids.filtered('activity_id')
        self._validated(self.plan_lines['02.01.01'], 30, DAY)
        self._validated(contract_line, 3, DAY)
        valuation = self.env['construction.valuation']._create_from_progress(self.fmc, CUTOFF_2)
        self.assertAlmostEqual(self._line(valuation, self.lines['02.01.01']).pct_rule, 75.0, 2)
        self.assertAlmostEqual(self._line(valuation, change.sale_line_id).pct_rule, 50.0, 2)
        values = self.fmc._construction_physical_values(CUTOFF_2)['lines']
        self.assertAlmostEqual(values[self.lines['02.01.01']][0], 0.75)
        self.assertAlmostEqual(values[change.sale_line_id][0], 0.5)
        delivery = self.env['construction.weekly.delivery'].create({
            'project_id': self.fmc.id,
            'period_start': self.fmc._construction_period(CUTOFF_2)[0]})
        delivery._refresh_lines()
        rows = {line.sale_line_id: line.progress_end for line in delivery.line_ids}
        self.assertAlmostEqual(rows[self.lines['02.01.01']], 0.75)
        # La entrega mide lo valorizado: la puerta sin instalar aún pesa.
        self.assertAlmostEqual(rows[change.sale_line_id], 180.0 / 2360.0)
        # Replanificar conserva el cambio de cada línea.
        wizard = self.env['construction.plan.replan.wizard'].create({
            'plan_id': self.fmc_plan.id, 'mode': 'all', 'reason': 'Versión 2'})
        new_plan = self.env['construction.resource.plan'].browse(
            wizard.action_create_version()['res_id'])
        self.assertEqual(new_plan.line_ids.change_id, change)
        lines = self.fmc._construction_lines_by_partida(new_plan)
        self.assertEqual(lines[change.sale_line_id].previous_line_id, change.plan_line_ids.filtered(
            lambda l: l.plan_id == self.fmc_plan))

    def test_cr207_label_when_registering(self):
        change = self._change()
        number = change._construction_short_number()
        line = change.plan_line_ids.filtered('activity_id')
        self.assertEqual(line._construction_executor_parts()['details'][0], 'Adicional %s' % number)
        self.assertIn('Adicional %s' % number, line.with_context(
            construction_progress_executor=True).display_name)
        for detail in self.plan_lines['02.01.01']._construction_executor_parts()['details']:
            self.assertNotIn('Adicional', detail)

    def _deductive(self, qty=-20, price=50.0):
        return self._change(kind='deductive', reason='Se quitan tabiques', line_ids=[
            Command.create({
                'task_id': self.tasks['01.01.01'].id, 'resource_type': 'contract',
                'activity_id': self.point.id, 'product_uom_id': self.uoms['m2'].id, 'qty': qty,
                'price_unit': 30000.0 / 505, 'price_rule': 'new_price',
                'sale_price_unit': price})])

    def test_cr207_deductive_follows_its_partida(self):
        self._validated(self.plan_lines['01.01.01'], 40, DAY)
        change = self._deductive()
        self.assertAlmostEqual(change.sale_line_id.price_subtotal, -1000.0, 2)
        valuation = self.env['construction.valuation']._create_from_progress(self.fmc, CUTOFF_2)
        partida = self._line(valuation, self.lines['01.01.01'])
        line = self._line(valuation, change.sale_line_id)
        self.assertAlmostEqual(partida.pct_rule, 50.0, 2)
        self.assertAlmostEqual(line.pct_rule, 50.0, 2)
        self.assertAlmostEqual(line.amount_confirmed, -500.0, 2)
        self.assertEqual(line.amount_amortization, 0.0)
        line.write({'pct_manual': 40.0, 'manual_reason': 'Acta'})
        self.assertAlmostEqual(line.amount_confirmed, -400.0, 2)
        with self.assertRaises(ValidationError):
            line.write({'amount_confirmed': -1200.0})
        delivery = self.env['construction.weekly.delivery'].create({
            'project_id': self.fmc.id,
            'period_start': self.fmc._construction_period(CUTOFF_2)[0]})
        delivery._refresh_lines()
        rows = {row.sale_line_id: row for row in delivery.line_ids}
        self.assertAlmostEqual(rows[change.sale_line_id].progress_end, 0.5)
        self.assertEqual(rows[change.sale_line_id].cost_amount, 0.0)
        # Con entregas, el deductivo tampoco queda en cero.
        self.fmc.construction_valuation_basis = 'delivery'
        delivery.with_user(self.manager).action_confirm()
        values = {v['sale_line_id']: v for v in self.env[
            'construction.valuation']._get_line_values(self.fmc, delivery, delivery.period_end)}
        self.assertAlmostEqual(values[change.sale_line_id.id]['amount_confirmed'], -500.0, 2)

    def test_cr207_footer_closes_with_the_contract(self):
        change = self._change()
        pcts = {line: 100 for line in self.fmc_order.order_line}
        pcts[change.sale_line_id] = 50
        for role in ('overhead', 'profit', 'discount'):
            pcts.pop(self.lines[role])
        for scope in ('order', 'section'):
            self.fmc.construction_proportional_scope = scope
            valuation = self._valued(CUTOFF_2, pcts)
            self.assertEqual(self._amounts(valuation), [3368.0, 2947.0, -968.3], scope)
            valuation.sudo().unlink()

    def test_cr207_inside_the_partidas(self):
        change = self._change()
        for role in ('overhead', 'profit', 'discount'):
            self.lines[role].construction_invoice_presentation = 'inside'
        self._first()
        second = self._second(change)
        self._confirm_fmc(second)
        self.fmc_contract.sudo().collection_days = 60
        wizard = self.env['construction.valuation.invoice.wizard'].with_user(self.finance).browse(
            second.with_user(self.finance).action_open_invoice_preview()['res_id'])
        self.assertFalse(wizard.missing)
        wizard.action_create()
        line = second.invoice_id.invoice_line_ids.filtered(
            lambda l: change.sale_line_id in l.sale_line_ids)
        self.assertAlmostEqual(line.price_subtotal, 1900.0, 2)
        self.assertAlmostEqual(second.invoice_id.amount_untaxed, second.amount_confirmed, 2)

    def test_cr207_only_the_change_in_the_period(self):
        for role in ('overhead', 'profit', 'discount'):
            self.lines[role].construction_invoice_presentation = 'inside'
        change = self._change()
        valuation = self._valued(CUTOFF_2, {change.sale_line_id: 50})
        self._confirm_fmc(valuation)
        self.fmc_contract.sudo().collection_days = 60
        valuation.with_user(self.finance).action_create_invoice()
        self.assertAlmostEqual(valuation.invoice_id.amount_untaxed, 1900.0, 2)

    def test_cr207_negative_total_does_not_bill(self):
        change = self._deductive()
        valuation = self._valued(CUTOFF_2, {change.sale_line_id: 40})
        self._confirm_fmc(valuation)
        with self.assertRaisesRegex(UserError, 'negativo'):
            valuation.with_user(self.finance).action_create_invoice()
        self.assertFalse(valuation.invoice_id)

    def test_cr207_confirmed_amounts_do_not_move(self):
        first = self._first()
        amounts = (first.amount_amortization, first.amount_guarantee, first.amount_to_collect)
        self.fmc_contract.sudo().write({'advance_pct': 5.0, 'guarantee_pct': 10.0})
        self.fmc.sudo().construction_advance_pct = 5.0
        self.env.flush_all()
        self.env.invalidate_all()
        self.assertEqual((first.amount_amortization, first.amount_guarantee,
                          first.amount_to_collect), amounts)

    def test_cr207_locked_sale_warns(self):
        self.fmc_order.action_lock()
        change = self._change()
        self.assertFalse(change.sale_line_id)
        valuation = self._valued(CUTOFF_2, {self.lines['01.01.01']: 10})
        html = valuation.with_user(self.projects_user).client_warning_html
        self.assertIn('%s</a> está aprobado y no tiene línea en la venta %s' % (
            change.name, self.fmc_order.name), html)
        self.assertIn('/odoo/construction.change.order/%s' % change.id, html)

    def test_cr207_change_in_the_currency_of_the_sale(self):
        usd = self.env.ref('base.USD')
        if self.company.currency_id == usd:
            usd = self.env.ref('base.EUR')
        usd.active = True
        self.env['res.currency.rate'].create({
            'currency_id': usd.id, 'company_id': self.company.id, 'name': date(2026, 12, 19),
            'inverse_company_rate': 4.0})
        order = self.env['sale.order'].create({
            'partner_id': self.customer.id, 'order_line': [Command.create({
                'product_id': self.partida_product.id, 'product_uom_qty': 1,
                'price_unit': 5000.0})]})
        order.currency_id = usd
        order.action_confirm()
        self.project.construction_sale_order_id = order
        change = self.env['construction.change.order'].create({
            'project_id': self.project.id, 'kind': 'additional', 'reason': 'En dólares',
            'date': date(2026, 12, 20), 'line_ids': [Command.create({
                'task_id': self.space.id, 'resource_type': 'material',
                'product_id': self.material.id, 'qty': 1, 'price_unit': 1500.0,
                'price_rule': 'new_price', 'sale_price_unit': 1000.0})]})
        self.assertEqual(change.sale_currency_id, usd)
        self.assertEqual(change.amount_cost, 1500.0)
        self.assertAlmostEqual(change.amount_margin, 1000.0 * 4.0 - 1500.0, 2)
        change.with_user(self.manager).action_approve()
        self.assertEqual(change.sale_line_id.currency_id, usd)
        self.assertAlmostEqual(change.sale_line_id.price_subtotal, 1000.0, 2)

    # CR-208 -------------------------------------------------------------
    def test_cr208_attention(self):
        contract = self.fmc_contract
        self.assertEqual(contract.attention_partner_id, self.contact)
        other = self.env['res.partner'].create({'name': 'Otro cliente', 'is_company': True})
        stranger = self.env['res.partner'].create({'name': 'Ajeno', 'parent_id': other.id})
        with self.assertRaises(ValidationError):
            contract.attention_partner_id = stranger
        view = self.env['construction.contract'].get_view(view_type='form')['arch']
        self.assertIn('name="attention_partner_id"', view)
        with Form(contract) as form:
            form.attention_partner_id = self.env['res.partner']
        self.assertFalse(contract.attention_partner_id)

    def test_cr208_site_address(self):
        user = self.projects_user
        expected = 'Av. Ejemplo 123, piso 17, San Isidro'
        self.assertEqual(self.fmc.with_user(user)._construction_site_address(), expected)
        self.fmc_order.partner_shipping_id = self.contact
        self.fmc.partner_id = self.env['res.partner'].create({
            'name': 'ZZ Contacto de obra', 'street': 'Jr. Central 456', 'city': 'Lima'})
        self.assertEqual(self.fmc.with_user(user)._construction_site_address(),
                         'Jr. Central 456, Lima')
        site = self.env['project.project'].create({'name': 'Sin venta', 'partner_id': False})
        self.assertEqual(site._construction_site_address(), '')
