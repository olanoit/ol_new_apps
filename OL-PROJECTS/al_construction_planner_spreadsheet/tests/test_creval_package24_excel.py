# -*- coding: utf-8 -*-
"""Paquete 24 de CREVAL, CR-190: la hoja se descarga, se llena en Excel y se
vuelve a cargar."""
import base64
import json
import os
import shutil
import subprocess
import tempfile
from datetime import datetime
from io import BytesIO

import openpyxl

from odoo.exceptions import UserError
from odoo.tests import HttpCase, no_retry, tagged

from odoo.addons.al_construction_planner_spreadsheet.models.budget_sheet import CRONOGRAMA, PRESUPUESTO

from .sede_common import LABOR, OWN, SEDE, SedeCommon

HEADERS = {tab: {key: header for key, header, _kind, _width in columns}
           for tab, columns in (('PRESUPUESTO', PRESUPUESTO), ('CRONOGRAMA', CRONOGRAMA))}
CREW = {'mode': LABOR, 'partner': 'CONTRATISTA ZZ-1'}
# CARGA_EJEMPLO: (fila de la que va debajo, valores).
EXAMPLE = [
    ('01.01.01', {'item': '01.01.01.01', 'level': 4, 'name': 'Zona oficinas', 'mode': LABOR,
                  'site_qty': 360}),
    ('01.01.01', dict(CREW, item='01.01.01.01.01', level=5, name='Piso 1', days=10, site_qty=210,
                      fixed=datetime(2026, 12, 7))),
    ('01.01.01', dict(CREW, item='01.01.01.01.02', level=5, name='Piso 2', days=8, site_qty=150,
                      pred='01.01.01.01.01')),
    ('01.01.01', dict(CREW, item='01.01.01.02', level=4, name='Zona agencia', days=10,
                      site_qty=200, pred='01.01.01.01.02')),
    ('01.02.01', {'level': 3, 'name': 'Contrapiso nivelado', 'mode': OWN, 'site_qty': 500}),
]
CHANGES = {'01.02.01': {'partner': 'CONTRATISTA ZZ-2'}, '01.03.01': {'sold_qty': 220}}


class ExcelCommon(SedeCommon):

    def _fill(self, file, added=(), changes=None, tab='CRONOGRAMA'):
        """El archivo descargado, llenado como lo haría la persona."""
        book = openpyxl.load_workbook(BytesIO(base64.b64decode(file['data'])))
        sheet = book[tab]
        columns = {cell.value: cell.column for cell in sheet[1]}
        headers = HEADERS[tab]
        rows = {row[columns['Ítem'] - 1].value: row[0].row for row in sheet.iter_rows(min_row=2)
                if row[columns['Ítem'] - 1].value}
        for item, values in (changes or {}).items():
            for key, value in values.items():
                sheet.cell(rows[item], columns[headers[key]]).value = value
        for index, (above, values) in enumerate(reversed(added)):
            row = rows[above] + 1
            sheet.insert_rows(row)
            for key, value in values.items():
                sheet.cell(row, columns[headers[key]]).value = value
            rows = {item: number + (number >= row) for item, number in rows.items()}
        output = BytesIO()
        book.save(output)
        return base64.b64encode(output.getvalue()).decode()


@tagged('post_install', '-at_install')
class TestCrevalPackage24Excel(ExcelCommon):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.resident = cls._resident()

    def _plan_file(self, schedule=None):
        self._sell()
        document = self._sede_plan().with_user(self.resident)
        sheets = self._sede_sheets(schedule=schedule or {})
        return document, sheets, document.construction_excel_download(sheets)

    def _kinds(self, preview):
        return {line['item'] or line['name']: line['kind'] for line in preview['lines']}

    def test_download(self):
        """Punto 1: lo de la venta y lo calculado, bloqueado; lo editable, con
        sus listas; de qué hoja salió, en una hoja oculta."""
        document, _sheets, file = self._plan_file()
        self.assertTrue(file['name'].endswith('_Planificacion.xlsx'))
        book = openpyxl.load_workbook(BytesIO(base64.b64decode(file['data'])))
        self.assertEqual([(sheet.title, sheet.sheet_state) for sheet in book], [
            ('CRONOGRAMA', 'visible'), ('_LISTAS', 'hidden'), ('_ODOO', 'hidden')])
        sheet = book['CRONOGRAMA']
        self.assertTrue(sheet.protection.sheet)
        columns = {cell.value: cell.column for cell in sheet[1]}
        row = next(cells[0].row for cells in sheet.iter_rows(min_row=2)
                   if cells[columns['Ítem'] - 1].value == '01.01.01')
        locked = {header: sheet.cell(row, col).protection.locked for header, col in columns.items()}
        self.assertEqual({header for header, value in locked.items() if not value}, {
            'Modalidad final', 'Contratista', 'Inicio fijo', 'Días', 'Predecesora', 'Confirmada',
            'Metrado de obra'})
        self.assertGreaterEqual(len(sheet.data_validations.dataValidation), 4)
        self.assertEqual(str(document.id), book['_ODOO']['B1'].value)

    def test_example(self):
        """Criterios 1, 2 y 8 (lo ya cargado), con un residente sin derechos de
        administrador."""
        document, sheets, file = self._plan_file()
        data = self._fill(file, EXAMPLE, CHANGES)
        preview = document.construction_excel_preview('obra.xlsx', data, sheets)
        self.assertEqual(preview['counts'], {'new': 5, 'change': 1, 'rejected': 1, 'same': 4})
        self.assertEqual(preview['info']['changes'], 'Ninguno desde la descarga')
        self.assertEqual(self._kinds(preview), {
            '01.01.01.01': 'new', '01.01.01.01.01': 'new', '01.01.01.01.02': 'new',
            '01.01.01.02': 'new', '01.02.02': 'outside', '01.02.01': 'change',
            '01.03.01': 'rejected'})
        lines = {line['item']: line for line in preview['lines']}
        outside = lines['01.02.02']
        self.assertTrue(outside['assigned'])
        self.assertEqual((outside['result'], outside['what']), (
            'Fuera de la venta', '500.00 · Personal propio · sin fechas'))
        self.assertEqual(lines['01.02.01']['what'], 'Contratista: vacío → CONTRATISTA ZZ-2')
        self.assertEqual((lines['01.03.01']['what'], lines['01.03.01']['note']), (
            'Metrado vendido: 200.00 → 220.00', 'Viene de la venta. Use «Metrado de obra».'))
        first = lines['01.01.01.01.01']['record']
        self.assertEqual({key: first[key] for key in ('fixed', 'days', 'confirmed', 'date_source')}, {
            'fixed': '2026-12-07', 'days': '10', 'confirmed': 'TRUE', 'date_source': 'Planificador'})
        # Nada se escribió ni se envió.
        self.assertFalse(self.env['construction.resource.plan'].search(
            [('project_id', '=', self.project.id)]).line_ids)
        # Cargado, el mismo archivo no trae nada.
        loaded = {line['item']: dict(line['record']) for line in preview['lines']
                  if line['kind'] != 'rejected'}
        loaded['01.02.02'].update(uom='m²')
        after = self._sede_sheets(schedule=loaded)
        again = document.construction_excel_preview('obra.xlsx', data, after)
        self.assertEqual({line['item']: line['kind'] for line in again['lines']},
                         {'01.03.01': 'rejected'})

    def test_both_changed(self):
        """Criterio 6: sin marcar, con los dos valores y quién lo cambió."""
        document, sheets, file = self._plan_file(
            {'01.02.01': {'partner': 'CONTRATISTA ZZ-1', 'days': 20}})
        data = self._fill(file, changes={'01.02.01': {'partner': 'CONTRATISTA ZZ-2'},
                                         '01.03.01': {'days': 12}})
        columns = [key for key, _header, _kind, _width in CRONOGRAMA]
        revision = self.env['spreadsheet.revision'].sudo().with_user(self.planner).sudo().create({
            'res_model': 'documents.document', 'res_id': document.id, 'revision_uuid': 'zz-1',
            'parent_revision_id': self.env['spreadsheet.revision'].sudo().with_context(
                active_test=False).search([('res_model', '=', 'documents.document'),
                                           ('res_id', '=', document.id)], order='id desc',
                                          limit=1).id,
            'commands': json.dumps({'type': 'REMOTE_REVISION', 'commands': [{
                'type': 'UPDATE_CELL', 'sheetId': 'sheet_cronograma', 'row': 5,
                'col': columns.index('partner'), 'content': ''}]})})
        self.assertTrue(revision)
        now = self._sede_sheets(schedule={'01.02.01': {'partner': '', 'days': 25}})
        preview = document.construction_excel_preview('obra.xlsx', data, now)
        lines = {line['item']: line for line in preview['lines']}
        self.assertEqual((lines['01.02.01']['kind'], lines['01.02.01']['marked']), ('conflict', False))
        self.assertEqual(lines['01.02.01']['what'], 'Contratista: vacío → CONTRATISTA ZZ-2')
        self.assertIn(self.planner.name, lines['01.02.01']['note'])
        # Lo que solo cambió en Odoo se conserva.
        self.assertNotIn('days', lines['01.02.01']['record'])
        self.assertEqual((lines['01.03.01']['kind'], lines['01.03.01']['marked']), ('change', True))
        self.assertEqual(preview['info']['changes'], '1 filas desde la descarga')

    def test_libreoffice(self):
        """El archivo guardado con LibreOffice se lee igual."""
        office = shutil.which('soffice')
        if not office:
            self.skipTest('LibreOffice no está instalado')
        document, sheets, file = self._plan_file()
        with tempfile.TemporaryDirectory() as folder:
            source = os.path.join(folder, 'obra.xlsx')
            with open(source, 'wb') as target:
                target.write(base64.b64decode(self._fill(file, EXAMPLE, CHANGES)))
            subprocess.run([
                office, '-env:UserInstallation=file://%s/perfil' % folder, '--headless',
                '--convert-to', 'xlsx:Calc MS Excel 2007 XML', '--outdir', folder + '/guardado',
                source], check=True, capture_output=True, timeout=120)
            with open(folder + '/guardado/obra.xlsx', 'rb') as saved:
                data = base64.b64encode(saved.read()).decode()
        preview = document.construction_excel_preview('obra.xlsx', data, sheets)
        self.assertEqual(preview['counts'], {'new': 5, 'change': 1, 'rejected': 1, 'same': 4})

    def test_blank_and_divide(self):
        """Una celda vaciada se vacía; una partida que se divide da a su primera
        subpartida el contratista y las fechas que llevaba."""
        document, sheets, file = self._plan_file({
            '01.01.01': {'partner': 'CONTRATISTA ZZ-1', 'fixed': '2027-01-04', 'days': 20,
                         'confirmed': '', 'date_source': 'Presupuesto'},
            '01.02.01': {'partner': 'CONTRATISTA ZZ-1', 'days': 10, 'fixed': '2027-01-04'}})
        data = self._fill(file, [
            ('01.01.01', {'item': '01.01.01.01', 'name': 'Tramo A', 'site_qty': 500}),
            ('01.01.01', {'item': '01.01.01.02', 'name': 'Tramo B', 'site_qty': 60, 'days': 3}),
        ], {'01.02.01': {'partner': None, 'fixed': None, 'days': None, 'confirmed': None}})
        preview = document.construction_excel_preview('obra.xlsx', data, sheets)
        lines = {line['item']: line for line in preview['lines']}
        self.assertEqual(lines['01.02.01']['record'], {
            'partner': '', 'fixed': '', 'days': '', 'confirmed': '', 'date_source': ''})
        first = lines['01.01.01.01']
        self.assertIsNotNone(first['mother'])
        self.assertEqual(
            {key: first['record'].get(key) for key in (
                'partner', 'fixed', 'days', 'confirmed', 'date_source')},
            {'partner': 'CONTRATISTA ZZ-1', 'fixed': '2027-01-04', 'days': '20',
             'confirmed': None, 'date_source': 'Presupuesto'})
        second = lines['01.01.01.02']['record']
        self.assertEqual((second['partner'], second['days'], second.get('fixed')),
                         ('CONTRATISTA ZZ-1', '3', None))

    def test_what_is_not_applied(self):
        """Punto 5: se dice el motivo y el resto se carga."""
        document, sheets, file = self._plan_file()
        data = self._fill(file, [
            ('01.02.01', {'name': 'Sin nivel (test)'}),
            ('04.01.01', {'item': '09.01.01', 'name': 'Suelta (test)'}),
        ], {'01.01.01': {'mode': 'A medias', 'days': 'diez', 'site_qty': '360,5'},
            '01.02.01': {'partner': 'NADIE (test)', 'fixed': '04/01/2027'},
            '01.03.01': {'pred': '08.01', 'days': 2.5}, '01': {'name': 'Otro título'}})
        preview = document.construction_excel_preview('obra.xlsx', data, sheets)
        wrong = {(line['item'], line['what'].split(':')[0]): line['note']
                 for line in preview['lines'] if line['kind'] == 'rejected'}
        self.assertEqual(wrong, {
            ('', 'Fila %s' % next(iter([key[1].split()[-1] for key in wrong if not key[0]]))):
                'Falta el nivel de la fila.',
            ('09.01.01', 'Fila nueva'): 'No cuelga de ninguna fila de la hoja.',
            ('01.01.01', 'Modalidad final'): 'No está en la lista.',
            ('01.01.01', 'Días'): 'No es un número.',
            ('01.02.01', 'Contratista'): 'No está entre los proveedores.',
            ('01.03.01', 'Predecesora'): 'Ninguna fila tiene ese ítem.',
            ('01.03.01', 'Días'): 'Escriba un número entero mayor que 0.',
            ('01', 'Descripción'): 'Viene de la venta.'})
        records = {line['item']: line['record'] for line in preview['lines']
                   if line['kind'] == 'change'}
        self.assertEqual(records, {
            '01.01.01': {'site_qty': '360.5'},
            '01.02.01': {'fixed': '2027-01-04', 'confirmed': 'TRUE', 'date_source': 'Planificador'}})

    def test_wrong_files(self):
        """Criterio 7 y límites: otra hoja, otro formato, macros o muy grande."""
        document, sheets, file = self._plan_file()

        def refused(message, name='obra.xlsx', data=None, **changes):
            with self.assertRaises(UserError) as error:
                document.construction_excel_preview(
                    name, file['data'] if data is None else data, sheets)
            self.assertIn(message, str(error.exception))
        refused('.xlsx', name='obra.xlsm')
        refused('no se pudo leer', data=base64.b64encode(b'no es un Excel').decode())
        refused('5 MB', data=base64.b64encode(b'0' * (5 * 1024 * 1024 + 1)).decode())
        book = openpyxl.load_workbook(BytesIO(base64.b64decode(file['data'])))
        book['_ODOO']['B1'], book['_ODOO']['B3'] = '1', 'SO-ZZ · Otra obra (test)'
        output = BytesIO()
        book.save(output)
        refused('SO-ZZ · Otra obra (test)', data=base64.b64encode(output.getvalue()).decode())
        del book['_ODOO']
        output = BytesIO()
        book.save(output)
        refused('Descargar para trabajar en Excel', data=base64.b64encode(output.getvalue()).decode())

    def test_600_rows(self):
        """Criterio 10: 600 filas entran y ninguna se pierde; 601, no."""
        document, sheets, file = self._plan_file()
        count = 600 - len(SEDE)
        added = [('04.01.01', {'item': '04.01.01.%03d' % number, 'name': 'Tramo %s' % number,
                               'mode': LABOR, 'site_qty': 1}) for number in range(1, count + 1)]
        # Se escriben al final, como un pegado.
        book = openpyxl.load_workbook(BytesIO(base64.b64decode(file['data'])))
        sheet = book['CRONOGRAMA']
        columns = {cell.value: cell.column for cell in sheet[1]}

        def fill(rows):
            for index, (_above, values) in enumerate(rows, start=200):
                for key, value in values.items():
                    sheet.cell(index, columns[HEADERS['CRONOGRAMA'][key]]).value = value
            output = BytesIO()
            book.save(output)
            return base64.b64encode(output.getvalue()).decode()
        preview = document.construction_excel_preview('obra.xlsx', fill(added), sheets)
        self.assertEqual(preview['counts']['new'], count)
        self.assertFalse(preview['counts']['rejected'])
        with self.assertRaises(UserError):
            document.construction_excel_preview('obra.xlsx', fill(
                added + [('', {'item': '04.01.01.900', 'name': 'De más'})]), sheets)

    def test_budget(self):
        """Criterio 9, con un presupuestador sin derechos de administrador."""
        self.order.with_user(self.budgeter).action_construction_open_budget_sheet()
        document = self._document('sale').with_user(self.budgeter)
        sheets = self._sede_sheets()
        file = document.construction_excel_download(sheets)
        data = self._fill(file, [
            ('02.01.01', {'level': 3, 'name': 'Tablero de reserva (test)', 'uom': 'm²',
                          'qty_real': 2, 'unit_cost': 100}),
        ], {'02.01.01': {'qty_real': 5, 'unit_cost': 4000},
            '01.01.01': {'unit_cost': 1}, '01.02.01': {'qty_real': '510,5'}}, 'PRESUPUESTO')
        preview = document.construction_excel_preview('oferta.xlsx', data, sheets)
        lines = {line['item']: line for line in preview['lines']}
        self.assertEqual(lines['02.01.01']['record'], {'qty_real': '5', 'unit_cost': '4000'})
        self.assertEqual(lines['01.02.01']['record'], {'qty_real': '510.5'})
        self.assertEqual((lines['01.01.01']['kind'], lines['01.01.01']['note']),
                         ('rejected', 'Sale de su APU.'))
        self.assertEqual([line for line in preview['lines'] if line['kind'] == 'rejected'
                          and line['item'] == '02.01.02'], [])
        self.assertEqual((lines['02.01.02']['kind'], lines['02.01.02']['result']),
                         ('new', 'Partida nueva'))
        self.order.sudo().action_confirm()
        with self.assertRaises(UserError):
            document.construction_excel_preview('oferta.xlsx', data, sheets)


@tagged('post_install', '-at_install')
class TestCrevalPackage24ExcelScreen(ExcelCommon, HttpCase):

    @no_retry
    def test_load_in_the_sheet(self):
        self._sell()
        self._catalog()
        document = self._browser_plan('Hoja ZZ-SEDE Excel', dates=False)
        file = document.construction_excel_download(self._sede_sheets(schedule={}))
        self.env['ir.attachment'].create({
            'name': 'ZZ-SEDE carga.xlsx', 'datas': self._fill(file, EXAMPLE, CHANGES)})
        self.browser_js(
            '/web/tests?headless&loglevel=2&preset=desktop&timeout=170000'
            '&filter=@al_construction_planner_spreadsheet/sheet/excel_load',
            '', '', login='admin', timeout=300, success_signal='[HOOT] Test suite succeeded')
