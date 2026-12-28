# -*- coding: utf-8 -*-
"""Paquete 30 de CREVAL, primera entrega (CR-215 a CR-220), con la obra ZZ-SEDE y
quien cotiza, sin derechos de administrador."""
import base64
import io
import json

from odoo.exceptions import UserError
from odoo.tests import HttpCase, no_retry, tagged

from .sede_common import SEDE, SedeCommon

FULL = 'Contrata a todo costo'
OWN = 'Personal propio'


class Package30Common(SedeCommon):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.company = cls.env.company
        cls.category = cls.env['product.category'].create({'name': 'Contratas ZZ (test)'})
        cls.child = cls.env['product.category'].create({
            'name': 'Eléctricas ZZ (test)', 'parent_id': cls.category.id})
        cls.services = cls.env['product.product'].create([
            {'name': name, 'default_code': code, 'type': 'service', 'categ_id': categ.id}
            for name, code, categ in (
                ('Contrata de pisos ZZ', 'ZZ-PIS', cls.category),
                ('Contrata de tableros ZZ', 'ZZ-TAB', cls.child))])
        cls.other = cls.env['product.product'].create({
            'name': 'Movilidad ZZ', 'default_code': 'ZZ-MOV', 'type': 'service'})

    def _wizard(self, **values):
        return self.env['construction.budget.book.wizard'].with_user(self.budgeter).create(
            dict({'sale_order_id': self.order.id}, **values))

    def _send_budget(self, sheets=None, accept=True):
        """Pasa la hoja a la cotización: el asistente."""
        if not self._document('sale'):
            self.order.with_user(self.budgeter).action_construction_open_budget_sheet()
        document = self._document('sale').with_user(self.budgeter)
        result = document.action_construction_send_to_planner(
            sheets or self._sede_sheets(), 'budget')
        wizard = document.env['construction.budget.book.wizard'].browse(result['res_id'])
        if accept:
            self.assertTrue(wizard.can_send, wizard.preview_html)
            wizard.accept_warnings = True
            wizard.action_import()
        return wizard

    def _line(self, item):
        return self.order.order_line.filtered(lambda l: l.construction_budget_item == item)

    def _rows(self, sold=True):
        return {row['item']: row for row in self.env['project.project'].with_context(
            construction_with_library=True)._construction_budget_rows(
                self.order, self.project, sold=sold)['PRESUPUESTO'] if row.get('item')}


@tagged('post_install', '-at_install')
class TestCrevalPackage30(Package30Common):

    # CR-215
    def test_cr215_without_file(self):
        wizard = self._wizard()
        action = wizard.action_download_template()
        self.assertEqual(action['type'], 'ir.actions.act_url')
        result = wizard.action_preview()
        self.assertEqual((result['res_id'], wizard.file_missing, wizard.state),
                         (wizard.id, True, 'upload'))
        with self.assertRaises(UserError):
            wizard.action_import()

    # CR-216
    def _template(self):
        from openpyxl import load_workbook
        return load_workbook(io.BytesIO(self._wizard()._template_workbook()))

    def _read(self, book):
        output = io.BytesIO()
        book.save(output)
        return self._wizard(file=base64.b64encode(output.getvalue()), filename='libro.xlsx')

    def test_cr216_template(self):
        self.company.write({'construction_budget_overhead_pct': 8,
                            'construction_budget_profit_pct': 7})
        partida = self._catalog()
        book = self._template()
        self.assertEqual(book.sheetnames, [
            'INSTRUCCIONES', 'OBRA', 'INSUMOS', 'APU', 'APU_DETALLE', 'PRESUPUESTO', 'RESUMEN',
            'EJEMPLO', 'LISTAS'])
        lists = [cell.value for cell in book['LISTAS']['R'][1:] if cell.value]
        approved = self.env['construction.partida'].search_count([
            ('state', '=', 'approved'), ('company_id', '=', self.company.id)])
        self.assertEqual(len(lists), approved)
        self.assertTrue(any(text.endswith('· %s' % partida.code) for text in lists))
        sheet = book['PRESUPUESTO']
        rules = {str(rule.sqref): rule for rule in sheet.data_validations.dataValidation}
        self.assertTrue(rules['M8:M307'].formula1.endswith('$R$%s' % (approved + 1)))
        self.assertIn('$R$%s' % (approved + 1), sheet['AA8'].value)
        # Criterio 4: fuera de la lista, Excel no la acepta.
        for zone in ('C8:C307', 'E8:E307'):
            self.assertEqual((rules[zone].errorStyle, rules[zone].showErrorMessage), ('stop', True))
        obra = {row[0].value: row[1].value for row in book['OBRA'].iter_rows()}
        self.assertEqual((obra['Gastos generales %'], obra['Utilidad %']), (8, 7))
        warning = next(rule for rule in book['OBRA'].data_validations.dataValidation
                       if rule.type == 'custom')
        self.assertEqual(warning.errorStyle, 'warning')

    def test_cr216_empty_template(self):
        """Criterio 2: recién descargada, ni partidas ni filas sueltas."""
        parsed, errors, _warnings = self._read(self._template())._parse()
        self.assertFalse(parsed['partidas'] or parsed['apus'] or parsed['insumos'])
        self.assertFalse([error for error in errors if error[1]], errors)

    def test_cr216_filled_template(self):
        book = self._template()
        sheet = book['PRESUPUESTO']
        for row, values in enumerate((
                {'A': '01', 'B': 'Arquitectura ZZ'}, {'A': '01.01', 'B': 'Muros ZZ'},
                {'A': '01.01.01', 'B': 'Muro ZZ', 'C': 'm²', 'D': 10, 'E': OWN, 'G': 12.5},
                {'A': '01.01.02', 'B': 'Piso ZZ', 'C': 'm²', 'D': 4, 'E': FULL, 'G': 30}), start=8):
            for letter, value in values.items():
                sheet['%s%s' % (letter, row)] = value
        wizard = self._read(book)
        parsed, errors, _warnings = wizard._parse()
        self.assertFalse(errors)
        self.assertEqual([(row['item'], row['mode']) for row in parsed['partidas']],
                         [('01.01.01', 'own'), ('01.01.02', 'full_contract')])
        self.assertAlmostEqual(wizard._book_direct_cost(parsed), 245.0, 2)

    # CR-217
    def test_cr217_mode_is_kept(self):
        sheets = self._sede_sheets()
        items = [row[0] for row in SEDE if row[2]]
        self._send_budget(sheets)
        wanted = {row[0]: row[5] for row in SEDE if row[2]}
        names = {'own': OWN, 'full_contract': FULL,
                 'labor_contract': 'Contrata solo de mano de obra'}
        for item in items:
            self.assertEqual(names[self._line(item).construction_execution_mode], wanted[item], item)
        # Otra modalidad en la línea: la hoja que se arma otra vez la respeta.
        line = self._line('03.01.01')
        line.construction_execution_mode = 'own'
        self.assertEqual(self._rows()['03.01.01']['mode'], OWN)
        self.assertEqual(self.order.copy().order_line.filtered(
            lambda l: l.construction_budget_item == '03.01.01').construction_execution_mode, 'own')

    def test_cr217_review(self):
        wizard = self._send_budget(accept=False)
        for text in ('Costo directo (a costo)', OWN, FULL):
            self.assertIn(text, wizard.preview_html)

    # CR-219
    def test_cr219_category(self):
        Project = self.env['project.project']
        resources = Project._construction_resource_rows(self.company, {})
        every = [row[0] for row in Project._construction_service_rows(self.company, resources)]
        self.assertIn('Movilidad ZZ · ZZ-MOV', every)
        self.company.construction_contract_category_id = self.category
        resources = Project._construction_resource_rows(self.company, {})
        self.assertEqual(
            [row[0] for row in Project._construction_service_rows(self.company, resources)],
            ['Contrata de pisos ZZ · ZZ-PIS', 'Contrata de tableros ZZ · ZZ-TAB'])
        contracts = {row[4] for row in resources if row[1] == 'Subcontrato'}
        self.assertEqual(contracts, {'ZZ-PIS', 'ZZ-TAB'})
        settings = self.env['res.config.settings'].create({})
        self.assertEqual(settings.construction_contract_service_count, 2)
        self.assertEqual(self.env['product.product'].search(
            settings.action_construction_contract_services()['domain']), self.services)

    def test_cr219_outside_category_warns(self):
        """La contrata que quedó fuera de la categoría se conserva, con aviso."""
        self.company.construction_contract_category_id = self.category
        wizard = self._send_budget(accept=False)
        self.assertIn('no está en la categoría de contratas.', wizard.warnings_html)
        self.assertIn('CONTRATAS', wizard.warnings_html)
        self.assertIn('o_construction_cell_link', wizard.warnings_html)

    def test_cr219_suggestion(self):
        self.env['product.product'].create({
            'name': 'Contrata de aparatos ZZ', 'default_code': 'ZC-SAN', 'type': 'service'})
        self._send_budget()
        self.assertEqual(self._line('03.01.01').construction_contract_code, 'ZC-SAN')
        self.assertTrue(self.env['project.project']._construction_budget_contracts(
            self.order)['03.01.01'].endswith(' · ZC-SAN'))
        specialty = next(row[1] for row in SEDE if row[0] == '03')
        document = self._document('sale').with_user(self.budgeter)
        data = document.construction_contract_choices([
            {'item': '09.01', 'catalog': '', 'specialty': specialty},
            {'item': '09.02', 'catalog': '', 'specialty': 'Ninguna ZZ'}])
        self.assertTrue(data['suggested']['09.01']['service'].endswith(' · ZC-SAN'))
        self.assertEqual(data['suggested']['09.01']['origin'], 'specialty')
        self.assertNotIn('09.02', data['suggested'])

    # CR-220
    def test_cr220_same_total(self):
        """Lo que dice la revisión es lo que queda en la cotización."""
        wizard = self._send_budget(self._sede_sheets(
            obra={'Gastos generales %': 8.33, 'Utilidad %': 7}), accept=False)
        self.assertEqual(wizard.preview_html.count('Costo directo (a costo)'), 2)
        amounts = wizard._book_amounts(wizard._parse()[0])
        wizard.accept_warnings = True
        wizard.action_import()
        partidas = self.order.order_line.filtered(
            lambda l: l.construction_line_role == 'partida' and not l.display_type)
        self.assertAlmostEqual(amounts['partidas'], sum(partidas.mapped('price_subtotal')), 2)
        self.assertAlmostEqual(amounts['total'], self.order.amount_total, 2)

    def test_cr220_same_total_with_decimals(self):
        """Precios de tres y cuatro decimales, en soles y en dólares, con el
        impuesto redondeado sobre el total."""
        self.company.tax_calculation_rounding_method = 'round_globally'
        self.env.ref('product.decimal_price').digits = 4
        for name in ('PEN', 'USD'):
            currency = self.env.ref('base.%s' % name)
            currency.active = True
            pricelist = self.env['product.pricelist'].create({
                'name': 'Lista ZZ %s' % name, 'currency_id': currency.id})
            order = self.env['sale.order'].create({
                'partner_id': self.customer.id, 'pricelist_id': pricelist.id,
                'user_id': self.budgeter.id})
            book = self._template()
            sheet = book['PRESUPUESTO']
            for row, cost in enumerate((822.3875, 353.125, 1578.9875, 921.075, 639.1625, 0.333),
                                       start=8):
                for letter, value in {'A': '01.01.%02d' % row, 'B': 'Partida ZZ %s' % row,
                                      'C': 'm²', 'D': 2 if row > 11 else 1, 'E': OWN,
                                      'G': cost}.items():
                    sheet['%s%s' % (letter, row)] = value
            wizard = self._read(book)
            wizard.sale_order_id = order
            amounts = wizard._book_amounts(wizard._parse()[0])
            wizard.action_preview()
            wizard.accept_warnings = True
            wizard.action_import()
            self.assertEqual(order.currency_id, currency)
            self.assertAlmostEqual(amounts['total'], order.amount_total, 2, name)

    def test_cr220_accept_warnings(self):
        self.company.construction_contract_category_id = self.category
        wizard = self._send_budget(accept=False)
        self.assertTrue(wizard.has_warnings)
        with self.assertRaises(UserError):
            wizard.action_import()


@tagged('post_install', '-at_install')
class TestCrevalPackage30Screen(Package30Common, HttpCase):

    @no_retry
    def test_cr218_cr219_sheet(self):
        """Lista en celdas con fórmula, «Asignar contrata…», «Ir» y redondeo."""
        self.env['product.product'].create([{
            'name': 'Contrata %s ZZ' % code, 'default_code': code, 'type': 'service'}
            for code in ('ZC-SAN', 'ZC-TAB')])
        self._send_budget()
        self.company.construction_worksheet_rows = 60
        document = self._document('sale')
        document.datas = base64.b64encode(json.dumps(self._sale_sheet_data()).encode())
        document.name = 'Hoja ZZ-SEDE paquete 30'
        self.env.ref('base.user_admin').write({
            'company_ids': [(4, self.company.id)], 'company_id': self.company.id})
        self.browser_js(
            '/web/tests?headless&loglevel=2&preset=desktop&timeout=120000'
            '&filter=@al_construction_planner_spreadsheet/sheet/package30',
            '', '', login='admin', timeout=300, success_signal='[HOOT] Test suite succeeded')
