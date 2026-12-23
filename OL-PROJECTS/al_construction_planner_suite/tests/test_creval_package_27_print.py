# -*- coding: utf-8 -*-
"""Paquete 27 de CREVAL, CR-204: el impreso de la valorización que recibe el
cliente no lleva costos ni notas internas, y sus porcentajes son los del
importe cerrado. Datos ficticios."""
import re
from datetime import date

from odoo.tests import tagged

from .test_income import PRICE, IncomeCommon

REPORT = 'al_construction_planner_sale.report_construction_valuation'
INTERNAL = ('Planificado', 'Porcentajes manuales', '(manual)', 'la regla proponía',
            'Entregado', 'Confirmado', 'Por valorizar', 'NETO A COBRAR')


@tagged('post_install', '-at_install')
class TestCrevalPackage27Print(IncomeCommon):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        if not cls.partida.tax_ids:
            cls.partida.tax_ids = cls.env['account.tax'].create({
                'name': 'IGV 18% (test 27)', 'amount': 18.0, 'amount_type': 'percent',
                'type_tax_use': 'sale', 'company_id': cls.company.id})

    def _valuation_30(self):
        """Valorización con el avance de la obra y un 30 % acordado a mano."""
        self._confirm(self._execute_until_week())
        valuation = self._prepare_valuation(date(2026, 11, 4))
        self.user_reason = 'Acuerdo interno con el cliente'
        valuation.line_ids.with_user(self.projects_user).write({
            'pct_manual': 30.0, 'manual_reason': self.user_reason})
        return valuation

    def _html(self, valuation):
        html = self.env['ir.actions.report'].with_user(self.projects_user)._render_qweb_html(
            REPORT, valuation.ids)[0].decode()
        return re.sub(r'\s+', ' ', html.replace('\xa0', ' '))

    def _check_client_document(self, html, valuation):
        for text in INTERNAL + (self.user_reason, self.projects_user.name):
            self.assertNotIn(text, html)
        for row in valuation._construction_stage_progress():
            if row['planned']:
                self.assertNotIn('{:,.2f}'.format(row['planned']), html)

    def test_cr204_no_costs_nor_internal_notes(self):
        valuation = self._valuation_30()
        self.assertFalse(self.projects_user.has_group('base.group_system'))
        rows = valuation._construction_stage_progress()
        self.assertTrue(any(row['planned'] for row in rows))
        html = self._html(valuation)
        self._check_client_document(html, valuation)
        self.assertIn(rows[0]['label'], html)
        self.assertIn('Neto sin IGV', html)
        self.assertIn('Entregas', html)

    def test_cr204_percentages_of_the_printed_amount(self):
        valuation = self._valuation_30()
        line = valuation.line_ids
        self.assertAlmostEqual(line.amount_confirmed, round(PRICE * 0.3, 2), 2)
        self.assertNotAlmostEqual(line.pct_rule, 30.0, 1)
        html = self._html(valuation)
        self.assertEqual(html.count('30.00 %'), 2, 'periodo y acumulado')
        self.assertIn('{:,.2f}'.format(line.amount_confirmed), html)
        self.assertNotIn('%.2f %%' % line.pct_rule, html)

    def test_cr204_sent_pdf_uses_the_same_document(self):
        """Lo que se adjunta al enviar y el anexo de la factura salen del mismo
        informe que la impresión."""
        valuation = self._valuation_30()
        rendered = []
        Report = type(self.env['ir.actions.report'])

        def _render(report, report_ref, res_ids=None, data=None):
            name = report._get_report(report_ref).report_name
            rendered.append((name, list(res_ids)))
            return b'%PDF-1.4', 'pdf'
        self.patch(Report, '_render_qweb_pdf', _render)
        valuation.with_user(self.projects_user).action_send()
        self._confirm_valuation(valuation)
        valuation.with_user(self.finance).action_create_invoice()
        self.assertEqual(rendered, [(REPORT, valuation.ids)] * 2)
        self._check_client_document(self._html(valuation), valuation)
