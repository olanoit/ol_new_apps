# -*- coding: utf-8 -*-
"""Paquete 1.23, entrega 2: M123-03 (Validar completo) y M123-04 (pegado por
bloques y filas con fórmulas). Datos ficticios."""
from odoo.tests import HttpCase, TransactionCase, tagged

from ..models.sale_sheet import OBRA_ROWS, SALE_COLUMNS
from .test_package_117_e3b import SaleSheetCommon
from .test_package_123_e1 import technical_office_user
from .test_worksheet_v18 import TestWorksheetV18


def _sale_rows(name, records):
    columns = [column[0] for column in SALE_COLUMNS[name]]
    return [columns] + [[record.get(key, '') for key in columns] for record in records]


@tagged('post_install', '-at_install')
class TestPackage123SaleValidate(SaleSheetCommon, TransactionCase):
    """M123-03, punto 1: los nueve casos negativos de la hoja de venta."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls._setup_quote()

    def test_negative_cases_are_errors(self):
        user = technical_office_user(self.env, 'ot_m123_03')
        action = self.order.action_construction_open_spreadsheet()
        document = self.env['documents.document'].browse(
            action['params']['spreadsheet_id']).with_user(user)
        obra = {'Proyecto': 'Edificio', 'Cliente': 'Inmobiliaria', 'Código de cotización': 'S1',
                'Departamentos según el plano': 'dieciocho', 'Inicio': 'el lunes',
                'Adelanto %': 150, 'Descuento comercial': -5}
        sheets = {'OBRA': [['Dato', 'Valor']] + [[name, obra.get(name, '')]
                                                 for name in OBRA_ROWS]}
        issues = document._construction_validate_sale(sheets)
        found = {(sheet, row) for sheet, row, _col, _msg, kind in issues if kind == 'error'}
        obra_row = {name: index for index, name in enumerate(OBRA_ROWS, start=2)}
        for name in ('Departamentos según el plano', 'Inicio', 'Adelanto %',
                     'Descuento comercial'):
            self.assertIn(('OBRA', obra_row[name]), found, name)
        # Fin anterior al inicio (fechas como número).
        obra.update({'Inicio': 46400, 'Fin': 46300, 'Departamentos según el plano': 18,
                     'Adelanto %': 30, 'Descuento comercial': 0})
        sheets['OBRA'] = [['Dato', 'Valor']] + [[name, obra.get(name, '')] for name in OBRA_ROWS]
        sheets['EDIFICIO'] = _sale_rows('EDIFICIO', [
            {'floor_from': 7, 'floor_to': 2, 'space': 'Cocina', 'typology': 'C01'},
            # Con Agrupador y sin pisos: no hereda, como «Piso desde usado (calc.)».
            {'group': 'Torre B', 'space': 'Cocina', 'typology': 'C02'}])
        sheets['METRADO'] = _sale_rows('METRADO', [
            {'typology': 'C01', 'detail': -2}, {'typology': 'C01', 'plan': 'dos'}])
        issues = document._construction_validate_sale(sheets)
        errors = {(sheet, row, column): message
                  for sheet, row, column, message, kind in issues if kind == 'error'}
        self.assertIn('anterior al inicio', errors[('OBRA', obra_row['Fin'], 'Valor')])
        self.assertIn('menor que el piso desde', errors[('EDIFICIO', 2, 'Piso hasta')])
        self.assertIn('no tiene pisos', errors[('EDIFICIO', 3, 'Piso desde')])
        self.assertIn('menor que 0', errors[('METRADO', 2, 'Medida del detalle')])
        self.assertIn('«dos» no es un número', errors[('METRADO', 3, 'Medida del plano')])
        # Fila sin Agrupador, pisos ni posición: hereda los de arriba, como la hoja.
        sheets['EDIFICIO'] = _sale_rows('EDIFICIO', [
            {'floor_from': 2, 'floor_to': 5, 'position': '01', 'space': 'Cocina',
             'typology': 'C01'},
            {'space': 'Closet dormitorio principal', 'typology': 'CL01'},
            {'space': ''}, {'space': 'Baño principal', 'typology': 'B01'}])
        building = {(sheet, row) for sheet, row, _column, _message, kind
                    in document._construction_validate_sale(sheets) if kind == 'error'}
        self.assertNotIn(('EDIFICIO', 3), building, 'hereda los pisos de la fila 2')
        self.assertIn(('EDIFICIO', 5), building, 'una fila sin ambiente corta la herencia')


@tagged('post_install', '-at_install')
class TestPackage123BomProducts(TestWorksheetV18):
    """M123-03, puntos 2 y 3: BOM con un producto que la hoja no reconoce y la
    casilla «Crear los productos que no existen»."""

    def test_unknown_bom_product_blocks_and_box_is_off(self):
        self.site.action_construction_open_spreadsheet()
        document = self.env['documents.document'].search(
            [('construction_project_id', '=', self.site.id)])
        sheets = self._sheets()
        keys = sheets['BOM'][0]
        sheets['BOM'].append(['' for _key in keys])
        row = sheets['BOM'][-1]
        values = {'Tipología': 'COCINA 04', 'Módulo': 'MB01',
                  'Código del producto': 'TORNILLOS 4X50 SIN CODIGO', 'Cantidad': 8,
                  'Etapa de consumo': '1.2 Armado'}
        for header, value in values.items():
            row[keys.index(header)] = value
        result = document.action_construction_validate(sheets)
        errors = [line for line in result['rows'] if line[4] == 'Error']
        self.assertTrue(any(line[0] == 'BOM' and line[1] == len(sheets['BOM'])
                            and 'El producto TORNILLOS 4X50 SIN CODIGO no existe ni está en '
                                'PRODUCTOS NUEVOS.' == line[3] for line in errors), errors)
        # El envío: la casilla viene desmarcada y PRODUCTOS NUEVOS se crea igual.
        action = document.action_construction_send_to_planner(self._sheets())
        wizard = self.env['construction.master.import.wizard'].browse(action['res_id'])
        self.assertFalse(wizard.create_missing_products)
        data = wizard._analyze()
        self.assertEqual([vals['name'] for vals in data['products_to_create'].values()],
                         ['Tablero melamínico capri 18 mm (test v18h)'])
        self.assertNotIn('Productos que se crearán', str(wizard.preview_html))
        wizard.create_missing_products = True
        self.assertIn('Tablero melamínico capri 18 mm (test v18h)', str(wizard.preview_html))


@tagged('post_install', '-at_install')
class TestPackage123PasteTour(HttpCase):
    """M123-04 en el navegador, con Oficina Técnica."""

    def test_paste_grows_the_sheet(self):
        user = technical_office_user(self.env, 'ot_m123_04')
        site = self.env['project.project'].create({
            'name': 'Obra pegado por bloques (test 1.23)', 'is_construction_site': True,
            'construction_spreadsheet_rows': 20, 'user_id': user.id})
        site.action_construction_open_spreadsheet()
        document = self.env['documents.document'].search(
            [('construction_project_id', '=', site.id)])
        document.sudo().owner_id = user
        self.assertEqual(document.construction_sheet_rows, 20)
        self.start_tour('/odoo', 'al_construction_package_123_e2', login=user.login)
        # El bloque pide 31 filas de datos (desde la 2): se amplía a 31 × 1,1.
        self.assertEqual(document.construction_sheet_rows, 35)
        versions = self.env['documents.document'].search(
            [('construction_source_id', '=', document.id)])
        self.assertIn('Antes de pegar 30 filas en BOM',
                      ' '.join(versions.mapped('construction_version_reason')))


@tagged('post_install', '-at_install')
class TestPackage123PickTour(HttpCase):
    """M123-05 en el navegador, con Oficina Técnica."""

    def test_product_and_category_formats(self):
        user = technical_office_user(self.env, 'ot_m123_05')
        self.env['product.product'].create({
            'name': 'TORNILLOS 4X50 LECCO', 'default_code': '3105983', 'type': 'consu',
            'standard_price': 0.08})
        site = self.env['project.project'].create({
            'name': 'Obra producto por nombre (test 1.23)', 'is_construction_site': True,
            'construction_spreadsheet_rows': 20, 'user_id': user.id})
        site.action_construction_open_spreadsheet()
        document = self.env['documents.document'].search(
            [('construction_project_id', '=', site.id)])
        document.sudo().owner_id = user
        self.start_tour('/odoo', 'al_construction_package_123_e2_pick', login=user.login)


@tagged('post_install', '-at_install')
class TestPackage123RestoreTour(SaleSheetCommon, HttpCase):
    """M123-07 en el navegador, con Oficina Técnica."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        # Los tiempos del recorrido son para 300 filas (la compañía nace con 600).
        cls.env.company.construction_worksheet_rows = 300
        cls._setup_quote()

    def test_restore_keeps_measures(self):
        user = technical_office_user(self.env, 'ot_m123_07')
        self.env.ref('sales_team.group_sale_salesman_all_leads').user_ids |= user
        action = self.order.action_construction_open_spreadsheet()
        document = self.env['documents.document'].browse(action['params']['spreadsheet_id'])
        document.sudo().owner_id = user
        self.start_tour('/odoo', 'al_construction_package_123_e2_restore', login=user.login)
