# -*- coding: utf-8 -*-
"""Paquete 27 de CREVAL: impreso por partidas, resumen (CR-205) y detalle
(CR-206). Obra ZZ-FMC."""
import logging
import time
from datetime import date

from lxml import html

from odoo import Command
from odoo.tests import tagged

from .fmc_common import CUTOFF_1, FmcCommon, PARTIDAS

_logger = logging.getLogger(__name__)
REPORT = 'al_construction_planner_sale.report_construction_valuation_partidas'


@tagged('post_install', '-at_install')
class TestCrevalPackage27Report(FmcCommon):

    def _both(self):
        first = self._first()
        change = self._change()
        return first, self._second(change), change

    def _data(self, valuation):
        return valuation.with_user(self.projects_user)._construction_client_report_data()

    def _figures(self, row):
        return [row['contracted'], *row['values'], row['done'], row['pending']]

    def _html(self, valuation, user=None):
        report = self.env['ir.actions.report'].with_user(user or self.projects_user)
        name = valuation._construction_client_report().report_name
        return html.fromstring(report._render_qweb_html(name, valuation.ids)[0])

    def _cells(self, row):
        return [' '.join(cell.text_content().split()) for cell in row.xpath('./td')]

    def test_cr205_summary_figures(self):
        _first, second, change = self._both()
        self.assertTrue(second.client_format)
        data = self._data(second)
        self.assertEqual([(r['item'], r['contracted']) for r in data['summary']],
                         [('01', 34450.0), ('02', 7650.0)])
        self.assertEqual(self._figures(data['summary'][0]),
                         [34450.0, 5780.0, 12245.0, 18025.0, 16425.0])
        self.assertEqual(self._figures(data['direct']),
                         [42100.0, 9220.0, 14350.0, 23570.0, 18530.0])
        self.assertEqual([self._figures(row) for row in data['footer']], [
            [3368.0, 737.6, 1148.0, 1885.6, 1482.4], [2947.0, 645.4, 1004.5, 1649.9, 1297.1],
            [-968.3, -212.06, -330.05, -542.11, -426.19]])
        self.assertEqual(self._figures(data['subtotal']),
                         [47446.7, 10390.94, 16172.45, 26563.39, 20883.31])
        self.assertEqual(self._figures(data['amortization']),
                         [14234.01, 3117.28, 4851.73, 7969.01, 6265.0])
        self.assertEqual(self._figures(data['total']),
                         [33212.69, 7273.66, 11320.72, 18594.38, 14618.31])
        subtotal = data['subtotal']
        self.assertEqual([*subtotal['pcts'], subtotal['done_pct'], subtotal['pending_pct']],
                         [21.9, 34.09, 55.99, 44.01])
        self.assertEqual(len(data['changes']), 1)
        self.assertEqual(self._figures(data['changes'][0]), [3800.0, 0.0, 1900.0, 1900.0, 1900.0])
        self.assertIn(change.name, data['changes'][0]['label'])
        rows = [[round(row[key], 2) for key in ('pct', 'net', 'tax', 'total', 'guarantee', 'collect')]
                for row in data['history']]
        self.assertEqual(rows, [
            [20.28, 7273.66, 1309.26, 8582.92, 519.55, 8063.37],
            [35.27, 13220.72, 2379.73, 15600.45, 903.63, 14696.82],
            [55.54, 20494.38, 3688.99, 24183.37, 1423.18, 22760.19]])
        # La ficha y el impreso dicen lo mismo.
        self.assertAlmostEqual(second.amount_invoice_total, 15600.45, 2)
        self.assertAlmostEqual(second.amount_to_collect + second.amount_detraction, 14696.82, 2)
        # Y el texto de la factura, el mismo porcentaje.
        self.company.construction_invoice_text = '{avance}|{avance_acumulado}'
        self.assertEqual(second.with_user(self.finance)._construction_template_text(),
                         '35.27 %|55.54 %')

    def test_cr205_document(self):
        _first, second, change = self._both()
        second.with_user(self.projects_user).action_send()
        tree = self._html(second)
        text = ' '.join(tree.text_content().split())
        for value in ('Valorización de obra 02', 'Estado: Enviada', 'Atención',
                      'ZZ Jefa de Proyectos del cliente',
                      'Av. Ejemplo 123, piso 17, San Isidro', '30.00 %', 'O.S. 4500012345',
                      'Descuento comercial', 'Valorización 2 · actual', 'Neto a cobrar',
                      'El % de avance de esta tabla es la valorización cerrada antes'):
            self.assertIn(value, text)
        for value in ('Acta con el cliente', '2,000.00', 'Contrata', 'Costo del plan'):
            self.assertNotIn(value, text)
        summary = tree.xpath("//table[@name='summary']/tbody/tr")
        rows = [self._cells(row) for row in summary]
        self.assertIn(['2.01', change.sale_line_id.name.replace('\n', ' '), '', '3,800.00', '—',
                       '1,900.00', '1,900.00', '1,900.00'], rows)
        self.assertIn(['% de avance', '100.00 %', '21.90 %', '34.09 %', '55.99 %', '44.01 %'], rows)
        # Sin contacto, la fila no sale.
        self.fmc_contract.attention_partner_id = False
        self.assertNotIn('Atención', self._html(second).text_content())

    def test_cr205_first_valuation_printed_again(self):
        first, _second, _change = self._both()
        data = self._data(first)
        self.assertFalse(data['changes'])
        self.assertEqual(data['history'][0]['pct'], 21.9)
        self.assertEqual(len(data['columns']), 1)
        self.assertNotIn('Adicionales y deductivos'.upper(), self._html(first).text_content())

    def test_cr205_older_column(self):
        first = self._first()
        last = first
        for number, cutoff in enumerate((date(2026, 12, 31), date(2027, 1, 15), date(2027, 1, 31),
                                         date(2027, 2, 15)), 2):
            pct = 30 + number * 10
            last = self._valued(cutoff, {self.lines[r[0]]: max(pct, r[5])
                                         for r in PARTIDAS if len(r) > 2})
            if number < 5:
                self._confirm_fmc(last)
        data = self._data(last)
        self.assertEqual([c['title'] for c in data['columns']],
                         ['Anteriores', 'Val. 3', 'Val. 4', 'Val. 5 · actual'])
        self.assertEqual(data['columns'][0]['subtitle'], 'Val. 1 y 2')
        self.assertAlmostEqual(data['direct']['done'], 42100.0 * 0.8, 2)
        self.assertAlmostEqual(sum(data['subtotal']['values']), data['subtotal']['done'], 2)
        self.assertEqual(len(data['history']), 6)
        started = time.time()
        pdf = self.env['ir.actions.report']._render_qweb_pdf(
            last._construction_client_report(), last.ids)[0]
        _logger.info('CR-206: PDF de cinco valorizaciones en %.1f s', time.time() - started)
        self.assertTrue(pdf)

    def test_cr205_warnings(self):
        first = self._first(confirm=False)
        first.with_user(self.projects_user).action_send()
        second = self._second()
        html_text = second.with_user(self.projects_user).client_warning_html
        self.assertIn('La valorización %s no está confirmada' % first.name, html_text)
        self.assertIn('la venta no tiene un anticipo facturado', html_text)
        self.assertNotIn('no está confirmada', first.client_warning_html)

    def test_cr205_invoiced_outside(self):
        """Lo facturado sin valorización va en «Anteriores»."""
        first = self._first(confirm=False)
        line = self._line(first, self.lines['01.01.01'])
        line.confirmed_before = 1100.0
        data = self._data(first)
        self.assertEqual([c['subtitle'] for c in data['columns']][0], 'Facturado sin valorización')
        self.assertEqual(self._figures(data['direct']),
                         [42100.0, 1100.0, 9220.0, 10320.0, 31780.0])

    def test_cr205_one_report_for_each_valuation(self):
        first = self._first()
        reports = self.env.ref(
            'al_construction_planner_sale.action_report_construction_valuation_partidas') \
            | self.env.ref('al_construction_planner_sale.action_report_construction_valuation')
        self.assertEqual(reports.get_valid_action_reports(first._name, first.ids), reports[0].ids)
        action = first.with_user(self.projects_user).action_print_client_report()
        self.assertEqual(action['report_name'], REPORT)
        other = self.env['construction.valuation'].create({
            'project_id': self.project.id, 'sale_order_id': self.order.id,
            'cutoff_date': CUTOFF_1})
        self.assertEqual(reports.get_valid_action_reports(other._name, other.ids), reports[1].ids)

    def test_cr205_no_titles_no_advance_no_fund(self):
        self.fmc_contract.sudo().write({'advance_pct': 0.0, 'guarantee_pct': 0.0})
        self.fmc_order.order_line.filtered('display_type').unlink()
        data = self._data(self._first(confirm=False))
        self.assertEqual([(r['item'], r['label'], r['contracted']) for r in data['summary']],
                         [('', 'Partidas', 42100.0)])
        self.assertFalse(data['amortization'])
        self.assertFalse(data['has_guarantee'])
        self.assertFalse(data['advance_pct'])

    # CR-206 -------------------------------------------------------------
    def test_cr206_detail(self):
        _first, second, change = self._both()
        tree = self._html(second)
        rows = [self._cells(row) for row in tree.xpath("//table[@name='detail']/tbody/tr")]
        self.assertIn(['01.01.01', 'Tabique de drywall 12 cm', 'm2', '100.00', '110.00',
                       '11,000.00', '30.00', '40.00', '3,300.00', '4,400.00', '70.00', '7,700.00',
                       '3,300.00'], rows)
        self.assertIn(['01.02.02', 'Cenefa de drywall', 'm', '80.00', '35.00', '2,800.00', '0.00',
                       '0.00', '—', '—', '0.00', '—', '2,800.00'], rows)
        self.assertIn(['01.02', 'FALSO CIELO RASO'], rows)
        self.assertEqual(rows[-1], ['Subtotal sin IGV (A)', '47,446.70', '21.90', '34.09',
                                    '10,390.94', '16,172.45', '55.99', '26,563.39', '20,883.31'])
        self.assertIn(['Gastos generales 8 %', '3,368.00', '21.90', '34.09', '737.60', '1,148.00',
                       '55.99', '1,885.60', '1,482.40'], rows)
        code = change.name[change.name.find('CAM'):]
        rows = [self._cells(row) for row in tree.xpath("//table[@name='change']/tbody/tr")]
        self.assertEqual([row[0:2] + row[5:6] + row[9:10] for row in rows[1:3]], [
            ['%s.1' % code, 'Puerta de vidrio templado', '3,200.00', '1,600.00'],
            ['%s.2' % code, 'Salida de datos', '600.00', '300.00']])
        self.assertEqual(rows[3][0:2], ['Subtotal sin IGV (B)', '3,800.00'])
        self.assertNotIn('ZZ-MAMPARA', tree.text_content())

    def test_cr206_zero_lines_and_rounding(self):
        zero = self.lines['01.01.02']
        change = self._change(approve=False)
        change.line_ids = [
            Command.clear(),
            *[Command.create({
                'sequence': index, 'task_id': self.tasks['02.01.01'].id,
                'resource_type': 'contract', 'activity_id': self.point.id, 'qty': 1,
                'price_unit': 60.0, 'price_rule': 'reinstall' if index == 2 else 'new_price',
                'sale_price_unit': price, 'reinstall_amount': 50.0 if index == 2 else 0.0,
                'client_description': 'Línea %s' % index})
              for index, price in enumerate((33.33, 33.33, 33.35, 0.0), 1)]]
        change.with_user(self.manager).action_approve()
        zero.price_unit = 0.0
        valuation = self._second(change)
        data = self._data(valuation)
        self.assertNotIn('01.01.02', [row['item'] for row in data['detail']])
        table = data['change_tables'][0]
        self.assertEqual([row['label'] for row in table['rows']], [
            'Línea 1', 'Línea 2', 'Desmontaje y reinstalación · Línea 2', 'Línea 3'])
        self.assertAlmostEqual(sum(row['values'][-1] for row in table['rows']),
                               table['total']['values'][-1], 2)
        # La venta corrigió el importe: una sola fila.
        change.sale_line_id.price_unit = 200.0
        self._line(valuation, change.sale_line_id).sudo().price = 200.0
        table = self._data(valuation)['change_tables'][0]
        self.assertEqual([row['contracted'] for row in table['rows']], [200.0])

    def test_cr206_many_partidas(self):
        """400 partidas: el PDF sale completo."""
        product = self.lines['01.01.01'].product_id
        self.env['sale.order.line'].create([{
            'order_id': self.fmc_order.id, 'sequence': 65, 'product_id': product.id,
            'name': '02.01.%03d Partida de prueba %s' % (index, index),
            'construction_budget_item': '02.01.%03d' % index, 'product_uom_qty': 10,
            'price_unit': 12.5, 'tax_ids': [Command.set(self.igv.ids)]}
            for index in range(3, 397)])
        valuation = self._first(confirm=False)
        started = time.time()
        pdf = self.env['ir.actions.report']._render_qweb_pdf(
            valuation._construction_client_report(), valuation.ids)[0]
        _logger.info('CR-206: PDF de 400 partidas en %.1f s (%s bytes)',
                     time.time() - started, len(pdf))
        self.assertTrue(pdf)

    def test_cr205_send_and_annex(self):
        _first, second, _change = self._both()
        self._confirm_fmc(second)
        self.fmc_contract.sudo().collection_days = 60
        second.with_user(self.finance).action_create_invoice()
        self.assertTrue(self.env['ir.attachment'].search_count([
            ('res_model', '=', 'account.move'), ('res_id', '=', second.invoice_id.id),
            ('name', 'like', 'Anexo_%')]))
        self.assertTrue(second.message_ids.attachment_ids.filtered(
            lambda a: a.name.startswith(second.name.replace('/', '-'))))
