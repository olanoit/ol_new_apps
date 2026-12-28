# -*- coding: utf-8 -*-
"""Paquete 30 de CREVAL, CR-225: la obra vuelve de Project."""
import base64
from datetime import date, datetime, timedelta

from lxml import etree

from odoo import Command, fields
from odoo.exceptions import AccessError, UserError
from odoo.tests import HttpCase, new_test_user, tagged

from .test_creval_package_15 import PLANNER
from .test_creval_package_30_download import DownloadCase

NS = 'http://schemas.microsoft.com/project'
KINDS = {'FF': '0', 'FS': '1', 'SF': '2', 'SS': '3'}


def tag(name):
    return '{%s}%s' % (NS, name)


class ProjectFile:
    """El archivo descargado, editado como lo guarda Project."""

    def __init__(self, content, calendar):
        self.root = etree.fromstring(content)
        self.tasks = self.root.find(tag('Tasks'))
        self.calendar = calendar
        self.last = 5000

    def _get(self, node, name):
        return node.findtext(tag(name))

    def _set(self, node, name, value):
        child = node.find(tag(name))
        if child is None:
            child = etree.SubElement(node, tag(name))
        child.text = str(value)

    def row(self, name):
        found = [node for node in self.tasks if self._get(node, 'Name') == name]
        assert len(found) == 1, (name, len(found))
        return found[0]

    def by_task(self, task):
        key = '-%s' % task.id
        return next(node for node in self.tasks for value in node.iter(tag('Value'))
                    if (value.text or '').endswith(key) and '|' not in value.text)

    def dates(self, node, start, end, days=None):
        days = self.calendar.count(start, end) if days is None else days
        self._set(node, 'Start', datetime.combine(start, datetime.min.time().replace(
            hour=8)).isoformat())
        self._set(node, 'Finish', datetime.combine(end, datetime.min.time().replace(
            hour=17 if days else 8)).isoformat())
        self._set(node, 'Duration', 'PT%sH0M0S' % (days * 8))
        self._set(node, 'Milestone', 0 if days else 1)

    def field(self, node, label, value):
        """Una columna de Odoo de la fila; vacía, se quita."""
        field_id = next(self._get(attribute, 'FieldID') for attribute in self.root.find(
            tag('ExtendedAttributes')) if self._get(attribute, 'Alias') == label)
        for attribute in node.findall(tag('ExtendedAttribute')):
            if self._get(attribute, 'FieldID') == field_id:
                node.remove(attribute)
        if value:
            attribute = etree.SubElement(node, tag('ExtendedAttribute'))
            etree.SubElement(attribute, tag('FieldID')).text = field_id
            etree.SubElement(attribute, tag('Value')).text = str(value)

    def link(self, node, source, kind='FS', days=0):
        link = etree.SubElement(node, tag('PredecessorLink'))
        for name, value in (('PredecessorUID', self._get(source, 'UID')), ('Type', KINDS[kind]),
                            ('LinkLag', days * 4800), ('LagFormat', 7)):
            etree.SubElement(link, tag(name)).text = str(value)

    def _block(self, node):
        level, nodes = int(self._get(node, 'OutlineLevel')), list(self.tasks)
        start = nodes.index(node)
        end = start + 1
        while end < len(nodes) and int(self._get(nodes[end], 'OutlineLevel')) > level:
            end += 1
        return nodes[start:end]

    def add(self, parent, name, start, end, qty=None, days=None, level=None):
        """Una fila nueva, al final de las de ``parent``."""
        self.last += 1
        node = etree.Element(tag('Task'))
        depth = level or int(self._get(parent, 'OutlineLevel')) + 1
        for key, value in (('UID', self.last), ('ID', self.last), ('Name', name),
                           ('OutlineLevel', depth), ('Summary', 0), ('Manual', 0)):
            self._set(node, key, value)
        self.dates(node, start, end, days)
        if qty:
            self.field(node, 'Metrado', qty)
        self._block(parent)[-1].addnext(node)
        self._set(parent, 'Summary', 1)
        return node

    def remove(self, node):
        gone = self._block(node)
        uids = {self._get(one, 'UID') for one in gone}
        for one in gone:
            self.tasks.remove(one)
        for task in self.tasks:
            for link in task.findall(tag('PredecessorLink')):
                if self._get(link, 'PredecessorUID') in uids:
                    task.remove(link)

    def content(self):
        for number, node in enumerate(self.tasks, start=1):
            self._set(node, 'ID', number)
        return base64.b64encode(etree.tostring(self.root, xml_declaration=True, encoding='UTF-8'))


class LoadCase(DownloadCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        # Un nivel debajo de la partida: se puede dividir en subpartidas.
        cls.levels.line_ids = [Command.create({
            'sequence': 4, 'name': 'Subpartida', 'role': 'work_sublevel'})]

    def setUp(self):
        super().setUp()
        self.Load = self.env['construction.project.load'].with_user(self.planner)

    def _file(self, project=None):
        project = project or self.taller
        return ProjectFile(self._download(project)[1], project._construction_work_days())

    def _load(self, file, project=None, user=None):
        """``(carga, lo que ve la pantalla)``"""
        payload = self.Load.with_user(user or self.planner).read_file(
            (project or self.taller).id, 'taller_Planificado.xml', file.content())
        return self.Load.browse(payload['id']), payload

    def _counts(self, payload):
        return {count['key']: count['count'] for count in payload['counts']}

    def _shown(self, payload, name):
        found = [row for group in payload['groups'] for row in group['rows']
                 if name in row['name']]
        self.assertEqual(len(found), 1, name)
        return found[0]

    def _apply(self, load, **answers):
        payload = load.answer(answers) if answers else load.compare()
        self.assertTrue(payload['can_apply'], (payload['pending_text'], payload['blocking']))
        return load.apply_load(payload['stamp'])

    def _approve(self, plan):
        plan.state = 'to_approve'
        plan.with_user(self.head).sudo()._write_approved()

    def _approved_plan(self):
        lines = self._stages(self._partida(self.taller, 'Tabique de drywall'), self.works)
        self._approve(lines.plan_id)
        self.assertIn(lines.plan_id.state, ('approved', 'in_progress'))
        return lines

    def _find(self, name):
        return self.env['project.task'].search([
            ('project_id', '=', self.taller.id), ('name', 'like', name)])

    def _snapshot(self):
        return {task.id: task._construction_kept_values() for task in self._tasks(self.taller)}


@tagged('post_install', '-at_install')
class TestCrevalPackage30Load(LoadCase):

    def test_same_file_changes_nothing(self):
        """Criterio 1."""
        load, payload = self._load(self._file())
        self.assertEqual(self._counts(payload), {'same': 143})
        self.assertFalse(payload['can_apply'])
        with self.assertRaises(UserError):
            load.apply_load(payload['stamp'])

    def test_what_is_refused_to_read(self):
        """El archivo del cliente, el de otra obra, el Excel y el que perdió la
        clave."""
        client = self._download(use='client')[1]
        with self.assertRaisesRegex(UserError, 'se descargó para el cliente'):
            self.Load.read_file(self.taller.id, 'x.xml', base64.b64encode(client))
        with self.assertRaisesRegex(UserError, 'vuelven con el archivo .xml'):
            self.Load.read_file(self.taller.id, 'x.xlsx', base64.b64encode(b'PK\x03\x04'))
        other = self._site('P30-09')
        content = self._file().content()
        with self.assertRaisesRegex(UserError, 'es de la obra'):
            self.Load.read_file(other.id, 'x.xml', content)
        file = self._file()
        file.field(file.tasks[0], 'Clave Odoo', None)
        with self.assertRaisesRegex(UserError, 'perdió la columna'):
            self._load(file)
        reader = new_test_user(self.env, 'p30_view', groups=PLANNER + 'group_planner_plan_viewer')
        with self.assertRaises(AccessError):
            self._load(self._file(), user=reader)

    def _edited(self):
        """La obra trabajada en Project, con lo de la muestra."""
        site, file = self.taller, self._file()
        wall = self._partida(site, 'Tabique de drywall')
        self.first, self.second = wall.child_ids.sorted('gantt_number')[:2]
        slab = self._row(site, 20)[0]
        file.field(file.by_task(slab.parent_id), 'Metrado', 90)
        sold = self._row(site, 34)[0].parent_id
        file._set(file.by_task(sold), 'Name', 'Otro nombre')
        return file, wall, slab, sold

    def test_the_comparison(self):
        """Puntos 4 a 9: lo que viene de la venta, lo que cambia, lo nuevo, lo que
        falta y lo que no se sabe dónde va."""
        file, wall, slab, sold = self._edited()
        calendar = self.taller._construction_work_days()
        start, end = self._days(self.first)
        file.dates(file.by_task(self.first), start, calendar.add(end, 1))
        file.add(file.by_task(wall), 'Trazo y replanteo (test)', start, start)
        for name, qty in (('Zona A', 6), ('Zona B', 3)):
            file.add(file.by_task(sold), name, start, end, qty=qty)
        title = wall.parent_id
        file.add(file.by_task(title), 'Piso nuevo (test)', start, end, qty=25)
        file.add(file.tasks[0], 'Andamio (test)', start, start, level=2)
        controls = self._tasks(self.taller).filtered(
            lambda t: t.construction_schedule_row == 'group')
        file.add(file.by_task(controls), 'Entrega de la zona A', start, start, days=0)
        gone = self._row(self.taller, 98)
        file.remove(file.by_task(gone))
        load, payload = self._load(file)
        self.assertEqual(self._counts(payload), {
            'new': 5, 'change': 1, 'place': 1, 'refused': 2, 'missing': 1, 'same': 139})
        self.assertIn('Use «Metrado de obra» en la hoja', self._shown(
            payload, slab.parent_id.name)['notes'][0])
        self.assertEqual(self._shown(payload, 'Otro nombre')['notes'], ['Viene de la venta.'])
        zones = self._shown(payload, 'Zona A, Zona B')
        self.assertEqual(zones['what'], '2 subpartidas')
        self.assertEqual(zones['result'], 'Nuevas, con aviso')
        self.assertEqual(zones['warnings'][0],
                         'Suman 9.00 de 10.00: corríjalo en la hoja antes de enviar.')
        self.assertEqual(self._shown(payload, 'Piso nuevo (test)')['color'], 'outside')
        self.assertEqual(self._shown(payload, 'Andamio')['input'], 'place')
        self.assertEqual(self._shown(payload, 'Entrega de la zona A')['what'], 'Hito')
        self.assertIn('ubicar 1 fila', payload['pending_text'])
        self.assertFalse(payload['can_apply'])
        with self.assertRaisesRegex(UserError, 'ubicar 1 fila'):
            load.apply_load(payload['stamp'])
        key = self._shown(payload, 'Andamio')['key']
        self.assertIn(title.id, [place['id'] for place in payload['places']])
        payload = load.answer({key: {'place': title.id}})
        self.assertTrue(payload['can_apply'])
        before = {partida.id: partida.name for partida in slab.parent_id | sold}
        result = load.apply_load(payload['stamp'])
        self.assertTrue(result['done'])
        self.assertIn('4 entran a la hoja', result['text'])
        # Lo vendido no cambió; lo nuevo cuelga de lo suyo, con su código.
        self.assertEqual({task.id: task.name for task in slab.parent_id | sold}, before)
        self.assertEqual(slab.parent_id.construction_qty, 10)
        self.assertEqual(self._days(self.first), (start, calendar.add(end, 1)))
        trace = self._find('Trazo y replanteo (test)')
        self.assertEqual((trace.parent_id, trace.construction_schedule_row), (wall, 'activity'))
        zone = self._find('Zona A').filtered('construction_level')
        self.assertEqual(zone.parent_id, sold)
        self.assertEqual(zone.construction_item, sold.construction_item + '.01')
        self.assertEqual(zone.construction_qty, 6)
        self.assertFalse(zone.construction_out_of_sale or zone.sale_line_id)
        floor, scaffold = self._find('Piso nuevo (test)'), self._find('Andamio (test)')
        self.assertTrue(floor.construction_out_of_sale and scaffold.construction_out_of_sale)
        self.assertEqual((floor | scaffold).parent_id, title)
        self.assertEqual(len(set((title.child_ids).mapped('construction_item'))),
                         len(title.child_ids))
        self.assertTrue(gone.exists().active)
        numbers = self._tasks(self.taller).mapped('gantt_number')
        self.assertEqual(sorted(numbers), list(range(1, 150)))
        self.assertEqual(load.state, 'applied')
        self.assertEqual(load.sheet_state, 'add')
        self.assertEqual(len(load.sheet_rows), 4)
        # El mismo archivo otra vez: no duplica nada.
        _again, payload = self._load(file)
        self.assertFalse({'new', 'change', 'place'} & set(self._counts(payload)),
                         payload['counts'])
        # Solo lo que viene de la venta; la que se ubicó a mano ya no se pregunta.
        self.assertEqual(self._counts(payload)['refused'], 2, payload['groups'])

    def test_changes_on_both_sides(self):
        """Punto 6: se elige el archivo u Odoo."""
        file = self._file()
        row = self._partida(self.taller, 'Tabique de drywall').child_ids.sorted('gantt_number')[-1]
        calendar = self.taller._construction_work_days()
        start, end = self._days(row)
        file.dates(file.by_task(row), start, calendar.add(end, 2))
        self._move(row, end=calendar.add(end, 1), chain=False)
        load, payload = self._load(file)
        shown = self._shown(payload, row.name)
        self.assertEqual((shown['input'], shown['result']), ('choose', 'Elija uno'))
        self.assertEqual(len(shown['options']), 2)
        self.assertIn('elegir en 1', payload['pending_text'])
        self.assertFalse(load.answer({shown['key']: {'choose': 'odoo'}})['can_apply'])
        self._apply(load, **{shown['key']: {'choose': 'file'}})
        self.assertEqual(self._days(row), (start, calendar.add(end, 2)))

    def test_links_and_circle(self):
        site, file = self.taller, self._file()
        wall = self._partida(site, 'Tabique de drywall')
        one, two = wall.child_ids.sorted('gantt_number')[:2]
        far = self._row(site, 98)
        file.link(file.by_task(far), file.by_task(one), 'SS', 2)
        load, payload = self._load(file)
        self.assertEqual(self._counts(payload)['change'], 1)
        self._apply(load)
        link = self.env['al.gantt.link'].search([
            ('successor_id', '=', far.id), ('predecessor_id', '=', one.id)])
        self.assertEqual((link.link_type, link.lag), ('SS', 2))
        file = self._file()
        file.link(file.by_task(one), file.by_task(far))
        try:
            _load, payload = self._load(file)
        except UserError as error:
            self.assertIn('círculo', str(error).lower())
        else:
            self.assertIn('círculo', payload['blocking'])
            self.assertFalse(payload['can_apply'])

    def test_order_and_started_partidas(self):
        """Puntos 14 a 16."""
        site = self.taller
        site.user_id = self.head
        wall = self._partida(site, 'Tabique de drywall')
        line = self._stages(wall, self.works)
        order = self._contract(line)
        rows = wall.child_ids.sorted('gantt_number')
        calendar = site._construction_work_days()
        first = min(rows, key=lambda row: self._days(row)[0])
        start, end = self._days(first)
        file = self._file()
        file.dates(file.by_task(first), calendar.add(start, -1), end)
        file.add(file.by_task(wall), 'División (test)', start, end, qty=2)
        load, payload = self._load(file)
        self.assertEqual(self._shown(payload, 'División')['result'], 'No se aplica')
        shown = self._shown(payload, first.name)
        self.assertIn('Se avisa al coordinador', ' '.join(shown['notes']))
        self.assertIn(order.name, ' '.join(shown['notes']))
        self._apply(load)
        self.assertEqual(self._days(first), (start, end))
        activity = site.activity_ids.filtered(lambda a: 'Project' in (a.summary or ''))
        self.assertEqual(activity.user_id, self.head)
        # Otra vez el mismo archivo: ni se pregunta ni se avisa.
        _again, payload = self._load(file)
        self.assertEqual(self._counts(payload), {'refused': 1, 'same': 143})
        self.assertFalse(payload['can_apply'])

    def test_started_partida_asks_the_reason(self):
        site = self.taller
        wall = self._partida(site, 'Tabique de drywall')
        first = min(wall.child_ids, key=lambda row: self._days(row)[0])
        start, end = self._days(first)
        line = self._stages(wall, self.works)
        line.plan_id.state = 'approved'
        self.env['construction.task.progress'].create({
            'plan_line_id': line.id, 'task_id': wall.id, 'date': start,
            'activity_id': self.activity.id, 'qty': 1,
            'attachment_ids': [Command.create({'name': 'foto.png', 'raw': b'foto'})]})
        line.plan_id.state = 'draft'
        self.assertTrue(wall._construction_date_holds())
        calendar = site._construction_work_days()
        file = self._file()
        file.dates(file.by_task(first), calendar.add(start, 1), calendar.add(end, 1))
        load, payload = self._load(file)
        shown = self._shown(payload, first.name)
        self.assertEqual((shown['input'], shown['result']), ('start', 'Conserva el inicio'))
        question = load.start_question(shown['key'])
        self.assertIn('Tabique', question['name'])
        payload = load.answer({shown['key']: {'start': 'Llegó tarde el material'}})
        self.assertEqual(self._shown(payload, first.name)['result'], 'Cambia el inicio')
        self._apply(load)
        self.assertEqual(self._days(first)[0], calendar.add(start, 1))
        self.assertIn('Llegó tarde el material', ' '.join(
            str(body) for body in site.message_ids.mapped('body')))

    def test_started_partida_keeps_its_start(self):
        """Criterio 13: la que conservó su inicio no sale otra vez."""
        wall = self._partida(self.taller, 'Tabique de drywall')
        first = min(wall.child_ids, key=lambda row: self._days(row)[0])
        start, end = self._days(first)
        line = self._stages(wall, self.works)
        line.plan_id.state = 'approved'
        self.env['construction.task.progress'].create({
            'plan_line_id': line.id, 'task_id': wall.id, 'date': start,
            'activity_id': self.activity.id, 'qty': 1,
            'attachment_ids': [Command.create({'name': 'foto.png', 'raw': b'foto'})]})
        line.plan_id.state = 'draft'
        calendar = self.taller._construction_work_days()
        file = self._file()
        file.dates(file.by_task(first), calendar.add(start, 1), calendar.add(end, 1))
        load, _payload = self._load(file)
        self._apply(load)
        self.assertEqual(self._days(first), (start, calendar.add(end, 1)))
        self.assertEqual(self._counts(self._load(file)[1]), {'same': 143})
        # Si el archivo pide otra fecha, se dice.
        file.dates(file.by_task(first), calendar.add(start, 2), calendar.add(end, 2))
        self.assertEqual(self._shown(self._load(file)[1], first.name)['result'],
                         'Conserva el inicio')

    def test_lost_and_repeated_keys(self):
        """Punto 3: copiar y pegar repite la clave; borrarla la pierde."""
        file = self._file()
        wall = self._partida(self.taller, 'Tabique de drywall')
        one, two = wall.child_ids.sorted('gantt_number')[:2]
        key = next(value.text for value in file.by_task(one).iter(tag('Value'))
                   if (value.text or '').endswith('-%s' % one.id))
        start, end = self._days(one)
        copy = file.add(file.by_task(wall), 'Copia (test)', start, end)
        file.field(copy, 'Clave Odoo', key)
        file.field(file.by_task(two), 'Clave Odoo', None)
        load, payload = self._load(file)
        self.assertEqual(self._shown(payload, 'Copia')['result'], 'Nueva')
        shown = self._shown(payload, two.name)
        self.assertEqual(shown['input'], 'confirm')
        self._apply(load, **{shown['key']: {'confirm': 'same'}})
        self.assertEqual(len(wall.child_ids), 4)

    def test_missing_rows(self):
        """Punto 9: se conserva; una actividad se puede eliminar."""
        file = self._file()
        wall = self._partida(self.taller, 'Tabique de drywall')
        row = wall.child_ids.sorted('gantt_number')[-1]
        file.remove(file.by_task(row))
        sold = self._row(self.taller, 34)[0].parent_id
        file.remove(file.by_task(sold))
        load, payload = self._load(file)
        self.assertEqual(self._shown(payload, sold.name)['input'], '')
        shown = self._shown(payload, row.name)
        self.assertEqual((shown['input'], shown['result']), ('remove', 'Se conserva'))
        self.assertFalse(payload['can_apply'])
        self._apply(load, **{shown['key']: {'remove': True}})
        self.assertFalse(row.active)
        self.assertTrue(sold.active)

    def test_undo(self):
        """Punto 17."""
        file, wall, _slab, sold = self._edited()
        calendar = self.taller._construction_work_days()
        start, end = self._days(self.first)
        file.dates(file.by_task(self.first), start, calendar.add(end, 1))
        file.link(file.by_task(self._row(self.taller, 98)), file.by_task(self.first), 'SS')
        file.add(file.by_task(sold), 'Zona A', start, end, qty=6)
        before, photo = self._snapshot(), self._file()
        load, _payload = self._load(file)
        self._apply(load)
        self.assertNotEqual(self._snapshot(), before)
        self.assertEqual(self.Load.open_site(self.taller.id)['undo'], load.id)
        load.undo_load()
        self.assertEqual(self._snapshot(), before)
        self.assertEqual(load.state, 'undone')
        self.assertFalse(self._find('Zona A').filtered('construction_level'))
        self.assertTrue(photo)
        load, _payload = self._load(file)
        self._apply(load)
        # El código de la carga deshecha se vuelve a usar.
        self.assertEqual(self._find('Zona A').filtered('construction_level').construction_item,
                         sold.construction_item + '.01')
        self._move(self.first, end=calendar.add(end, 2), chain=False)
        self.assertFalse(self.Load.open_site(self.taller.id)['undo'])
        with self.assertRaisesRegex(UserError, 'cambiaron'):
            load.undo_load()

    def test_saved_to_continue(self):
        file = self._file()
        wall = self._partida(self.taller, 'Tabique de drywall')
        file.add(file.tasks[0], 'Andamio (test)', *[self._days(wall)[0]] * 2, level=2)
        load, payload = self._load(file)
        load.save_for_later()
        self.assertEqual(self.Load.open_site(self.taller.id)['saved']['id'], load.id)
        key = self._shown(payload, 'Andamio')['key']
        payload = load.answer({key: {'apply': False}})
        self.assertFalse(payload['pending_text'])
        self.assertTrue(load.compare()['saved'])

    def test_someone_else_changed_the_site(self):
        file = self._file()
        wall = self._partida(self.taller, 'Tabique de drywall')
        file.add(file.by_task(wall), 'Nueva (test)', *[self._days(wall)[0]] * 2)
        load, payload = self._load(file)
        other = self._row(self.taller, 98)
        start, end = self._days(other)
        self._move(other, end=end + timedelta(days=7), chain=False)
        result = load.apply_load(payload['stamp'])
        self.assertIn('cambió mientras', result['moved'])
        self.assertEqual(load.state, 'draft')

    # ------------------------------------------------------------------
    # Con el plan aprobado
    # ------------------------------------------------------------------
    def _pending(self):
        lines = self._approved_plan()
        plan = lines.plan_id
        file = self._file()
        sold = self._row(self.taller, 34)[0].parent_id
        first, second = self._row(self.taller, 98), self._row(self.taller, 34)[0]
        calendar = self.taller._construction_work_days()
        for row in (first, second):
            start, end = self._days(row)
            file.dates(file.by_task(row), start, calendar.add(end, 1))
        file.add(file.by_task(sold), 'Zona A', *self._days(sold), qty=6)
        load, payload = self._load(file)
        self.assertIn('Crea la versión 2', payload['plan_text'])
        before = self._snapshot()
        result = load.apply_load(payload['stamp'])
        version = self.env['construction.resource.plan'].browse(result['plan_id'])
        self.assertEqual((version.version, version.state, load.state), (2, 'draft', 'pending'))
        self.assertIn('Cargado desde Project', version.replan_reason)
        self.assertEqual(self._snapshot(), before)
        return plan, version, load, (first, second), calendar

    def test_the_site_changes_when_the_version_is_approved(self):
        """Puntos 11 y 12."""
        _plan, version, load, (first, second), calendar = self._pending()
        changes = version.construction_project_changes
        self.assertIn('El cronograma cambia al aprobar esta versión', changes)
        self.assertIn('Fin de obra', changes)
        self.assertEqual(version.action_construction_project_changes()['params']['load_id'], load.id)
        ends = {row: self._days(row)[1] for row in first | second}
        baseline = self.taller._construction_reference('tasks')
        self.assertTrue(baseline)
        # La hoja se envía mientras tanto: su fila no se ve en el Cronograma.
        from odoo.addons.al_construction_planner.models.common import PLAN_FORCE
        item = load.sheet_rows[0]
        waiting = self.env['project.task'].with_context(construction_plan_force=PLAN_FORCE).create({
            'name': item['item'] + ' Zona A', 'project_id': self.taller.id,
            'parent_id': second.parent_id.id, 'construction_item': item['item'],
            'construction_level_line_id': self.levels.line_ids.sorted('sequence')[-1].id})
        self.assertEqual(waiting.construction_waiting_plan_id, version)
        payload = self.env['al.gantt.data'].with_user(self.planner).get_data(
            [self.taller.id], {'construction_schedule': True, 'construction_rows': 'tasks'})
        self.assertNotIn(waiting.id, [row['id'] for row in payload['tasks']])
        self._move(first, end=calendar.add(ends[first], 3), chain=False)
        version.invalidate_recordset()
        self.assertIn('1 fila cambió en Odoo', version.construction_project_changes)
        self._approve(version)
        self.assertEqual(load.state, 'applied')
        self.assertEqual(self._days(first)[1], calendar.add(ends[first], 3))
        self.assertEqual(self._days(second)[1], calendar.add(ends[second], 1))
        self.assertFalse(waiting.construction_waiting_plan_id)
        self.assertEqual(len(self._find('Zona A').filtered('construction_level')), 1)
        # La línea base del Cronograma no cambia.
        self.assertEqual(self.taller._construction_reference('tasks'), baseline)

    def test_an_order_issued_while_waiting(self):
        """Punto 12: la que recibió una orden conserva su inicio."""
        line = self._approved_plan()
        wall, calendar = line.task_id, self.taller._construction_work_days()
        first = min(wall.child_ids, key=lambda row: self._days(row)[0])
        start, end = self._days(first)
        file = self._file()
        file.dates(file.by_task(first), calendar.add(start, 1), calendar.add(end, 1))
        load, payload = self._load(file)
        version = self.env['construction.resource.plan'].browse(
            load.apply_load(payload['stamp'])['plan_id'])
        self._contract(line)
        version.invalidate_recordset()
        self.assertIn('Recibió una orden después de la carga',
                      version.construction_project_changes)
        self._approve(version)
        self.assertEqual(self._days(first)[0], start)

    def test_the_version_is_cancelled(self):
        _plan, version, load, rows, _calendar = self._pending()
        before = self._snapshot()
        version.with_user(self.planner).action_cancel()
        self.assertEqual(load.state, 'cancel')
        self.assertEqual(self._snapshot(), before)

    def test_waiting_for_the_answer(self):
        _plan, version, _load, _rows, _calendar = self._pending()
        version.state = 'to_approve'
        with self.assertRaisesRegex(UserError, 'está en aprobación'):
            self.Load.open_site(self.taller.id)

    # ------------------------------------------------------------------
    # El catálogo
    # ------------------------------------------------------------------
    def test_homologation(self):
        """Punto 8: una partida nueva que el catálogo no reconoce."""
        uom = self.env.ref('uom.product_uom_unit')
        known = self.env['construction.partida'].create({
            'name': 'Piso vinílico (test P30)', 'state': 'approved', 'company_id': self.company.id,
            'specialty_account_id': self.specialty.id, 'uom_id': uom.id})
        self.env.ref('base.group_user').implied_ids += self.env.ref(
            PLANNER + 'group_planner_feature_partida_catalog')
        wall = self._partida(self.taller, 'Tabique de drywall')
        file = self._file()
        file.add(file.by_task(wall.parent_id), 'Vinílico de oficina', *self._days(wall), qty=25)
        load, payload = self._load(file)
        self.assertEqual(self._shown(payload, 'Vinílico')['input'], 'homologate')
        self.assertIn('homologar 1', payload['pending_text'])
        data = load.homologation_data()
        self.assertEqual(len(data['rows']), 1)
        row = data['rows'][0]
        self.assertFalse(self.env['project.task'].search([
            ('project_id', '=', self.taller.id), ('construction_item', '=', row['item'])]),
            "El ítem propuesto no es el de otra partida.")
        payload = load.homologation_apply([{
            'key': row['key'], 'sheet': 'PLAN', 'item': row['item'], 'name': row['name'],
            'uom_id': False, 'answer': 'catalog', 'partida_id': known.id, 'all_partners': True}])
        self.assertTrue(payload['can_apply'])
        load.apply_load(payload['stamp'])
        self.assertEqual(self._find('Piso vinílico (test P30)').construction_partida_id, known)


@tagged('post_install', '-at_install')
class TestCrevalPackage30LoadScreen(HttpCase):

    def test_screen(self):
        """La ventana y la opción «Project» de «Exportar» (Hoot)."""
        self.browser_js(
            '/web/tests?headless&loglevel=2&preset=desktop&timeout=15000'
            '&filter=@al_construction_planner/schedule/project_load', '', '',
            login='admin', timeout=180, success_signal='[HOOT] Test suite succeeded')
