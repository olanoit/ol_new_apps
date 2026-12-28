# -*- coding: utf-8 -*-
"""Paquete 30 de CREVAL, CR-223: la descarga del cronograma para Project."""
import base64
import io
from collections import Counter
from datetime import date

from lxml import etree
from openpyxl import load_workbook

from odoo import Command
from odoo.exceptions import AccessError, UserError
from odoo.tests import new_test_user, tagged

from odoo.addons.al_project_gantt_base.models.gantt_project_file import CLIENT_CATEGORY
from odoo.addons.al_project_gantt_base.tools import project_xml

from .taller_single import partidas
from .test_creval_package_15 import PLANNER
from .test_creval_package_30_single import SingleScheduleCase


class DownloadCase(SingleScheduleCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.taller = cls._site()
        plan = cls.env['account.analytic.plan'].create({'name': 'Especialidad (test P30)'})
        cls.specialty = cls.env['account.analytic.account'].create({
            'name': 'Arquitectura (test P30)', 'plan_id': plan.id, 'construction_prefix': 'ZQP'})

    def _wizard(self, project=None, user=None, **vals):
        Wizard = self.env['al.gantt.project.download'].with_user(user or self.planner)
        action = Wizard.action_open((project or self.taller).ids)
        wizard = Wizard.browse(action['res_id'])
        wizard.write(vals)
        return wizard

    def _download(self, project=None, user=None, **vals):
        """``(nombre, contenido)``"""
        action = self._wizard(project, user, **vals).action_download()
        attachment = self.env['ir.attachment'].browse(
            int(action['params']['url'].split('/')[-1].split('?')[0]))
        return attachment.name, attachment.raw

    def _read(self, content):
        return project_xml.read_project(content)

    @staticmethod
    def _value(task, name):
        return task['fields'].get(name, {}).get('value')


@tagged('post_install', '-at_install')
class TestCrevalPackage30Download(DownloadCase):

    def test_plan_file(self):
        """Criterios 1, 3, 4, 7 y 10, con quien planifica."""
        partida = self.env['construction.partida'].create({
            'name': 'Tabique (test P30)', 'state': 'approved', 'company_id': self.company.id,
            'specialty_account_id': self.specialty.id,
            'uom_id': self.env.ref('uom.product_uom_unit').id})
        self._partida(self.taller, 'Tabique de drywall').construction_partida_id = partida
        wizard = self._wizard()
        self.assertEqual(wizard.use, 'plan')
        self.assertEqual(wizard.summary,
                         '143 tareas · 82 predecesoras · del 13/07/2026 al 14/08/2026. Lleva el '
                         'catálogo, el ítem, el metrado y la clave de cada fila.')
        self.assertFalse(wizard.warning)
        self.assertIn('es para uso interno', wizard.note)
        name, content = self._download()
        self.assertRegex(name, r'^[\w.-]+_Planificar_\d{8}\.xml$')
        data = self._read(content)
        tasks = data['tasks']
        self.assertEqual(len(tasks), 144)
        self.assertEqual(sum(task['milestone'] for task in tasks), 24)
        links = [(link['type'], bool(link['lag'])) for task in tasks for link in task['links']]
        self.assertEqual(Counter(links), {
            ('FS', False): 14, ('FS', True): 44, ('SS', False): 21, ('SS', True): 3})
        off = {day for day in data['calendar']['off'] if date(2026, 7, 13) <= day <= date(2026, 8, 14)}
        self.assertEqual(off, {date(2026, 7, 23), date(2026, 7, 28), date(2026, 7, 29),
                               date(2026, 8, 6)})
        keys = {self._value(task, 'Clave Odoo') for task in tasks[1:]}
        self.assertEqual(len(keys - {None}), 143)
        self.assertEqual(sum(bool(self._value(task, 'Metrado')) for task in tasks), 38)
        self.assertEqual(Counter(self._value(task, 'Origen') for task in tasks), {
            'Título': 26, 'Vendida': 38, 'Actividad': 53, 'Hito': 24, 'Control': 1, None: 2})
        self.assertTrue(data['columns']['Partida del catálogo']['choices'])
        wall = next(task for task in tasks if task['name'] == 'Tabique de drywall')
        self.assertEqual(self._value(wall, 'Ítem'), '02.03.01')
        self.assertTrue(self._value(wall, 'Partida del catálogo'))
        text = content.decode()
        for word in ('Cost', 'Resources', 'http://localhost', '/odoo', 'PercentWork'):
            self.assertNotIn('<%s' % word, text)
        self.assertFalse(data['category'])

    def test_same_dates_when_recalculated(self):
        """Criterio 2: las fechas del archivo cumplen sus vínculos y
        restricciones, así que Project no mueve nada; y las de Odoo son esas."""
        # Una que la trajo de Project la conserva.
        self._row(self.taller, 71)[0].write({
            'construction_project_constraint': 4,
            'construction_project_constraint_date': date(2026, 8, 3)})
        for use in ('plan', 'client'):
            _name, content = self._download(use=use)
            data = self._read(content)
            tasks = {task['uid']: task for task in data['tasks']}
            calendar = self.taller._construction_work_days()
            for task in data['tasks']:
                if task['summary']:
                    self.assertFalse(task['constraint'])
                    continue
                self.assertFalse(task['manual'], task['name'])
                starts = [calendar.required_start(
                    round(task['days']), link['type'], round(link['lag']),
                    tasks[link['uid']]['start'], tasks[link['uid']]['end'])
                    for link in task['links']]
                if task['constraint']:
                    self.assertEqual(task['constraint'], 4)
                    self.assertLessEqual(task['constraint_date'], task['start'])
                    starts.append(task['constraint_date'])
                self.assertEqual(max(starts), task['start'], task['name'])
                self.assertEqual(calendar.finish(task['start'], round(task['days'])), task['end'])
            days = {self._value(task, 'Ítem' if use == 'plan' else 'Ítem de partida'):
                    (task['start'], task['end']) for task in data['tasks']}
            for item, _name, _numbers, start, end in partidas():
                self.assertEqual(days[item], (start, end), item)
            constraints = sum(bool(task['constraint']) for task in data['tasks'])
            # Para planificar, solo las que empiezan después de lo que se pide.
            self.assertEqual(constraints, 2 if use == 'plan' else 78)

    def test_moved_schedule_and_baseline(self):
        """Criterio 6: el archivo es la situación de hoy; la línea base, la de
        referencia."""
        row = self._row(self.taller, 20)[0]
        self._move(row, end=date(2026, 7, 24))
        data = self._read(self._download()[1])
        self.assertEqual(max(task['end'] for task in data['tasks']), date(2026, 8, 18))
        root = etree.fromstring(self._download(use='client')[1])
        ends = [node.text[:10] for node in root.iterfind(
            './/{%s}Baseline/{%s}Finish' % (project_xml.NAMESPACE, project_xml.NAMESPACE))]
        self.assertEqual(len(ends), 144)
        self.assertEqual(max(ends), '2026-08-14')

    def test_progress(self):
        """Criterio 5."""
        partida = self._partida(self.taller, 'Tabique de drywall')
        line = self._stages(partida, self.works)
        line.write({'resource_type': 'contract', 'qty_planned': 10, 'price_unit_planned': 10})
        line.plan_id.state = 'approved'
        self.env['construction.task.progress'].create({
            'plan_line_id': line.id, 'task_id': partida.id, 'date': '2026-07-22',
            'activity_id': self.activity.id, 'qty': 4,
            'attachment_ids': [Command.create({'name': 'foto.png', 'raw': b'foto'})]},
        ).write({'state': 'validated'})
        partida.invalidate_recordset()
        self.assertAlmostEqual(partida.construction_progress_pct, 0.4)

        def complete(content):
            root = etree.fromstring(content)
            tag = '{%s}' % project_xml.NAMESPACE
            return {node.findtext(tag + 'Name'): node.findtext(tag + 'PercentComplete')
                    for node in root.iter(tag + 'Task')}
        self.assertEqual(complete(self._download()[1])['Tabique de drywall'], '40')
        client = complete(self._download(use='client')[1])
        self.assertEqual(client['Tabique de drywall'], '40')
        self.assertIsNone(complete(self._download(
            use='client', include_progress=False)[1])['Tabique de drywall'])

    def test_client_file(self):
        """Criterios 7, 8, 10 y 14, y el punto 11."""
        self._partida(self.taller, 'Tabique de drywall').description = '<p>Nota interna</p>'
        wizard = self._wizard(use='client', detail='partidas')
        self.assertIn('64 tareas', wizard.summary)
        self.assertIn('predecesoras de las filas que se omiten', wizard.warning)
        data = self._read(self._download(use='client', detail='partidas')[1])
        self.assertEqual(len(data['tasks']), 65)
        items = {item for item, *_rest in partidas()}
        found = [self._value(task, 'Ítem de partida') for task in data['tasks']]
        self.assertEqual(sum(item in items for item in found), 38)
        name, content = self._download(use='client')
        self.assertRegex(name, r'_Cronograma_\d{8}\.xml$')
        data = self._read(content)
        self.assertEqual(data['category'], CLIENT_CATEGORY)
        self.assertEqual(set(data['columns']), {'Ítem de partida'})
        self.assertFalse([task for task in data['tasks'] if task['notes']])
        self.assertNotIn('Nota interna', content.decode())
        data = self._read(self._download(use='client', include_milestones=False)[1])
        self.assertFalse([task for task in data['tasks'] if task['milestone']])
        sheet = load_workbook(io.BytesIO(
            self._download(use='client', file_format='xlsx')[1])).active
        head = [cell.value for cell in sheet[1]]
        self.assertEqual(head[10:], ['Ítem', '% avance', 'Comienzo base', 'Fin base'])
        self.assertFalse([cell.value for cell in sheet['J'][1:] if cell.value])

    def test_excel_file(self):
        """Criterios 11 y 12."""
        wizard = self._wizard(file_format='xlsx')
        self.assertIn('Lleva las columnas de Project, el ítem, la unidad, el metrado y el avance.',
                      wizard.summary)
        name, content = self._download(file_format='xlsx')
        self.assertRegex(name, r'_Planificar_\d{8}\.xlsx$')
        sheet = load_workbook(io.BytesIO(content))['Tabla_Tareas']
        head = [cell.value for cell in sheet[1]]
        self.assertEqual(head, [
            'Id', 'Activo', 'Modo de tarea', 'Nombre', 'Duración', 'Comienzo', 'Fin',
            'Predecesoras', 'Nivel de esquema', 'Notas', 'Ítem', 'Und', 'Metrado', 'Origen',
            '% avance'])
        self.assertEqual(sheet.max_row, 145)
        self.assertEqual(sheet.freeze_panes, 'E2')
        self.assertTrue(sheet.auto_filter.ref)
        self.assertEqual(sum(bool(cell.value) for cell in sheet['M'][1:]), 38)
        self.assertEqual(sheet['E3'].value, '20 días')
        self.assertEqual(sheet['F2'].value, '13 julio 2026 08:00')
        self.assertIn('34FC-1 día', [cell.value for cell in sheet['H']])
        Reader = self.env['construction.schedule.file']
        excel = Reader._read_book(base64.b64encode(content))
        xml = Reader._read_book(base64.b64encode(self._download()[1]))
        self.assertFalse(excel['errors'] + xml['errors'])

        def key(data):
            return [(row['number'], row['name'], row['parent'], row['days'], row['start'],
                     row['end'], row['links']) for row in data['rows']]
        self.assertEqual(key(excel), key(xml))
        self.assertEqual(sum(len(row['links']) for row in excel['rows']), 82)

    def test_tasks_that_project_would_move(self):
        """Punto 6: el aviso las cuenta y las nombra."""
        row = self._row(self.taller, 28)[0]
        self._move(row, date(2026, 7, 20), date(2026, 7, 20), chain=False)
        wizard = self._wizard()
        self.assertIn('«%s»' % row.name, wizard.warning)
        self.assertIn('Project', wizard.warning)

    def test_keeps_the_photo_and_the_history(self):
        Download = self.env['construction.project.download']
        before = Download.search([('project_id', '=', self.taller.id)])
        self._download(file_format='xlsx')
        self._download(use='client')
        self.assertEqual(Download.search([('project_id', '=', self.taller.id)]), before)
        self._download()
        photo = Download.search([('project_id', '=', self.taller.id)]) - before
        self.assertEqual(len(photo.rows), 143)
        self.assertEqual(photo.user_id, self.planner)
        with self.assertRaises(AccessError):
            photo.with_user(self.planner).read(['rows'])
        messages = self.taller.message_ids.filtered(lambda m: 'Se descargó' in (m.body or ''))
        self.assertEqual(len(messages), 3)
        self.assertEqual(messages.author_id, self.planner.partner_id)

    def test_who_downloads(self):
        """Criterio 9 y punto 10: sin planificar, solo para el cliente."""
        viewer = new_test_user(
            self.env, 'p30_view', name='Coordinador (test)',
            groups='project.group_project_user,al_project_gantt_base.group_gantt_user')
        wizard = self._wizard(user=viewer)
        self.assertEqual((wizard.use, wizard.can_plan), ('client', False))
        self._download(user=viewer)
        with self.assertRaises(UserError):
            self._download(user=viewer, use='plan')
        project = self.env['project.project'].create({
            'name': 'Mudanza (test P30)', 'privacy_visibility': 'employees'})
        start, end = self.env['project.task']._gantt_date_fields()
        first, second = self.env['project.task'].create([
            {'name': 'Embalar', 'project_id': project.id, start: '2026-07-13 13:00:00',
             end: '2026-07-14 22:00:00'},
            {'name': 'Trasladar', 'project_id': project.id, start: '2026-07-18 13:00:00',
             end: '2026-07-18 22:00:00'}])
        second.depend_on_ids = first
        wizard = self._wizard(project)
        self.assertEqual((wizard.use, wizard.can_plan, wizard.is_site), ('client', False, False))
        data = self._read(self._download(project)[1])
        self.assertEqual([task['name'] for task in data['tasks']],
                         ['Mudanza (test P30)', 'Embalar', 'Trasladar'])
        self.assertEqual(data['columns'], {})
        # Un sábado: con programación manual para que Project no lo mueva.
        self.assertTrue(data['tasks'][2]['manual'])
        self.assertEqual(data['tasks'][2]['start'], date(2026, 7, 18))
        with self.assertRaises(UserError):
            self._wizard(project | self.taller)
