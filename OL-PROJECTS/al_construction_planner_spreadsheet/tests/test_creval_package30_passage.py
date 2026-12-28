# -*- coding: utf-8 -*-
"""Paquete 30 de CREVAL, CR-221: del cronograma de Project a PRESUPUESTO, con un
presupuestador sin derechos de administrador. Lo que calcula la hoja se prueba
en el navegador; aquí, lo que decide y devuelve el servidor."""
import base64
import json
import re

from odoo import Command
from odoo.exceptions import UserError
from odoo.tests import HttpCase, new_test_user, no_retry, tagged

from odoo.addons.al_construction_planner.tests.project_file import build_file, taller_rows

from ..models.budget_sheet import PRESUPUESTO, SHEET_LAYOUT
from ..models.project_rows import (
    ACTIVITY, APART, CONTROL, PARTIDA, PROJECT, TITLE, groups_of, passage, project_rows)
from ..models.project_schedule_sheet import COLUMNS, PROJECT_SHEET
from ..models.sheet_keys import col_letter
from .test_creval_package30_homologation import HomologationCommon

KEYS = [column[0] for column in COLUMNS]
BUDGET_KEYS = [column[0] for column in PRESUPUESTO]
WALL, PIPE, HAUL = 'Tabique ZZ (test)', 'Tubería ZZ (test)', 'Acarreo ZZ (test)'


@tagged('post_install', '-at_install')
class TestCrevalPackage30Passage(HomologationCommon):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        env = cls.env
        cls.other_specialty = env['account.analytic.account'].create({
            'name': 'Sanitarias ZZ', 'plan_id': cls.specialty.plan_id.id,
            'construction_prefix': 'ZIS'})
        cls.pipes = env['construction.partida.group'].create({
            'name': 'Redes ZZ', 'specialty_account_id': cls.other_specialty.id})
        meter, whole = env['uom.uom'].create([
            {'name': 'm ZZ221', 'relative_factor': 1.0},
            {'name': 'Global', 'relative_factor': 1.0}])
        assert whole.construction_is_global and not meter.construction_is_global
        cls.wall, cls.pipe, cls.haul = env['construction.partida'].create([
            {'name': name, 'uom_id': uom.id, 'company_id': cls.company.id,
             'specialty_account_id': specialty.id, 'group_id': group.id}
            for name, uom, specialty, group in (
                (WALL, meter, cls.specialty, cls.group),
                (PIPE, meter, cls.other_specialty, cls.pipes),
                (HAUL, whole, cls.specialty, cls.group))])
        cls.order = env['sale.order'].create({
            'partner_id': cls.customer.id, 'user_id': cls.budgeter.id,
            'construction_work_week': 'mon_fri'})

    # ------------------------------------------------------------------
    def _names(self, **names):
        """El taller de 98 filas con otro nombre en ``n<N°>``."""
        rows = taller_rows()
        for row in rows:
            row['name'] = names.get('n%s' % row['number'], row['name'])
        return build_file(rows)

    def _load(self, content, order=None):
        order = (order or self.order).with_user(self.budgeter)
        action = order.action_construction_load_schedule()
        wizard = order.env[action['res_model']].browse(action['res_id'])
        wizard.write({'file': content, 'filename': 'taller.xlsx'})
        self.assertTrue(wizard.can_load, wizard.report_html)
        return wizard, wizard.action_load()

    def _sheet(self, document):
        data = json.loads(document.with_user(self.budgeter).spreadsheet_data)
        return next(sheet for sheet in data['sheets'] if sheet['name'] == PROJECT_SHEET)

    def _written(self, sheet, budget=(), changes=None):
        """Los valores calculados de la hoja: ``changes`` = {N°: {clave: valor}}."""
        cells, rows, effective, places = sheet['cells'], [], {}, {}
        last = max(int(re.sub(r'\D', '', ref)) for ref in cells if ref.startswith('A'))
        for number in range(3, last + 1):
            row = {key: cells.get('%s%s' % (col_letter(index), number), '')
                   for index, key in enumerate(KEYS)}
            if not str(row['number']).isdigit() or not row['key']:
                continue
            row.update((changes or {}).get(int(row['number']), {}))
            if row['what'].startswith('='):
                above = effective.get(row['parent'], '')
                row['what'] = ACTIVITY if row['proposed'] != CONTROL and above in (
                    PARTIDA, APART, ACTIVITY) else row['proposed']
            effective[row['number']], places[number] = row['what'], row
            row['confirmed'] = row['confirmed'] in ('TRUE', True)
            if str(row['item']).startswith('='):
                at = int(re.search(r'\$(\d+)', row['item'])[1])
                row['item'] = budget[at - 3]['item'] if at - 3 < len(budget) else ''
            charged = row['what'] in (PARTIDA, APART)
            row['state'] = '' if not charged else 'Elija la partida' if not row['partida'] \
                else 'Por confirmar' if not row['confirmed'] else 'Listo'
            rows.append(row)
        table = [[], KEYS] + [[row[key] for key in KEYS] for row in rows]
        lines = [[], BUDGET_KEYS] + [[row.get(key, '') for key in BUDGET_KEYS] for row in budget]
        keys = [['Pestaña', 'Clave', 'Columna', 'Fila']]
        for name, names in ((PROJECT_SHEET, KEYS), ('PRESUPUESTO', BUDGET_KEYS)):
            keys += [[name, 'x:state' if key == 'state' and name == 'PRESUPUESTO' else key,
                      index + 1, 2] for index, key in enumerate(names)]
        return {PROJECT_SHEET: table, 'PRESUPUESTO': lines, '_CLAVES': keys}

    def _budget(self, result, budget=()):
        """PRESUPUESTO después de escribir lo que devolvió el servidor."""
        rows, position = [dict(row) for row in budget], 0
        for entry in result['updates']:
            rows[entry['row'] - 3].update(entry['values'])
        for entry in result['inserts']:
            at = (entry['after'] - 2 if entry['after'] else 0) + position
            position += 1
            values = dict(entry['values'])
            rows.insert(at, dict(values, state='' if values.get('uom') else 'Título'))
        return rows

    def _start(self, **names):
        content = self._names(**dict({
            'n5': HAUL, 'n28': WALL, 'n29': 'Habilitación ZZ', 'n30': 'Estructura ZZ',
            'n49': PIPE, 'n50': 'Excavación ZZ', 'n27': 'Inicio protocolo ZZ'}, **names))
        _wizard, action = self._load(content)
        self.assertEqual(action['params']['construction_sheet'], PROJECT_SHEET)
        document = self.env['documents.document'].browse(action['params']['spreadsheet_id'])
        return content, document

    def _everything(self, sheet, budget=(), **changes):
        """Lo que no interesa a la prueba va en «No va»."""
        rows = taller_rows()
        titles = {row['number'] for row, below in zip(rows, rows[1:])
                  if below['level'] > row['level']}
        wanted = {row['number']: {'what': 'No va'} for row in rows if row['number'] not in titles}
        wanted.update({int(key[1:]): dict({'what': PARTIDA}, **values)
                       for key, values in changes.items()})
        return self._written(sheet, budget, wanted)

    # ------------------------------------------------------------------
    def test_cr221_rows(self):
        """Criterio 1: qué es cada fila."""
        _content, document = self._start()
        rows = self._written(self._sheet(document))[PROJECT_SHEET][2:]
        what = [row[KEYS.index('what')] for row in rows]
        self.assertEqual(len(rows), 98)
        self.assertEqual([what.count(kind) for kind in (PROJECT, TITLE, PARTIDA, CONTROL)],
                         [1, 20, 52, 25])
        state = {int(row[0]): row[KEYS.index('state')] for row in rows}
        self.assertEqual((state[5], state[28], state[49], state[27]),
                         ('Listo', 'Listo', 'Listo', ''))
        self.assertNotEqual(state[29], 'Listo')
        self.assertFalse(self.order.order_line)

    def test_cr221_passage(self):
        """Criterios 3, 5, 6, 7, 9, 10 y 12."""
        _content, document = self._start()
        mine = document.with_user(self.budgeter)
        label = self.wall._construction_sheet_label()
        joined = {'partida': label['name'], 'uom': label['uom'], 'catalog': label['label'],
                  'confirmed': 'TRUE'}
        pipe = self.pipe._construction_sheet_label()
        changes = {'n5': {'what': PARTIDA}, 'n28': {'what': PARTIDA}, 'n29': dict(joined),
                   'n30': dict(joined), 'n49': {'what': PARTIDA}, 'n50': {
                       'partida': pipe['name'], 'uom': pipe['uom'], 'catalog': pipe['label'],
                       'confirmed': 'TRUE'}}
        sheets = self._everything(self._sheet(document), **changes)
        review = mine.construction_passage_review(sheets)
        self.assertEqual((review['new'], review['known'], review['titles']), (3, 0, 4))
        self.assertEqual([entry['numbers'] for entry in review['joined']],
                         [['28', '29', '30'], ['49', '50']])
        self.assertFalse(review['homologation']['rows'])
        result = mine.construction_passage(sheets)
        budget = self._budget(result)
        by_name = {row['name']: row for row in budget}
        self.assertEqual([row['item'] for row in budget],
                         ['01', '01.01', '01.01.01', '01.01.02', '02', '02.01', '02.01.01'])
        self.assertEqual((by_name[HAUL]['qty_real'], by_name[WALL]['qty_real']), (1, ''))
        self.assertEqual((by_name[WALL]['start'], by_name[WALL]['end']),
                         ('2026-07-22', '2026-07-27'))
        self.assertEqual(by_name[WALL]['project'], '28, 29, 30')
        # Lo confirmado se recuerda y no es un alias.
        known = self.env['construction.partida.equivalence'].search([
            ('company_id', '=', self.company.id)])
        self.assertEqual({(line.name, line.partida_id) for line in known}, {
            ('Habilitación ZZ', self.wall), ('Estructura ZZ', self.wall),
            ('Excavación ZZ', self.pipe)})
        self.assertFalse(self.wall.alias_ids | self.pipe.alias_ids)
        match = self.env['construction.partida']._construction_match(
            'Habilitación ZZ', company=self.company, similar=False)
        self.assertEqual(match[1], 'none', 'Un libro con ese nombre se lee igual que antes.')

        # Otra vez, sin cambios: nada nuevo y sin tocar metrados ni nombres.
        for entry in result['rows']:
            row = sheets[PROJECT_SHEET][entry['row'] - 1]
            row[KEYS.index('item')] = entry['item']
            for key, value in entry['values'].items():
                row[KEYS.index(key)] = value
        self.assertEqual(mine._construction_passage_items(sheets), {
            '5': ['01.01.01'], '28': ['01.01.02'], '29': ['01.01.02'], '30': ['01.01.02'],
            '49': ['02.01.01'], '50': ['02.01.01']})
        self.order._construction_store_schedule_items(mine._construction_passage_items(sheets))
        self.assertEqual(self.order._construction_schedule_partidas()[50], ['02.01.01'])
        by_name[WALL].update(qty_real=60, name='Tabique editado')
        sheets['PRESUPUESTO'] = [[], BUDGET_KEYS] + [
            [row.get(key, '') for key in BUDGET_KEYS] for row in budget]
        again = mine.construction_passage(sheets)
        self.assertEqual((again['new'], again['known'], again['inserts']), (0, 3, []))
        self.assertEqual({key for entry in again['updates'] for key in entry['values']},
                         {'start', 'end', 'project'})

        # Cargar el mismo archivo conserva lo elegido y el ítem.
        stamp = self.order._construction_schedule_stamp()
        taken = mine.construction_schedule_take(stamp, sheets)
        kept = {int(row[0]): dict(zip(KEYS, row)) for row in self._written(
            taken['sheet'], budget)[PROJECT_SHEET][2:]}
        self.assertEqual((kept[29]['partida'], kept[29]['confirmed'], kept[29]['item'],
                          kept[51]['what']), (WALL, True, '01.01.02', 'No va'))
        self.assertTrue(kept[29]['passed'])

        # En otra cotización, lo confirmado llega confirmado.
        self.order = self.order.copy({'user_id': self.budgeter.id})
        _content, second = self._start()
        rows = {int(row[0]): dict(zip(KEYS, row))
                for row in self._written(self._sheet(second))[PROJECT_SHEET][2:]}
        self.assertEqual((rows[30]['partida'], rows[30]['state']), (WALL, 'Listo'))

    def test_cr221_new_partida(self):
        """Criterios 14 y 18: un nombre fuera del catálogo se homologa al
        pasar; sin responder, no escribe nada."""
        _content, document = self._start()
        mine = document.with_user(self.budgeter)
        sheets = self._everything(self._sheet(document), n5={'what': PARTIDA}, n28={
            'what': PARTIDA, 'partida': 'Letrero ZZ', 'uom': '', 'catalog': '',
            'confirmed': 'TRUE'})
        review = mine.construction_passage_review(sheets)
        [row] = review['homologation']['rows']
        self.assertEqual((row['name'], row['number']), ('Letrero ZZ', '28'))
        with self.assertRaises(UserError):
            mine.construction_passage(sheets)
        answer = dict({key: row[key] for key in ('key', 'sheet', 'item', 'name', 'uom_id')},
                      answer='new', values={
                          'name': 'Letrero ZZ', 'uom_id': self.wall.uom_id.id,
                          'specialty_id': self.specialty.id, 'group_id': self.group.id})
        result = mine.construction_passage(sheets, [answer])
        self.assertIn('Letrero ZZ', [row['name'] for row in self._budget(result)])
        proposal = self.env['construction.partida'].search([('name', '=', 'Letrero ZZ')])
        self.assertEqual(proposal.state, 'proposed')

    def test_c2_without_section(self):
        """Correcciones, punto 2: la partida sin sub-especialidad se completa al
        pasar, queda en el catálogo y no se pregunta otra vez."""
        self.wall.group_id = False
        _content, document = self._start()
        mine = document.with_user(self.budgeter)
        sheets = self._everything(self._sheet(document), n5={'what': PARTIDA}, n28={'what': PARTIDA})
        [row] = mine.construction_passage_review(sheets)['ungrouped']
        self.assertEqual((row['id'], row['name'], row['number'], row['specialty']),
                         (self.wall.id, WALL, '28', self.specialty.name))
        self.assertIn({'value': self.group.id, 'label': self.group.name}, row['groups'])
        with self.assertRaisesRegex(UserError, 'Elija la sub-especialidad de «%s»' % re.escape(WALL)):
            mine.construction_passage(sheets)
        with self.assertRaises(UserError):
            mine.construction_passage(sheets, [], [
                {'partida_id': self.wall.id, 'group_id': self.pipes.id}])
        self.assertFalse(self.wall.group_id)
        result = mine.construction_passage(sheets, [], [
            {'partida_id': self.wall.id, 'group_id': self.group.id}])
        self.assertEqual(self.wall.group_id, self.group)
        by_name = {row['name']: row['item'] for row in self._budget(result)}
        self.assertEqual(by_name[WALL], '01.01.02', 'Debajo del título elegido.')
        message = self.wall.message_ids.filtered(lambda m: self.order.name in (m.body or ''))
        self.assertEqual(message.author_id, self.budgeter.partner_id)
        self.assertFalse(mine.construction_passage_review(sheets)['ungrouped'])

    def test_c3_order_of_titles(self):
        """Correcciones, punto 3: los títulos van en el orden del cronograma, no en
        el del código de la sub-especialidad."""
        places = [('Arquitectura', 'Obras menores', 'S09'), ('Arquitectura', 'Pisos', 'S05'),
                  ('Arquitectura', 'Obras menores', 'S09'), ('Provisionales', 'Limpieza', 'S01'),
                  ('Arquitectura', 'Muros', 'S01')]
        rows = [{'_row': index + 3, 'number': index + 1, 'name': 'Tarea %s' % index, 'what': PARTIDA,
                 'partida': 'Partida %s' % index, 'uom': 'm', 'catalog': '', 'parent': '',
                 'qty': 1, 'item': '', 'start': '2026-07-13', 'end': '2026-07-14'}
                for index in range(len(places))]

        def catalog(group):
            index = int(group['partida'].split()[1])
            specialty, name, code = places[index]
            return {'name': group['partida'], 'uom': 'm', 'label': 'L%s' % index, 'apu': '',
                    'specialty': specialty, 'group': name, 'group_code': code, 'whole': False}

        def items(result):
            return {entry['values']['name']: entry['values']['item'] for entry in result['inserts']}
        self.assertEqual(items(passage(rows, [], catalog)), {
            'Arquitectura': '01', 'Obras menores': '01.01', 'Partida 0': '01.01.01',
            'Partida 2': '01.01.02', 'Pisos': '01.02', 'Partida 1': '01.02.01', 'Muros': '01.03',
            'Partida 4': '01.03.01', 'Provisionales': '02', 'Limpieza': '02.01',
            'Partida 3': '02.01.01'})
        # Con partidas en la hoja, los títulos nuevos van al final de su especialidad.
        budget = [
            {'_row': 3, 'item': '01', 'name': 'Arquitectura', 'uom': '', 'title': True, 'catalog': ''},
            {'_row': 4, 'item': '01.01', 'name': 'Muros', 'uom': '', 'title': True, 'catalog': ''},
            {'_row': 5, 'item': '01.01.01', 'name': 'Partida 4', 'uom': 'm', 'title': False,
             'catalog': 'L4'}]
        found = items(passage(rows, budget, catalog))
        self.assertEqual((found['Obras menores'], found['Pisos'], found['Partida 0']),
                         ('01.02', '01.03', '01.02.01'))
        self.assertNotIn('Partida 4', found)

    def test_cr221_guards(self):
        """Filas por revisar, dos personas a la vez, venta confirmada y hoja con
        la plantilla anterior."""
        _content, document = self._start()
        mine = document.with_user(self.budgeter)
        with self.assertRaisesRegex(UserError, 'Falta revisar la fila'):
            mine.construction_passage_review(self._written(self._sheet(document)))
        sheets = self._everything(self._sheet(document), n5={'what': PARTIDA})
        other = new_test_user(
            self.env, 'p30_otro', name='Otro presupuestador (test 30)',
            groups='al_construction_planner_spreadsheet.group_construction_budgeter,'
                   'sales_team.group_sale_salesman_all_leads')
        mine.construction_passage(sheets)
        document.access_ids = [Command.create({'partner_id': other.partner_id.id, 'role': 'edit'})]
        with self.assertRaisesRegex(UserError, 'está pasando el cronograma'):
            document.with_user(other).construction_passage(sheets)
        document.construction_sheet_layout = SHEET_LAYOUT - 1
        with self.assertRaisesRegex(UserError, 'plantilla anterior'):
            self._load(self._names())
        self.order.state = 'sale'
        with self.assertRaisesRegex(UserError, 'ya está confirmada'):
            mine.construction_passage_review(sheets)

    def test_cr221_other_books(self):
        reader = self.env['construction.schedule.file'].with_user(self.budgeter)
        self.assertIn('Cargar Excel a la hoja', reader._other_book_message(['CRONOGRAMA', '_ODOO']))
        self.assertIn('Importar libro', reader._other_book_message(['APU_DETALLE', 'PRESUPUESTO']))

    def test_cr221_calendar_note(self):
        self.order.construction_work_week = False
        self.company.resource_calendar_id = self.env['resource.calendar'].create({
            'name': 'Lunes a sábado ZZ', 'company_id': self.company.id, 'attendance_ids': [
                Command.create({'name': day, 'dayofweek': day, 'hour_from': 8, 'hour_to': 16,
                                'day_period': 'morning'}) for day in '012345']})
        order = self.order.with_user(self.budgeter)
        action = order.action_construction_load_schedule()
        wizard = order.env[action['res_model']].browse(action['res_id'])
        wizard.write({'file': build_file(), 'filename': 'taller.xlsx'})
        self.assertRegex(wizard.order_note, r'\d+ de 77 fechas no coinciden con Project')

    def test_cr221_places_and_apart(self):
        """Punto 17, «Partida aparte» y las que ya estaban, sin la hoja."""
        def row(number, parent, what=PARTIDA, **values):
            return dict({'number': number, 'name': 'Fila %s' % number, 'parent': parent,
                         'what': what, 'partida': 'Tabique', 'uom': 'm²', 'catalog': 'T · m² · 1',
                         'qty': '', 'item': '', 'start': '2026-07-0%s' % (number % 9 + 1),
                         'end': '2026-07-09'}, **values)
        rows = [row(1, '', TITLE, name='Piso 1'), row(2, 1), row(3, '', TITLE, name='Piso 2'),
                row(4, 3), row(5, 3, qty=4), row(6, 3, APART), row(7, 6, ACTIVITY)]
        self.assertEqual([len(group['rows']) for group in groups_of(rows)], [1, 2, 1])
        record = {'name': 'Tabique', 'uom': 'm²', 'label': 'T · m² · 1', 'specialty': 'Arq',
                  'group': 'Muros', 'group_code': 'S01', 'apu': '', 'whole': False}
        result = passage(rows, [], lambda group: dict(record))
        values = [entry['values'] for entry in result['inserts']][2:]
        self.assertEqual([value['name'] for value in values],
                         ['Tabique · Piso 1', 'Tabique · Piso 2', 'Tabique'])
        self.assertEqual([value['client_description'] for value in values], ['', '', 'Fila 6'])
        self.assertEqual(values[1]['qty_real'], 4)
        self.assertEqual(values[2]['project'], '6, 7')
        budget = [
            {'_row': 3, 'item': '01', 'name': 'Otras', 'uom': '', 'title': True},
            {'_row': 4, 'item': '01.05', 'name': 'Otra', 'uom': 'm²', 'title': False},
            {'_row': 5, 'item': '02', 'name': 'Arq', 'uom': '', 'title': True},
            {'_row': 6, 'item': '02.01', 'name': 'Muros', 'uom': '', 'title': True},
            {'_row': 7, 'item': '02.01.07', 'name': 'Tabique · Piso 2', 'uom': 'm²',
             'title': False},
            {'_row': 8, 'item': '03', 'name': 'Final', 'uom': '', 'title': True}]
        result = passage(rows, budget, lambda group: dict(record))
        self.assertEqual((result['new'], result['known'], result['titles']), (2, 1, 0))
        self.assertEqual([(entry['after'], entry['values']['item']) for entry in
                          result['inserts']], [(7, '02.01.08'), (7, '02.01.09')])
        self.assertEqual([entry['row'] for entry in result['updates']], [7])

    def test_cr221_template_rows(self):
        """Punto 10: con la plantilla, la jerarquía dice qué es cada fila."""
        def row(number, level, parent, **values):
            return dict({'number': number, 'name': 'Fila %s' % number, 'level': level,
                         'parent': parent, 'days': 1, 'preds': '', 'summary': False,
                         'start': '2026-07-13', 'end': '2026-07-13'}, **values)
        rows = [row(1, 1, False, summary=True), row(2, 2, 1, summary=True, qty=12.0),
                row(3, 3, 2), row(4, 2, 1, summary=True, partida_id=7), row(5, 3, 4),
                row(6, 2, 1, partida_id=7), row(7, 2, 1, days=0)]
        guess = ({'name': 'P', 'uom': 'm', 'label': 'P · m'}, False)
        sure = (guess[0], True)
        result = project_rows({'rows': rows, 'root': 1},
                              lambda line: sure if line.get('partida_id') else guess)
        self.assertEqual([line['proposed'] for line in result],
                         [PROJECT, PARTIDA, PARTIDA, APART, PARTIDA, APART, CONTROL])
        self.assertEqual((result[1]['partida'], result[1]['confirmed'], result[1]['catalog']),
                         ('Fila 2', True, ''), 'Sin partida elegida es nueva.')
        self.assertFalse(result[2]['partida'], 'Una actividad no propone partida.')


@tagged('post_install', '-at_install')
class TestCrevalPackage30PassageScreen(TestCrevalPackage30Passage, HttpCase):
    """La pestaña, el botón, la ventana y el «Deshacer», con el modelo de la
    hoja en el navegador y el servidor de verdad."""

    test_cr221_rows = test_cr221_passage = test_cr221_new_partida = test_cr221_guards = None
    test_cr221_other_books = test_cr221_calendar_note = test_cr221_places_and_apart = test_cr221_template_rows = None
    test_c2_without_section = test_c3_order_of_titles = None

    @no_retry
    def test_cr221_screen(self):
        _content, document = self._start(n29='Habilitación de fierro', n30='Izado de grúa')
        document.name = 'Hoja del taller (test 30)'
        self.env.ref('base.user_admin').write({
            'company_ids': [Command.link(self.company.id)], 'company_id': self.company.id})
        self.browser_js(
            '/web/tests?headless&loglevel=2&preset=desktop&timeout=120000'
            '&filter=@al_construction_planner_spreadsheet/sheet/passage',
            '', '', login='admin', timeout=300, success_signal='[HOOT] Test suite succeeded')

    @no_retry
    def test_c9_sync(self):
        """Correcciones, punto 9: con envíos que fallan, la hoja termina guardada."""
        _content, document = self._start()
        document.name = 'Hoja que se guarda (test 30)'
        self.env.ref('base.user_admin').write({
            'company_ids': [Command.link(self.company.id)], 'company_id': self.company.id})
        self.browser_js(
            '/web/tests?headless&loglevel=2&preset=desktop&timeout=120000'
            '&filter=@al_construction_planner_spreadsheet/sheet/sheet_sync',
            '', '', login='admin', timeout=300, success_signal='[HOOT] Test suite succeeded')
