# -*- coding: utf-8 -*-
"""Paquete 20 de CREVAL, CR-162: el plazo contractual y el calendario de la obra
en la pestaña OBRA de las dos hojas y en su envío."""
import json
from datetime import date

from odoo.tests import tagged

from ..models import budget_sheet
from .test_creval_package14_levels import LevelSheetCommon


@tagged('post_install', '-at_install')
class TestCrevalPackage20Sheet(LevelSheetCommon):

    def _obra(self, sheets, values, days_off=()):
        rows = sheets['OBRA']
        for row in rows:
            if row[0] in values:
                row[1] = values[row[0]]
        rows += [['', '']] * (20 - len(rows))
        rows += [['Otros días no laborables de la obra', ''], ['Fecha', 'Motivo']]
        rows += [list(line) for line in days_off] + [['', '']] * (30 - len(days_off))
        return sheets

    def _wizard(self, sheets):
        self.order.with_user(self.budgeter).action_construction_open_budget_sheet()
        document = self._document('sale')
        result = document.with_user(self.budgeter).action_construction_send_to_planner(
            sheets, 'budget')
        return document, self.env['construction.budget.book.wizard'].browse(result['res_id'])

    def test_obra_rows_and_formulas(self):
        self.order.write({'construction_contract_days': 35, 'construction_work_week': 'mon_fri',
                          'construction_day_off_ids': [(0, 0, {
                              'date': '2026-07-21', 'reason': 'Aniversario'})]})
        self.order.with_user(self.budgeter).action_construction_open_budget_sheet()
        sheets = {sheet['name']: sheet for sheet in json.loads(
            self._document('sale').spreadsheet_data)['sheets']}
        cells = sheets['OBRA']['cells']
        self.assertEqual([cells['A%s' % row] for row in range(16, 20)], [
            'Plazo contractual (días calendario)', 'Fin contractual',
            'Días laborables de la obra', 'Feriados'])
        self.assertEqual((cells['B16'], cells['B17'], cells['B18']),
                         ('35', '=IF(OR(B14="",B16=""),"",B14+B16-1)', 'Lunes a viernes'))
        self.assertEqual((cells['A21'], cells['A23'], cells['B23']),
                         ('Otros días no laborables de la obra', '2026-07-21', 'Aniversario'))
        rules = {rule['ranges'][0]: rule['criterion']['values']
                 for rule in sheets['OBRA']['dataValidationRules']}
        self.assertEqual(rules['B18'], ['Lunes a viernes', 'Lunes a sábado', 'Lunes a domingo'])
        self.assertEqual(rules['B19'], ['No se trabaja', 'Se trabaja'])
        # Criterio 7: LISTAS lee OBRA con fórmulas.
        lists = sheets['LISTAS']['cells']
        text = [str(cell) for cell in lists.values()]
        self.assertTrue(any('OBRA!$B$18="Lunes a sábado","0000001"' in cell for cell in text))
        self.assertEqual(sum('OBRA!$A$' in cell for cell in text), 30)
        self.assertIn(budget_sheet.HOLIDAY_HEADER, text)

    def test_send_keeps_the_calendar(self):
        sheets = self._obra(self._level_sheets(), {
            'Inicio de la obra': '2026-07-13', 'Fin de la obra': '2026-08-20',
            'Plazo contractual (días calendario)': 35,
            'Días laborables de la obra': 'Lunes a viernes', 'Feriados': 'No se trabaja',
        }, [('2026-07-21', 'Aniversario')])
        document, wizard = self._wizard(sheets)
        self.assertTrue(wizard.can_send, wizard.preview_html)
        # Criterio 3: avisa y deja enviar.
        self.assertIn('Fin de la obra posterior al fin contractual en 4 días calendario',
                      '%s %s' % (wizard.warnings_html, wizard.preview_html))
        self.assertIn('Días laborables de la obra: (el de la compañía) → Lunes a viernes',
                      wizard.preview_html)
        wizard.accept_warnings = True
        wizard.action_import()
        order = self.order
        self.assertEqual((order.construction_contract_days, order.construction_work_week,
                          order.construction_holiday_mode), (35, 'mon_fri', 'off'))
        self.assertEqual(order._construction_days_off(), {date(2026, 7, 21): 'Aniversario'})
        result = document.with_user(self.budgeter).action_construction_validate(sheets)
        self.assertEqual(result['errors'], 0)
        self.assertTrue(any('fin contractual en 4 días' in row[3] for row in result['rows']))

    def test_old_sheet_does_not_erase(self):
        """Criterio 8: una hoja sin las filas no toca lo que ya había."""
        self.order.write({'construction_contract_days': 40, 'construction_work_week': 'mon_sat',
                          'construction_day_off_ids': [(0, 0, {'date': '2026-07-21'})]})
        sheets = self._level_sheets()
        sheets['OBRA'] = sheets['OBRA'][:15]
        _document, wizard = self._wizard(sheets)
        wizard.accept_warnings = True
        wizard.action_import()
        self.assertEqual((self.order.construction_contract_days,
                          self.order.construction_work_week), (40, 'mon_sat'))
        self.assertTrue(self.order.construction_day_off_ids)
        # Con las filas vacías sí se borra.
        _document, wizard = self._wizard(self._obra(self._level_sheets(), {}))
        wizard.accept_warnings = True
        wizard.action_import()
        self.assertFalse(self.order.construction_contract_days)
        self.assertFalse(self.order.construction_work_week)
        self.assertFalse(self.order.construction_day_off_ids)

    def test_plan_sheet_sends_to_the_site(self):
        self._pass_budget()
        self.order.action_confirm()
        self.project.with_user(self.planner).action_construction_open_plan_sheet()
        document = self._document('plan')
        document.construction_plan_setup = False
        sheets = self._obra(self._level_sheets(schedule={}), {
            'Plazo contractual (días calendario)': 35, 'Feriados': 'Se trabaja'},
            [('2026-07-21', 'Aniversario')])
        result = document.with_user(self.planner).action_construction_send_to_planner(
            sheets, 'plan')
        wizard = self.env['construction.budget.book.wizard'].browse(result['res_id'])
        self.assertTrue(wizard.can_send, wizard.preview_html)
        wizard.write({'accept_warnings': True, 'replan_reason': 'Calendario de la obra'})
        wizard.action_import()
        self.assertEqual((self.project.construction_contract_days,
                          self.project.construction_holiday_mode), (35, 'work'))
        self.assertEqual(self.project._construction_days_off(),
                         {date(2026, 7, 21): 'Aniversario'})
        # «Traer la venta» no toma las fechas del bloque como etiquetas.
        labels = self.env['project.project']._construction_sheet_read(sheets, 6)['OBRA']
        self.assertNotIn('2026-07-21', [row[0] for row in labels])
