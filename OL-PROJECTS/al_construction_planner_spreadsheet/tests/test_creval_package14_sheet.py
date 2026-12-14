# -*- coding: utf-8 -*-
"""Paquete 14 de CREVAL: la hoja de planificación nace de la de presupuesto
(CR-110) y el plazo de la obra y el marco de los títulos llegan al plan
(CR-111). Caso ficticio con cuatro partidas por contrata."""
import base64
import json
from datetime import date

from odoo import Command
from odoo.tests import TransactionCase, new_test_user, tagged

from odoo.addons.al_construction_planner_spreadsheet.models.plan_sheet import SheetData
from odoo.addons.al_construction_planner_spreadsheet.models.project_project import (
    OBRA_LABELS, PLAN_COLUMNS,
)

LABOR, FULL = 'Contrata solo de mano de obra', 'Contrata a todo costo'
OBRA = {'Moneda': 'PEN', 'Tipo de contrato': 'Suma alzada', 'Formato de impresión': 'Solo precios',
        'Gastos generales %': 10, 'Imprevistos %': 8, 'Utilidad %': 12, 'Descuento %': 5,
        'IGV %': 18, 'Margen por defecto %': 0, 'Inicio de la obra': '2026-12-01',
        'Fin de la obra': '2027-02-28'}
# ítem, nombre, unidad, metrado, APU, modalidad, inicio, fin
TREE = [
    ('01', 'Arquitectura', '', '', '', '', '2026-12-01', '2027-02-28'),
    ('01.01', 'Tabiquería', '', '', '', '', '2026-12-01', '2027-01-15'),
    ('01.01.01', 'Tabique de yeso', 'm²', 180, 'T01', LABOR, '2026-12-01', '2027-01-15'),
    ('01.02', 'Pintura', '', '', '', '', '2027-01-15', '2027-02-28'),
    ('01.02.01', 'Pintura en muros', 'm²', 520, 'T02', LABOR, '2027-01-18', '2027-02-26'),
    ('02', 'Instalaciones eléctricas', '', '', '', '', '2026-12-07', '2027-01-31'),
    ('02.01', 'Salidas eléctricas', '', '', '', '', '2026-12-07', '2027-01-31'),
    ('02.01.01', 'Salida de tomacorriente', 'Units', 36, 'T03', FULL, '2026-12-07', '2027-01-31'),
    ('03', 'Instalaciones sanitarias', '', '', '', '', '2026-12-07', '2027-01-15'),
    ('03.01', 'Salidas sanitarias', '', '', '', '', '2026-12-07', '2027-01-15'),
    ('03.01.01', 'Salida de agua', 'Units', 6, 'T04', FULL, '2026-12-07', '2027-01-15'),
]
MATERIALS = [
    ('TM-PLA', 'Placa (test)', 22.0), ('TM-PAR', 'Parante (test)', 6.5),
    ('TM-RIE', 'Riel (test)', 6.75), ('TM-TOR', 'Tornillo (test)', 0.025),
    ('TM-MAS', 'Masilla (test)', 29.0), ('TM-PIN', 'Pintura látex (test)', 69.0),
    ('TM-EMP', 'Empaste (test)', 2.0), ('TM-LIJ', 'Lija (test)', 1.5)]
APUS = {
    'T01': ('Tabique de yeso', 'm²', LABOR, [
        ('TM-PLA', 0.7), ('TM-PAR', 0.85), ('TM-RIE', 0.3), ('TM-TOR', 30), ('TM-MAS', 0.02)]),
    'T02': ('Pintura en muros', 'm²', LABOR, [('TM-PIN', 0.057), ('TM-EMP', 0.5), ('TM-LIJ', 0.1)]),
    'T03': ('Salida de tomacorriente', 'Units', FULL, []),
    'T04': ('Salida de agua', 'Units', FULL, []),
}
# ítem, código, servicio, costo unitario
CONTRACTS = [('01.01.01', 'TC-DRY', 'Contrata de tabiquería (test)', 9.0),
             ('01.02.01', 'TC-PIN', 'Contrata de pintura (test)', 15.0),
             ('02.01.01', 'TC-ELE', 'Contrata eléctrica (test)', 132.55),
             ('03.01.01', 'TC-SAN', 'Contrata sanitaria (test)', 121.36)]


class Package14SheetCommon(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        env = cls.env
        env.ref('product.decimal_price').digits = 4
        env['tier.definition'].search([('model', '=', 'construction.resource.plan')]).active = False
        grp = 'al_construction_planner.group_planner_'
        cls.planner = new_test_user(env, 'p14_hoja_plan', name='Residente (test paquete 14)',
                                    groups=f'{grp}planner,{grp}amounts')
        cls.stage = env['construction.stage'].create(
            {'name': 'Ejecución (test hoja 14)', 'code': 'p14_sheet_stage', 'sequence': 940})
        template = env['construction.level.template'].create({
            'name': 'Partidas (test hoja 14)', 'line_ids': [
                Command.create({'sequence': 1, 'name': 'Especialidad', 'role': 'group'}),
                Command.create({'sequence': 2, 'name': 'Sub-especialidad', 'role': 'group'}),
                Command.create({'sequence': 3, 'name': 'Partida', 'role': 'space'})]})
        cls.project = env['project.project'].create({
            'name': 'Obra hoja 14 (test)', 'is_construction_site': True, 'allow_billable': True,
            'construction_level_template_id': template.id, 'construction_apu_source': 'excel'})
        cls.customer = env['res.partner'].create({'name': 'Cliente hoja 14 (test)'})
        cls.order = env['sale.order'].create(
            {'partner_id': cls.customer.id, 'project_id': cls.project.id})
        cls.currency = env.company.currency_id.name

    def _rows(self, tree=TREE, contracts=CONTRACTS, obra=None):
        """Las pestañas con sus valores calculados, como las recoge el envío."""
        costs = {code: cost for _item, code, _name, cost in contracts or []}
        price = {code: cost for code, _name, cost in MATERIALS}
        by_item = {item: cost for item, _code, _name, cost in CONTRACTS}
        sheets = {
            'OBRA': [[label, dict(OBRA, **(obra or {})).get(label, '')] for label in OBRA_LABELS],
            'INSUMOS': [['Código', 'Descripción', 'Tipo de insumo', 'Unidad', 'Precio sin IGV',
                         'Moneda']] + [[code, name, 'Material', 'Units', cost, self.currency]
                                       for code, name, cost in MATERIALS],
            'APU': [['Código', 'Descripción', 'Unidad', 'Rendimiento por día', 'Horas por jornada',
                     'Modalidad por defecto', 'Etapa']] + [
                [code, name, uom, '', '', mode, 'p14_sheet_stage']
                for code, (name, uom, mode, _lines) in APUS.items()],
            'APU_DETALLE': [['Código del APU', 'Código del insumo', 'Cuadrilla',
                             '% de la mano de obra', 'Cantidad por unidad', 'Precio manual']] + [
                [apu, code, '', '', qty, ''] for apu, (_n, _u, _m, lines) in APUS.items()
                for code, qty in lines],
            'PRESUPUESTO': [['Ítem', 'Partida', 'Unidad', 'Metrado real', 'Código del APU',
                             'Modalidad', 'Costo real']],
            'PLAN': [PLAN_COLUMNS],
            'LISTAS': [['Escrito como', 'Unidad']],
        }
        for item, name, uom, qty, apu, mode, start, end in tree:
            unit = by_item.get(item, 0.0) + sum(
                qty_unit * price[code] for code, qty_unit in (APUS[apu][3] if apu else []))
            sheets['PRESUPUESTO'].append(
                [item, name, uom, qty, apu, mode, round(qty * unit, 2) if qty else ''])
            sheets['PLAN'].append([item, name, mode, '', start, end, ''])
        if contracts is not None:
            sheets['CONTRATAS'] = [
                ['Ítem', 'Partida', 'Und', 'Metrado', 'Modalidad', 'Código del APU',
                 'Contrata (servicio)', 'Código de la contrata', 'Costo unitario',
                 'Monto por adjudicar']] + [
                [item, '', '', '', '', '', name, code, costs[code], ''] for item, code, name, cost
                in contracts]
        return sheets

    def _sale_sheet(self):
        """Hoja de presupuesto de la venta con una pestaña del usuario."""
        self.order.action_construction_open_budget_sheet()
        document = self.env['documents.document'].search([
            ('construction_sale_order_id', '=', self.order.id),
            ('construction_budget_role', '=', 'sale')])
        # Una hoja de la plantilla 5, como las que ya existen: la de hoy se
        # prueba en test_creval_package14_levels.
        document.construction_sheet_layout = 5
        data = self.env['project.project']._construction_budget_spreadsheet_data(
            self.order, self.project)
        sheets = {sheet['name']: sheet for sheet in data['sheets']}
        book = SheetData(data)

        def write(name, row, values):
            columns = dict(book.headers(name), **book.keys(name))
            for header, value in values.items():
                if value != '':
                    letter = chr(65 + columns[header]) if columns[header] < 26 else \
                        'A' + chr(39 + columns[header])
                    sheets[name]['cells']['%s%s' % (letter, row)] = str(value)
        for number, label in enumerate(OBRA_LABELS, start=1):
            if label in OBRA:
                sheets['OBRA']['cells']['B%s' % number] = str(OBRA[label])
        for number, (item, name, uom, qty, apu, mode, start, end) in enumerate(TREE, start=2):
            write('PRESUPUESTO', number, {
                'item': item, 'name': name, 'qty_real': qty,
                'APU (escriba el nombre)': '%s · %s' % (APUS[apu][0], apu) if apu else ''})
            write('PLAN', number, {'Ítem': item, 'Partida': name, 'Modalidad final': mode,
                                   'Inicio': start, 'Fin': end})
        data['sheets'].append({
            'id': 'contratas_usuario', 'name': 'CONTRATAS', 'colNumber': 12, 'rowNumber': 50,
            'cells': {'A1': 'Ítem', 'H1': 'Código de la contrata', 'A2': '=PRESUPUESTO!A4',
                      'L1': '=SUM(J2:J40)'}, 'styles': {}, 'formats': {}})
        document.datas = base64.b64encode(json.dumps(data).encode())
        return document

    def _send_plan(self, sheets, user=None):
        document = self.env['documents.document'].search([
            ('construction_project_id', '=', self.project.id),
            ('construction_budget_role', '=', 'plan')])
        wizard = self.env['construction.budget.book.wizard'].browse(
            document.with_user(user or self.env.user).action_construction_send_to_planner(
                sheets, 'plan')['res_id'])
        self.assertTrue(wizard.can_send, wizard.preview_html)
        wizard.accept_warnings = True
        wizard.action_import()
        return wizard, self.env['construction.resource.plan'].search(
            [('project_id', '=', self.project.id)])


@tagged('post_install', '-at_install')
class TestCrevalPackage14Sheet(Package14SheetCommon):

    def _open_plan(self):
        self.project.construction_sale_order_id = self.order
        self.project.with_user(self.planner).action_construction_open_plan_sheet()
        return self.env['documents.document'].search([
            ('construction_project_id', '=', self.project.id),
            ('construction_budget_role', '=', 'plan')])

    def _check_plan_sheet(self, document):
        sheets = {sheet['name']: sheet for sheet in
                  json.loads(document.spreadsheet_data)['sheets']}
        plan = sheets['PLAN']['cells']
        self.assertEqual([plan.get('A%s' % row) for row in range(2, 14)],
                         [row[0] for row in TREE] + [None])
        self.assertEqual([plan[ref] for ref in ('B4', 'C4', 'E4', 'F4')],
                         ['Tabique de yeso', LABOR, '2026-12-01', '2027-01-15'])
        # La pestaña del usuario, con su fórmula; OBRA, como se escribió.
        self.assertEqual(sheets['CONTRATAS']['cells']['L1'], '=SUM(J2:J40)')
        obra = sheets['OBRA']['cells']
        for label in ('Gastos generales %', 'Imprevistos %', 'Utilidad %', 'Descuento %',
                      'Inicio de la obra', 'Fin de la obra'):
            self.assertEqual(obra['B%s' % (OBRA_LABELS.index(label) + 1)], str(OBRA[label]))
        self.assertEqual(sheets['INICIO']['cells']['A1'], 'Hoja de planificación de obra')
        self.assertIn('CONTROL', sheets)

    def test_cr110_plan_sheet_is_a_copy_of_the_budget_sheet(self):
        source = self._sale_sheet()
        before = source.spreadsheet_data
        document = self._open_plan()
        self.assertFalse(document.construction_plan_setup)
        self._check_plan_sheet(document)
        self.assertEqual(source.spreadsheet_data, before, 'La hoja de venta no se toca.')
        self.assertEqual(self._open_plan(), document, 'Abrir dos veces abre la misma.')

    def test_cr110_budget_sheet_with_pending_changes(self):
        """Con cambios en revisiones, se copian y el navegador la termina."""
        source = self._sale_sheet()
        self.env['spreadsheet.revision'].create({
            'res_model': 'documents.document', 'res_id': source.id,
            'revision_uuid': 'p14', 'commands': json.dumps({'type': 'REMOTE_REVISION',
                                                            'commands': []})})
        document = self._open_plan()
        self.assertTrue(document.construction_plan_setup)
        self.assertEqual(len(document.sudo().spreadsheet_revision_ids), 1)
        data = json.loads(source.spreadsheet_data)
        document.with_user(self.planner).construction_plan_sheet_setup(data, {})
        self.assertFalse(document.construction_plan_setup)
        self.assertFalse(document.sudo().spreadsheet_revision_ids)
        self._check_plan_sheet(document)

    def test_cr110_without_budget_sheet(self):
        document = self._open_plan()
        self.assertFalse(document.construction_plan_setup)
        names = [sheet['name'] for sheet in json.loads(document.spreadsheet_data)['sheets']]
        self.assertIn('CRONOGRAMA', names)
        self.assertNotIn('PLAN', names)

    def _budget(self, **kwargs):
        """La cotización con sus partidas, desde la misma hoja."""
        self.order.action_construction_open_budget_sheet()
        document = self.env['documents.document'].search([
            ('construction_sale_order_id', '=', self.order.id),
            ('construction_budget_role', '=', 'sale')])
        sheets = self._rows(**kwargs)
        # Con CR-112 la contrata de un APU es una línea suya; aquí basta el costo.
        for code, (item, contract, name, cost) in zip(APUS, CONTRACTS):
            sheets['INSUMOS'].append([contract, name, 'Subcontrato', APUS[code][1], cost,
                                      self.currency])
            sheets['APU_DETALLE'].append([code, contract, '', '', 1, ''])
        wizard = self.env['construction.budget.book.wizard'].browse(
            document.action_construction_send_to_planner(sheets, 'budget')['res_id'])
        self.assertTrue(wizard.can_send, wizard.preview_html)
        wizard.accept_warnings = True
        wizard.action_import()

    def test_cr110_cr111_contracts_dates_and_frames(self):
        self._budget()
        self.assertEqual((self.order.construction_date_start, self.order.construction_date_end),
                         (date(2026, 12, 1), date(2027, 2, 28)))
        self.assertFalse(self.project.date_start)
        self.order.action_confirm()
        self.assertEqual((self.project.date_start, self.project.date),
                         (date(2026, 12, 1), date(2027, 2, 28)))
        self._open_plan()
        # Con CONTRATAS, INSUMOS ya no trae los subcontratos.
        _wizard, plan = self._send_plan(self._rows(), self.planner)
        self.assertEqual((plan.date_start, plan.date_end), (date(2026, 12, 1), date(2027, 2, 28)))
        amount = lambda kind: round(sum(plan.line_ids.filtered(  # noqa: E731
            lambda l: l.resource_type == kind).mapped('amount_planned')), 2)
        self.assertEqual(amount('material'), 7013.56)
        self.assertEqual(amount('contract'), 14919.96)
        contracts = plan.line_ids.filtered(lambda l: l.resource_type == 'contract')
        self.assertEqual(sorted(contracts.mapped('activity_id.code')),
                         ['TC-DRY', 'TC-ELE', 'TC-PIN', 'TC-SAN'])
        # Volver a enviar no duplica.
        self._send_plan(self._rows(), self.planner)
        self.assertEqual(len(plan.line_ids.filtered(lambda l: l.resource_type == 'contract')), 4)
        # El título conserva su marco aunque la partida se mueva dentro.
        painting = plan.line_ids.task_id.filtered(lambda t: t.construction_item == '01.02.01')
        title = painting.parent_id
        company = self.env.company
        start, end = self.env['construction.space.stage']._task_date_fields()
        dates = lambda task: (company._construction_site_date(task[start]),  # noqa: E731
                              company._construction_site_date(task[end]))
        self.assertEqual(dates(painting), (date(2027, 1, 18), date(2027, 2, 26)))
        self.assertEqual(dates(title), (date(2027, 1, 15), date(2027, 2, 28)))
        painting.construction_stage_ids[:1].write({'date_start': date(2027, 1, 25)})
        self.assertEqual(dates(title), (date(2027, 1, 15), date(2027, 2, 28)))

    def test_cr111_date_out_of_the_title(self):
        self._budget()
        self.order.action_confirm()
        self._open_plan()
        tree = [row[:7] + ('2027-03-05',) if row[0] == '01.02.01' else row for row in TREE]
        wizard, _plan = self._send_plan(self._rows(tree=tree), self.planner)
        self.assertTrue(wizard.has_warnings)

    def test_cr111_titles_without_dates_and_order_without_term(self):
        tree = [row if row[4] else row[:6] + ('', '') for row in TREE]
        obra = {'Inicio de la obra': '', 'Fin de la obra': ''}
        self._budget(tree=tree, obra=obra)
        self.order.action_confirm()
        self.assertFalse(self.project.date_start)
        self._open_plan()
        _wizard, plan = self._send_plan(self._rows(tree=tree, obra=obra), self.planner)
        painting = plan.line_ids.task_id.filtered(lambda t: t.construction_item == '01.02.01')
        start, _end = self.env['construction.space.stage']._task_date_fields()
        self.assertEqual(painting.parent_id[start], painting[start])
