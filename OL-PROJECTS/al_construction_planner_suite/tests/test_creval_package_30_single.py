# -*- coding: utf-8 -*-
"""Paquete 30 de CREVAL, CR-222: un solo cronograma en la obra."""
from datetime import date, timedelta
from unittest.mock import patch

from odoo import Command
from odoo.exceptions import UserError
from odoo.tests import new_test_user, tagged

from odoo.addons.al_construction_planner.tests.project_file import build_file

from .taller_single import partidas, passage
from .test_creval_package_15 import PLANNER, TestCrevalPackage15Manager


class SingleScheduleCase(TestCrevalPackage15Manager):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.levels = cls.env['construction.level.template'].create({
            'name': 'PROF 3 (test P30)', 'apu_any_level': True, 'line_ids': [
                Command.create({'sequence': 1, 'name': 'Especialidad', 'role': 'group'}),
                Command.create({'sequence': 2, 'name': 'Sub-especialidad', 'role': 'group'}),
                Command.create({'sequence': 3, 'name': 'Partida', 'role': 'space'})]})
        cls.company.construction_level_template_id = cls.levels
        cls.works = cls.env.ref(PLANNER + 'stage_works_execution')
        cls.finish = cls.env.ref(PLANNER + 'stage_works_finishing')
        cls.activity = cls.env['construction.labor.activity'].create({
            'name': 'Trabajo (test P30)', 'code': 'P30T', 'stage': cls.works.code,
            'uom_id': cls.env.ref('uom.product_uom_unit').id})
        cls.planner = new_test_user(
            cls.env, 'p30_plan', name='Residente de obra (test)',
            groups='project.group_project_user,' + PLANNER + 'group_planner_plan_planner')

    @classmethod
    def _taller(cls, code='P30-01', **vals):
        """La venta de ZZ-TALLER con el cronograma pasado al presupuesto."""
        vals = {'construction_work_week': 'mon_fri', **vals}
        order = cls._quotation(cls, code, **vals)
        titles = {}
        for item, *_rest in partidas():
            titles.setdefault(item[:2], 'Especialidad')
            titles.setdefault(item[:5], 'Sub-especialidad')
        order.sudo().order_line = [Command.clear()] + [Command.create({
            'product_id': cls.service.id, 'name': name, 'product_uom_qty': 10, 'price_unit': 100,
            'sequence': 100 + index, 'construction_budget_item': item,
            'construction_budget_path': [[code, titles[code]] for code in (item[:2], item[:5])],
        }) for index, (item, name, *_rest) in enumerate(partidas())]
        order.with_user(cls.head).sudo()._construction_store_schedule(
            cls.env['construction.schedule.file']._read_book(build_file()), 'taller.xlsx')
        order.sudo()._construction_store_schedule_items(
            {str(number): items for number, items in passage().items()})
        order.action_confirm()
        return order

    @classmethod
    def _site(cls, code='P30-01', **vals):
        order = cls._taller(code, **vals)
        site = cls._site_of(cls, order)
        site.allow_timesheets = True
        cls.env.flush_all()
        cls.env.invalidate_all()
        return site

    def _tasks(self, site):
        return self.env['project.task'].search([('project_id', '=', site.id)])

    def _partida(self, site, name):
        return self.env['project.task'].search([
            ('project_id', '=', site.id), ('name', '=', name), ('construction_level', '!=', False)])

    def _row(self, site, number, parent=None):
        return self.env['project.task'].search([
            ('project_id', '=', site.id), ('construction_project_number', '=', number)]
            + ([('parent_id', '=', parent.id)] if parent else []))

    def _days(self, task):
        task.invalidate_recordset()
        return task._construction_partida_days()[task.id]

    def _move(self, task, start=False, end=False, chain=True, user=None, **context):
        """Arrastrar la barra."""
        names = task._gantt_date_fields()
        company = task.company_id or task.project_id.company_id
        change = {'id': task.id}
        for key, name, day in (('start', names[0], start), ('end', names[1], end)):
            value = company._construction_site_datetime(day, end=key == 'end') \
                if day else task[name]
            change[key] = value.strftime('%Y-%m-%d %H:%M:%S')
        return self.env['al.gantt.data'].with_user(user or self.planner).with_context(
            **context).apply_changes({'tasks': {'update': [change]}, 'reschedule_chain': chain})

    def _stages(self, task, *stages):
        plan = self.env['construction.resource.plan'].search(
            [('project_id', '=', task.project_id.id)], limit=1) \
            or self.env['construction.resource.plan'].create({'project_id': task.project_id.id})
        lines = self.env['construction.resource.plan.line'].create([{
            'plan_id': plan.id, 'task_id': task.id, 'resource_type': 'material',
            'product_id': self.board.id, 'product_uom_id': self.board.uom_id.id,
            'activity_id': self.activity.id, 'qty_planned': 5, 'price_unit_planned': 1, 'stage': stage.code} for stage in stages])
        self.env['construction.space.stage']._sync_from_plan(plan)
        return lines

    def _contract(self, line, state='purchase'):
        order = self.env['purchase.order'].create({
            'partner_id': self.vendor.id, 'construction_is_service_order': True,
            'construction_project_id': line.plan_id.project_id.id,
            'order_line': [Command.create({
                'product_id': self.service.id, 'product_qty': 1, 'price_unit': 10})]})
        self.env['construction.resource.plan.allocation'].create({
            'plan_line_id': line.id, 'kind': 'service_order', 'qty_allocated': 1,
            'purchase_line_id': order.order_line.id})
        order.write({'state': state})
        return order


@tagged('post_install', '-at_install')
class TestCrevalPackage30Single(SingleScheduleCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.taller = cls._site()
        cls.order = cls.taller.construction_sale_order_id

    def test_the_site_is_born_with_one_schedule(self):
        """Criterios 1 a 5 y 12, con un vendedor que no escribe en la obra."""
        site = self.taller
        self.assertTrue(site.construction_single_schedule)
        tasks = self._tasks(site)
        rows = tasks.grouped('construction_schedule_row')
        self.assertEqual({key: len(group) for key, group in rows.items()},
                         {False: 64, 'activity': 53, 'control': 25, 'group': 1})
        self.assertEqual(sorted(tasks.mapped('gantt_number')), list(range(1, 144)))
        links = self.env['al.gantt.link'].search_count([('successor_id', 'in', tasks.ids)])
        self.assertEqual(links, 82)
        wall = self._partida(site, 'Tabique de drywall')
        self.assertEqual(wall.child_ids.sorted('gantt_number').mapped('construction_project_number'),
                         [28, 29, 30])
        self.assertEqual(wall.child_ids.sorted('gantt_number').mapped('gantt_number'),
                         [wall.gantt_number + n for n in (1, 2, 3)])
        for _item, name, _numbers, start, end in partidas():
            self.assertEqual(self._days(self._partida(site, name)), (start, end), name)
        self.assertFalse(rows['activity'].sale_line_id | rows['control'].sale_line_id)
        self.assertEqual(self._days(self._row(site, 40)[0]), (date(2026, 8, 10), date(2026, 8, 12)))
        self.assertFalse(wall.construction_dates_confirmed)
        self.assertEqual(wall.construction_date_source, 'budget')
        baseline = self.env['al.gantt.baseline'].sudo().search([('project_id', '=', site.id)])
        self.assertEqual(len(baseline), 1)
        payload = self.env['al.gantt.data'].with_user(self.planner).get_data(
            [site.id], {'construction_schedule': True, 'construction_rows': 'tasks',
                        'critical_path': True})
        self.assertEqual(len(payload['tasks']), 143)
        critical = {tasks.browse(row['id']).construction_project_number
                    for row in payload['tasks'] if row.get('critical')} - {0}
        self.assertEqual(critical, {5, 6, 20, 24, 28, 30, 34, 35, 50, 98})
        kinds = [row['schedule_kind'] for row in payload['tasks']]
        self.assertEqual((kinds.count('partida'), kinds.count('title')), (38, 27))
        self.order.sudo()._action_cancel()
        self.order.sudo().action_draft()
        self.order.action_confirm()
        self.assertEqual(len(self._tasks(site)), 143)

    def test_the_site_is_in_the_schedule_selector(self):
        """Sin plan de recursos, la obra está en el selector del Cronograma."""
        Plan = self.env['construction.resource.plan'].with_user(self.planner)

        def options():
            return [plan['id'] for group in Plan.get_schedule_plans()['groups']
                    for plan in group['plans'] if plan['project_id'][0] == self.taller.id]
        self.assertEqual(options(), [False])
        plan = self.env['construction.resource.plan'].create({'project_id': self.taller.id})
        self.assertEqual(options(), [plan.id])

    def test_the_plan_follows_the_dates_of_the_site(self):
        """La cabecera del plan lleva las fechas de la obra, salvo la escrita a mano."""
        site = self.taller
        plan = self.env['construction.resource.plan'].create({'project_id': site.id})
        start, end = site.date_start, site.date
        self.assertEqual((plan.date_start, plan.date_end), (start, end))
        week = timedelta(days=7)
        for state in ('draft', 'to_approve', 'approved', 'in_progress'):
            plan.with_context(skip_validation_check=True).write({'state': state})
            start, end = start + week, end + week
            site.write({'date_start': start, 'date': end})
            self.assertEqual((plan.date_start, plan.date_end), (start, end), state)
            self.assertEqual(plan.state, state)
        own = end + week
        plan.date_end = own
        site.write({'date_start': start + week, 'date': end + week + week})
        self.assertEqual((plan.date_start, plan.date_end), (start + week, own))
        plan.with_context(skip_validation_check=True).write({'state': 'replaced'})
        site.write({'date_start': start, 'date': end})
        self.assertEqual(plan.date_start, start + week)

    def test_a_failure_leaves_nothing(self):
        """Punto 14."""
        with patch.object(type(self.env['project.project']), '_construction_create_row_links',
                          side_effect=UserError('falla de prueba')):
            site = self._site('P30-02')
        self.assertEqual(site.construction_sale_order_id.state, 'sale')
        self.assertFalse(site.construction_single_schedule)
        self.assertFalse(self.env['project.task'].search_count(
            [('project_id', '=', site.id), ('gantt_number', '>', 0)]))
        self.assertTrue(any('falla de prueba' in (body or '')
                            for body in site.message_ids.mapped('body')))

    def test_chain_and_undo(self):
        """Criterios 6 y 7."""
        site = self.taller
        slab, wall = self._row(site, 20), self._partida(site, 'Tabique de drywall')
        lines = self._stages(wall, self.works)
        stage = wall.construction_stage_ids
        self.assertEqual((stage.date_start, stage.date_end), self._days(wall))
        needed = lines.date_needed
        result = self._move(slab, end=date(2026, 7, 24))
        self.assertEqual(self._days(wall), (date(2026, 7, 27), date(2026, 7, 31)))
        self.assertEqual(self._days(self._row(site, 98))[1], date(2026, 8, 18))
        self.assertIn('18/08/2026', result['chain']['text'])
        self.assertIn('Tabique de drywall 27/07–31/07', result['chain']['text'])
        self.assertEqual((stage.date_start, stage.date_end), self._days(wall))
        self.assertEqual(lines.date_needed, needed + timedelta(days=5))
        self.assertTrue(wall.construction_dates_confirmed)
        self.env['al.gantt.data'].with_user(self.planner).undo_changes(result['chain']['undo'])
        self.assertEqual(self._days(wall), (date(2026, 7, 22), date(2026, 7, 27)))
        self.assertEqual((stage.date_start, stage.date_end), self._days(wall))
        self.assertEqual(lines.date_needed, needed)
        self.assertEqual(self._days(self._row(site, 98))[1], date(2026, 8, 14))

    def test_two_stages_do_not_move(self):
        """Criterio 9."""
        site = self.taller
        wall = self._partida(site, 'Tabique de drywall')
        self._stages(wall, self.works, self.finish)
        before = wall.construction_stage_ids.mapped('date_start')
        result = self._move(self._row(site, 30), date(2026, 7, 28), date(2026, 7, 30))
        self.assertEqual(wall.construction_stage_ids.mapped('date_start'), before)
        self.assertIn('Tabique de drywall tiene 2 etapas: revise sus fechas.', result['warnings'])

    def test_move_the_whole_schedule(self):
        """Criterio 13."""
        site = self._site('P30-03', construction_date_start='2026-08-03', construction_date_end='2026-09-30')
        days = {task: task.gantt_work_days for task in self._tasks(site)
                if task.construction_schedule_row != 'group' and not task.child_ids}
        payload = self.env['al.gantt.data'].get_data([site.id], {'construction_schedule': True, 'construction_rows': 'tasks'})
        self.assertEqual(payload['construction']['move_to'], '03/08/2026')
        text = self.env['al.gantt.data'].with_user(self.planner).construction_move_schedule(
            site.id)['chain']['text']
        self.assertTrue(text.startswith('El cronograma se movió al 03/08/2026. Fin programado:'), text)
        self.env.invalidate_all()
        self.assertEqual(site._construction_schedule_start(), date(2026, 8, 3))
        self.assertEqual({task: task.gantt_work_days for task in days}, days)
        self.assertEqual(self._days(self._partida(site, 'Movilización de equipos y materiales'))[0],
                         date(2026, 8, 3))

    def test_issued_order_keeps_the_start(self):
        """Criterio 14."""
        site = self.taller
        feeder, row = self._partida(site, 'Alimentador del tablero'), self._row(site, 71)
        order = self._contract(self._stages(feeder, self.works), 'draft')
        result = self._move(row, date(2026, 8, 5), date(2026, 8, 6), chain=False)
        self.assertTrue(result['ok'])
        self.env['al.gantt.data'].undo_changes(result['chain']['undo'])
        order.write({'state': 'purchase'})
        for start, end in ((date(2026, 8, 5), date(2026, 8, 6)), (False, date(2026, 8, 4)),
                           (date(2026, 8, 3), False)):
            self.assertIn(order.name, self._move(row, start, end)['held']['text'])
        answer = self.env['al.gantt.data'].with_user(self.planner).edit_cell(
            row.id, 'start', '2026-08-05')
        self.assertIn(order.name, answer['held']['text'])
        self.assertEqual(answer['held']['id'], order.id)
        with self.assertRaisesRegex(UserError, order.name), self.env.cr.savepoint():
            row.with_user(self.planner).write({row._gantt_date_fields()[0]: '2026-08-03 13:00:00'})
        self.assertEqual(self._days(feeder), (date(2026, 8, 4), date(2026, 8, 5)))
        self._move(row, end=date(2026, 8, 7))
        self.assertEqual(self._days(feeder), (date(2026, 8, 4), date(2026, 8, 7)))
        self.assertTrue(order.activity_ids.filtered(lambda a: '07/08/2026' in (a.note or '')))
        # Por «Encadenar» se queda y el resultado la nombra.
        result = self._move(self._row(site, 63), date(2026, 8, 6), date(2026, 8, 12))
        self.assertEqual(self._days(feeder)[0], date(2026, 8, 4))
        self.assertTrue(any(order.name in text for text in result['warnings']))
        order.write({'state': 'cancel'})
        self.assertTrue(self._move(row, date(2026, 8, 10), date(2026, 8, 11), chain=False)['ok'])

    def test_started_partida_asks(self):
        """Criterios 15 y 16."""
        site = self.taller
        shelf, row = self._partida(site, 'Anaquel metálico 3.25 x 2.40 m'), self._row(site, 39)
        line = self._stages(shelf, self.works)
        line.plan_id.state = 'approved'
        record = self.env['construction.task.progress'].create({
            'plan_line_id': line.id, 'task_id': line.task_id.id, 'date': '2026-08-12',
            'activity_id': self.activity.id, 'qty': 1,
            'attachment_ids': [Command.create({'name': 'foto.png', 'raw': b'foto'})]})
        result = self._move(row, date(2026, 8, 13), date(2026, 8, 13))
        self.assertEqual(result['question']['name'], '02.05.01 %s' % shelf.name)
        shelf.name = '02.05.01 %s' % shelf.name
        result = self._move(row, date(2026, 8, 13), date(2026, 8, 13))
        self.assertEqual(result['question']['name'], shelf.name)
        self.assertEqual(result['question']['earlier'], ['12/08/2026'])
        self.assertEqual(result['question']['needs_count'], 1)
        self.assertEqual(result['question']['finish'], ['14/08/2026', '14/08/2026'])
        self.assertEqual(self._days(shelf)[0], date(2026, 8, 12))
        result = self._move(row, date(2026, 8, 13), date(2026, 8, 13),
                            construction_start_reason='Llegó tarde el metal')
        self.assertTrue(result['ok'])
        self.assertEqual(self._days(shelf)[0], date(2026, 8, 13))
        self.assertEqual(str(record.date), '2026-08-12')
        self.assertTrue(any('Llegó tarde el metal' in (body or '')
                            for body in site.message_ids.mapped('body')))

    def test_change_dates_of_the_plan(self):
        """Criterio 17: «Cambiar fechas»."""
        site = self.taller
        feeder = self._partida(site, 'Alimentador del tablero')
        shelf = self._partida(site, 'Anaquel metálico 3.25 x 2.40 m')
        free = self._partida(site, 'Tablero general')
        line = self._stages(feeder, self.works)
        shelf_line = self._stages(shelf, self.works)
        self._stages(free, self.works)
        order = self._contract(line)
        line.plan_id.state = 'approved'
        self.env['construction.task.progress'].create({
            'plan_line_id': shelf_line.id, 'task_id': shelf.id, 'date': '2026-08-12',
            'activity_id': self.activity.id, 'qty': 1,
            'attachment_ids': [Command.create({'name': 'foto.png', 'raw': b'foto'})]})
        wizard = self.env['construction.plan.reschedule.wizard'].create({
            'plan_id': line.plan_id.id, 'task_ids': [Command.set((feeder | shelf | free).ids)],
            'mode': 'shift', 'days': 1, 'move_tasks': True})
        self.assertIn(order.name, wizard.held_note)
        self.assertIn(shelf.name, wizard.held_note)
        wizard.action_apply()
        # Un día más: el 06/08 es feriado.
        self.assertEqual(self._days(feeder), (date(2026, 8, 4), date(2026, 8, 7)))
        self.assertEqual(self._days(shelf)[0], date(2026, 8, 12))
        self.assertEqual(self._days(free)[0], date(2026, 8, 4))

    def test_partida_without_activities(self):
        """Criterio 19."""
        site = self.taller
        parent = self._partida(site, 'Nivelado de piso').parent_id
        floor = self.env['project.task'].create({
            'name': 'Piso vinílico en oficina', 'project_id': site.id, 'parent_id': parent.id,
            'construction_level_line_id': self.levels.line_ids[-1].id, 'construction_has_apu': True})
        self.assertTrue(floor.gantt_number)
        self.assertEqual(len(set(self._tasks(site).mapped('gantt_number'))), 144)
        names = floor._gantt_date_fields()
        company = site.company_id or self.company
        floor.write({names[0]: company._construction_site_datetime(date(2026, 7, 22)),
                     names[1]: company._construction_site_datetime(date(2026, 7, 24), end=True)})
        self.assertFalse(self.env['al.gantt.data']._cell_locks(floor))
        result = self._move(floor, date(2026, 8, 18), date(2026, 8, 20))
        # Dos días hábiles: el 23/07 es feriado.
        self.assertIn('19/08/2026', result['chain']['text'])
        self.assertEqual(self._days(parent)[1], date(2026, 8, 19))
        payload = self.env['al.gantt.data'].get_data([site.id], {'construction_schedule': True, 'construction_rows': 'tasks'})
        self.assertIn('19/08/2026', str(payload['construction']))
        self.assertIn(floor.id, [row['id'] for row in site._construction_current_rows('tasks')])

    def test_activities_are_only_time(self):
        """Criterio 11 y punto 9."""
        site = self.taller
        request = self.env['construction.material.request']
        domain = request._fields['construction_gantt_task_id'].domain
        self.assertIn('construction_schedule_row', domain)
        with self.assertRaises(UserError):
            self.env['construction.schedule.load']._load(
                site, self.order.construction_schedule_data, 'otro.xlsx')
        wall = self._partida(site, 'Tabique de drywall')
        self.assertFalse(wall.child_ids.mapped('construction_level_line_id'))
        self.assertFalse(any(wall.child_ids.mapped('construction_has_apu')))

    def test_stages_mode(self):
        """Punto 18: «Etapas» en una obra anterior, sin un solo cronograma."""
        site = self.site
        site.construction_level_template_id = self.levels
        parent = self.env['project.task']
        for line in self.levels.line_ids:
            parent = self.env['project.task'].create({
                'name': line.name, 'project_id': site.id, 'parent_id': parent.id,
                'construction_level_line_id': line.id,
                'construction_has_apu': line.role == 'space'})
        line = self._stages(parent, self.works)
        stage = parent.construction_stage_ids
        stage.write({'date_start': '2026-08-03', 'date_end': '2026-08-05'})
        self.assertFalse(site.construction_single_schedule)
        order = self._contract(line)
        self.assertIn(order.name, stage.action_gantt_reschedule(
            '2026-08-04', '2026-08-06')['held']['text'])
        self.assertIn(order.name, stage.action_gantt_edit_cell(
            'start', '2026-08-04')['held']['text'])
        self.assertEqual(str(stage.date_start), '2026-08-03')
        stage.action_gantt_reschedule('2026-08-03', '2026-08-07')
        self.assertEqual(str(stage.date_end), '2026-08-07')
        # En mobiliario no se cuida: la plantilla no lo pide.
        self.levels.protect_dates = False
        self.assertNotIn('held', stage.action_gantt_reschedule('2026-08-04', '2026-08-10'))

    def test_single_stage_follows_the_activities(self):
        site = self.taller
        wall = self._partida(site, 'Tabique de drywall')
        self._stages(wall, self.works)
        with self.assertRaisesRegex(UserError, 'muévalas en «Tareas»'):
            wall.construction_stage_ids.action_gantt_reschedule('2026-07-24', '2026-07-28')

    def test_portal_names_the_partida_once(self):
        """Criterio 18."""
        site = self.taller
        starting = self.env['project.project']._tasks_starting(site, '2026-07-22') \
            if hasattr(self.env['project.project'], '_tasks_starting') \
            else self.env['construction.portal.service']._tasks_starting(site, '2026-07-22')
        expected = {name for _item, name, _n, start, _end in partidas()
                    if start == date(2026, 7, 22)}
        self.assertEqual(len(starting), len(expected))
        self.assertEqual(set(starting.mapped('name')), expected)

    def test_removed_row_leaves_with_its_activities(self):
        """Punto 8: el retiro de una fila de la hoja."""
        site = self.taller
        wall = self._partida(site, 'Tabique de drywall')
        rows = wall.child_ids
        self.assertFalse(rows._construction_schedule_in_use())
        wall.write({'construction_out_of_sale': True, 'construction_item': '99.01.01'})
        plan = self.env['construction.resource.plan'].create({'project_id': site.id})
        wizard = self.env['construction.budget.book.wizard'].create({
            'sale_order_id': self.order.id, 'project_id': site.id, 'target': 'plan'})
        self.assertFalse(wizard._drop_removed_rows({'plan': {}}, plan))
        self.assertFalse(any((wall | rows).mapped('active')))
        self.assertEqual(len(set(self._tasks(site).mapped('gantt_number'))),
                         len(self._tasks(site)))

    def test_hours_count_as_a_start(self):
        """Punto 12: también empezó con jornales, horas del tareo o consumo."""
        wall = self._partida(self.taller, 'Tabique de drywall')
        line = self._stages(wall, self.works)
        self.assertFalse(wall._construction_date_holds())
        self.env['construction.crew.day'].create({
            'kind': 'executed', 'project_id': self.taller.id, 'company_id': wall.company_id.id,
            'plan_line_id': line.id, 'task_id': line.task_id.id, 'date': '2026-07-24', 'days': 1,
            'source': 'attendance'})
        self.assertEqual(wall._construction_date_holds()[wall.id]['days'], [date(2026, 7, 24)])
