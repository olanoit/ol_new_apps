# -*- coding: utf-8 -*-
"""Dependencias con tipo y desfase (paquete 20, CR-159)."""
from odoo.exceptions import AccessError, UserError, ValidationError
from odoo.fields import Command
from odoo.tests.common import new_test_user, tagged

from ..hooks import create_missing_links
from .common import GanttCommon


@tagged('post_install', '-at_install')
class TestGanttLinks(GanttCommon):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.project.allow_task_dependencies = True
        cls.one = cls._create_task('Uno')
        cls.two = cls._create_task('Dos', day_offset=2)
        cls.three = cls._create_task('Tres', day_offset=4)
        cls.Link = cls.env['al.gantt.link']
        cls.planner = new_test_user(
            cls.env, login='gantt.links@example.com',
            groups='project.group_project_user,al_project_gantt_base.group_gantt_user')

    def _pairs(self, task):
        return {(link.predecessor_id, link.link_type, link.lag) for link in task.gantt_link_ids}

    def test_native_to_link(self):
        self.two.with_user(self.planner).depend_on_ids = [Command.link(self.one.id)]
        self.assertEqual(self._pairs(self.two), {(self.one, 'FS', 0)})
        self.two.with_user(self.planner).depend_on_ids = [Command.unlink(self.one.id)]
        self.assertFalse(self.Link.search([('successor_id', '=', self.two.id)]))

    def test_native_from_the_other_side(self):
        self.one.dependent_ids = [Command.set([self.two.id, self.three.id])]
        self.assertEqual(self._pairs(self.two), {(self.one, 'FS', 0)})
        self.one.dependent_ids = [Command.set(self.three.ids)]
        self.assertFalse(self.Link.search([('successor_id', '=', self.two.id)]))
        self.assertEqual(self._pairs(self.three), {(self.one, 'FS', 0)})

    def test_native_create_and_keep_type(self):
        task = self._create_task('Cuatro', depend_on_ids=[Command.set(self.one.ids)])
        self.assertEqual(self._pairs(task), {(self.one, 'FS', 0)})
        task.gantt_link_ids.write({'link_type': 'SS', 'lag': 1})
        task.depend_on_ids = [Command.set((self.one | self.two).ids)]
        self.assertEqual(self._pairs(task), {(self.one, 'SS', 1), (self.two, 'FS', 0)})

    def test_link_to_native(self):
        self.two.with_user(self.planner).write({'gantt_link_ids': [Command.create({
            'predecessor_id': self.one.id, 'link_type': 'FS', 'lag': -3})]})
        self.assertEqual(self.two.depend_on_ids, self.one)
        link = self.two.gantt_link_ids
        link.predecessor_id = self.three
        self.assertEqual(self.two.depend_on_ids, self.three)
        link.unlink()
        self.assertFalse(self.two.depend_on_ids)

    def test_archived_predecessor_keeps_its_link(self):
        self.two.depend_on_ids = self.one
        self.one.active = False
        self.two.depend_on_ids = [Command.link(self.three.id)]
        self.assertEqual(len(self.Link.search([('successor_id', '=', self.two.id)])), 2)

    def test_circle_is_rejected(self):
        self.two.depend_on_ids = self.one
        with self.assertRaises(ValidationError):
            self.Link.create({'predecessor_id': self.two.id, 'successor_id': self.one.id})

    def test_waiting_state_by_type(self):
        for kind, lag, waits in (('FS', 0, True), ('FS', 2, True), ('FS', -1, False),
                                 ('SS', 0, False), ('SS', 1, False), ('FF', 0, False),
                                 ('SF', 0, False)):
            with self.subTest(kind=kind, lag=lag):
                self.two.gantt_link_ids.unlink()
                self.Link.create({'predecessor_id': self.one.id, 'successor_id': self.two.id,
                                  'link_type': kind, 'lag': lag})
                self.assertEqual(self.two.is_blocked_by_dependences(), waits)
                self.assertEqual(self.two.state,
                                 '04_waiting_normal' if waits else '01_in_progress')

    def test_waiting_state_ends_with_predecessor_and_type(self):
        self.two.depend_on_ids = self.one
        self.assertEqual(self.two.state, '04_waiting_normal')
        self.two.gantt_link_ids.link_type = 'SS'
        self.assertEqual(self.two.state, '01_in_progress')
        self.two.gantt_link_ids.link_type = 'FS'
        self.assertEqual(self.two.state, '04_waiting_normal')
        self.one.state = '1_done'
        self.assertEqual(self.two.state, '01_in_progress')

    def test_enable_dependencies_keeps_the_rule(self):
        self.two.depend_on_ids = self.one
        self.two.gantt_link_ids.link_type = 'SS'
        self.three.depend_on_ids = self.one
        self.project.allow_task_dependencies = False
        self.project.allow_task_dependencies = True
        self.assertEqual(self.two.state, '01_in_progress')
        self.assertEqual(self.three.state, '04_waiting_normal')

    def test_migration_creates_one_row_per_pair(self):
        self.two.depend_on_ids = self.one
        self.three.depend_on_ids = self.one | self.two
        self.env.flush_all()
        self.env.cr.execute('DELETE FROM al_gantt_link WHERE successor_id IN %s',
                            [(self.two.id, self.three.id)])
        self.env.invalidate_all()
        create_missing_links(self.env)
        self.assertEqual(self._pairs(self.two), {(self.one, 'FS', 0)})
        self.assertEqual(self._pairs(self.three), {(self.one, 'FS', 0), (self.two, 'FS', 0)})

    def test_copy_project_and_template(self):
        parent = self._create_task('Título')
        (self.one | self.two | self.three).parent_id = parent
        self.one.gantt_number = 1
        self.two.depend_on_ids = self.one
        self.two.gantt_link_ids.write({'link_type': 'SS', 'lag': 1})
        self.three.depend_on_ids = self.two
        self.three.gantt_link_ids.lag = -3
        copy = self.project.copy()
        tasks = {task.name: task for task in copy.with_context(active_test=False).task_ids}
        self.assertEqual(self._pairs(tasks['Dos']), {(tasks['Uno'], 'SS', 1)})
        self.assertEqual(self._pairs(tasks['Tres']), {(tasks['Dos'], 'FS', -3)})
        self.assertEqual(tasks['Uno'].gantt_number, 1)
        # Y el original queda como estaba.
        self.assertEqual(self._pairs(self.two), {(self.one, 'SS', 1)})

    def test_copy_task(self):
        self.two.gantt_number = 2
        self.two.depend_on_ids = self.one
        self.two.gantt_link_ids.write({'link_type': 'FF', 'lag': 2})
        copy = self.two.copy()
        self.assertEqual(self._pairs(copy), {(self.one, 'FF', 2)})
        self.assertFalse(copy.gantt_number)

    def test_gantt_payload_and_drawn_link(self):
        self.two.depend_on_ids = self.one
        self.two.gantt_link_ids.write({'link_type': 'SS', 'lag': 1})
        self.env['project.project'].with_user(self.planner).apply_gantt_changes({
            'links': {'create': [{'source': self.two.id, 'target': self.three.id,
                                  'type': 'FF'}]}})
        self.assertEqual(self._pairs(self.three), {(self.two, 'FF', 0)})
        payload = self._get_data(user=self.planner, project_ids=self.project.ids)
        self.assertEqual({(link['source'], link['target'], link['type'], link['lag'])
                          for link in payload['links']},
                         {(self.one.id, self.two.id, 'SS', 1),
                          (self.two.id, self.three.id, 'FF', 0)})
        with self.assertRaises(UserError):
            self.env['project.project'].apply_gantt_changes({
                'links': {'create': [{'source': self.one.id, 'target': self.three.id,
                                      'type': 'XX'}]}})

    def test_private_tasks_are_protected(self):
        private = self.env['project.project'].create({
            'name': 'Privado', 'privacy_visibility': 'followers',
            'allow_task_dependencies': True})
        hidden = self._create_task('Oculta', project=private)
        self.two.depend_on_ids = hidden
        links = self.Link.with_user(self.planner)
        self.assertFalse(links.search([('successor_id', '=', self.two.id)]))
        self.assertFalse(self.two.with_user(self.planner).gantt_link_ids)
        for predecessor, successor in ((hidden, self.three), (self.three, hidden)):
            with self.assertRaises(AccessError):
                links.create({'predecessor_id': predecessor.id, 'successor_id': successor.id})
        with self.assertRaises(AccessError):
            self.two.sudo().gantt_link_ids.with_user(self.planner).lag = 4

    def test_days_follow_the_dates(self):
        if not self.start_field:
            self.skipTest('Sin fecha de inicio no hay días que contar')
        self.assertEqual(self.one.gantt_work_days, 3)
        self.one.gantt_work_days = 0
        self.assertEqual(self.one.gantt_fixed_days, 0)
        self.one.write(self._task_dates(day_offset=0, duration_days=4))
        self.assertEqual(self.one.gantt_work_days, 5)
