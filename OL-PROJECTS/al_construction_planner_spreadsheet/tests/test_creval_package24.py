# -*- coding: utf-8 -*-
"""Paquete 24 de CREVAL, CR-186 a CR-190: las filas de CRONOGRAMA, la división
de partidas, lo que se agrega fuera de la venta, las fechas y contratistas entre
la hoja y el plan, y la carga desde Excel."""
import json

from odoo.tests import HttpCase, no_retry, tagged

from odoo.addons.al_construction_planner_spreadsheet.models import budget_sheet
from odoo.addons.al_construction_planner_spreadsheet.models.project_project import (
    LEVELS_LAYOUT, SHEET_LAYOUT,
)

from .sede_common import COMPLETE, OWN, TOTAL, SedeCommon


@tagged('post_install', '-at_install')
class TestCrevalPackage24(SedeCommon):

    def test_sede_is_sold(self):
        self._sell()
        partidas = self.order.order_line.filtered(
            lambda l: not l.display_type and l.construction_line_role == 'partida')
        self.assertEqual(len(partidas), 6)
        self.assertAlmostEqual(sum(partidas.mapped('construction_amount_real')), TOTAL, 2)

    # ------------------------------------------------------------------
    # CR-186
    # ------------------------------------------------------------------
    def test_cr186_columns_and_old_sheets(self):
        """La hoja nueva trae las columnas; una de la plantilla anterior sigue
        por niveles y las recibe al actualizarse, con lo escrito confirmado."""
        self._sell()
        self.order.company_id = self.env.company
        document = self._sede_plan()
        self.assertEqual(document.construction_sheet_layout, SHEET_LAYOUT)
        headers = [column[1] for column in budget_sheet.CRONOGRAMA]
        self.assertEqual(headers[8:17], [
            'Inicio', 'Fin', 'Confirmada', 'Estado', 'Origen', 'Und', 'Metrado vendido',
            'Metrado de obra', 'Costo unitario'])
        document.construction_sheet_layout = LEVELS_LAYOUT
        self.assertTrue(document._construction_by_levels())
        sheets = self._sede_sheets(schedule={
            '01.01.01': {'partner': 'CONTRATISTA ZZ-1', 'fixed': '2026-12-14', 'days': 20}})
        # Una hoja anterior no tiene las columnas nuevas.
        new = {'confirmed', 'date_source', 'unit_cost', 'root', 'apu', 'qty', 'sub_qty'}
        sheets['_CLAVES'] = [row for row in sheets['_CLAVES']
                             if row[0] != 'CRONOGRAMA' or row[1] not in new]
        book = self.env['project.project']._construction_sheet_to_book(sheets)
        self.assertNotIn('Confirmada', book['PLAN'][0])
        document.with_user(self.planner).construction_budget_upgrade(sheets, {'sheets': []})
        self.assertEqual(document.construction_sheet_layout, SHEET_LAYOUT)
        tab = next(sheet for sheet in json.loads(document.spreadsheet_data)['sheets']
                   if sheet['name'] == 'CRONOGRAMA')
        letters = {key: next(ref[:-1] for ref, value in tab['cells'].items()
                             if value == header and ref[-1] == '1' and ref[:-1].isalpha())
                   for key, header, _kind, _width in (
                       budget_sheet.CRONOGRAMA + budget_sheet.CRONOGRAMA_HIDDEN)}
        cells = {key: tab['cells'].get('%s4' % letters[key])
                 for key in ('item', 'partner', 'fixed', 'days', 'confirmed', 'date_source')}
        self.assertEqual(cells, {
            'item': '01.01.01', 'partner': 'CONTRATISTA ZZ-1', 'fixed': '2026-12-14', 'days': '20',
            'confirmed': 'TRUE', 'date_source': 'Planificador'})

    def test_cr186_row_without_code(self):
        """Punto 7: descripción sin código, o el código repetido, son errores."""
        self._sell()
        sheets = self._sede_sheets(schedule=COMPLETE)
        width = len(sheets['CRONOGRAMA'][0])
        sheets['CRONOGRAMA'].append((['', '', 'Pegada (test)'] + [''] * width)[:width])
        sheets['CRONOGRAMA'].append(list(sheets['CRONOGRAMA'][3]))
        result = self._sede_plan().with_user(self.planner).action_construction_validate(sheets)
        errors = [row for row in result['rows'] if row[4] == 'Error']
        self.assertEqual([(row[0], row[1]) for row in errors],
                         [('CRONOGRAMA', 18), ('CRONOGRAMA', 19)])
        self.assertIn('Fila sin código', errors[0][3])
        self.assertIn('01.01.01', errors[1][3])

    def test_cr186_six_levels(self):
        """Criterio 8, con un residente sin derechos de administrador."""
        self._sell()
        schedule = dict(COMPLETE)
        dates = schedule.pop('01.03.01')
        for item, qty in (('01.03.01.01', 200), ('01.03.01.01.01', 200),
                          ('01.03.01.01.01.01', 120), ('01.03.01.01.01.02', 80)):
            schedule[item] = {'name': 'Tramo %s' % item, 'mode': OWN, 'site_qty': qty, **dates}
        self._send(schedule, self._resident())
        tasks = self._tasks()
        for item in ('01.03.01.01', '01.03.01.01.01', '01.03.01.01.01.01', '01.03.01.01.01.02'):
            self.assertEqual(tasks[item].parent_id, tasks[item.rpartition('.')[0]], item)
        self.assertEqual(tasks['01.03.01.01.01.02'].construction_qty, 80)


@tagged('post_install', '-at_install')
class TestCrevalPackage24Screen(SedeCommon, HttpCase):
    """La hoja con su modelo de cálculo (``static/tests/sheet``)."""

    def _check_sheet(self, name):
        self.browser_js(
            '/web/tests?headless&loglevel=2&preset=desktop&timeout=120000'
            '&filter=@al_construction_planner_spreadsheet/sheet/%s' % name,
            '', '', login='admin', timeout=300, success_signal='[HOOT] Test suite succeeded')

    @no_retry
    def test_cr186_rows(self):
        self._sell()
        self._browser_plan('Hoja ZZ-SEDE filas')
        self._check_sheet('schedule_rows')
