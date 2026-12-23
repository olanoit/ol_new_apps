# -*- coding: utf-8 -*-
"""Paquete 22 de CREVAL: la hoja de planificación completa (CR-167), los ítems
del Excel (CR-168) y lo que se corrige en la hoja."""
import json
import uuid

from odoo.exceptions import UserError
from odoo.tests import HttpCase, no_retry, tagged

from odoo.addons.al_construction_planner_sale.tests.tienda_common import TiendaMixin

from .sede_common import SEDE, SedeCommon


def _tabs(document):
    return {sheet['name']: sheet for sheet in
            json.loads(document._get_spreadsheet_serialized_snapshot())['sheets']}


@tagged('post_install', '-at_install')
class TestCrevalPackage22Session(SedeCommon):

    def _message(self, kind, base, data=None):
        revision = str(uuid.uuid4())
        message = {'type': kind, 'serverRevisionId': base, 'nextRevisionId': revision,
                   'version': 1}
        if kind == 'SNAPSHOT':
            message['data'] = dict(data, revisionId=revision)
        else:
            message.update(clientId='zz', commands=[], timestamp=0)
        return message

    def _browser_setup(self, document, user):
        """Lo que hace la sesión del navegador al abrir la hoja por armar:
        devuelve su revisión y la copia que se queda en memoria."""
        document = document.with_user(user)
        memory = json.loads(document.sudo()._get_spreadsheet_serialized_snapshot())
        base = document.current_revision_uuid
        action = document.construction_plan_sheet_setup(memory, self._sede_sheets())
        return document, base, memory, action

    def test_cr167_old_session_cannot_write(self):
        """La sesión que armó la hoja se cierra y guarda su copia: no entra. Lo
        que se escribe en la hoja ya armada, sí."""
        self._sell()
        self.order.company_id = self.env.company
        document = self._browser_plan('Hoja ZZ-SEDE sesión')
        self.assertTrue(document.construction_plan_setup)
        document, base, memory, action = self._browser_setup(document, self.planner)
        self.assertFalse(document.construction_plan_setup)
        self.assertEqual(action['params']['construction_sheet'], 'CRONOGRAMA')
        self.assertIn('CRONOGRAMA', _tabs(document.sudo()))
        for kind in ('SNAPSHOT', 'REMOTE_REVISION'):
            self.assertFalse(document.dispatch_spreadsheet_message(
                self._message(kind, base, memory)), kind)
            self.assertIn('CRONOGRAMA', _tabs(document.sudo()))
        # La sesión nueva escribe, y otra que parte de esa revisión también.
        first = self._message('REMOTE_REVISION', document.current_revision_uuid)
        self.assertTrue(document.dispatch_spreadsheet_message(first))
        self.assertTrue(document.dispatch_spreadsheet_message(
            self._message('REMOTE_REVISION', first['nextRevisionId'])))
        # La segunda pestaña que abrió la hoja por armar no la rehace.
        data = document.sudo().spreadsheet_data
        document.construction_plan_sheet_setup(memory, self._sede_sheets())
        self.assertEqual(document.sudo().spreadsheet_data, data)

    def test_cr167_upgrade_leaves_sessions_behind(self):
        self._sell()
        self.order.company_id = self.env.company
        document = self._sede_plan().with_user(self.planner)
        base = document.current_revision_uuid
        memory = json.loads(document.sudo()._get_spreadsheet_serialized_snapshot())
        document.construction_budget_upgrade(self._sede_sheets(schedule={}), {'sheets': []})
        self.assertNotEqual(document.current_revision_uuid, base)
        self.assertFalse(document.dispatch_spreadsheet_message(
            self._message('SNAPSHOT', base, memory)))

    def _rebuild(self, sheets):
        document = self._sede_plan().with_user(self.planner)
        before = len(document.construction_versions())
        action = document.construction_plan_rebuild(sheets, {'sheets': []})
        self.assertEqual(action['params']['construction_sheet'], 'CRONOGRAMA')
        self.assertEqual(len(document.construction_versions()), before + 1)
        tabs = _tabs(document.sudo())
        for name in ('OBRA', 'PRESUPUESTO', 'CRONOGRAMA', 'CONTRATAS', 'CONTROL'):
            self.assertIn(name, tabs)
        cells = tabs['CRONOGRAMA']['cells']
        columns = {}
        for ref, value in cells.items():
            if ref[-1] == '1' and ref[:-1].isalpha():
                columns[value] = ref[:-1]
        return {cells['A%s' % row]: {header: cells.get('%s%s' % (letter, row))
                                     for header, letter in columns.items()}
                for row in range(2, 60) if cells.get('A%s' % row)}

    def test_cr167_rebuild_without_schedule(self):
        """Sin CRONOGRAMA: lo escrito en PRESUPUESTO pasa por su ítem."""
        self._sell()
        self.order.company_id = self.env.company
        rows = self._rebuild(self._sede_sheets())
        self.assertEqual(rows['01.01.01']['Inicio fijo'], '2026-12-07')
        self.assertNotEqual(rows['01.01.01']['Confirmada'], 'TRUE')
        self.assertEqual(rows['01.01.01']['Modalidad final'], 'Contrata solo de mano de obra')
        self.assertEqual(len(rows), len(SEDE))

    def test_cr167_rebuild_keeps_the_schedule(self):
        """Con CRONOGRAMA: conserva tramos, lo fuera de la venta y lo confirmado."""
        self._sell()
        self.order.company_id = self.env.company
        rows = self._rebuild(self._sede_sheets(schedule={
            '01.01.01.01': {'name': 'Tramo 1', 'site_qty': 300, 'partner': 'CONTRATISTA ZZ-1',
                            'fixed': '2026-12-14', 'days': 5},
            '01.01.01.02': {'name': 'Tramo 2', 'site_qty': 300, 'partner': 'CONTRATISTA ZZ-2'},
            '01.02.02': {'name': 'Contrapiso nivelado', 'uom': 'm²', 'site_qty': 500,
                         'unit_cost': 22, 'fixed': '2027-01-11', 'days': 6}}))
        self.assertEqual(rows['01.01.01.01']['Contratista'], 'CONTRATISTA ZZ-1')
        self.assertEqual(rows['01.01.01.01']['Confirmada'], 'TRUE')
        self.assertEqual(rows['01.01.01.02']['Metrado de obra'], '300')
        self.assertEqual(rows['01.02.02']['Costo unitario'], '22')
        self.assertEqual(rows['01.02.02']['Días'], '6')

    def test_cr167_rebuild_only_plan(self):
        document = self._sell()
        with self.assertRaises(UserError):
            document.construction_plan_rebuild({}, {'sheets': []})


class TiendaCommon(TiendaMixin, SedeCommon):
    """La cotización de ZZ-TIENDA, importada de su Excel por quien cotiza."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.env.company.construction_worksheet_rows = 60

    def _import_tienda(self):
        self._tienda_uoms()
        wizard = self._tienda_wizard(self.order)
        wizard.action_preview()
        wizard.action_import()
        self.order.with_user(self.budgeter).action_construction_open_budget_sheet()
        document = self._document('sale')
        document.name = 'Hoja ZZ-TIENDA (test)'
        self.env.ref('base.user_admin').write({
            'company_ids': [(4, self.order.company_id.id)],
            'company_id': self.order.company_id.id})
        return document


@tagged('post_install', '-at_install')
class TestCrevalPackage22Screen(TiendaCommon, HttpCase):

    def _check_sheet(self, name):
        self.browser_js(
            '/web/tests?headless&loglevel=2&preset=desktop&timeout=120000'
            '&filter=@al_construction_planner_spreadsheet/sheet/%s' % name,
            '', '', login='admin', timeout=300, success_signal='[HOOT] Test suite succeeded')

    @no_retry
    def test_cr168_sheet(self):
        self._import_tienda()
        self._check_sheet('tienda')
