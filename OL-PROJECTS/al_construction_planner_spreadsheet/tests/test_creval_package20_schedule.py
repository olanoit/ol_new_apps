# -*- coding: utf-8 -*-
"""Paquete 20 de CREVAL, CR-163: el cronograma de Project en la hoja de
presupuesto."""
import json
from datetime import date, timedelta

from odoo import fields
from odoo.exceptions import AccessError, UserError
from odoo.tests import new_test_user, tagged

from odoo.addons.al_construction_planner.tests.project_file import build_file

from ..models.project_schedule_sheet import PROJECT_MARK, PROJECT_SHEET
from .test_creval_package14_levels import LevelSheetCommon


@tagged('post_install', '-at_install')
class TestCrevalPackage20Schedule(LevelSheetCommon):

    def _load(self, content=None, user=None):
        order = self.order.with_user(user or self.budgeter)
        action = order.action_construction_load_schedule()
        wizard = order.env[action['res_model']].browse(action['res_id'])
        wizard.write({'file': content or build_file(), 'filename': 'taller.xlsx'})
        return wizard

    def _open(self):
        self.order.with_user(self.budgeter).action_construction_open_budget_sheet()
        document = self._document('sale')
        return document, json.loads(document.spreadsheet_data)

    def test_wizard_from_the_quotation(self):
        """Criterios 1, 3 y 4, con un presupuestador."""
        wizard = self._load()
        self.assertTrue(wizard.can_load, wizard.report_html)
        self.assertIn('hoja de presupuesto', wizard.report_html)
        self.assertFalse(wizard.order_note)
        self.order.construction_date_end = '2026-08-20'
        wizard = self._load()
        self.assertIn('20/08/2026', wizard.order_note)
        self.assertIn('14/08/2026', wizard.order_note)
        lines = self.order.order_line.mapped('price_subtotal')
        mails = self.env['mail.mail'].search_count([])
        wizard.action_load()
        self.assertEqual((self.order.construction_date_start, self.order.construction_date_end),
                         (date(2026, 7, 13), date(2026, 8, 20)))
        self.assertIn('98 filas, 79 vínculos', self.order.construction_schedule_text)
        self.assertEqual(self.order.order_line.mapped('price_subtotal'), lines)
        self.assertEqual(self.env['mail.mail'].search_count([]), mails)
        # El calendario de la cotización, desde el mismo asistente.
        action = wizard.action_calendar()
        calendar = wizard.env[action['res_model']].with_context(action['context']).browse(
            action['res_id'])
        calendar.work_week = 'mon_sat'
        self.assertEqual(calendar.action_save()['res_id'], wizard.id)
        self.assertEqual(self.order.construction_work_week, 'mon_sat')

    def test_dates_that_would_cross(self):
        self.order.construction_date_start = '2026-09-01'
        wizard = self._load()
        self.assertIn('el fin quedaría antes del inicio', wizard.order_note)
        wizard.action_load()
        self.assertFalse(self.order.construction_date_end)

    def test_who_and_when(self):
        other = new_test_user(self.env, 'p20_v', name='Vendedor (test 20)',
                              groups='sales_team.group_sale_salesman_all_leads')
        with self.assertRaises(AccessError):
            self.order.with_user(other).action_construction_load_schedule()
        self.assertTrue(self.order.construction_schedule_loadable)
        wizard = self._load()
        self.order.state = 'sale'
        self.assertFalse(self.order.construction_schedule_loadable)
        with self.assertRaises(UserError):
            wizard.action_load()

    def test_new_sheet_with_schedule(self):
        """Criterio 2: la hoja nace con la pestaña."""
        self._load().action_load()
        _document, data = self._open()
        names = [sheet['name'] for sheet in data['sheets']]
        self.assertEqual(names.index(PROJECT_SHEET), names.index('PIE DE PRESUPUESTO') + 1)
        self.assertEqual(names.index(PROJECT_SHEET), names.index('ERRORES') - 1)
        sheet = next(sheet for sheet in data['sheets'] if sheet['name'] == PROJECT_SHEET)
        cells = sheet['cells']
        self.assertRegex(cells['A1'], r'^Cronograma de Project · taller\.xlsx · cargado el '
                                      r'\d\d/\d\d/\d{4} · 98 filas · 79 vínculos$')
        self.assertEqual(sum(1 for ref in cells if ref.startswith('C')), 99)
        self.assertEqual([cells['%s15' % letter] for letter in 'ABDEFG'],
                         ['13', 'Actividad', '3', '2026-08-11', '2026-08-13', '12FC-3d'])
        self.assertEqual(cells['B3'], 'Título')
        self.assertIn(str(sheet['styles']['A3:G3']), data['styles'])
        start = next(s for s in data['sheets'] if s['name'] == 'INICIO')['cells']
        step = next(ref for ref, text in start.items()
                    if ref.startswith('A') and 'CRONOGRAMA DE PROJECT · Opcional' in str(text))
        self.assertIn('Opcional', start['D' + step[1:]])
        self.assertIn('Sin cronograma de Project', start['E' + step[1:]])
        keys = next(s for s in data['sheets'] if s['name'] == '_CLAVES')['cells']
        self.assertIn(PROJECT_MARK, keys.values())

    def test_sheet_already_in_use(self):
        """Criterios 5, 7 y 11: la carga no toca el archivo; la hoja pide la
        pestaña al abrirse y una sola persona la escribe."""
        document, data = self._open()
        self.assertNotIn(PROJECT_SHEET, [sheet['name'] for sheet in data['sheets']])
        before = document.datas
        self._load().action_load()
        self.assertEqual(document.datas, before)
        mine = document.with_user(self.budgeter)
        stamp = mine._get_spreadsheet_metadata()['construction_schedule_stamp']
        self.assertTrue(stamp)
        self.assertFalse(mine.construction_schedule_take(stamp - 1))
        taken = mine.construction_schedule_take(stamp)
        self.assertEqual(taken['sheet']['name'], PROJECT_SHEET)
        self.assertEqual(taken['obra'], {'Inicio de la obra': '2026-07-13',
                                         'Fin de la obra': '2026-08-14'})
        self.assertFalse(mine.construction_schedule_take(stamp), 'Otra persona la escribe.')
        self.order.construction_schedule_date = fields.Datetime.now() + timedelta(days=1)
        newer = mine._get_spreadsheet_metadata()['construction_schedule_stamp']
        self.assertTrue(newer > stamp and mine.construction_schedule_take(newer))

    def test_plan_sheet_without_the_tab(self):
        """Criterio 10."""
        self._load().action_load()
        source = self._pass_budget()
        self.assertIn(PROJECT_SHEET, [sheet['name'] for sheet in json.loads(
            source.spreadsheet_data)['sheets']])
        self.order.action_confirm()
        document = self._open_plan()
        self.assertFalse(document._get_spreadsheet_metadata()['construction_schedule_stamp'])
        document.with_user(self.planner).construction_plan_sheet_setup(
            json.loads(source.spreadsheet_data), self._level_sheets())
        data = json.loads(document.spreadsheet_data)
        self.assertNotIn(PROJECT_SHEET, [sheet['name'] for sheet in data['sheets']])
        keys = next(s for s in data['sheets'] if s['name'] == '_CLAVES')['cells']
        self.assertNotIn(PROJECT_MARK, keys.values())

    def test_upgrade_keeps_one_tab(self):
        self._load().action_load()
        document, data = self._open()
        document.with_user(self.budgeter).construction_budget_upgrade(self._level_sheets(), data)
        names = [sheet['name'] for sheet in json.loads(document.spreadsheet_data)['sheets']]
        self.assertEqual(names.count(PROJECT_SHEET), 1)

    def _open_plan(self):
        self.project.construction_sale_order_id = self.order
        self.project.with_user(self.planner).action_construction_open_plan_sheet()
        return self._document('plan')
