# -*- coding: utf-8 -*-
"""Paquete 24 de CREVAL, CR-186 a CR-190: las filas de CRONOGRAMA, la división
de partidas, lo que se agrega fuera de la venta, las fechas y contratistas entre
la hoja y el plan, y la carga desde Excel."""
import json
from base64 import b64encode

from odoo import Command
from odoo.tests import HttpCase, no_retry, tagged

from odoo.addons.al_construction_planner_spreadsheet.models import budget_sheet
from odoo.addons.al_construction_planner_spreadsheet.models.project_project import (
    LEVELS_LAYOUT, SHEET_LAYOUT,
)

from .sede_common import COMPLETE, FULL, LABOR, OWN, TOTAL, SedeCommon

PHOTO = b64encode(b'GIF89a\x01\x00\x01\x00\x00\xff\x00,\x00\x00\x00\x00\x01\x00\x01\x00\x00\x02\x00;')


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

    # ------------------------------------------------------------------
    # CR-187
    # ------------------------------------------------------------------
    def _split(self, item, *quantities, **values):
        """COMPLETE con la partida dividida en tramos con esos metrados."""
        schedule = {key: dict(row) for key, row in COMPLETE.items()}
        base = schedule.pop(item)
        for index, qty in enumerate(quantities, start=1):
            code = '%s.%02d' % (item, index)
            schedule[code] = dict(base, name='Tramo %s' % index, site_qty=qty,
                                  mode=OWN if item == '01.03.01' else LABOR, **values)
        return schedule

    def test_cr187_plan_costs_what_control_says(self):
        """Criterios 1, 2 y 6, con un residente sin derechos de administrador."""
        self._sell()
        schedule = self._split('01.01.01', 300, 300)
        schedule.update({key: row for key, row in self._split('01.02.01', 300, 200).items()
                         if key.startswith('01.02')})
        schedule.pop('01.02.01')
        resident = self._resident()
        _wizard, plan = self._send(schedule, resident)
        control = self._sede_plan().with_user(resident).construction_plan_control()['items']
        self.assertEqual({item: round(control[item], 2) for item in control}, {
            '01.01.01': 31968.0, '01.01.01.01': 15984.0, '01.01.01.02': 15984.0,
            '01.02.01': 28300.0, '01.02.01.01': 16980.0, '01.02.01.02': 11320.0,
            '01.03.01': 13553.0, '02.01.01': 17559.08, '03.01.01': 4854.4, '04.01.01': 8060.0})
        self.assertAlmostEqual(sum(plan.line_ids.mapped('amount_planned')), TOTAL, 2)
        # Un segundo envío cuelga de las mismas tareas y no cambia el costo.
        before = {item: task.id for item, task in self._tasks().items()}
        _wizard, plan = self._send(schedule, resident)
        self.assertEqual({item: task.id for item, task in self._tasks().items()}, before)
        self.assertEqual(self._tasks()['01.01.01'].sale_line_id.construction_budget_item, '01.01.01')
        self.assertAlmostEqual(sum(plan.line_ids.mapped('amount_planned')), TOTAL, 2)
        material = plan.line_ids.filtered(lambda l: l.product_id.default_code == 'ZM-PLA')
        self.assertEqual(sum(material.mapped('qty_planned')), 600)

    def test_cr187_half_done(self):
        """Criterio 8: terminar el primer tramo deja la partida en 50 %."""
        self._sell()
        self.env['construction.labor.activity'].search(
            [('code', '=', 'ZC-DRY')]).driver_source = 'level'
        _wizard, plan = self._send(self._split('01.01.01', 300, 300))
        plan.sudo().write({'state': 'approved'})
        tasks = self._tasks()
        line = plan.line_ids.filtered(lambda l: l.task_id == tasks['01.01.01.01']
                                      and l.resource_type == 'contract')
        progress = self.env['construction.task.progress'].create({
            'task_id': tasks['01.01.01.01'].id, 'activity_id': line.activity_id.id, 'qty': 300,
            'attachment_ids': [Command.create({'name': 'avance.png', 'datas': PHOTO})]})
        progress.action_validate()
        tasks['01.01.01'].invalidate_recordset()
        self.assertAlmostEqual(tasks['01.01.01.01'].construction_driver_progress_pct, 1.0)
        self.assertAlmostEqual(tasks['01.01.01'].construction_driver_progress_pct, 0.5)

    def test_cr187_undo_the_split(self):
        """Quitar los tramos de la hoja devuelve el costo a la partida, también
        en una contrata sin análisis de precios unitarios."""
        self._sell()
        schedule = self._split('01.01.01', 300, 300)
        schedule.update({
            '02.01.01.%02d' % index: dict(COMPLETE['02.01.01'], name='Tablero %s' % index,
                                          mode=FULL, site_qty=2) for index in (1, 2)})
        schedule.pop('02.01.01')
        _wizard, plan = self._send(schedule)
        self.assertAlmostEqual(sum(plan.line_ids.mapped('amount_planned')), TOTAL, 2)
        self.assertEqual(sorted(plan.line_ids.filtered(
            lambda l: (l.task_id.construction_item or '').startswith('02')).mapped('amount_planned')),
            [8779.54, 8779.54])
        _wizard, plan = self._send(COMPLETE)
        self.assertAlmostEqual(sum(plan.line_ids.mapped('amount_planned')), TOTAL, 2)
        self.assertNotIn('01.01.01.01', self._tasks())
        self.assertTrue(self._tasks()['01.01.01'].construction_has_apu)

    def test_cr187_an_approved_plan_does_not_change(self):
        """Criterio 9: el plan aprobado conserva costo y estado."""
        self._sell()
        _wizard, plan = self._send(COMPLETE)
        plan.sudo().write({'state': 'approved'})
        before = (plan.state, sum(plan.line_ids.mapped('amount_planned')), len(plan.line_ids))
        self.env.invalidate_all()
        self._sede_plan().with_user(self.planner).construction_plan_control()
        self.assertEqual((plan.state, sum(plan.line_ids.mapped('amount_planned')),
                          len(plan.line_ids)), before)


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

    @no_retry
    def test_cr187_split(self):
        self._sell()
        self._browser_plan('Hoja ZZ-SEDE tramos')
        self._check_sheet('subpartidas')
