# -*- coding: utf-8 -*-
"""Obra ZZ-SEDE de los criterios del paquete 24 de CREVAL: seis partidas, su
calendario de lunes a sábado, dos contratistas y una partida del catálogo que
nadie vendió. Todo es ficticio."""
import base64
import json
from datetime import date

from odoo import Command
from odoo.tests import new_test_user

from odoo.addons.al_construction_planner_spreadsheet.models import budget_sheet
from odoo.addons.al_construction_planner_spreadsheet.models.project_project import OBRA_LABELS

from .test_creval_package14_levels import TABS, LevelSheetCommon

OWN, LABOR, FULL = budget_sheet.OWN, budget_sheet.LABOR, budget_sheet.FULL
OBRA = {'Moneda': 'PEN', 'Tipo de contrato': 'Suma alzada', 'Formato de impresión': 'Solo precios',
        'Gastos generales %': 0, 'Imprevistos %': 0, 'Utilidad %': 0, 'Descuento %': 0,
        'IGV %': 18, 'Margen por defecto %': 0, 'Inicio de la obra': '2026-12-07',
        'Fin de la obra': '2027-03-31', 'Días laborables de la obra': 'Lunes a sábado',
        'Feriados': 'No se trabaja'}
HOLIDAYS = [date(2026, 12, 8), date(2026, 12, 9), date(2026, 12, 25), date(2027, 1, 1),
            date(2027, 3, 25), date(2027, 3, 26)]
# código: (nombre, unidad, tipo, costo)
RESOURCES = {
    'ZM-PLA': ('Placa y perfiles (test)', 'm²', 'Material', 20.28),
    'ZM-CER': ('Cerámico y pegamento (test)', 'm²', 'Material', 31.60),
    'ZM-ZOC': ('Zócalo y fragua (test)', 'm²', 'Material', 47.765),
    'ZM-CEM': ('Cemento y arena (test)', 'm²', 'Material', 12.0),
    'ZL-ALB': ('Mano de obra de albañilería (test)', 'm²', 'Mano de obra', 20.0),
    'ZC-DRY': ('Contrata de drywall (test)', 'm²', 'Subcontrato', 33.0),
    'ZC-PIS': ('Contrata de pisos (test)', 'm²', 'Subcontrato', 25.0),
    'ZC-TAB': ('Contrata de tableros (test)', 'Units', 'Subcontrato', 4389.77),
    'ZC-SAN': ('Contrata de aparatos (test)', 'Units', 'Subcontrato', 121.36),
    'ZC-ROC': ('Contrata de rociadores (test)', 'Units', 'Subcontrato', 32.24),
}
APUS = {
    'ZA1': ('Falso cielo raso de drywall', LABOR, [('ZM-PLA', 1), ('ZC-DRY', 1)]),
    'ZA2': ('Piso cerámico o porcelanato', LABOR, [('ZM-CER', 1), ('ZC-PIS', 1)]),
    'ZA3': ('Zócalo de porcelanato o cerámico', OWN, [('ZM-ZOC', 1), ('ZL-ALB', 1)]),
}
# Está en la biblioteca y en el catálogo; ninguna partida vendida la usa.
LIBRARY = {'ZA9': ('Contrapiso nivelado', OWN, [('ZM-CEM', 1), ('ZL-ALB', 0.5)])}
# ítem, nombre, unidad, metrado, APU o contrata, modalidad, inicio, fin
SEDE = [
    ('01', 'Arquitectura', '', '', '', '', '', ''),
    ('01.01', 'Cielorrasos', '', '', '', '', '', ''),
    ('01.01.01', 'Falso cielo raso de drywall', 'm²', 600, 'ZA1', LABOR, '2026-12-07', '2027-01-15'),
    ('01.02', 'Pisos', '', '', '', '', '', ''),
    ('01.02.01', 'Piso cerámico o porcelanato', 'm²', 500, 'ZA2', LABOR, '2027-01-04',
     '2027-02-12'),
    ('01.03', 'Zócalos', '', '', '', '', '', ''),
    ('01.03.01', 'Zócalo de porcelanato o cerámico', 'm²', 200, 'ZA3', OWN, '2027-02-01',
     '2027-02-26'),
    ('02', 'Instalaciones eléctricas', '', '', '', '', '', ''),
    ('02.01', 'Tableros', '', '', '', '', '', ''),
    ('02.01.01', 'Tablero eléctrico', 'Units', 4, 'ZC-TAB', FULL, '2027-03-01', '2027-03-19'),
    ('03', 'Instalaciones sanitarias', '', '', '', '', '', ''),
    ('03.01', 'Aparatos sanitarios', '', '', '', '', '', ''),
    ('03.01.01', 'Aparato sanitario', 'Units', 40, 'ZC-SAN', FULL, '2027-02-15', '2027-03-12'),
    ('04', 'Agua contra incendios', '', '', '', '', '', ''),
    ('04.01', 'Rociadores', '', '', '', '', '', ''),
    ('04.01.01', 'Rociador', 'Units', 250, 'ZC-ROC', FULL, '2026-12-14', '2027-03-26'),
]
TOTAL = 104294.48
ITEMS = [row[0] for row in SEDE if row[2]]
# Lo que se escribe para completar la hoja: contratista y fechas.
COMPLETE = {
    '01.01.01': {'partner': 'CONTRATISTA ZZ-1', 'start': '2026-12-07', 'end': '2027-01-15'},
    '01.02.01': {'partner': 'CONTRATISTA ZZ-2', 'start': '2027-01-04', 'end': '2027-02-12'},
    '01.03.01': {'start': '2027-02-01', 'end': '2027-02-26'},
    '02.01.01': {'partner': 'CONTRATISTA ZZ-1', 'start': '2027-03-01', 'end': '2027-03-19'},
    '03.01.01': {'partner': 'CONTRATISTA ZZ-1', 'start': '2027-02-15', 'end': '2027-03-12'},
    '04.01.01': {'partner': 'CONTRATISTA ZZ-1', 'start': '2026-12-14', 'end': '2027-03-24'},
}


def unit_cost(code):
    """Costo unitario de un APU o de una contrata."""
    if code in RESOURCES:
        return RESOURCES[code][3]
    return round(sum(qty * RESOURCES[part][3] for part, qty in dict(APUS, **LIBRARY)[code][2]), 4)


class SedeCommon(LevelSheetCommon):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        env = cls.env
        company = env.company
        cls.project.write({'name': 'ZZ-SEDE'})
        cls.customer.name = 'CLIENTE ZZ (test)'
        # A mediodía: el mismo día en la hora de la compañía y en la universal.
        # Los feriados de los criterios, en lugar de los que tenga la base.
        env['resource.calendar.leaves'].search([
            ('resource_id', '=', False), ('company_id', 'in', (company.id, False)),
            ('date_from', '<', '2027-05-01'), ('date_to', '>', '2026-12-01')]).unlink()
        env['resource.calendar.leaves'].create([{
            'name': 'Feriado %s (test)' % day, 'company_id': company.id, 'calendar_id': False,
            'resource_id': False, 'date_from': '%s 12:00:00' % day,
            'date_to': '%s 20:00:00' % day} for day in HOLIDAYS])
        cls.project.construction_work_week = 'mon_sat'
        cls.contractors = env['res.partner'].create([
            {'name': 'CONTRATISTA ZZ-1', 'supplier_rank': 1, 'vat': '20000000001'},
            {'name': 'CONTRATISTA ZZ-2', 'supplier_rank': 1, 'vat': '20000000002'}])
        # Hasta el nivel 6, como la obra que divide sus partidas.
        cls.project.construction_level_template_id.write({
            'apu_any_level': True,
            'line_ids': [Command.create({'sequence': level, 'name': 'Subpartida N%s' % level,
                                         'role': 'work_sublevel'}) for level in (4, 5, 6)]})

    # ------------------------------------------------------------------
    # Los valores calculados de la hoja, como los manda el navegador
    # ------------------------------------------------------------------
    def _sede_sheets(self, schedule=None, tree=SEDE, order=None, obra=None):
        """``schedule`` = {ítem: {clave: valor}}: lo escrito en CRONOGRAMA."""
        records = {name: [] for name in TABS}
        apus = dict(LIBRARY, **APUS)
        records['INSUMOS'] = [{
            'kind': kind, 'name': name, 'uom': uom, 'price': cost, 'current': cost,
            'currency': self.currency, 'code': code}
            for code, (name, uom, kind, cost) in RESOURCES.items()]
        for code, (name, mode, lines) in apus.items():
            if code == 'ZA1':
                marks = [['APU', 'first:block', len(records['APU']) + 2],
                         ['APU_DETALLE', 'first:block', len(records['APU_DETALLE']) + 2],
                         ['ARMAR APU', 'template:blue', 611]]
            records['APU'].append({'name': name, 'uom': 'm²', 'mode': mode, 'code': code,
                                   'stage': 'p14_sheet_stage', 'unit': unit_cost(code)})
            records['APU_DETALLE'] += [{'apu': code, 'code': part, 'qty': qty}
                                       for part, qty in lines]
        planned = {item: dict(values) for item, values in (schedule or {}).items()}
        for item, name, uom, qty, code, mode, start, end in tree:
            row = {'item': item, 'name': name, 'uom': uom, 'qty_real': qty, 'mode': mode,
                   'start': start, 'end': end, 'state': 'OK' if uom else 'Título'}
            if uom:
                row.update(unit_cost=unit_cost(code), cost_real=round(qty * unit_cost(code), 2))
                if code in RESOURCES:
                    row['cost_no_apu'] = str(unit_cost(code))
                else:
                    row['apu'] = code
                service = code if code in RESOURCES else next(
                    (part for part, _qty in apus[code][2] if part.startswith('ZC-')), '')
                if service:
                    records['CONTRATAS'].append({
                        'item': item, 'service': '%s · %s' % (RESOURCES[service][0], service),
                        'code': service, 'cost': RESOURCES[service][3]})
            records['PRESUPUESTO'].append(row)
            if schedule is None:
                continue
            values = {'item': item, 'name': name, 'mode': mode, 'uom': uom, 'sold_qty': qty,
                      'title': 0 if uom else 1, 'origin': 'Venta',
                      'unit_cost': row.get('unit_cost', '')}
            values.update(planned.pop(item, {}))
            records['CRONOGRAMA'].append(values)
        for item, values in sorted(planned.items()):
            root = next((row for row in tree if row[2] and item.startswith(row[0] + '.')), None)
            entry = {'item': item, 'title': 0, 'origin': 'Obra' if root else 'Fuera de la venta',
                     'uom': root[2] if root else '', 'unit_cost': unit_cost(root[4]) if root else ''}
            entry.update(values)
            at = max((index for index, row in enumerate(records['CRONOGRAMA'])
                      if row['item'] < item), default=-1)
            records['CRONOGRAMA'].insert(at + 1, entry)
        for row in records['CRONOGRAMA']:
            if not row['title'] and (row.get('start') or row.get('fixed')):
                row.setdefault('confirmed', True)
                row.setdefault('date_source', 'Planificador')
            row.setdefault('confirmed', '')
        if schedule is None:
            records.pop('CRONOGRAMA')
        given = dict(OBRA, **(obra or {}))
        sheets = {'OBRA': [[label, given.get(label, '')] for label in OBRA_LABELS],
                  'LISTAS': [['Escrito como', 'Unidad']]}
        claves = [['Pestaña', 'Clave', 'Columna', 'Fila']]
        for name, rows in records.items():
            columns, header = TABS[name]
            sheets[name] = [['']] * (header - 1) + [[column[1] for column in columns]] + [
                [row.get(column[0], '') for column in columns] for row in rows]
            for index, column in enumerate(columns, start=1):
                hidden = name == 'PRESUPUESTO' and column[0] in budget_sheet.PRESUPUESTO_UNKEYED
                claves.append([name, ('x:' if hidden else '') + column[0], index, header])
        if 'CRONOGRAMA' in sheets:
            # Como en la hoja: la leyenda de colores y la fila plantilla, debajo.
            at = [column[0] for column in TABS['CRONOGRAMA'][0]].index('name')
            last = len(sheets['CRONOGRAMA'])
            sheets['CRONOGRAMA'] += [[]] + [[''] * at + [budget_sheet.BAR_LABELS[1]]]
            marks.append(['CRONOGRAMA', 'template:row', last + 10])
        sheets['_CLAVES'] = claves + marks
        return sheets

    # ------------------------------------------------------------------
    # La obra
    # ------------------------------------------------------------------
    def _sell(self):
        """La cotización con lo de la hoja de presupuesto, confirmada."""
        self.order.with_user(self.budgeter).action_construction_open_budget_sheet()
        document = self._document('sale')
        result = document.with_user(self.budgeter).action_construction_send_to_planner(
            self._sede_sheets(), 'budget')
        wizard = self.env['construction.budget.book.wizard'].browse(result['res_id'])
        self.assertTrue(wizard.can_send, wizard.preview_html)
        wizard.accept_warnings = True
        wizard.action_import()
        # Los servicios de contrata los da de alta quien lleva el maestro: el
        # residente no crea productos.
        for code in ('ZC-TAB', 'ZC-SAN', 'ZC-ROC'):
            name, uom, _kind, cost = RESOURCES[code]
            wizard._contract_activity({'uom': self.env.ref('uom.product_uom_unit')}, {
                'code': code, 'name': name, 'uom': uom, 'cost': cost})
        self.order.action_confirm()
        self.project.construction_sale_order_id = self.order
        return document

    def _sede_plan(self):
        """La hoja de planificación, ya armada."""
        document = self._document('plan')
        if not document:
            self.project.with_user(self.planner).action_construction_open_plan_sheet()
            document = self._document('plan')
            document.construction_plan_setup = False
        return document

    def _send(self, schedule, user=None, accept=True, tree=SEDE):
        """Envía el plan: (asistente, plan)."""
        document = self._sede_plan().with_user(user or self.planner)
        result = document.action_construction_send_to_planner(
            self._sede_sheets(schedule=schedule, tree=tree), 'plan')
        wizard = document.env['construction.budget.book.wizard'].browse(result['res_id'])
        if not accept:
            return wizard, None
        self.assertTrue(wizard.can_send, wizard.preview_html)
        wizard.accept_warnings = True
        wizard.action_import()
        plan = self.env['construction.resource.plan'].search(
            [('project_id', '=', self.project.id)], order='id desc', limit=1)
        return wizard, plan

    def _tasks(self):
        return {task.construction_item: task for task in self.env['project.task'].search(
            [('project_id', '=', self.project.id), ('construction_item', '!=', False)])}

    # ------------------------------------------------------------------
    # La hoja en el navegador
    # ------------------------------------------------------------------
    def _sale_sheet_data(self, dates=True):
        """La hoja de venta con lo vendido y, con ``dates``, sus fechas."""
        Project = self.env['project.project']
        values = Project.with_context(construction_with_library=True)._construction_budget_rows(
            self.order, self.project, sold=True)
        given = {row[0]: row[6:] for row in SEDE}
        for row in values['PRESUPUESTO']:
            if dates and given.get(row.get('item')):
                row['start'], row['end'] = given[row['item']]
        values['OBRA'] = [[label, OBRA.get(label, value)] for label, value in values['OBRA']]
        return Project._construction_budget_sheet_data(self.order, self.project, 'sale', values)

    def _catalog(self):
        """«Contrapiso nivelado» en el catálogo, con su análisis de precios
        unitarios en la biblioteca: 22.00 por m²."""
        env = self.env
        env.ref('base.group_user').sudo()._apply_group(
            env.ref('al_construction_planner.group_planner_feature_partida_catalog'))
        uom = env['construction.budget.book.wizard']._uom('m²')
        company = env.company
        cement = env['product.product'].create({
            'name': 'Cemento y arena (test)', 'default_code': 'ZM-CEM', 'type': 'consu',
            'standard_price': 12.0, 'uom_id': uom.id})
        activity = env['construction.labor.activity'].search([('code', '=', 'ZL-ALB')], limit=1)
        recipe = env['construction.execution.template'].create({
            'name': 'Contrapiso nivelado', 'code': 'ZA9', 'company_id': company.id,
            'uom_id': uom.id, 'execution_mode': 'own', 'line_ids': [
                Command.create({'resource_type': 'material', 'product_id': cement.id, 'qty': 1,
                                'product_uom_id': uom.id, 'price_unit': 12.0}),
                Command.create({'resource_type': 'labor', 'activity_id': activity.id,
                                'product_id': activity.product_id.id, 'qty': 0.5,
                                'product_uom_id': uom.id, 'price_unit': 20.0})]})
        plan = env['account.analytic.plan'].create({'name': 'Especialidad ZZ (test)'})
        specialty = env['account.analytic.account'].create({
            'name': 'Pisos ZZ (test)', 'plan_id': plan.id, 'construction_prefix': 'PZZ'})
        return env['construction.partida'].create({
            'name': 'Contrapiso nivelado', 'uom_id': uom.id, 'recipe_id': recipe.id,
            'company_id': company.id, 'specialty_account_id': specialty.id})

    def _browser_plan(self, name, dates=True):
        """La hoja de planificación, por armar en el navegador, y su nombre."""
        self.env.company.construction_worksheet_rows = 60
        self._document('sale').datas = base64.b64encode(
            json.dumps(self._sale_sheet_data(dates)).encode())
        self.project.action_construction_open_plan_sheet()
        document = self._document('plan')
        document.name = name
        self.env.ref('base.user_admin').write({
            'company_ids': [(4, self.order.company_id.id)],
            'company_id': self.order.company_id.id})
        return document

    @classmethod
    def _resident(cls):
        """Residente: planifica y no administra nada."""
        grp = 'al_construction_planner.group_planner_'
        return new_test_user(
            cls.env, 'zz_residente', password='zz_residente', name='Residente ZZ (test)',
            groups=f'{grp}planner,{grp}amounts,documents.group_documents_user')
