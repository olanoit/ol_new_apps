# -*- coding: utf-8 -*-
"""Paquete 20 de CREVAL, CR-160: carga del cronograma desde el Excel de Project."""
from unittest.mock import patch

from odoo.exceptions import AccessError, UserError
from odoo.tests import tagged
from odoo.tools.safe_eval import safe_eval

from odoo.addons.al_construction_planner.tests.project_file import build_file, taller_rows
from .test_creval_package_20_calendar import SiteCalendarCommon


@tagged('post_install', '-at_install')
class TestProjectScheduleLoad(SiteCalendarCommon):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.reader = cls.env['construction.schedule.file']
        cls.content = build_file()

    def _wizard(self, content=None, user=None, site=None):
        site = (site or self.site).with_user(user or self.resident)
        action = site.action_construction_load_schedule()
        wizard = site.env[action['res_model']].browse(action['res_id'])
        wizard.write({'file': content or self.content, 'filename': 'taller.xlsx'})
        return wizard

    def _messages(self, content):
        return [(error['row'], error['message']) for error in self.reader._read_book(content)['errors']]

    # ------------------------------------------------------------------
    # Lectura
    # ------------------------------------------------------------------
    def test_summary(self):
        """Criterios 1 y 2, con los encabezados en los dos idiomas."""
        for options in ({}, {'english': True}, {'as_dates': True}):
            data = self.reader._read_book(build_file(**options))
            self.assertFalse(data['errors'], options)
            summary = self.reader._summary(data)
            self.assertEqual(
                [summary[key] for key in ('rows', 'root', 'titles', 'activities', 'milestones',
                                          'with_preds', 'links', 'start', 'end')],
                [98, 1, 20, 53, 24, 76, 79, '2026-07-13', '2026-08-14'], options)
            self.assertEqual([(kind['label'], kind['count']) for kind in summary['types']], [
                ('Fin a comienzo', 14), ('Fin a comienzo con desfase', 41),
                ('Comienzo a comienzo', 21), ('Comienzo a comienzo con desfase', 3)])
        spanish = self.reader._summary(self.reader._read_book(self.content))
        self.assertEqual([kind['example'] for kind in spanish['types']],
                         ['8', '12FC-3d', '5CC', '15CC+1d'])
        self.assertEqual(spanish['absent'], ['Fin a fin', 'Comienzo a fin'])

    def test_date_check(self):
        """Criterios 3 y 4."""
        data = self.reader._read_book(self.content)
        check = self.reader._check(data, self.site._construction_work_days())
        self.assertEqual((check['ok'], check['later'], len(check['review'])), (77, 0, 0))
        self.env['resource.calendar.leaves'].search([('name', '=', 'Feriado 2026-07-23 (test)')]).unlink()
        if 'pe.public.holiday' in self.env:
            self.env['pe.public.holiday'].search([('date', '=', '2026-07-23')]).unlink()
        self.env.cr.cache.pop('al_construction_holidays', None)
        check = self.reader._check(data, self.site._construction_work_days())
        self.assertEqual((check['ok'], check['later'], len(check['review'])), (62, 5, 10))
        self.assertEqual(check['review'][0]['number'], 10)
        self.assertEqual(check['review'][0]['text'], 'Días: Project 20, Odoo 21')

    def test_missing_column(self):
        """Criterio 6."""
        with self.assertRaisesRegex(UserError, '«Predecesoras»'):
            self.reader._read_book(build_file(drop=('Predecesoras',)))
        wizard = self._wizard(build_file(drop=('Predecesoras',)))
        self.assertFalse(wizard.can_load)
        self.assertIn('Predecesoras', wizard.report_html)
        with self.assertRaises(UserError):
            wizard.action_load()
        with self.assertRaisesRegex(UserError, 'no es un Excel'):
            self.reader._read_book(b'aG9sYQ==')

    def test_errors_together(self):
        """Criterio 8: todos los errores a la vez, con su fila."""
        rows = taller_rows()
        rows[8]['preds'] = '120'
        rows[10]['preds'] = '10CC+4h'
        rows[11]['duration'] = '3 sem.'
        rows[12]['preds'] = '5CC+50%'
        messages = self._messages(build_file(rows))
        self.assertEqual([row for row, _message in messages], [9, 11, 12, 13])
        self.assertIn('120', messages[0][1])
        self.assertIn('Desfase no admitido', messages[1][1])
        self.assertIn('3 sem.', messages[2][1])
        self.assertIn('Desfase no admitido', messages[3][1])

    def test_circle_and_inactive(self):
        rows = taller_rows()
        rows[7]['preds'] = '9CC'
        messages = self._messages(build_file(rows))
        self.assertEqual(len(messages), 1)
        self.assertIn('8, 9', messages[0][1])
        rows = taller_rows()
        rows[8]['active'] = 'No'
        users = sum('9' in [''.join(c for c in part if c.isdigit() or c in '+-CFSc').split('C')[0].split('F')[0]
                            for part in row['preds'].split(';')] for row in rows)
        data = self.reader._read_book(build_file(rows))
        self.assertFalse(data['errors'])
        self.assertEqual((data['skipped_rows'], data['skipped_links']), (1, users))
        self.assertEqual(len(data['rows']), 97)

    def test_notation(self):
        errors = []
        links = self.reader._links('14; 12FC-3d;5CC,15CC+1 día;21FF;30CF+2d;31FS-3 days;32SS', 1, errors)
        self.assertFalse(errors)
        self.assertEqual(links, [
            [14, 'FS', 0], [12, 'FS', -3], [5, 'SS', 0], [15, 'SS', 1], [21, 'FF', 0],
            [30, 'SF', 2], [31, 'FS', -3], [32, 'SS', 0]])
        self.assertEqual(self.reader._days('3 días?', 1, errors), 3)
        self.assertFalse(errors)

    # ------------------------------------------------------------------
    # Carga
    # ------------------------------------------------------------------
    def test_load(self):
        """Criterios 5, 10 y 11, con un planificador que no administra."""
        mails = self.env['mail.mail'].search_count([])
        messages = self.site.message_ids
        wizard = self._wizard()
        self.assertTrue(wizard.can_load, wizard.report_html)
        for text in ('Coinciden', '>77<', 'Por revisar', '15CC+1d', 'Taller de prueba'):
            self.assertIn(text, wizard.report_html)
        wizard.action_load()
        load = self.site._construction_schedule_load()
        tasks = load.task_ids
        self.assertEqual(len(tasks), 98)
        root = load.root_task_id
        self.assertEqual((root.name, root.gantt_number), ('Taller de prueba', 1))
        self.assertEqual(tasks.filtered(lambda t: not t.parent_id), root)
        links = self.env['al.gantt.link'].search([('successor_id', 'in', tasks.ids)])
        self.assertEqual(len(links), 79)
        by_number = {task.gantt_number: task for task in tasks}
        self.assertEqual(by_number[9].parent_id, by_number[4])
        self.assertEqual(by_number[10].gantt_work_days, 20)
        self.assertFalse(tasks.user_ids)
        self.assertFalse(any(task.construction_level for task in tasks))
        self.assertFalse(self.env['construction.resource.plan.line'].search_count(
            [('task_id', 'in', tasks.ids)]))
        self.assertEqual(self.env['mail.mail'].search_count([]), mails, 'Sin correos.')
        new = self.site.message_ids - messages
        self.assertEqual(len(new.filtered('attachment_ids')), 1)
        # Los hitos, a una sola hora: el Gantt los dibuja como rombos.
        start_field, _end = self.env['project.task']._gantt_date_fields()
        zero = tasks.filtered(lambda t: t.gantt_fixed_days == 0)
        self.assertEqual(len(zero), 24)
        self.assertTrue(all(task[start_field] == task.date_deadline for task in zero))
        payload = self.env['al.gantt.data'].with_user(self.resident).get_data(
            [self.site.id], {'construction_schedule': True, 'construction_rows': 'tasks'})
        self.assertEqual(len(payload['tasks']), 98)
        self.assertEqual(sum(bool(task.get('is_milestone')) for task in payload['tasks']), 24)
        # «Tarea del Gantt» no las ofrece.
        field = self.env['construction.material.request']._fields['construction_gantt_task_id']
        domain = safe_eval(field.domain, {'project_id': self.site.id})
        self.assertFalse(self.env['project.task'].search(domain) & tasks)

    def test_without_plan(self):
        """Criterio 9."""
        action = self.site.with_user(self.resident).action_construction_open_schedule()
        self.assertEqual(action['context']['construction_schedule_project_id'], self.site.id)
        self.assertNotIn('construction_plan_id', action['context'])
        payload = self.env['al.gantt.data'].with_user(self.resident).get_data(
            [self.site.id], {'construction_schedule': True, 'construction_rows': 'tasks'})
        self.assertFalse(payload['construction']['plan_id'])
        with self.assertRaises(AccessError):
            self.site.with_user(self.reporter).action_construction_load_schedule()

    def test_second_load(self):
        """Criterio 7."""
        self._wizard().action_load()
        first = self.site._construction_schedule_load()
        task = first.task_ids.filtered(lambda t: t.gantt_number == 20)
        task.date_deadline = '2026-07-24 22:00:00'
        wizard = self._wizard()
        self.assertIn('1 tareas cambiaron de fecha', wizard.previous_note)
        with self.assertRaisesRegex(UserError, 'Confirme'):
            wizard.action_load()
        self.env['ir.attachment'].create({
            'name': 'foto.png', 'raw': b'x', 'res_model': 'project.task', 'res_id': task.id})
        wizard = self._wizard()
        self.assertIn('Tarea 20', wizard.blocked_note)
        wizard.replace = True
        with self.assertRaisesRegex(UserError, 'Tarea 20'):
            wizard.action_load()
        self.env['ir.attachment'].search([
            ('res_model', '=', 'project.task'), ('res_id', '=', task.id)]).unlink()
        wizard = self._wizard()
        wizard.replace = True
        old = first.task_ids
        wizard.action_load()
        second = self.site._construction_schedule_load()
        self.assertNotEqual(first, second)
        self.assertFalse(first.active)
        self.assertEqual(len(second.task_ids), 98)
        self.assertFalse(old.exists().filtered('active'))
        self.assertEqual(len(old.exists()), 98)

    def test_second_load_with_hours(self):
        if 'timesheet_ids' not in self.env['project.task']._fields:
            self.skipTest('Sin partes de horas.')
        self._wizard().action_load()
        load = self.site._construction_schedule_load()
        task = load.task_ids.filtered(lambda t: t.gantt_number == 20)
        employee = self.env['hr.employee'].create({'name': 'Operario (test 20)'})
        self.site.allow_timesheets = True
        self.env['account.analytic.line'].create({
            'name': '/', 'project_id': self.site.id, 'task_id': task.id, 'unit_amount': 1,
            'employee_id': employee.id})
        self.assertIn('Tarea 20', self._wizard().blocked_note)

    def test_all_or_nothing(self):
        before = self.env['project.task'].search_count([('project_id', '=', self.site.id)])
        wizard = self._wizard()
        wizard.env.flush_all()
        with patch.object(type(self.env['construction.schedule.load']), '_create_links',
                          side_effect=UserError('falla')), \
                self.assertRaises(UserError), self.env.cr.savepoint():
            wizard.action_load()
        self.assertEqual(before, self.env['project.task'].search_count(
            [('project_id', '=', self.site.id)]))

    def test_calendar_from_the_wizard(self):
        wizard = self._wizard()
        action = wizard.action_calendar()
        calendar = wizard.env[action['res_model']].with_context(action['context']).browse(
            action['res_id'])
        calendar.write({'work_week': 'mon_sat', 'contract_days': 20})
        back = calendar.action_save()
        self.assertEqual((back['res_model'], back['res_id']), (wizard._name, wizard.id))
        self.assertEqual(self.site.construction_work_week, 'mon_sat')
        self.assertIn('Lunes a sábado', wizard.report_html)
        self.assertIn('Fin de la obra posterior al fin contractual en', wizard.report_html)

    def test_file_without_summary(self):
        rows = [dict(row, level=row['level'] - 1) for row in taller_rows()[1:] if row['level'] > 1]
        rows = [dict(row, level=max(row['level'] - 1, 1)) for row in rows]
        data = self.reader._read_book(build_file(rows))
        self.assertFalse(data['errors'])
        load = self.env['construction.schedule.load']._load(self.site, dict(data, root=False), 'x.xlsx')
        self.assertEqual(load.root_task_id.name, 'Cronograma de Project')
        self.assertEqual(len(load.task_ids), len(rows) + 1)
