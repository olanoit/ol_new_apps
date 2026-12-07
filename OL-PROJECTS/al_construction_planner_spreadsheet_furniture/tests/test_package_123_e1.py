# -*- coding: utf-8 -*-
"""Paquete 1.23, entrega 1: configuración regional de las dos hojas (M123-01)
y ruta de INICIO con Validar (M123-02). El envío por Oficina Técnica
(M123-08) está en ``test_worksheet_v18``. Datos ficticios."""
import json

from odoo.tests import HttpCase, TransactionCase, tagged

from .test_package_117_e3b import SaleSheetCommon

PLANNER_GROUPS = [
    'base.group_user', 'documents.group_documents_user',
    'al_construction_planner.group_planner_plan_approver',
    'al_construction_planner.group_planner_exec_approver',
    'al_construction_planner.group_planner_revenue',
    'al_construction_planner.group_planner_project_head',
]


def technical_office_user(env, login):
    """Usuario de Oficina Técnica sin «Planificación de obra: administración»."""
    groups = list(PLANNER_GROUPS)
    if env.ref('al_construction_planner_approvals.group_planner_technical_office',
               raise_if_not_found=False):
        groups.append('al_construction_planner_approvals.group_planner_technical_office')
    return env['res.users'].create({
        'name': 'Oficina técnica (%s)' % login, 'login': login, 'password': login,
        'company_id': env.company.id, 'company_ids': [(6, 0, env.company.ids)],
        'group_ids': [(6, 0, [env.ref(group).id for group in groups])]})


def peru_locale(env):
    """Español (PE) activo y en el contacto de la compañía: fecha dd/mm/aaaa,
    decimal «.» y miles «,»."""
    lang = env['res.lang'].with_context(active_test=False).search([('code', '=', 'es_PE')])
    if not lang:
        lang = env['res.lang'].create({
            'name': 'Spanish (PE) / Español (PE)', 'code': 'es_PE', 'iso_code': 'es_PE',
            'url_code': 'es_PE', 'date_format': '%d/%m/%Y', 'decimal_point': '.',
            'thousands_sep': ','})
    lang.write({'active': True, 'date_format': '%d/%m/%Y', 'decimal_point': '.',
                'thousands_sep': ','})
    env.company.construction_sheet_lang_id = lang
    return lang


@tagged('post_install', '-at_install')
class TestPackage123Sheets(SaleSheetCommon, TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls._setup_quote()
        cls.lang = peru_locale(cls.env)
        cls.site = cls.env['project.project'].create({
            'name': 'Obra configuración regional (test 1.23)', 'is_construction_site': True,
            'construction_profile_id': cls.furniture.id, 'construction_spreadsheet_rows': 20})

    def test_both_sheets_take_the_company_locale(self):
        """M123-01: las dos hojas nacen con la configuración de la compañía,
        no con la de quien las crea."""
        user = technical_office_user(self.env, 'ot_m123_01')
        user.lang = 'en_US'
        sale_data = self.order._construction_sale_sheet_data(rows=10)
        planning_data = self.site.with_user(user)._construction_spreadsheet_data(10)
        for data in (sale_data, planning_data):
            locale = data['settings']['locale']
            self.assertEqual(locale['code'], 'es_PE')
            self.assertEqual(locale['dateFormat'], 'dd/mm/yyyy')
            self.assertEqual(locale['decimalSeparator'], '.')
            self.assertEqual(locale['thousandsSeparator'], ',')
        # Sin parámetro: el idioma del contacto de la compañía.
        self.env.company.construction_sheet_lang_id = False
        self.env.company.partner_id.lang = 'es_PE'
        self.assertEqual(self.env.company._construction_sheet_locale()['code'], 'es_PE')

    def test_system_dates_are_dates(self):
        """M123-01, punto 3: el sistema escribe las fechas como número de fecha."""
        self.order.date_order = '2026-11-18 10:00:00'
        values = self.order._construction_sale_obra_values()
        self.assertEqual(values['Fecha de cotización'], '46344')
        data = self.order._construction_sale_sheet_data(rows=10)
        summary = next(s for s in data['sheets'] if s['name'] == 'RESUMEN VENTA')
        date_format = next(key for key, text in data['formats'].items() if text == 'dd/mm/yyyy')
        self.assertEqual(summary['formats']['B8'], int(date_format))
        planning = self.site._construction_spreadsheet_data(10)
        obra = next(s for s in planning['sheets'] if s['name'] == 'OBRA')
        planning_date = next(key for key, text in planning['formats'].items()
                             if text == 'dd/mm/yyyy')
        self.assertIn(int(planning_date), obra['formats'].values())

    def test_start_route_uses_known_functions(self):
        """M123-02, punto 1: «Qué falta» sin funciones que la hoja no tiene."""
        planning = self.site._construction_spreadsheet_data(10)
        start = next(s for s in planning['sheets'] if s['name'] == 'INICIO')['cells']
        text = json.dumps(start)
        self.assertNotIn('TAKE(', text)
        self.assertIn('CHOOSEROWS(FILTER(', start['E14'])
        # Punto 2: ACABADOS DE OBRA vacía queda en «Falta».
        self.assertIn('COUNTIF(\'ACABADOS DE OBRA\'!$A$2:$A$61,"?*")>0', start['D13'])
        sale = self.order._construction_sale_sheet_data(rows=10)
        sale_start = next(s for s in sale['sheets'] if s['name'] == 'INICIO')['cells']
        for row, name in ((16, 'ACABADOS'), (17, 'PRECIOS'), (18, 'METRADO')):
            self.assertIn('COUNTIF(', sale_start['D%s' % row])
            self.assertIn('%s está vacía' % name, sale_start['E%s' % row])

    def test_validate_reports_what_start_marks_missing(self):
        """M123-02, punto 4: Validar escribe lo que INICIO marca «Falta»."""
        self.site.action_construction_open_spreadsheet()
        document = self.env['documents.document'].search(
            [('construction_project_id', '=', self.site.id)])
        sheets = {
            'ACABADOS DE OBRA': [
                ['Código del cliente (calc.)', 'Descripción (calc.)', 'Tipo de acabado (calc.)',
                 'Material de referencia (calc.)', 'Grupo de categoría', 'Categoría', 'Tablero'],
                ['STD', 'Estándar blanco', 'Color', 'Melamina blanca', '', '', '']],
            'TIPOLOGIAS': [['code', '#En la obra (calc.)', '#Módulos (calc.)'], ['C07', 6, 0]],
            'ARBOL': [['typology', '#Módulos (calc.)'], ['X99', 'Falta']],
            'BOM': [['product_name']],
            'TARIFAS': [['activity']],
        }
        issues = {(sheet, row, column): (message, kind) for sheet, row, column, message, kind
                  in document._construction_route_issues(sheets)}
        self.assertEqual(issues[('ACABADOS DE OBRA', 2, 'Tablero')][1], 'error')
        self.assertIn('STD sin tablero', issues[('ACABADOS DE OBRA', 2, 'Tablero')][0])
        self.assertIn('C07 sin módulos', issues[('TIPOLOGIAS', 2, 'Módulos (calc.)')][0])
        self.assertIn('X99', issues[('ARBOL', 2, 'Tipología')][0])
        self.assertEqual(issues[('TIPOLOGIAS', 2, 'Módulos (calc.)')][1], 'error')
        # Pestaña vacía: aviso; el paso de INICIO sigue en «Falta».
        self.assertEqual(issues[('BOM', '', '')][1], 'warning')
        self.assertEqual(issues[('TARIFAS', '', '')][1], 'warning')


@tagged('post_install', '-at_install')
class TestPackage123Tour(HttpCase):
    """M123-01 y M123-02 en el navegador, con Oficina Técnica: fechas dd/mm,
    INICIO sin #NAME? y la validación que vence al cambiar la hoja."""

    def test_dates_route_and_stale_validation(self):
        peru_locale(self.env)
        user = technical_office_user(self.env, 'ot_m123_tour')
        user.lang = 'en_US'
        site = self.env['project.project'].create({
            'name': 'Obra ruta de INICIO (test 1.23)', 'is_construction_site': True,
            'construction_spreadsheet_rows': 20, 'user_id': user.id})
        site.action_construction_open_spreadsheet()
        document = self.env['documents.document'].search(
            [('construction_project_id', '=', site.id)])
        document.sudo().owner_id = user
        self.start_tour('/odoo', 'al_construction_package_123_e1', login=user.login)
