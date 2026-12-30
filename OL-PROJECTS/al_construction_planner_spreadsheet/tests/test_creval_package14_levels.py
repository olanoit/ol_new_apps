# -*- coding: utf-8 -*-
"""Paquete 14 de CREVAL, CR-112 y CR-113: la hoja de presupuesto por niveles con
ARMAR APU y la hoja de planificación con CRONOGRAMA. Aquí lo que hace el
servidor; lo que calcula la hoja se prueba en el navegador (recorridos)."""
import base64
import json
from datetime import date

from odoo import Command, fields
from odoo.exceptions import AccessError
from odoo.tests import HttpCase, new_test_user, tagged

from odoo.addons.al_construction_planner_spreadsheet.models import apu_card, budget_sheet
from odoo.addons.al_construction_planner_spreadsheet.models.project_project import (
    OBRA_LABELS, SHEET_LAYOUT,
)

from .test_creval_package14_sheet import (
    APUS, CONTRACTS, FULL, LABOR, MATERIALS, OBRA, TREE, Package14SheetCommon,
)

OWN = 'Personal propio'
TABS = {
    'PRESUPUESTO': (budget_sheet.PRESUPUESTO, 2), 'ARMAR APU': (apu_card.ARMAR, 2),
    'INSUMOS': (budget_sheet.INSUMOS, 1), 'APU': (budget_sheet.APU, 1),
    'APU_DETALLE': (budget_sheet.APU_DETALLE, 1), 'CONTRATAS': (budget_sheet.CONTRATAS, 1),
    'CRONOGRAMA': (budget_sheet.CRONOGRAMA + budget_sheet.CRONOGRAMA_HIDDEN, 1),
}


class LevelSheetCommon(Package14SheetCommon):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        env = cls.env
        cls.budgeter = new_test_user(
            env, 'p14_presupuesto', name='Presupuestador (test paquete 14)',
            groups='al_construction_planner_spreadsheet.group_construction_budgeter')
        # Cada presupuestador ve sus cotizaciones.
        cls.order.user_id = cls.budgeter
        # La biblioteca de la compañía: un APU que ninguna partida usa.
        cls.library = env['construction.execution.template'].create({
            'name': 'Muro de biblioteca (test 14)', 'code': 'BIB14', 'company_id': env.company.id,
            'uom_id': env.ref('uom.product_uom_unit').id})

    def _document(self, role):
        return self.env['documents.document'].search([
            ('construction_budget_role', '=', role), '|',
            ('construction_sale_order_id', '=', self.order.id),
            ('construction_project_id', '=', self.project.id)])

    def _level_sheets(self, tree=TREE, schedule=None, library=True):
        """Los valores calculados de una hoja de la plantilla 6, como los manda
        el navegador. ``schedule`` = {ítem: {clave: valor}} de CRONOGRAMA."""
        price = {code: cost for code, _name, cost in MATERIALS}
        contracts = {item: (code, name, cost) for item, code, name, cost in CONTRACTS}
        records = {name: [] for name in TABS}
        records['INSUMOS'] = [{
            'kind': 'Material', 'name': name, 'uom': 'Units', 'price': cost, 'current': cost,
            'currency': self.currency, 'code': code} for code, name, cost in MATERIALS]
        if library:
            records['INSUMOS'].append({
                'kind': 'Material', 'name': 'Ladrillo de biblioteca (test)', 'uom': 'Units',
                'price': 1.5, 'currency': self.currency, 'code': 'TM-BIB'})
            records['APU'].append({'name': self.library.name, 'uom': 'Units', 'code': 'BIB14'})
            records['APU_DETALLE'].append({'apu': 'BIB14', 'code': 'TM-BIB', 'qty': 40})
        marks = [['APU', 'first:block', len(records['APU']) + 2],
                 ['APU_DETALLE', 'first:block', len(records['APU_DETALLE']) + 2],
                 ['ARMAR APU', 'template:bar', 611]]
        used = {row[4] for row in tree}
        for item, name, uom, qty, apu, mode, start, end in tree:
            title = not uom
            row = {'item': item, 'name': name, 'uom': uom, 'qty_real': qty, 'mode': mode}
            if title:
                row.update(start=start, end=end, state='Título')
            elif mode == FULL:
                row.update(unit_cost=contracts[item][2], cost_no_apu=str(contracts[item][2]),
                           cost_real=round(qty * contracts[item][2], 2))
            else:
                unit = contracts[item][2] + sum(
                    part * price[code] for code, part in APUS[apu][3])
                row.update(apu=apu, unit_cost=unit, cost_real=round(qty * round(unit, 4), 2))
            records['PRESUPUESTO'].append(row)
            if item in contracts:
                code, service, cost = contracts[item]
                records['CONTRATAS'].append({
                    'item': item, 'service': '%s · %s' % (service, code), 'code': code,
                    'cost': cost})
            if not title and mode != FULL:
                name, uom, mode, lines = APUS[apu]
                blue = len(records['ARMAR APU']) + 3
                records['ARMAR APU'].append({
                    'row': 'bar', 'pick': '%s · %s' % (item, name), 'code': apu})
                at = marks[0][2] + blue - 3 - len(records['APU']) - 1
                records['APU'] += [{}] * at + [{
                    'name': name, 'uom': uom, 'mode': mode, 'stage': 'p14_sheet_stage',
                    'code': apu}]
                records['APU_DETALLE'].append({})
                contract = contracts[item]
                records['INSUMOS'].append({
                    'kind': 'Subcontrato', 'name': contract[1], 'uom': uom, 'price': contract[2],
                    'currency': self.currency, 'code': contract[0]})
                for code, part in lines + [(contract[0], 1)]:
                    records['ARMAR APU'].append({'row': 'mat', 'pick': code})
                    records['APU_DETALLE'].append({'apu': apu, 'code': code, 'qty': part})
        self.assertTrue(used)
        if schedule is not None:
            for row in records['PRESUPUESTO']:
                title = row.get('state') == 'Título'
                values = {'item': row['item'], 'name': row['name'], 'mode': row['mode'],
                          'title': 1 if title else 0, 'origin': 'Venta'}
                if title:
                    values.update(frame_start=row['start'], frame_end=row['end'],
                                  start=row['start'], end=row['end'])
                values.update(schedule.get(row['item'], {}))
                records['CRONOGRAMA'].append(values)
                records['CRONOGRAMA'] += [
                    dict({'item': item, 'title': 0, 'origin': 'Obra'}, **extra)
                    for item, extra in schedule.items()
                    if item.rsplit('.', 1)[0] == row['item'] and
                    item not in {line[0] for line in tree}]
                records['CRONOGRAMA'] += [
                    dict({'item': item, 'title': 0, 'origin': 'Obra'}, **extra)
                    for item, extra in schedule.items()
                    if item.count('.') == 4 and item.startswith(row['item'] + '.')
                    and row.get('state') != 'Título']
        else:
            records.pop('CRONOGRAMA')
        sheets = {'OBRA': [[label, OBRA.get(label, '')] for label in OBRA_LABELS],
                  'LISTAS': [['Escrito como', 'Unidad']]}
        claves = [['Pestaña', 'Clave', 'Columna', 'Fila']]
        for name, rows in records.items():
            columns, header = TABS[name]
            sheets[name] = [['']] * (header - 1) + [[column[1] for column in columns]] + [
                [row.get(column[0], '') for column in columns] for row in rows]
            for index, column in enumerate(columns, start=1):
                hidden = name == 'PRESUPUESTO' and column[0] in budget_sheet.PRESUPUESTO_UNKEYED
                claves.append([name, ('x:' if hidden else '') + column[0], index, header])
        sheets['_CLAVES'] = claves + marks
        return sheets

    def _pass_budget(self):
        self.order.with_user(self.budgeter).action_construction_open_budget_sheet()
        document = self._document('sale')
        result = document.with_user(self.budgeter).action_construction_send_to_planner(
            self._level_sheets(), 'budget')
        wizard = self.env['construction.budget.book.wizard'].browse(result['res_id'])
        self.assertTrue(wizard.can_send, wizard.preview_html)
        wizard.accept_warnings = True
        wizard.action_import()
        return document


@tagged('post_install', '-at_install')
class TestCrevalPackage14Levels(LevelSheetCommon):

    def _tabs(self, document):
        return {sheet['name']: sheet for sheet in json.loads(document.spreadsheet_data)['sheets']}

    def test_cr112_new_sheet_with_the_library(self):
        self.env.company.construction_worksheet_rows = 600
        self.order.with_user(self.budgeter).action_construction_open_budget_sheet()
        document = self._document('sale')
        self.assertEqual(document.construction_sheet_layout, SHEET_LAYOUT)
        data = json.loads(document.spreadsheet_data)
        self.assertEqual([sheet['name'] for sheet in data['sheets'] if sheet.get(
            'isVisible', True)], [
                # Paquete 20: el cronograma de Project es una pestaña opcional.
                name for name in budget_sheet.SALE_ORDER if name != 'CRONOGRAMA DE PROJECT'])
        tabs = self._tabs(document)
        # Criterio 1: la biblioteca de la compañía, para elegir.
        self.assertIn('BIB14', tabs['APU']['cells'].values())
        # Punto 8: las fórmulas cubren las 600 filas y su fila plantilla.
        budget = tabs['PRESUPUESTO']['cells']
        self.assertTrue(budget['D602'].startswith('=IF('))
        self.assertTrue(budget['D612'].startswith('=IF('))
        # Punto 7: fechas, dinero, porcentaje e ítem con su formato.
        formats = {ref: data['formats'][str(number)]
                   for ref, number in tabs['PRESUPUESTO']['formats'].items()}
        self.assertEqual([formats[ref] for ref in ('B3:B602', 'K3:K602', 'L3:L602', 'N3:N602')],
                         ['@', '#,##0.00', 'dd/mm/yyyy', '0" %"'])
        self.assertEqual(tabs['PRESUPUESTO']['panes'], {'xSplit': 3, 'ySplit': 2})

    def test_cr112_pass_the_budget(self):
        self._pass_budget()
        order = self.order
        partidas = order.order_line.filtered(
            lambda l: not l.display_type and l.construction_line_role == 'partida')
        self.assertEqual(len(partidas), 4)
        # Criterio 10: el costo directo de la hoja.
        self.assertAlmostEqual(sum(partidas.mapped('construction_amount_real')), 21933.52, 2)
        # La biblioteca que nadie usa no se guarda como receta de la venta.
        recipes = self.env['construction.execution.template'].search([
            '|', ('construction_sale_order_id', '=', order.id),
            ('project_id', '=', self.project.id)])
        self.assertEqual(sorted(set(recipes.mapped('code'))), ['T01', 'T02'])
        self.assertFalse(self.env['product.product'].search([('default_code', '=', 'TM-BIB')]))

    def test_cr112_errors_point_to_the_block(self):
        self.order.with_user(self.budgeter).action_construction_open_budget_sheet()
        sheets = self._level_sheets()
        columns = [column[0] for column in budget_sheet.APU_DETALLE]
        row = next(row for row in sheets['APU_DETALLE'] if row[1] == 'TM-PIN')
        row[columns.index('code')] = 'NO-EXISTE'
        sheets['APU'].append([])
        sheets['APU'].append([{'name': 'Suelto (test)', 'uom': 'Units', 'code': 'R99'}.get(
            column[0], '') for column in budget_sheet.APU])
        result = self._document('sale').with_user(self.budgeter).action_construction_validate(
            sheets)
        self.assertEqual(result['errors'], 1)
        error = result['rows'][0]
        self.assertEqual(error[0], 'ARMAR APU')
        self.assertIn('NO-EXISTE', error[3])
        armar = sheets['ARMAR APU']
        self.assertEqual(armar[error[1] - 1][1], 'TM-PIN', 'La fila del recurso en ARMAR APU.')
        self.assertTrue(any('Suelto (test)' in line[3] for line in result['rows']))

    def _open_plan(self):
        self.project.construction_sale_order_id = self.order
        self.project.with_user(self.planner).action_construction_open_plan_sheet()
        return self._document('plan')

    def test_cr113_plan_sheet_from_the_budget_sheet(self):
        source = self._pass_budget()
        data = json.loads(source.spreadsheet_data)
        data['sheets'].append({'id': 'mia', 'name': 'Mis notas', 'colNumber': 5, 'rowNumber': 20,
                               'cells': {'A1': '=PRESUPUESTO!J1'}, 'styles': {}, 'formats': {}})
        source.datas = base64.b64encode(json.dumps(data).encode())
        self.order.action_confirm()
        document = self._open_plan()
        self.assertTrue(document.construction_plan_setup, 'La arma el navegador al abrirla.')
        self.assertEqual(document.construction_sheet_layout, SHEET_LAYOUT)
        document.with_user(self.planner).construction_plan_sheet_setup(
            data, self._level_sheets())
        self.assertFalse(document.construction_plan_setup)
        sheets = json.loads(document.spreadsheet_data)['sheets']
        names = [sheet['name'] for sheet in sheets if sheet.get('isVisible', True)]
        self.assertEqual(names, [name for name in budget_sheet.PLAN_ORDER
                                 if name != 'PIE DE PRESUPUESTO'] + ['Mis notas'])
        # Criterio 1: los 7 títulos y las 4 partidas.
        schedule = next(sheet for sheet in sheets if sheet['name'] == 'CRONOGRAMA')['cells']
        self.assertEqual([schedule.get('A%s' % row) for row in range(2, 14)],
                         [row[0] for row in TREE] + [None])
        self.assertNotIn('PLAN', names)

    def test_cr113_plan_sheet_without_budget_sheet(self):
        self.order.company_id = self.env.company
        document = self._open_plan()
        self.assertFalse(document.construction_plan_setup)
        self.assertEqual(document.construction_sheet_layout, SHEET_LAYOUT)
        tabs = self._tabs(document)
        self.assertIn('CRONOGRAMA', tabs)
        self.assertFalse(tabs['PIE DE PRESUPUESTO'].get('isVisible', True))

    def test_cr113_every_supplier_is_offered(self):
        """La lista de contratistas no se corta en 300 proveedores."""
        self.order.company_id = self.env.company
        self.env['res.partner'].create([
            {'name': 'Contratista %03d' % number, 'supplier_rank': 1} for number in range(320)])
        count = self.env['res.partner'].search_count([('supplier_rank', '>', 0)])
        tabs = self._tabs(self._open_plan())
        self.assertIn('ODOO.LIST(3,%s,' % count, tabs['REFERENCIAS']['cells']['H%s' % (count + 2)])
        rule = next(rule for rule in tabs['CRONOGRAMA']['dataValidationRules']
                    if rule['id'] == 'CRONOGRAMA_partner')
        last = int(rule['criterion']['values'][0].rpartition('$')[2])
        self.assertGreaterEqual(last, count + 2)

    def test_cr113_send_the_schedule(self):
        """Fechas de partidas, títulos y subpartidas, y la predecesora como
        «Bloqueada por»; el residente, sin derechos de administrador."""
        self._pass_budget()
        self.order.action_confirm()
        self._open_plan().construction_plan_setup = False
        self.project.construction_level_template_id.line_ids = [
            Command.create({'sequence': 4, 'name': 'Subpartida', 'role': 'furniture'}),
            Command.create({'sequence': 5, 'name': 'Tarea', 'role': 'module'})]
        schedule = {
            '01.01.01': {'start': '2026-12-01', 'end': '2026-12-18', 'days': 14},
            '01.02.01': {'start': '2026-12-21', 'end': '2027-01-29', 'pred': '01.01.01'},
            '02.01.01': {'start': '2026-12-07', 'end': '2027-01-29'},
            '02.01.01.01': {'name': 'Canalizado', 'mode': OWN, 'site_qty': 30,
                            'start': '2026-12-07', 'end': '2026-12-31'},
            '02.01.01.02': {'name': 'Cableado', 'mode': OWN, 'site_qty': 6, 'pred': '02.01.01.01',
                            'start': '2027-01-04', 'end': '2027-01-29'},
        }
        wizard, _plan = self._send_plan(self._level_sheets(schedule=schedule), self.planner)
        self.assertEqual(wizard.state, 'done')
        tasks = {task.construction_item: task for task in self.env['project.task'].search(
            [('project_id', '=', self.project.id), ('construction_item', '!=', False)])}
        start, end = self.env['construction.space.stage']._task_date_fields()
        company = self.env.company
        dates = lambda task: (company._construction_site_date(task[start]),  # noqa: E731
                              company._construction_site_date(task[end]))
        self.assertEqual(dates(tasks['01.02.01']), (date(2026, 12, 21), date(2027, 1, 29)))
        self.assertEqual(dates(tasks['02.01.01.02']), (date(2027, 1, 4), date(2027, 1, 29)))
        # El marco del título es el de presupuestos.
        self.assertEqual(dates(tasks['01.01.01'].parent_id), (date(2026, 12, 1), date(2027, 1, 15)))
        # Criterio 6.
        self.assertEqual(tasks['01.02.01'].depend_on_ids, tasks['01.01.01'])
        self.assertEqual(tasks['02.01.01.02'].depend_on_ids, tasks['02.01.01.01'])
        # Una dependencia con otra tarea de la obra se queda; la de la hoja, si
        # se borra allí, sale.
        other = self.env['project.task'].create(
            {'name': 'Permiso municipal (test)', 'project_id': self.project.id})
        tasks['01.02.01'].depend_on_ids += other
        schedule['01.02.01'].pop('pred')
        schedule['01.01.01']['pred'] = '99'
        wizard, _plan = self._send_plan(self._level_sheets(schedule=schedule), self.planner)
        self.assertIn('01.01.01 ← 99', str(wizard._parse()[2]))
        self.assertEqual(tasks['01.02.01'].depend_on_ids, other)

    def test_cr113_task_under_a_subpartida(self):
        """Nivel 5: el costo sale de las tareas y no se cuenta dos veces."""
        self._pass_budget()
        wizard = self.env['construction.budget.book.wizard'].new({})
        book = {'partidas': [{'item': '02.01.01'}], 'titles': {'02': 'x', '02.01': 'y'}, 'plan': {
            item: {} for item in ('02', '02.01', '02.01.01', '02.01.01.01', '02.01.01.01.01',
                                  '02.01.01.02', '02.01.02')}}
        children = {item: [code for code, _row in rows] for item, rows in
                    wizard._plan_subpartidas(book).items()}
        self.assertEqual(children, {'02.01.01': ['02.01.01.01', '02.01.01.02'],
                                    '02.01.01.01': ['02.01.01.01.01']})
        self.assertEqual([item for item, _row in wizard._plan_out_of_sale(book)], ['02.01.02'])

    def test_cr113_holidays_of_the_site(self):
        """El calendario de la obra va en LISTAS: la semana y los feriados."""
        company = self.env.company
        Company = type(company)
        self.patch(Company, '_construction_is_holiday',
                   lambda self, day, *args, **kwargs: day == date(2026, 12, 8))
        mask, holidays = self.env['project.project']._construction_site_calendar(
            self.env.company, date(2026, 12, 1), date(2027, 2, 28))
        self.assertEqual(len(mask), 7)
        self.assertEqual(holidays, [date(2026, 12, 8)])

    def test_cr112_bring_from_odoo(self):
        document = self._pass_budget()
        line = self.order.order_line.filtered(
            lambda l: l.construction_budget_item == '03.01.01')
        line.with_context(construction_keep_offer=True).name = 'Salida de agua fría (test)'
        sheets = self._level_sheets(tree=[row for row in TREE if row[0] != '02.01.01'])
        result = document.with_user(self.budgeter).construction_sheet_bring(sheets, {})
        budget = next(tab for tab in result['tabs'] if tab['name'] == 'PRESUPUESTO')
        kinds = {item['id']: item for item in budget['items']}
        self.assertEqual(kinds['02.01.01']['kind'], 'new')
        self.assertEqual(kinds['03.01.01']['kind'], 'change')
        self.assertFalse(kinds['03.01.01']['marked'], 'Lo que está escrito no se pisa solo.')
        other = self.env['sale.order'].create({'partner_id': self.customer.id})
        document.construction_sale_order_id = other
        document.construction_project_id = False
        with self.assertRaises(AccessError):
            document.with_user(new_test_user(
                self.env, 'p14_sin_venta', groups='base.group_user')).construction_sheet_bring(
                    sheets, {})

    def test_cr112_cr113_upgrade_an_old_sheet(self):
        """«Actualizar a la plantilla vigente»: los datos, la contrata que se
        hizo a mano en CONTRATAS y el marco de los títulos de PLAN."""
        self.order.with_user(self.budgeter).action_construction_open_budget_sheet()
        document = self._document('sale')
        document.construction_sheet_layout = 5
        old = {'sheets': [{'id': 'mia', 'name': 'Mis notas', 'cells': {'A1': 'hola'},
                           'colNumber': 5, 'rowNumber': 20, 'styles': {}, 'formats': {}}],
               'styles': {}, 'formats': {}}
        document.with_user(self.budgeter).construction_budget_upgrade(self._rows(), old)
        self.assertEqual(document.construction_sheet_layout, SHEET_LAYOUT)
        self.assertEqual(document.construction_budget_role, 'sale')
        tabs = self._tabs(document)
        self.assertIn('Mis notas', tabs)
        cells = tabs['PRESUPUESTO']['cells']
        # 01.01.01 en la fila 5: ítem, metrado y modalidad; el título, su marco.
        self.assertEqual([cells.get('%s5' % letter) for letter in 'BCFG'],
                         ['01.01.01', 'Tabique de yeso', '180', LABOR])
        self.assertEqual((cells['L4'], cells['M4']), ('2026-12-01', '2027-01-15'))
        # A todo costo, el costo de su contrata y ningún APU.
        self.assertEqual([cells.get('%s10' % letter) for letter in 'BG'], ['02.01.01', FULL])
        self.assertEqual(float(cells['I10']), 132.55)
        picks = [cells[ref] for ref in cells if ref.startswith('AK') and ' · TC-' in cells[ref]]
        self.assertEqual(len(picks), 4)
        self.assertIn('01.01.01 · Tabique de yeso', tabs['ARMAR APU']['cells'].values())
        self.assertIn('BIB14', tabs['APU']['cells'].values())


@tagged('post_install', '-at_install')
class TestCrevalPackage14LevelsTour(LevelSheetCommon, HttpCase):

    def _admin_in_company(self):
        self.env.ref('base.user_admin').write({
            'company_ids': [(4, self.order.company_id.id)],
            'company_id': self.order.company_id.id})

    def test_budget_sheet_route(self):
        """CR-112 en el navegador: la ruta de la hoja de presupuesto."""
        self.env.company.construction_worksheet_rows = 120
        for code, name, cost in MATERIALS[:2]:
            self.env['product.product'].create(
                {'name': name, 'default_code': code, 'standard_price': cost, 'is_storable': True})
        self.order.action_construction_open_budget_sheet()
        self._document('sale').name = 'Presupuesto por niveles (test)'
        self._admin_in_company()
        self.start_tour('/odoo', 'al_construction_level_budget', login='admin', timeout=180)
        lines = self.order.order_line.filtered(
            lambda l: not l.display_type and l.construction_line_role == 'partida')
        self.assertEqual(sorted(lines.mapped('construction_budget_item')), ['01.01.01', '01.01.02'])

    def test_plan_sheet_route(self):
        """CR-113 en el navegador: CRONOGRAMA de una hoja copiada de la venta."""
        self.env.company.construction_worksheet_rows = 120
        self._pass_budget()
        self.order.action_confirm()
        # La hoja de venta, con lo vendido escrito en ella.
        sale = self._document('sale')
        Project = self.env['project.project']
        sale.datas = base64.b64encode(json.dumps(Project._construction_budget_sheet_data(
            self.order, self.project, 'sale')).encode())
        self.project.construction_sale_order_id = self.order
        self.project.action_construction_open_plan_sheet()
        self._document('plan').name = 'Planificación con cronograma (test)'
        self._admin_in_company()
        self.start_tour('/odoo', 'al_construction_level_plan', login='admin', timeout=180)
        self.assertFalse(self._document('plan').construction_plan_setup)
        self.assertTrue(fields.Date.today())
