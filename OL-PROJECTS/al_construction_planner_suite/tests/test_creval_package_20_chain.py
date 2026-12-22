# -*- coding: utf-8 -*-
"""Paquete 20 de CREVAL, CR-161: «Encadenar», «Deshacer» y «Ruta crítica» con los
cuatro tipos, el desfase y los días hábiles de la obra."""
import time
from datetime import date, datetime, timedelta
from unittest.mock import patch

from odoo.exceptions import AccessError, UserError
from odoo.tests import new_test_user, tagged

from odoo.addons.al_construction_planner.tests.project_file import build_file

from .test_creval_package_20_calendar import SiteCalendarCommon

PROJECT_CRITICAL = [5, 6, 20, 24, 28, 30, 34, 35, 50, 98]


@tagged('post_install', '-at_install')
class TestProjectScheduleChain(SiteCalendarCommon):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.start_field, cls.end_field = cls.env['project.task']._gantt_date_fields()
        if not cls.start_field:
            return
        cls.calendar = cls.site._construction_work_days()
        cls.site.write({'date_start': '2026-07-13', 'construction_contract_days': 35})
        load = cls.env['construction.schedule.load'].with_user(cls.resident)._load(
            cls.site.with_user(cls.resident),
            cls.env['construction.schedule.file']._read_book(build_file()), 'taller.xlsx')
        cls.by_number = {task.gantt_number: task for task in load.sudo().task_ids}

    def setUp(self):
        super().setUp()
        if not self.start_field:
            self.skipTest('Sin campo de inicio de las tareas.')

    # ------------------------------------------------------------------
    def _at(self, day, end=True):
        value = self.calendar.to_datetime(date.fromisoformat(day), end)
        return value.isoformat() + 'Z'

    def _apply(self, number, chain=True, user=None, **dates):
        values = {'id': self.by_number[number].id}
        values.update({key: self._at(day, key == 'end') for key, day in dates.items()})
        return self.env['project.project'].with_user(user or self.resident).apply_gantt_changes(
            {'tasks': {'update': [values]}, 'reschedule_chain': chain})

    def _dates(self, *numbers):
        return [(self.calendar.to_day(self.by_number[n][self.start_field]).strftime('%d/%m'),
                 self.calendar.to_day(self.by_number[n][self.end_field]).strftime('%d/%m'))
                for n in numbers]

    def _all(self):
        return {number: (task[self.start_field], task[self.end_field], task.gantt_work_days)
                for number, task in self.by_number.items()}

    def _payload(self, **options):
        return self.env['al.gantt.data'].with_user(self.resident).get_data(
            [self.site.id], {'construction_schedule': True, 'construction_rows': 'tasks',
                             **options})

    # ------------------------------------------------------------------
    def test_lengthen_and_undo(self):
        """Criterios 2, 3 y 8, con un planificador sin administrador."""
        term = self._payload()['construction']['term']
        self.assertEqual(term, {'start': '13/07/2026', 'finish': '14/08/2026',
                                'contract_end': '16/08/2026', 'contract_days': 35, 'excess': 0})
        before, notes = self._all(), len(self.site.message_ids)
        mails = self.env['mail.mail'].search_count([])
        result = self._apply(20, end='2026-07-24')
        self.assertEqual(self.by_number[20].gantt_work_days, 4)
        self.assertEqual(self._dates(20, 21, 22, 23), [
            ('20/07', '24/07'), ('24/07', '24/07'), ('24/07', '24/07'), ('24/07', '24/07')])
        self.assertEqual(self._dates(28, 29, 30, 34, 35, 24, 98), [
            ('27/07', '27/07'), ('30/07', '31/07'), ('30/07', '31/07'), ('31/07', '18/08'),
            ('31/07', '18/08'), ('17/08', '18/08'), ('18/08', '18/08')])
        self.assertEqual(
            result['chain']['text'],
            'Encadenar movió 20 tareas y 8 títulos. Fin programado: 14/08/2026 → 18/08/2026. '
            'Desvío contra la línea base: +2 días hábiles.')
        self.assertEqual((result['construction_term']['finish'],
                          result['construction_term']['excess']), ('18/08/2026', 2))
        self.assertEqual(len(self.site.message_ids), notes + 1, 'Un solo mensaje.')
        self.assertEqual(self.env['mail.mail'].search_count([]), mails)
        undone = self.env['project.project'].with_user(self.resident).undo_gantt_changes(
            result['chain']['undo'])
        self.assertEqual(self._all(), before)
        self.assertEqual(self.by_number[20].gantt_work_days, 2)
        self.assertEqual(undone['construction_term']['finish'], '14/08/2026')

    def test_undo_after_another_change(self):
        result = self._apply(20, end='2026-07-24')
        self.by_number[28][self.end_field] = datetime(2026, 9, 1, 20, 0)
        after = self._all()
        with self.assertRaisesRegex(UserError, 'Tarea 28'):
            self.env['project.project'].with_user(self.resident).undo_gantt_changes(
                result['chain']['undo'])
        self.assertEqual(self._all(), after)

    def test_without_chain(self):
        """Criterio 4."""
        before = self._all()
        result = self._apply(20, chain=False, end='2026-07-24')
        moved = {number for number, values in self._all().items() if values != before[number]}
        titles = {number for number in moved if number != 20}
        self.assertIn(20, moved)
        self.assertTrue(all(self.by_number[number].child_ids for number in titles))
        self.assertEqual(result['chain']['tasks'], 0)

    def test_critical_path(self):
        """Criterios 5 y 11: también con una partida que termina después."""
        partida = self.env['project.task'].create({
            'name': 'Partida (test 20)', 'project_id': self.site.id, 'construction_level': 'floor',
            self.start_field: '2026-07-13 13:00:00', self.end_field: '2026-09-30 22:00:00'})
        payload = self._payload(critical_path=True)
        critical = sorted(task['number'] for task in payload['tasks'] if task['critical']
                          and task['number'] and not self.by_number[task['number']].child_ids)
        self.assertEqual(critical, PROJECT_CRITICAL)
        rows = {task['id']: task for task in payload['tasks']}
        self.assertTrue(all(isinstance(rows[self.by_number[n].id]['slack_days'], int)
                            for n in (20, 21)))
        # Criterio 7: los niveles de obra y los títulos no se arrastran.
        self.assertFalse(rows[partida.id]['editable'])
        self.assertFalse(rows[self.by_number[1].id]['editable'])
        self.assertTrue(rows[self.by_number[20].id]['editable'])

    def test_finish_to_finish(self):
        """Criterio 6."""
        self.env['al.gantt.link'].search([
            ('successor_id', '=', self.by_number[18].id)]).unlink()
        self.env['al.gantt.link'].create({
            'predecessor_id': self.by_number[16].id, 'successor_id': self.by_number[18].id,
            'link_type': 'FF', 'lag': 1})
        days = self.by_number[16].gantt_work_days
        start = date(2026, 7, 21)
        length = self.by_number[16][self.end_field] - self.by_number[16][self.start_field]
        end = self.calendar.to_datetime(start, False) + length
        self.env['project.project'].with_user(self.resident).apply_gantt_changes({
            'tasks': {'update': [{'id': self.by_number[16].id, 'start': self._at(
                '2026-07-21', False), 'end': end.isoformat() + 'Z'}]}, 'reschedule_chain': True})
        self.assertEqual(self.by_number[16].gantt_work_days, days)
        self.assertEqual(self._dates(18), [('21/07', '22/07')])
        self.assertEqual(self.by_number[18].gantt_work_days, 2)

    def test_closed_successor(self):
        """Criterio 9."""
        self.by_number[28].state = '1_done'
        before = self._dates(28)
        result = self._apply(20, end='2026-07-24')
        self.assertEqual(self._dates(28), before)
        self.assertTrue(any('Tarea 28' in text for text in result['warnings']))

    def test_level_successor(self):
        partida = self.env['project.task'].create({
            'name': 'Partida (test 20)', 'project_id': self.site.id, 'construction_level': 'floor',
            self.start_field: '2026-07-20 13:00:00', self.end_field: '2026-07-25 22:00:00'})
        self.env['al.gantt.link'].create({
            'predecessor_id': self.by_number[20].id, 'successor_id': partida.id})
        before = partida[self.start_field]
        result = self._apply(20, end='2026-07-24')
        self.assertEqual(partida[self.start_field], before)
        self.assertTrue(any('sus fechas salen de sus etapas' in text
                            for text in result['warnings']))

    def test_drop_on_a_day_off(self):
        """El 23/07 no es laborable: la tarea empieza el 24."""
        task = self.by_number[20]
        length = task[self.end_field] - task[self.start_field]
        start = self.calendar.to_datetime(date(2026, 7, 23), False)
        self.env['project.project'].with_user(self.resident).apply_gantt_changes({
            'tasks': {'update': [{'id': task.id, 'start': start.isoformat() + 'Z',
                                  'end': (start + length).isoformat() + 'Z'}]},
            'reschedule_chain': True})
        self.assertEqual(self._dates(20), [('24/07', '27/07')])
        self.assertEqual(task.gantt_work_days, 2)

    def test_all_or_nothing_without_permission(self):
        """Sin permiso en una de las que se mueven, no se guarda nada."""
        before = self._all()
        access = type(self.env['project.task'])._filtered_access
        hidden = self.by_number[28]

        def filtered(records, operation):
            allowed = access(records, operation)
            return allowed - hidden if operation == 'write' else allowed
        with patch.object(type(self.env['project.task']), '_filtered_access', filtered), \
                self.assertRaisesRegex(AccessError, 'Tarea 28'), self.env.cr.savepoint():
            self._apply(20, end='2026-07-24')
        self.assertEqual(self._all(), before)
        outsider = new_test_user(self.env, 'p20_lector', groups='base.group_user')
        with self.assertRaises(AccessError):
            self._apply(20, user=outsider, end='2026-07-24')

    def test_slack_successor_stays(self):
        """Criterio 10: una espera que sigue cumpliéndose no se toca."""
        before = self._all()
        self._apply(20, end='2026-07-20')
        after = self._all()
        self.assertFalse({n for n in after if after[n] != before[n]
                          and n != 20 and not self.by_number[n].child_ids})

    def test_long_chain(self):
        """Criterio 12: 600 tareas, cada una guardada una vez."""
        site = self.env['project.project'].create({
            'name': 'Obra larga (test 20)', 'is_construction_site': True})
        calendar, day, vals = site._construction_work_days(), date(2027, 1, 4), []
        for number in range(600):
            day = calendar.on_or_after(day)
            vals.append({'name': 'T%s' % number, 'project_id': site.id, 'gantt_fixed_days': 1,
                         'gantt_number': number + 1,
                         self.start_field: calendar.to_datetime(day, False),
                         self.end_field: calendar.to_datetime(day, True)})
            day += timedelta(days=1)
        tasks = self.env['project.task'].create(vals)
        self.env['al.gantt.link'].create([
            {'predecessor_id': one.id, 'successor_id': two.id}
            for one, two in zip(tasks, tasks[1:])])
        self.env.flush_all()
        writes, Task = [], type(tasks)
        original = Task.write

        def write(records, values):
            if self.start_field in values:
                writes.extend(records.ids)
            return original(records, values)
        first = calendar.to_day(tasks[0][self.start_field])
        target = calendar.add(first, 3)
        begin = time.time()
        with patch.object(Task, 'write', write):
            result = self.env['project.project'].apply_gantt_changes({
                'tasks': {'update': [{
                    'id': tasks[0].id,
                    'end': calendar.to_datetime(target, True).isoformat() + 'Z'}]},
                'reschedule_chain': True})
        self.assertEqual(result['chain']['tasks'], 599)
        self.assertEqual(sorted(writes), sorted(tasks.ids))
        self.assertLess(time.time() - begin, 60)
