# -*- coding: utf-8 -*-
"""Paquete 13 de CREVAL: pie del presupuesto en la cotización y su impresión
(CR-104), el pie fuera de la asignación de la venta (CR-105), «Confirmar
valorización» desde la pantalla (CR-107) y las líneas de la valorización por
su ítem y nombre (CR-109). Datos con la forma de la cotización de prueba del
requerimiento: tres partidas sin APU de 198.59, 213.76 y 10 × 90.04, margen 0,
gastos generales 6 % y utilidad 6 %. Datos ficticios."""
import base64
from datetime import date

from odoo import Command
from odoo.tests import Form, TransactionCase, new_test_user, tagged

PDF = base64.b64encode(b'%PDF-1.4 conformidad')


@tagged('post_install', '-at_install')
class TestPackage13Footer(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        env = cls.env
        cls.company = env.company
        # Como en la base del cliente: el IGV se redondea sobre el total.
        cls.company.tax_calculation_rounding_method = 'round_globally'
        group = env['account.tax.group'].create({'name': 'IGV', 'company_id': cls.company.id})
        cls.igv = env['account.tax'].create({
            'name': 'IGV 18% venta P13 (test)', 'amount': 18.0, 'amount_type': 'percent',
            'type_tax_use': 'sale', 'tax_group_id': group.id, 'company_id': cls.company.id})
        # El pie usa el producto «PARTIDA-PPTO»: el de la prueba, con su IGV.
        env['product.product'].search([('default_code', '=', 'PARTIDA-PPTO')]).write(
            {'default_code': 'PARTIDA-PPTO-ANTES'})
        cls.product = env['product.product'].create({
            'name': 'Partida de presupuesto P13 (test)', 'type': 'service',
            'default_code': 'PARTIDA-PPTO', 'taxes_id': [Command.set(cls.igv.ids)]})
        cls.partner = env['res.partner'].create({'name': 'Cliente P13 (test)',
                                                 'is_company': True})
        grp = 'al_construction_planner.group_planner_'
        # Ventas y Planificación, sin derechos de administrador.
        cls.user = new_test_user(
            env, 'p13_ventas_planificacion', name='Ventas y planificación P13 (test)',
            groups='base.group_user,sales_team.group_sale_salesman_all_leads,'
                   f'{grp}user,{grp}planner,{grp}plan_planner,{grp}amounts,{grp}project_head')
        cls.glb = env.ref('uom.product_uom_unit')

    # Utilidades ---------------------------------------------------------
    def _order(self, footer=True, code='P13-02-26'):
        title = {'product_id': False, 'product_uom_qty': 0, 'price_unit': 0}
        lines = [
            dict(title, display_type='line_section', name='Obras provisionales y preliminares'),
            dict(title, display_type='line_subsection', name='Obras provisionales'),
            {'name': '01.01.01 Movilización y desmovilización de equipos',
             'construction_budget_item': '01.01.01', 'price_unit': 198.59},
            {'name': '01.01.02 Limpieza permanente de obra',
             'construction_budget_item': '01.01.02', 'price_unit': 213.76},
            dict(title, display_type='line_subsection', name='Trabajos preliminares'),
            {'name': '01.02.01 Reubicación de luminarias existentes',
             'construction_budget_item': '01.02.01', 'price_unit': 90.04,
             'product_uom_qty': 10.0},
        ]
        order = self.env['sale.order'].create({
            'partner_id': self.partner.id, 'client_order_ref': code,
            'note': 'Plazo de ejecución: 30 días.',
            'order_line': [Command.create(dict({'product_id': self.product.id,
                                                'product_uom_qty': 1.0}, **line))
                           for line in lines]})
        if footer:
            self._apply_footer(order, overhead=6.0, profit=6.0)
        return order

    def _apply_footer(self, order, overhead=0.0, contingency=0.0, profit=0.0, discount=0.0):
        wizard = self.env['construction.budget.book.wizard'].new({'sale_order_id': order.id})
        wizard._apply_footer({'obra': {'overhead_pct': overhead, 'contingency_pct': contingency,
                                       'profit_pct': profit, 'discount_pct': discount}},
                             max(order.order_line.mapped('sequence')))

    @staticmethod
    def _footer_lines(order):
        return order.order_line.filtered(lambda l: l._construction_is_footer())

    def _html(self, order):
        html, _kind = self.env['ir.actions.report']._render_qweb_html(
            'sale.action_report_saleorder', order.ids)
        return html.decode()

    # CR-104 -------------------------------------------------------------
    def test_footer_block(self):
        """Criterio 1: costo directo, gastos generales y utilidad al 6 %,
        subtotal, IGV y total; el pie al final y fuera de las partidas."""
        order = self._order()
        footer = self._footer_lines(order)
        self.assertEqual(sorted(footer.mapped('construction_line_role')), ['overhead', 'profit'])
        self.assertEqual(set(footer.mapped('construction_footer_pct')), {6.0})
        partidas = order.order_line - footer
        self.assertGreater(min(footer.mapped('sequence')), max(partidas.mapped('sequence')))
        data = order._construction_footer_data()
        self.assertAlmostEqual(data['direct'], 1312.75, places=2)
        self.assertEqual([(r['label'], r['pct'], round(r['amount'], 2)) for r in data['rows']],
                         [('Gastos generales', 6.0, 78.77), ('Utilidad', 6.0, 78.77)])
        self.assertAlmostEqual(data['untaxed'], 1470.29, places=2)
        self.assertEqual([(t['label'], t['pct'], round(t['amount'], 2)) for t in data['taxes']],
                         [('IGV', 18.0, 264.65)])
        self.assertAlmostEqual(data['total'], 1734.94, places=2)
        self.assertTrue(order.construction_has_footer)
        self.assertIn('Pie del presupuesto', order.construction_footer_html)
        self.assertIn('(6.00 %)', order.construction_footer_html)
        self.assertNotIn('Imprevistos', order.construction_footer_html)

    def test_reapply_updates_without_duplicates(self):
        """Criterio 7: con utilidad 8 % la línea pasa a 105.02 sin crear otra."""
        order = self._order()
        self._apply_footer(order, overhead=6.0, profit=8.0)
        footer = self._footer_lines(order)
        self.assertEqual(len(footer), 2)
        profit = footer.filtered(lambda l: l.construction_line_role == 'profit')
        self.assertAlmostEqual(profit.price_subtotal, 105.02, places=2)
        self.assertEqual(profit.construction_footer_pct, 8.0)

    def test_full_footer(self):
        """Pie completo: gastos generales, imprevistos, utilidad y descuento."""
        order = self._order()
        self._apply_footer(order, overhead=6.0, contingency=2.0, profit=6.0, discount=1.0)
        rows = order._construction_footer_data()['rows']
        self.assertEqual([r['label'] for r in rows],
                         ['Gastos generales', 'Imprevistos', 'Utilidad', 'Descuento'])
        self.assertEqual([r['pct'] for r in rows], [6.0, 2.0, 6.0, 1.0])
        self.assertLess(rows[-1]['amount'], 0)

    def test_print_prices(self):
        """Criterios 3, 4 y 6: detalle con ítem y descripción, cantidad y
        precio con 2 decimales, el pie y sin Imprevistos ni Descuento."""
        order = self._order()
        order.construction_print_format = 'prices'
        html = self._html(order)
        for text in ('Costo directo', 'Gastos generales', '(6.00 %)', 'Total (sin IGV)',
                     '(18.00 %)', 'Total (con IGV)', '1,734.94', '1,470.29', '264.65',
                     '01.02.01', 'Reubicación de luminarias existentes', '10.00', '90.04',
                     'Consideraciones', 'Plazo de ejecución'):
            self.assertIn(text, html)
        self.assertNotIn('Imprevistos', html)
        self.assertNotIn('Descuento', html)
        self.assertNotIn('Especialidad', html)
        self.assertNotIn('10.0000', html)

    def test_print_breakdown(self):
        """Criterio 5: resumen por especialidad con el mismo pie."""
        order = self._order()
        order.construction_print_format = 'breakdown'
        html = self._html(order)
        self.assertIn('Especialidad', html)
        self.assertEqual(html.count('Total (con IGV)'), 2)
        summary = order._construction_specialty_summary()
        self.assertEqual([(r['item'], r['name'], round(r['total'], 2)) for r in summary],
                         [('01', 'Obras provisionales y preliminares', 1312.75)])
        rows = order._construction_budget_sections()
        subsections = [(r['item'], round(r['total'], 2)) for r in rows
                       if r['kind'] == 'subsection']
        self.assertEqual(subsections, [('01.01', 412.35), ('01.02', 900.4)])

    def test_title_item_formats(self):
        """El ítem de los títulos se lee de los dos formatos del libro."""
        order = self.env['sale.order']
        self.assertEqual(order._construction_title_item('01.02.01', 1), '01')
        self.assertEqual(order._construction_title_item('01.02.01', 2), '01.02')
        self.assertEqual(order._construction_title_item('2.0105', 1), '2')
        self.assertEqual(order._construction_title_item('2.0105', 2), '2.01')
        self.assertFalse(order._construction_title_item('2.01', 2))
        self.assertFalse(order._construction_title_item(False, 1))

    def test_plain_order_prints_as_before(self):
        """Una cotización sin partidas del libro ni pie se imprime como hoy."""
        order = self.env['sale.order'].create({
            'partner_id': self.partner.id, 'order_line': [Command.create({
                'product_id': self.product.id, 'name': 'Servicio', 'price_unit': 50.0})]})
        self.assertFalse(order._construction_is_budget_quote())
        self.assertFalse(order.construction_has_footer)
        html = self._html(order)
        self.assertNotIn('Costo directo', html)

    def test_sales_user_reads_footer(self):
        """Usuario de Ventas sin derechos de administrador."""
        order = self._order().with_user(self.user)
        self.assertTrue(order.construction_has_footer)
        self.assertIn('1,734.94', order.construction_footer_html.replace('\xa0', ' '))

    # CR-105 -------------------------------------------------------------
    def _contract(self, order):
        project = self.env['project.project'].create({
            'name': 'CLA-02-26 Obra P13 (test)', 'is_construction_site': True})
        project.construction_sale_order_id = order
        contract = self.env['construction.contract'].create({
            'name': 'Venta %s' % order.name, 'project_id': project.id,
            'partner_id': self.partner.id, 'currency_id': order.currency_id.id,
            'sale_order_id': order.id})
        contract._construction_sync_sale_prices()
        return contract

    def test_allocation_skips_footer(self):
        """Criterios 1 a 3: «Confirmar asignación» confirma sin pedir el pie;
        el pie muestra «Pie» y entra al reparto de la especialidad."""
        order = self._order()
        contract = self._contract(order)
        plan = self.env['account.analytic.plan'].create({'name': 'Especialidades P13 (test)'})
        specialty = self.env['account.analytic.account'].create({
            'name': 'Obras provisionales y preliminares', 'plan_id': plan.id,
            'construction_prefix': 'OPP'})
        Partida = self.env['construction.partida']
        footer_prices = contract.sale_price_line_ids.filtered('is_footer')
        self.assertEqual(len(footer_prices), 2)
        for price in contract.sale_price_line_ids - footer_prices:
            partida = Partida.create({'name': price.name, 'uom_id': self.glb.id,
                                      'specialty_account_id': specialty.id})
            price.allocation_ids.write({'partida_id': partida.id, 'pct': 100.0})
        allocations = contract.sale_allocation_ids.with_user(self.user)
        footer_rows = allocations.filtered(lambda a: a.price_line_id.is_footer)
        self.assertEqual(set(footer_rows.mapped('line_state')), {'footer'})
        self.assertEqual(set(footer_rows.mapped('line_state_label')), {'Pie'})
        self.env['construction.contract.sale.allocation'].with_user(self.user).with_context(
            default_contract_id=contract.id).action_confirm_allocation()
        self.assertEqual(contract.sale_allocation_state, 'confirmed')
        self.assertEqual(len(contract.sale_allocation_ids.filtered(
            lambda a: a.price_line_id.is_footer)), 2)
        direct = sum(contract.sale_allocation_ids.mapped('amount'))
        footer = sum(contract.sale_allocation_ids.mapped('footer_amount'))
        self.assertAlmostEqual(direct, 1312.75, places=2)
        self.assertAlmostEqual(direct + footer, order.amount_untaxed, places=2)
        shares = self.env['construction.contract.sale.allocation']._construction_revenue_shares(
            contract.project_id)
        self.assertEqual(shares, {specialty: 1.0})

    def test_allocation_without_footer(self):
        """Una venta sin pie se asigna como hoy."""
        order = self._order(footer=False)
        contract = self._contract(order)
        self.assertFalse(contract.sale_price_line_ids.filtered('is_footer'))
        self.assertEqual(set(contract.sale_allocation_ids.mapped('line_state')), {'partial'})

    # CR-107 y CR-109 ----------------------------------------------------
    def _valuation(self, order, lines):
        project = self.env['project.project'].create({
            'name': 'CLA-01-26 Obra P13 (test)', 'is_construction_site': True})
        project.construction_sale_order_id = order
        valuation = self.env['construction.valuation'].create({
            'project_id': project.id, 'sale_order_id': order.id,
            'cutoff_date': date(2026, 12, 10),
            'line_ids': [Command.create({'sale_line_id': line.id, 'price': line.price_subtotal,
                                         'amount_delivered': amount,
                                         'amount_confirmed': amount})
                         for line, amount in lines]})
        valuation.sudo().state = 'sent'
        return valuation

    def test_confirm_wizard_from_screen(self):
        """CR-107, criterios 1 y 2: el asistente se llena en pantalla y
        confirma; con 600.00 quedan 75.26 por valorizar."""
        order = self._order(footer=False)
        line = order.order_line.filtered(lambda l: l.construction_budget_item == '01.02.01')
        valuation = self._valuation(order, [(line, 675.26)])
        attachment = self.env['ir.attachment'].with_user(self.user).create({
            'name': 'conformidad.pdf', 'raw': PDF.decode()})
        Wizard = self.env['construction.valuation.confirm.wizard'].with_user(
            self.user).with_context(default_valuation_id=valuation.id)
        form = Form(Wizard)
        form.confirm_date = date(2026, 12, 10)
        form.confirm_name = 'Ing. Residente (test)'
        form.confirm_role = 'Residente de obra'
        form.attachment_ids.add(attachment)
        with form.line_ids.edit(0) as row:
            # CR-109: la partida por su ítem y su descripción.
            self.assertEqual(row.sale_line_id.with_context(
                construction_line_label=True).display_name,
                '01.02.01 Reubicación de luminarias existentes')
            row.amount_confirmed = 600.0
        wizard = form.save()
        self.assertEqual(wizard.line_ids.valuation_line_id, valuation.line_ids)
        wizard.action_confirm()
        self.assertEqual(valuation.state, 'confirmed')
        self.assertAlmostEqual(valuation.amount_confirmed, 600.0, places=2)
        self.assertAlmostEqual(valuation.amount_pending, 75.26, places=2)

    def test_valuation_line_labels(self):
        """CR-109: partidas por ítem y nombre, el pie por concepto y
        porcentaje y al final."""
        order = self._order()
        footer = self._footer_lines(order)
        partida = order.order_line.filtered(lambda l: l.construction_budget_item == '01.01.01')
        valuation = self._valuation(order, [(footer[0], 10.0), (partida, 100.0)])
        valuation.invalidate_recordset(['line_ids'])
        lines = valuation.line_ids
        self.assertEqual(lines[0].sale_line_id, partida)
        self.assertTrue(lines[-1].is_footer)
        labels = [line.sale_line_id._construction_line_label() for line in lines]
        self.assertEqual(labels[0], '01.01.01 Movilización y desmovilización de equipos')
        self.assertEqual(labels[1], 'Gastos generales 6.0 %')
        named = lines.sale_line_id.with_context(construction_line_label=True)
        self.assertIn('Gastos generales 6.0 %', named.mapped('display_name'))
        html, _kind = self.env['ir.actions.report']._render_qweb_html(
            'al_construction_planner_sale.action_report_construction_valuation', valuation.ids)
        self.assertIn('01.01.01 Movilización y desmovilización de equipos', html.decode())
