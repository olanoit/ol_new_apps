# -*- coding: utf-8 -*-
"""Paquete 32 de CREVAL, CR-234: el libro de APU y presupuesto se carga a la hoja
de trabajo y la cotización no cambia hasta «Pasar a la cotización»."""
import base64
from datetime import datetime
from io import BytesIO

import openpyxl

from odoo.exceptions import AccessError, UserError
from odoo.tests import HttpCase, no_retry, tagged

from .test_creval_package32 import CardsCommon

OWN = 'Personal propio'
FULL = 'Contrata a todo costo'
#: (ítem, nombre, unidad, metrado, modalidad, APU, costo sin APU, margen %)
TREE = [
    ('01', 'Estructuras', None, None, None, None, None, None),
    ('01.01', 'Losas', None, None, None, None, None, None),
    ('01.01.01', 'Losa de patio', 'Units', 80, OWN, 'ZZ-APU1', None, 25),
    ('01.01.02', 'Solado', 'Units', 10, OWN, 'ZZ-APU2', None, None),
    ('01.02', 'Varios', None, None, None, None, None, None),
    ('01.02.01', 'Limpieza final', 'Units', 1, FULL, None, 150, None),
]
#: (Id, nombre, días, comienzo, fin, predecesoras, nivel, qué es, ítem)
SCHEDULE = [
    (1, 'Obra ZZ', 6, 6, 13, None, 1, None, None),
    (2, 'Losa de patio', 3, 6, 8, None, 2, 'Partida', '01.01.01'),
    (3, 'Solado', 2, 9, 10, '2', 2, 'Partida', '01.01.02'),
    (4, 'Limpieza final', 1, 13, 13, '3', 2, 'Partida', '01.02.01'),
]


class BookCommon(CardsCommon):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.env['decimal.precision'].search([('name', '=', 'Product Price')]).digits = 4
        cls.order.order_line.unlink()
        cls.order.construction_schedule_data = False

    def _book(self, tree=TREE, old=False, loose=True, prices=None, schedule=SCHEDULE, extra=()):
        """El libro, con datos inventados. ``old``: sin las columnas del paquete 32."""
        book = openpyxl.Workbook()
        book.remove(book.active)

        def sheet(name, *rows, note=True):
            page = book.create_sheet(name)
            if note:
                page.append([name])
            for row in rows:
                page.append(list(row))
        sheet('OBRA', ('Obra', 'Otra obra ZZ'), ('Cliente', 'Otro cliente ZZ'), ('Utilidad %', 0),
              ('Margen por defecto %', 0), ('Inicio de la obra', datetime(2026, 7, 6)))
        price = dict({'ZZ-CEM': 21, 'ZZ-ALA': 5, 'ZZ-MEZ': 25, 'ZZ-OPE': 20}, **(prices or {}))
        kinds = {'ZZ-MEZ': 'Equipo', 'ZZ-OPE': 'Mano de obra'}
        names = {'ZZ-CEM': 'Cemento ZZ (test)', 'ZZ-ALA': 'Alambre ZZ (test)',
                 'ZZ-MEZ': 'Mezcladora ZZ (test)', 'ZZ-OPE': 'Operario ZZ (test)'}
        sheet('INSUMOS', ('Código', 'Descripción', 'Tipo de insumo', 'Unidad', 'Precio sin IGV'),
              *[(code, names[code], kinds.get(code, 'Material'),
                 'Hours' if code in kinds else 'Units', cost) for code, cost in price.items()])
        new = [] if old else ['Rendimiento de equipos por día', 'APU base']
        rows = [('ZZ-APU1', 'Losa de patio', 'Units', 10, 8, *([100, 'ZZ-LOSA'] if new else [])),
                ('ZZ-APU2', 'Solado', 'Units', 20, 8, *([None, 'ZZ-NADA'] if new else []))]
        if loose:
            rows.append(('ZZ-APU3', 'Muro sin partida', 'Units', 40, 8))
        sheet('APU', ('Código', 'Descripción', 'Unidad', 'Rendimiento por día',
                      'Horas por jornada', *new), *rows)
        crew = [] if old else ['Cuadrilla con rendimiento de equipos']
        lines = [('ZZ-APU1', 'ZZ-OPE', 1, None, *[None for _x in crew]),
                 ('ZZ-APU1', 'ZZ-CEM', None, 0.5, *[None for _x in crew]),
                 # 1 máquina a 100 por día son 0.08 horas por unidad.
                 ('ZZ-APU1', 'ZZ-MEZ', None, 0.08, *[1 for _x in crew]),
                 ('ZZ-APU2', 'ZZ-OPE', 1, None), ('ZZ-APU2', 'ZZ-CEM', None, 0.2)]
        if loose:
            lines.append(('ZZ-APU3', 'ZZ-OPE', 2, None))
        sheet('APU_DETALLE', ('Código del APU', 'Código del insumo', 'Cuadrilla',
                              'Cantidad por unidad', *crew), *lines, *extra)
        if schedule:
            sheet('CRONOGRAMA', (), ('Id', 'Activo', 'Nombre', 'Duración', 'Comienzo', 'Fin',
                                     'Predecesoras', 'Nivel de esquema', 'Qué es',
                                     'Partida del catálogo', 'Confirmada', 'Ítem en PRESUPUESTO'),
                  *[(number, 'Sí', name, days, datetime(2026, 7, start), datetime(2026, 7, end), preds,
                     level, what, name + ' · Units · ' if what else None, 'Sí' if what else None,
                     item) for number, name, days, start, end, preds, level, what, item
                    in schedule])
        sheet('PRESUPUESTO', ('Ítem', 'Partida', 'Unidad', 'Metrado real', 'Modalidad',
                              'Código del APU', 'Costo unitario sin APU', 'Margen (%)'), *tree)
        output = BytesIO()
        book.save(output)
        return base64.b64encode(output.getvalue()).decode()

    @staticmethod
    def _counts(preview):
        return {tab['name']: (tab['new'], tab['change'], tab['same'], tab['rejected'])
                for tab in preview['tabs']}


@tagged('post_install', '-at_install')
class TestCrevalPackage32Book(BookCommon):

    def test_cr234_new_sheet_from_the_quotation(self):
        """El Presupuestador ve todo como nuevo; al confirmar nace la hoja y la
        cotización sigue sin líneas."""
        order = self.order.with_user(self.budgeter)
        action = order.action_construction_import_book()
        self.assertEqual((action['tag'], action['params']['has_sheet']),
                         ('construction_book_load', False))
        data = self._book()
        preview = order.construction_book_preview('libro.xlsx', data)
        self.assertFalse(preview['errors'])
        self.assertEqual(self._counts(preview), {
            'OBRA': (3, 0, 0, 2), 'CRONOGRAMA DE PROJECT': (4, 0, 0, 0),
            'PRESUPUESTO · partidas': (3, 0, 0, 0), 'ARMAR APU · fichas': (3, 0, 0, 0),
            'INSUMOS · precios': (4, 0, 0, 0)})
        self.assertIn('No se aplica: obra, cliente de OBRA, porque salen de la cotización.',
                      preview['notes'])
        self.assertFalse(self._document('sale'), 'La vista previa no escribe.')
        self.assertFalse(order.construction_schedule_data)
        action = order.construction_book_load('libro.xlsx', data)
        self.assertEqual(action['params']['spreadsheet_id'], self._document('sale').id)
        self.assertFalse(order.order_line)
        self.assertTrue(order.construction_schedule_data)
        self.assertTrue(order.action_construction_import_book()['params']['has_sheet'])
        with self.assertRaisesRegex(UserError, 'ya tiene su hoja'):
            order.construction_book_load('libro.xlsx', data)

    def test_cr234_wrong_books(self):
        """Los errores salen con su hoja, su fila y su motivo; otro archivo, no
        entra."""
        order = self.order.with_user(self.budgeter)
        data = self._book(extra=[('ZZ-NO', 'ZZ-CEM', None, 1)])
        preview = order.construction_book_preview('libro.xlsx', data)
        self.assertEqual([error[0] for error in preview['errors']], ['APU_DETALLE'])
        self.assertTrue(preview['errors'][0][1])
        self.assertFalse(preview['tabs'])
        with self.assertRaisesRegex(UserError, 'tiene errores'):
            order.construction_book_load('libro.xlsx', data)
        with self.assertRaisesRegex(UserError, 'no es el libro'):
            order.construction_book_preview('otro.xlsx', base64.b64encode(b'nada').decode())
        with self.assertRaisesRegex(UserError, 'xlsx'):
            order.construction_book_preview('libro.csv', data)

    def test_cr234_locked_and_not_allowed(self):
        """Con la cotización confirmada no se carga; tampoco quien no presupuesta."""
        data = self._book()
        self.order.with_user(self.budgeter).construction_book_load('libro.xlsx', data)
        document = self._document('sale')
        seller = self.env['res.users'].create({
            'name': 'Vendedor ZZ (test)', 'login': 'zz_vendedor_32',
            'group_ids': [(6, 0, [self.env.ref('sales_team.group_sale_salesman').id])]})
        with self.assertRaises(AccessError):
            self.order.with_user(seller).construction_book_preview('libro.xlsx', data)
        self.order.order_line = [(0, 0, {'product_id': self.cement.id, 'product_uom_qty': 1})]
        self.order.action_confirm()
        for call in (
                lambda: self.order.with_user(self.budgeter).action_construction_import_book(),
                lambda: self.order.with_user(self.budgeter).construction_book_preview('a.xlsx', data),
                lambda: document.with_user(self.budgeter).construction_excel_preview(
                    'libro.xlsx', data, {}),
                lambda: document.with_user(self.budgeter).construction_book_load(
                    'libro.xlsx', data, {})):
            with self.assertRaisesRegex(UserError, 'ya está confirmada'):
                call()

    def test_cr234_old_book_costs_the_same(self):
        """Un libro sin las columnas nuevas lleva la cantidad que trae."""
        Project = self.env['project.project']
        costs = []
        for old in (False, True):
            raw = base64.b64decode(self._book(old=old))
            book, errors = Project._construction_book_read(raw, self.order, self.project)
            self.assertFalse(errors)
            mixer = next(line for apu in book['apus'] for line in apu['lines']
                         if line['code'] == 'ZZ-MEZ')
            costs.append((mixer['equip_crew'], mixer['qty']))
        self.assertEqual(costs, [('1', ''), ('', '0.08')])


@tagged('post_install', '-at_install')
class TestCrevalPackage32BookScreen(BookCommon, HttpCase):

    def _check_sheet(self, name, login):
        self.browser_js(
            '/web/tests?headless&loglevel=2&preset=desktop&timeout=120000'
            '&filter=@al_construction_planner_spreadsheet/sheet/%s' % name,
            '', '', login=login, timeout=300, success_signal='[HOOT] Test suite succeeded')

    def _file(self, name, data):
        self.env['ir.attachment'].create({'name': name, 'datas': data, 'public': True})

    @no_retry
    def test_cr234_book_in_both_sheets(self):
        """La hoja cargada cuesta lo que el libro, la segunda carga no cambia
        nada, un metrado cambiado es un cambio y lo propio se conserva. En la
        obra entran fechas, fichas y precios, y no nace ningún plan."""
        order = self.order.with_user(self.budgeter)
        order.construction_book_load('libro.xlsx', self._book())
        document = self._document('sale')
        self.assertEqual(self.order.construction_budget_sheet_state, 'pending',
                         'Lo cargado aún no está en la cotización.')
        document.name = 'Libro ZZ presupuesto'
        self._file('ZZ igual.xlsx', self._book())
        self._file('ZZ metrado.xlsx', self._book(tree=[
            (*row[:3], 90, *row[4:]) if row[0] == '01.01.01' else row for row in TREE]))
        self._check_sheet('book_budget', self.budgeter.login)
        self.assertFalse(self.order.order_line, 'La cotización no cambia al cargar.')
        self.assertTrue(self.env['documents.document'].search_count([
            ('construction_source_id', '=', document.id)]), 'Una versión antes de cargar.')
        wizard = self._last_wizard().with_user(self.budgeter)
        self.assertTrue(wizard.can_send, wizard.preview_html)
        wizard.accept_warnings = True
        wizard.action_import()
        lines = {line.construction_budget_item: line for line in self.order.order_line
                 if not line.display_type}
        self.assertEqual(sorted(lines), ['01.01.01', '01.01.02', '01.01.03', '01.02.01'])
        self.assertEqual(self.order.construction_budget_sheet_state, 'passed')
        self.assertEqual(lines['01.01.01'].product_uom_qty, 90)
        # 16 de mano de obra, 10.5 de material y 2 de equipos, más 25 %.
        self.assertAlmostEqual(lines['01.01.01'].price_unit, 35.625)
        # El mismo precio que muestra la hoja, con el costo en céntimos.
        self.assertAlmostEqual(lines['01.02.01'].price_unit, 353.125)

        self.order.action_confirm()
        self.project.construction_sale_order_id = self.order
        self.project.with_user(self.site_user).action_construction_open_plan_sheet()
        self._document('plan').name = 'Libro ZZ obra'
        self._file('ZZ obra.xlsx', self._book(
            prices={'ZZ-CEM': 22}, tree=TREE + [
                ('01.02.02', 'Partida nueva', 'Units', 5, FULL, None, 40, None)]))
        plans = self.env['construction.resource.plan'].search_count([])
        self._check_sheet('book_plan', self.site_user.login)
        self.assertEqual(self.env['construction.resource.plan'].search_count([]), plans)
        self.assertEqual(lines['01.01.01'].product_uom_qty, 90, 'La venta no cambia.')

    @no_retry
    def test_cr235_menus(self):
        """Planificación de obra, Partidas y APU, con sus opciones, en las dos
        hojas de construcción y en ninguna otra."""
        self.order.with_user(self.budgeter).construction_book_load('libro.xlsx', self._book())
        self._document('sale').name = 'Menús ZZ presupuesto'
        self._check_sheet('menus', self.budgeter.login)
        self._document('sale').name = 'Menús ZZ revisada'
        self.order.action_confirm()
        self.project.construction_sale_order_id = self.order
        self.project.with_user(self.site_user).action_construction_open_plan_sheet()
        self._document('plan').name = 'Menús ZZ obra'
        self._check_sheet('menus', self.site_user.login)
