# -*- coding: utf-8 -*-
"""Paquete 29 de CREVAL, entrega 1: curva S con el costo del CPI (CR-213), los
dos avances de la obra (CR-214) y el acceso a la ficha del contrato."""
from datetime import date

from freezegun import freeze_time

from odoo.exceptions import AccessError, UserError
from odoo.tests import tagged

from .cvs_common import CvsCommon

BOARD = 'al_construction_planner.project_project_view_form_construction_board'


@tagged('post_install', '-at_install')
class TestCrevalPackage29Curve(CvsCommon):

    def _cost(self, day, amount):
        account = self.env['account.account'].search([
            ('account_type', '=', 'expense'), ('code', '=', '6399029')], limit=1) or \
            self.env['account.account'].create({
                'name': 'Gasto ZZ (test 29)', 'code': '6399029', 'account_type': 'expense'})
        self.env['account.analytic.line'].create({
            'name': 'Gasto ZZ (test)', 'account_id': self.site.account_id.id,
            'general_account_id': account.id, 'amount': -amount, 'date': day,
            'company_id': self.company.id})

    @freeze_time('2027-01-25')
    def test_cr213_last_point_is_the_cost_today(self):
        self._cost(date(2027, 1, 6), 1000.0)
        self._cost(date(2027, 1, 20), 500.0)
        Sheet = self.env['construction.project.indicators']
        sheet = Sheet.get_indicator_sheet(self.site.id)
        cost = sheet['charts']['cost']
        self.assertEqual(cost['actual_dates'], ['2027-01-04', '2027-01-11', '2027-01-18',
                                                '2027-01-25'])
        self.assertEqual(cost['actual'], [0.0, 1000.0, 1000.0, 1500.0])
        self.assertEqual(cost['actual'][-1], sheet['executed']['cost'])
        self.assertTrue(sheet['can_open_cost'])
        action = Sheet.action_open_document(self.site.id, 'cost')
        self.assertEqual(self.env['account.analytic.line'].search_count(action['domain']), 2)
        self.assertEqual([view[1] for view in action['views']], ['list', 'pivot', 'form'])
        # La gerencia sin Contabilidad ve la curva, pero la leyenda no enlaza.
        head = self._user('p29_gerente', ['group_planner_operations_manager'])
        sheet = Sheet.with_user(head).get_indicator_sheet(self.site.id)
        self.assertEqual(sheet['charts']['cost']['actual'][-1], 1500.0)
        self.assertFalse(sheet['can_open_cost'])
        with self.assertRaises(UserError):
            Sheet.with_user(head).action_open_document(self.site.id, 'cost')

    @freeze_time("2027-01-25")
    def test_cr214_two_progresses(self):
        self._validated('01.01.01', 100, date(2027, 1, 20))
        viewer = self._user('p29_consulta', ['group_planner_plan_viewer'])
        site = self.site.with_user(viewer)
        self.assertFalse(viewer.has_group('al_construction_planner.group_planner_amounts'))
        values = site.web_read({'construction_has_sale': {}, 'construction_physical_progress': {},
                                'construction_board_progress': {}})[0]
        self.assertTrue(values['construction_has_sale'])
        self.assertAlmostEqual(values['construction_physical_progress'], 0.25)
        self.assertAlmostEqual(values['construction_board_progress'], 16000 / 58000, 4)
        arch = site.get_view(self.env.ref(BOARD).id, 'form')['arch']
        self.assertIn('construction_physical_progress', arch)
        self.assertIn('construction_board_progress', arch)
        with freeze_time('2027-01-25'):
            sheet = self.env['construction.project.indicators'].get_indicator_sheet(self.site.id)
            self.assertAlmostEqual(sheet['executed']['physical'], 0.25)
        self.site.construction_sale_order_id = False
        self.site.invalidate_recordset()
        self.assertFalse(self.site.with_user(viewer).construction_has_sale)

    def test_contract_sheet_follows_the_amounts_group(self):
        """La ficha del contrato la abre quien ve montos, no quien solo
        consulta el plan."""
        contract = self._contract()
        spec = {'name': {}, 'account_line_ids': {'fields': {'name': {}}}}
        contract.action_refresh_account()
        for login, groups in (('p29_oper', ['group_planner_operations_manager']),
                              ('p29_montos', ['group_planner_plan_viewer',
                                              'group_planner_amounts'])):
            values = contract.with_user(self._user(login, groups)).web_read(spec)[0]
            self.assertTrue(values['account_line_ids'], login)
        viewer = self._user('p29_solo_consulta', ['group_planner_plan_viewer'])
        with self.assertRaises(AccessError):
            contract.with_user(viewer).web_read(spec)
