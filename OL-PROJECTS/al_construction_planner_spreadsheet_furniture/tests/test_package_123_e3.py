# -*- coding: utf-8 -*-
"""Paquete 1.23, entrega 3: costo con tableros (M123-06), datos de la obra
desde la venta (M123-09), informe (M123-10), paneles y cifras (M123-11),
diálogos y menús (M123-12) y menú Archivo (M123-14). Datos ficticios."""
import json
import re

from lxml import etree

from odoo.tests import HttpCase, TransactionCase, tagged

from .test_package_117_e3b import SaleSheetCommon, _summary
from .test_package_123_e1 import technical_office_user


def _sheet(data, name):
    return next(sheet for sheet in data['sheets'] if sheet['name'] == name)


@tagged('post_install', '-at_install')
class TestPackage123Sale(SaleSheetCommon, TransactionCase):
    """M123-09 a M123-12 en la hoja de venta y la cotización."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls._setup_quote()
        cls.order.order_line.unlink()
        cls.env.company.construction_sale_partida_product_id = cls.env['product.product'].create(
            {'name': 'Mobiliario por partida (test 1.23)', 'type': 'service', 'list_price': 1})
        action = cls.order.action_construction_open_spreadsheet()
        cls.document = cls.env['documents.document'].browse(action['params']['spreadsheet_id'])

    def test_project_comes_from_site_name(self):
        """M123-09, puntos 1 a 4."""
        self.order.write({'construction_site_name': 'ZZ Obra 1.23', 'client_order_ref': 'ZZ123'})
        self.contact.write({'street': 'Jr. Monte Carmelo 551', 'street2': '', 'city': ''})
        values = self.order._construction_sale_obra_values()
        self.assertEqual(values['Proyecto'], 'ZZ Obra 1.23')
        self.assertEqual(values['Código de obra'], 'ZZ123')
        self.assertNotIn(', ,', values['Ubicación'])
        self.assertFalse(values['Ubicación'].endswith(','))
        # Pasar el resumen escribe el Nombre de la obra, no la referencia.
        self.order.construction_sale_pass(_summary(obra={'Proyecto': 'ZZ Obra escrita'}))
        self.assertEqual(self.order.construction_site_name, 'ZZ Obra escrita')
        self.assertEqual(self.order.client_order_ref, 'ZZ123')
        # Sin código, la vista previa avisa.
        self.order.client_order_ref = False
        preview = self.order.construction_sale_pass_preview(_summary())
        self.assertTrue(any('código de obra' in text for text in preview['warnings']))

    def test_automatic_site_code(self):
        """Paquete 21 de CREVAL, CR-164, punto 8: la hoja lee el código de la venta."""
        self.order.company_id.construction_code_auto = True
        self.order.client_order_ref = 'OS-4567'
        self.assertNotEqual(
            self.order._construction_sale_obra_values()['Código de obra'], 'OS-4567')
        self.assertEqual(self.order._construction_sale_obra_values()['Código de obra'],
                         self.order._construction_code_for_site())

    def test_phase_follows_confirmation(self):
        """M123-09, punto 5: INICIO › Fase de la hoja dice «Venta confirmada»."""
        self.document.construction_sale_phase = 'awarded'
        data = json.loads(self.document._get_spreadsheet_serialized_snapshot())
        start = _sheet(data, 'INICIO')['cells']['B7']
        self.assertEqual(start if isinstance(start, str) else start['content'],
                         'Venta confirmada')

    def test_stale_snapshot_after_rebuild_is_ignored(self):
        """Hoja rehecha en el servidor: la instantánea de la pestaña que la
        tenía abierta (revisión borrada) no la pisa; la de una sesión nueva sí."""
        document = self.document
        document.dispatch_spreadsheet_message({
            'type': 'REMOTE_REVISION', 'serverRevisionId': 'START_REVISION',
            'nextRevisionId': 'rev-before', 'commands': [], 'clientId': 'zz'})
        document._delete_collaborative_data()
        self.assertFalse(document._snapshot_spreadsheet(
            'rev-before', 'snap-old', {'revisionId': 'snap-old', 'sheets': []}))
        self.assertFalse(document.spreadsheet_snapshot)
        self.assertTrue(document._snapshot_spreadsheet(
            'START_REVISION', 'snap-new', {'revisionId': 'snap-new', 'sheets': []}))

    def test_report_date_header_and_total(self):
        """M123-10: fecha dd/mm/aaaa, tipología arriba con su total y ductos por piso."""
        summary = _summary(
            obra={'Cliente': 'Inmobiliaria', 'Fecha de cotización': '46344'},
            building=[{'typology': 'D01', 'unit_type': 'Ducto', 'from': '2', 'to': '7'}],
            typologies=[
                {'code': 'C07', 'partida': 'Cocina', 'name': 'COCINA 07', 'price': 3168.80,
                 'spaces': 6, 'departments': '201 al 701 (posición 01)',
                 'lines': [{'name': 'Mueble bajo', 'description': 'Mueble bajo: estructura R04 (x)',
                            'structure': 'R04', 'fronts': 'R02', 'qty': 2, 'uom': 'ML',
                            'price': 100, 'subtotal': 200}]},
                {'code': 'D01', 'partida': 'Ducto', 'name': 'DUCTO', 'price': 100, 'spaces': 6,
                 'departments': '290 al 790 (posición 90)', 'lines': []}])
        self.assertEqual(self.order._construction_report_date('46344'), '18/11/2026')
        view = self.order._construction_report_typologies(summary)
        self.assertTrue(view['C07']['header'].startswith('C07 · COCINA 07 · DPTO: 201 al 701'))
        self.assertIn('= ', view['C07']['total'])
        self.assertIn('19,012.80', view['C07']['total'].replace('\xa0', ''))
        self.assertEqual(view['C07']['lines'][0]['description'], 'Mueble bajo (R04 + R02)')
        self.assertIn('Pisos 2 al 7', view['D01']['header'])
        self.order.construction_sale_pass(summary)
        html, _kind = self.env['ir.actions.report']._render_qweb_html(
            'al_construction_planner_spreadsheet_furniture.report_sale_sheet_quotation',
            self.order.ids)
        text = html.decode()
        self.assertIn('18/11/2026', text)
        self.assertLess(text.index('C07 · COCINA 07'), text.index('Mueble bajo (R04 + R02)'))

    def test_panes_and_numbers(self):
        """M123-11: paneles de la venta y cifras del diálogo con formato."""
        data = json.loads(self.document.with_context(bin_size=False).spreadsheet_data)
        widths = {}
        for name in ('EDIFICIO', 'TARIFARIO', 'PRECIOS', 'METRADO', 'ACABADOS'):
            sheet = _sheet(data, name)
            frozen = sheet['panes']['xSplit']
            widths[name] = sum(sheet['cols'][str(i)]['size'] for i in range(frozen))
        # 40 % de 1 366 px a 125 % (1 093 px de pantalla).
        for name, width in widths.items():
            self.assertLessEqual(width, 437, name)
        self.order.construction_sale_pass(_summary())
        preview = self.order.construction_sale_pass_preview(_summary())
        self.assertIn(',', preview['order_total_text'])
        self.assertTrue(all('price_text' in line for line in preview['lines']))

    def test_dialogs(self):
        """M123-12: versión de «Ampliar filas», CONTROL sin datos y botones."""
        self.document.construction_sale_add_rows({'other': {}})
        reasons = self.env['documents.document'].search(
            [('construction_source_id', '=', self.document.id)]).mapped(
            'construction_version_reason')
        self.assertTrue(any('Antes de ampliar filas' in name for name in reasons), reasons)
        self.assertEqual(self.order.construction_quote_sheet_kind, 'furniture')
        arch = self.env['sale.order'].get_views([(False, 'form')])['views']['form']['arch']
        tree = etree.fromstring(arch)
        labels = [node.get('string') for node in tree.xpath(
            "//button[@name='action_construction_open_budget_sheet']")]
        self.assertIn('Hoja de venta', labels)


@tagged('post_install', '-at_install')
class TestPackage123Planning(TransactionCase):
    """M123-06, M123-11, M123-12 y M123-14 en la plantilla de planificación."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.site = cls.env['project.project'].create({
            'name': 'Obra costo con tableros (test 1.23)', 'is_construction_site': True,
            'construction_spreadsheet_rows': 20})
        cls.data = cls.site._construction_spreadsheet_data(20)

    def test_boards_enter_the_cost(self):
        pieces = _sheet(self.data, 'PIEZAS')['cells']
        headers = {value: ref for ref, value in pieces.items() if re.fullmatch(r'[A-Z]+1', ref)}
        for header in ('Planchas (calc.)', 'Costo de tableros (calc.)', 'Costo en la obra (calc.)'):
            self.assertIn(header, headers)
        boards = pieces[headers['Planchas (calc.)'][:-1] + '2']
        self.assertIn('REFERENCIAS!$K$3:$Y$', boards)
        self.assertIn('sin m² útiles', boards)
        self.assertEqual(_sheet(self.data, 'REFERENCIAS')['cells']['Y2'], 'm² útiles por unidad')
        typologies = json.dumps(_sheet(self.data, 'TIPOLOGIAS')['cells'])
        self.assertIn('PIEZAS', typologies)
        start = json.dumps(_sheet(self.data, 'INICIO')['cells'], ensure_ascii=False)
        self.assertIn('sin m² útiles', start)
        card = _sheet(self.data, 'FICHA')['cells']
        self.assertEqual(card['F4'], 'Mano de obra')
        self.assertIn('G', card['B21'])
        self.assertTrue(card['B7'].endswith('&""'))

    def test_panes(self):
        for name, freeze in (('BOM', 2), ('PIEZAS', 2)):
            self.assertEqual(_sheet(self.data, name)['panes']['xSplit'], freeze)
        self.assertEqual(_sheet(self.data, 'PROGRAMA')['panes'], {'xSplit': 1, 'ySplit': 0})
        control = _sheet(self.data, 'CONTROL')['cells']
        self.assertIn('Envíe la hoja al planificador para comparar', control['B3'])

    def test_file_menu_metadata(self):
        """M123-14: la hoja dice si quien la abre es administración."""
        self.site.action_construction_open_spreadsheet()
        document = self.env['documents.document'].search(
            [('construction_project_id', '=', self.site.id)])
        user = technical_office_user(self.env, 'ot_m123_14')
        document.sudo().owner_id = user
        self.assertFalse(document.with_user(user)._get_spreadsheet_metadata()[
            'construction_planner_admin'])
        self.assertTrue(document._get_spreadsheet_metadata()['construction_planner_admin'])


@tagged('post_install', '-at_install')
class TestPackage123E3Tour(HttpCase):
    """M123-06, M123-12 y M123-14 en el navegador: Oficina Técnica y administración."""

    def test_planning_sheet(self):
        user = technical_office_user(self.env, 'ot_m123_e3')
        self.env['product.product'].create([
            {'name': 'MELAMINA PRUEBA 18 MM', 'default_code': 'TAB1231', 'type': 'consu',
             'standard_price': 200.0, 'construction_board_m2': 4.0},
            {'name': 'MELAMINA SIN DATO 18 MM', 'default_code': 'TAB1232', 'type': 'consu',
             'standard_price': 150.0}])
        site = self.env['project.project'].create({
            'name': 'Obra menú y tableros (test 1.23)', 'is_construction_site': True,
            'construction_spreadsheet_rows': 20, 'user_id': user.id})
        site.action_construction_open_spreadsheet()
        document = self.env['documents.document'].search(
            [('construction_project_id', '=', site.id)])
        document.sudo().owner_id = user
        self.start_tour('/odoo', 'al_construction_package_123_e3', login=user.login)
        self.start_tour('/odoo', 'al_construction_package_123_e3_admin', login='admin')
