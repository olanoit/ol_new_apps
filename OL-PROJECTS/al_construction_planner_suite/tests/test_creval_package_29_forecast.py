# -*- coding: utf-8 -*-
"""Paquete 29 de CREVAL, entrega 3: la previsión de valorización, facturación
y cobranza cierra en la venta sin IGV (CR-212)."""
import base64
import io
from datetime import date

from freezegun import freeze_time
from openpyxl import load_workbook

from odoo import Command
from odoo.tests import tagged

from .cvs_common import CvsCommon


def rounded(values):
    return [round(value, 2) for value in values]


@tagged('post_install', '-at_install')
class TestCrevalPackage29Forecast(CvsCommon):

    def _column(self, key):
        return rounded(r[key] for r in self.site._construction_get_valuation_forecast()['rows'])

    def _schedule(self, user=None):
        Report = self.env['construction.schedule.report']
        return (Report.with_user(user) if user else Report).get_schedule(self.site.id)

    def test_cr212_table(self):
        """Criterio 1 y criterio 2 de CR-211."""
        contract = self._contract()
        self.assertEqual(self._column('amount'), [23000.0, 34500.0, 34500.0])
        self.assertEqual(self._column('amortization'), [2300.0, 3450.0, 3450.0])
        self.assertEqual(self._column('guarantee'), [1150.0, 1725.0, 1725.0])
        self.assertEqual(self._column('net'), [19550.0, 29325.0, 29325.0])
        html = self.site.construction_valuation_forecast_html
        for text in ('78,200.00', '1 partida sin fechas en el plan',
                     'Adelanto + neto + fondo'):
            self.assertIn(text, html)
        contract.valuation_frequency = 'biweekly'
        self.assertEqual(self._column('amount'), [10541.67, 12458.33, 18687.5, 15812.5, 14950.0,
                                                  19550.0])
        self.assertAlmostEqual(sum(self._column('amortization')), 9200.0)

    def test_cr212_schedule(self):
        """Criterios 2, 3, 4 y 8, con un usuario sin permisos de
        administrador."""
        self._contract()
        user = self._user('p29_gerencia', ['group_planner_operations_manager',
                                           'group_planner_revenue'])
        data = self._schedule(user)
        totals = data['totals']['plan']
        self.assertEqual(rounded((totals['cost'], totals['revenue'], totals['margin'],
                                  totals['collection_total'], totals['max_gap'])),
                         [58000.0, 92000.0, 34000.0, 92000.0, 24800.0])
        self.assertEqual(totals['max_gap_week'], '2027-02-15')
        self.assertFalse(totals['guarantee'])
        rows = data['rows']
        self.assertEqual(len(rows), 19)
        self.assertEqual([r['week_start'] for r in rows[-4:]],
                         ['2027-04-19', '2027-08-09', '2027-09-06', '2027-10-04'])
        self.assertEqual([r['plan']['invoice'] for r in rows if r['plan']['invoice']],
                         [9200.0, 20700.0, 31050.0, 31050.0])
        by_week = {r['week_start']: r['plan'] for r in rows}
        self.assertEqual(by_week['2027-03-29']['revenue'], 9200.0)
        self.assertEqual(by_week['2027-09-06']['collection_cum'], 90275.0)
        undated = data['undated']
        self.assertEqual((undated['count'], undated['amount'], undated['amount_full']),
                         (1, 5000.0, 5750.0))
        self.assertIn('con gastos generales y utilidad)', undated['text'])
        self.assertEqual(len(undated['lines']), 1)
        self.assertIn('Mobiliario suelto', undated['lines'][0]['name'])

    def test_cr212_excel_and_pivot(self):
        self._contract()
        Report = self.env['construction.schedule.report']
        self._schedule()
        rows = Report.search([('project_id', '=', self.site.id), ('scenario', '=', 'plan')])
        for concept, total in (('invoice', 92000.0), ('collection', 92000.0),
                               ('valuation', 92000.0), ('revenue', 92000.0)):
            self.assertAlmostEqual(
                sum(rows.filtered(lambda r, c=concept: r.concept == c).mapped('amount')), total)
        self.assertEqual(len(rows.filtered('is_guarantee_return')), 3)
        action = Report.action_export_xlsx(self.site.id)
        attachment = self.env['ir.attachment'].browse(
            int(action['url'].split('/')[3].split('?')[0]))
        sheet = load_workbook(io.BytesIO(base64.b64decode(attachment.datas))).worksheets[0]
        values = [row for row in sheet.iter_rows(min_row=4, values_only=True) if row[0]]
        self.assertEqual(len(values), 19)
        self.assertAlmostEqual(sum(row[7] for row in values), 92000.0)
        self.assertAlmostEqual(values[-1][9], 92000.0)

    def test_cr212_at_the_end_without_return_days(self):
        """Con cobro del fondo al cierre queda la fila de siempre."""
        self._contract(guarantee_return_days=0)
        totals = self._schedule()['totals']['plan']
        self.assertAlmostEqual(totals['guarantee'], 4600.0)
        self.assertAlmostEqual(totals['collection_total'], 92000.0)

    def test_cr212_targets_and_sheet(self):
        """Criterios 5 y 6: metas y ficha no cuentan dos veces el pie."""
        self._contract()
        for month, amount in ((1, 23000.0), (2, 34500.0), (3, 34500.0)):
            self.assertAlmostEqual(
                self.site._construction_month_target_amount(date(2027, month, 1)), amount)
        with freeze_time('2027-03-01'):
            sheet = self.env['construction.project.indicators'].get_indicator_sheet(self.site.id)
        planned = sheet['charts']['progress']['planned']
        self.assertEqual(rounded(step['value'] * 92000 for step in planned),
                         [23000.0, 57500.0, 92000.0])
        self.assertAlmostEqual(sheet['budget']['sale'], 57500.0)

    def test_cr212_change(self):
        """Criterio 7: el cambio va con su precio, sin pie ni adelanto y con
        fondo."""
        contract = self._contract()
        self.company.construction_change_product_id = self.product
        self.env['construction.change.order'].create({
            'project_id': self.site.id, 'kind': 'additional', 'date': date(2027, 2, 1),
            'contract_id': contract.id, 'reason': 'Salidas de datos',
            'line_ids': [Command.create({
                'task_id': self.tasks['02.01.01'].id, 'resource_type': 'contract',
                'activity_id': self.activity.id, 'qty': 1, 'price_unit': 1000.0,
                'price_rule': 'new_price', 'sale_price_unit': 3000.0,
                'client_description': 'Salida de datos'})]}).action_approve()
        self.site.invalidate_recordset()
        self.assertAlmostEqual(self.site._construction_sale_total(date(2027, 2, 1)), 95000.0)
        self.assertAlmostEqual(sum(self._column('amount')), 95000.0)
        # Sale en la valorización de la fecha del cambio (01/02), sin pie.
        self.assertEqual(self._column('amount'), [23000.0, 37500.0, 34500.0])
        self.assertEqual(self._column('amortization'), [2300.0, 3450.0, 3450.0])
        self.assertAlmostEqual(sum(self._column('amortization')), 9200.0)
        self.assertAlmostEqual(sum(self._column('guarantee')), 4750.0)
        totals = self._schedule()['totals']['plan']
        self.assertAlmostEqual(totals['revenue'], 95000.0)
        self.assertAlmostEqual(totals['collection_total'], 95000.0)

    def test_cr212_discount_and_section(self):
        self._contract()
        self._sale_line('DESCUENTO', -2000.0, sequence=60, construction_line_role='discount')
        self.assertAlmostEqual(sum(self._column('amount')), 90000.0)
        self.assertAlmostEqual(self._column('amount')[0], 22500.0)
        self.assertIn('gastos generales, utilidad y descuento', self._schedule()['undated']['text'])
        # Por especialidad sin secciones en la venta: sobre toda la venta.
        self.site.construction_proportional_scope = 'section'
        self.assertAlmostEqual(self._column('amount')[0], 22500.0)

    def test_cr212_without_footer_nor_advance(self):
        """Sin pie, sin adelanto y con todo en el plan: las cifras de antes."""
        self.lines['overhead'].price_unit = self.lines['profit'].price_unit = 0.0
        self.lines['03.01.01'].price_unit = 0.0
        self._contract(advance_pct=0.0, guarantee_return_days=0)
        self.assertEqual(self._column('amount'), [20000.0, 30000.0, 25000.0])
        data = self._schedule()
        self.assertFalse(data['undated'])
        self.assertAlmostEqual(data['totals']['plan']['collection_total'], 75000.0)

    def test_cr212_dollars(self):
        """Venta en dólares: la previsión cierra en la venta al cambio de hoy."""
        currency = self.env['res.currency'].with_context(active_test=False).search(
            [('id', '!=', self.company.currency_id.id)], limit=1)
        currency.active = True
        self.env['res.currency.rate'].create({
            'currency_id': currency.id, 'company_id': self.company.id,
            'name': date(2026, 12, 1), 'rate': 0.25})
        self.order.write({'currency_id': currency.id}) \
            if not self.order.pricelist_id else self.order.pricelist_id.write(
                {'currency_id': currency.id})
        self.env.flush_all()
        self.env.invalidate_all()
        if self.order.currency_id != currency:
            self.cr.execute('UPDATE sale_order SET currency_id = %s WHERE id = %s',
                            (currency.id, self.order.id))
            self.env.invalidate_all()
        self._contract()
        total = self.site._construction_sale_total(date.today())
        self.assertAlmostEqual(total, 92000.0 / 0.25, places=1)
        self.assertAlmostEqual(sum(self._column('amount')), total, places=1)
        self.assertAlmostEqual(self._schedule()['totals']['plan']['revenue'], total, places=1)

    def test_cr212_viewer_without_amounts(self):
        """Quien no ve montos abre su obra sin error de permisos."""
        self._contract()
        viewer = self._user('p29_sin_montos', ['group_planner_plan_viewer'])
        self.assertFalse(viewer.has_group('al_construction_planner.group_planner_amounts'))
        self.assertTrue(self.site.with_user(viewer).construction_valuation_forecast_html)
        self.assertEqual(len(self._schedule(viewer)['rows']), 19)
