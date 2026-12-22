# -*- coding: utf-8 -*-
"""Paquete 23 de CREVAL, CR-180: línea base automática, desvío en días hábiles y
cambio de la referencia con aprobación. Usuarios sin derechos de administrador."""
import time
from datetime import date
from unittest.mock import patch

from odoo.exceptions import AccessError, UserError
from odoo.tests import BaseCase, Form, new_test_user, tagged

from odoo.addons.al_construction_planner.models.construction_baseline import match_rows
from odoo.addons.al_construction_planner.tests.project_file import build_file, taller_rows

from .schedule_sites import build_carga, build_taller
from .test_package_23_schedule import GROUP, ScheduleSitesCommon

TODAY = date.today().strftime('%d/%m/%Y')


class BaselineCommon(ScheduleSitesCommon):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.env['tier.definition'].search(
            [('model', '=', 'construction.baseline.change')]).active = True
        # Las reglas del plan dependen de la base; aquí se aprueba sin ruta.
        cls.env['tier.definition'].search(
            [('model', '=', 'construction.resource.plan')]).active = False
        # Sin plan de recursos ni montos: solo planifica.
        cls.manager = new_test_user(
            cls.env, 'p23_gerente', name='Gerente ZZ', groups=f'{GROUP}operations_manager')
        cls.other_manager = new_test_user(
            cls.env, 'p23_gerente_otra', name='Gerente de otra obra ZZ', groups=f'{GROUP}operations_manager')
        cls.people = {
            'user_id': cls.coordinator.id, 'construction_resident_id': cls.resident.id,
            'construction_operations_manager_id': cls.manager.id}

    def _data(self, site, rows='tasks', user=None, **options):
        return self.env['al.gantt.data'].with_user(user or self.resident).get_data(
            [site.id], {'construction_schedule': True, 'construction_rows': rows, **options})

    def _taller(self):
        site = build_taller(self.env, self.resident, **self.people)
        return site, self._numbers(site)

    def _numbers(self, site):
        return {task.gantt_number: task for task in self.env['project.task'].search(
            site._construction_schedule_domain())}

    def _rows(self, data, tasks):
        by_id = {task['id']: task for task in data['tasks']}
        return {number: by_id[task.id] for number, task in tasks.items()}

    def _load(self, site, choice, rows=None):
        action = site.with_user(self.resident).action_construction_load_schedule()
        wizard = self.env[action['res_model']].with_user(self.resident).browse(action['res_id'])
        wizard.write({'file': build_file(rows), 'filename': 'taller-2.xlsx', 'replace': True,
                      'baseline_choice': choice})
        return wizard, wizard.action_load()['infos']

    def _cell(self, task, value='4'):
        return self.env['project.project'].with_user(self.resident).edit_gantt_cell(
            task.id, 'days', value, None, True)

    def _review(self, change, user, accept=True, comment='Conforme'):
        change.invalidate_recordset()
        review = change.with_user(user)
        self.assertTrue(review.can_review, user.name)
        if accept:
            review._validate_tier(review.review_ids.filtered(lambda r: r.status == 'pending'))
        else:
            reviews = review.review_ids.filtered(lambda r: r.status == 'pending')
            reviews.sudo().comment = comment
            review._rejected_tier(reviews)
        self.env.flush_all()
        change.invalidate_recordset()

    def _change(self, site):
        return self.env['construction.baseline.change'].search(
            [('project_id', '=', site.id)], limit=1)


@tagged('post_install', '-at_install')
class TestMatchRows(BaseCase):

    def _match(self, base, current):
        rows = [[{'id': key, 'number': number, 'name': name, 'path': path}
                 for key, number, name, path in side] for side in (base, current)]
        return {key: row['id'] for key, row in match_rows(*rows).items()}

    def test_match(self):
        # La misma tarea aunque cambie de nombre.
        self.assertEqual(self._match([(1, 1, 'A', '')], [(1, 5, 'Z', 'P')]), {1: 1})
        # Por nombre y títulos, sin mayúsculas ni espacios de más.
        self.assertEqual(self._match([(1, 1, 'Muro  Norte', 'P')], [(9, 7, 'muro norte', 'P')]), {9: 1})
        self.assertEqual(self._match([(1, 1, 'A', 'P')], [(9, 1, 'A', 'Q')]), {})
        # Repetidas: las mismas, en su orden; si no, primero por N°.
        self.assertEqual(self._match([(1, 1, 'A', ''), (2, 2, 'A', '')],
                                     [(8, 4, 'A', ''), (9, 5, 'A', '')]), {8: 1, 9: 2})
        self.assertEqual(self._match([(1, 1, 'A', ''), (2, 4, 'A', '')],
                                     [(7, 1, 'A', ''), (8, 4, 'A', ''), (9, 5, 'A', '')]), {7: 1, 8: 2})


@tagged('post_install', '-at_install')
class TestBaseline(BaselineCommon):

    def test_first_load(self):
        """Criterios 1 a 3: la carga guarda sus 98 tareas y mide el desvío."""
        site, tasks = self._taller()
        reference = site.construction_task_baseline_id
        self.assertEqual((reference.name, reference.task_count, reference.construction_automatic),
                         ('Carga del %s' % TODAY, 98, True))
        self.assertFalse(site.construction_stage_baseline_id)
        data = self._data(site)
        self.assertEqual([(b['id'], b['is_reference']) for b in data['baselines']], [(reference.id, True)])
        self.assertEqual(data['construction']['baseline']['id'], reference.id)
        self.assertFalse([t for t in data['tasks'] if t['baseline_variance_days'] or t.get('baseline_new')])
        result = self._cell(tasks[20])
        self.assertEqual(result['construction_baseline']['rows'][tasks[20].id], 2)
        rows = self._rows(self._data(site), tasks)
        self.assertEqual({n: (rows[n]['base_end'], rows[n]['baseline_variance_days'])
                          for n in (4, 15, 20, 24)},
                         {4: ('2026-08-13', 0), 15: ('2026-07-16', 0), 20: ('2026-07-21', 2),
                          24: ('2026-08-14', 2)})
        summary = self._data(site)['construction']['baseline']
        self.assertEqual((summary['finish'], summary['deviation'], summary['deviation_text']),
                         ('14/08/2026', 2, '+2 días hábiles'))

    def test_approved_plan(self):
        """Criterios 4 a 6: el plan aprobado guarda las etapas; la segunda versión
        avisa y reemplaza la referencia."""
        site, plan = build_carga(self.env, **self.people)
        self.assertFalse(plan.construction_baseline_note)
        plan._write_approved()
        first = site.construction_stage_baseline_id
        self.assertEqual((first.name, first.task_count), (
            '%s · aprobado %s' % (plan._construction_short_name(), TODAY), 2))
        self.assertFalse(site.construction_task_baseline_id)
        stage = self.env['construction.space.stage'].search(
            [('project_id', '=', site.id), ('stage', '=', 'installation')])
        stage.with_user(self.resident).action_gantt_reschedule('2027-01-27', '2027-01-30')
        data = self._data(site, 'stages')
        rows = {row['stage']: row for row in data['construction_stages']}
        self.assertEqual((rows['installation']['base_end'],
                          rows['installation']['baseline_variance_days']), ('2027-01-25', 5))
        self.assertEqual(rows['assembly']['baseline_variance_days'], 0)
        # Los títulos, del menor inicio al mayor fin de sus etapas.
        self.assertEqual({(t['base_start'], t['base_end'], t['baseline_variance_days'])
                          for t in data['tasks']}, {('2026-12-17', '2027-01-25', 5)})
        self.assertFalse(self._data(site, 'tasks')['baselines'])
        wizard = self.env['construction.plan.replan.wizard'].with_user(self.resident).create({
            'plan_id': plan.id, 'reason': 'Nuevas fechas'})
        second = self.env['construction.resource.plan'].browse(
            wizard.action_create_version()['res_id'])
        second.state = 'to_approve'
        note = Form(second.with_user(self.manager)).construction_baseline_note
        for text in ('%s · aprobado»' % second._construction_short_name(), first.name,
                     '25/01/2027 → <b>30/01/2027</b> (+5 días hábiles)'):
            self.assertIn(text, note)
        second._write_approved()
        self.assertNotEqual(site.construction_stage_baseline_id, first)
        self.assertTrue(first.exists())
        self.assertFalse(second.construction_baseline_note)

    def test_second_load_keep(self):
        """Criterio 7: Conservarla, con una fila insertada."""
        site, tasks = self._taller()
        reference = site.construction_task_baseline_id
        rows = taller_rows()
        extra = dict(rows[9], name='Tarea agregada', preds='')
        for row in rows[9:]:
            row['number'] += 1
        rows.insert(9, extra)
        for row in rows:
            row['preds'] = ''
        wizard, infos = self._load(site, 'keep', rows)
        self.assertEqual(infos['baseline_change'], '')
        self.assertEqual(site.construction_task_baseline_id, reference)
        self.assertFalse(self._change(site))
        shown = self._rows(self._data(site), self._numbers(site))
        self.assertEqual([n for n, row in shown.items() if row.get('baseline_new')], [10])
        self.assertEqual((shown[21]['name'], shown[21]['base_end']), ('Tarea 20', '2026-07-21'))
        self.assertFalse([n for n, row in shown.items() if row.get('baseline_variance_days')])

    def test_second_load_replace(self):
        """Criterios 8 y 12: hasta la aprobación rige la anterior."""
        site, _tasks = self._taller()
        reference = site.construction_task_baseline_id
        rows = taller_rows()
        rows[-1]['end'] = date(2026, 8, 18)
        rows[-1]['start'] = date(2026, 8, 18)
        rows[-1]['preds'] = ''
        wizard, infos = self._load(site, 'replace', rows)
        change = self._change(site)
        self.assertEqual(infos['baseline_change'], change.name)
        self.assertEqual((change.state, change.user_id), ('to_approve', self.resident))
        self.assertIn('14/08/2026 → <b>18/08/2026</b> (+2 días hábiles)', change.finish_html)
        self.assertEqual(site.construction_task_baseline_id, reference)
        self.assertEqual(self._data(site)['construction']['baseline']['deviation'], 2)
        self.assertEqual(change.review_ids.filtered(
            lambda r: r.status == 'pending').reviewer_ids, self.coordinator)
        self.assertIn('Coordinador de obra', change.steps_html)
        with self.assertRaises(AccessError):
            change.with_user(self.coordinator).write({'reason': 'Otro'})
        self._review(change, self.coordinator)
        self.assertEqual(change.state, 'to_approve')
        self.assertFalse(change.with_user(self.other_manager).can_review)
        # El formulario abre para quien aprueba, que no planifica.
        form = Form(change.with_user(self.manager))
        self.assertIn('visto bueno', form.steps_html)
        self.assertIn('→ <b>«Carga del', form.reference_html)
        self._review(change, self.manager)
        self.assertEqual((change.state, change.approved_by_id), ('approved', self.manager))
        self.assertEqual(site.construction_task_baseline_id, change.baseline_to_id)
        self.assertEqual(self._data(site)['construction']['baseline']['deviation'], 0)
        # Otra vez, con uno en curso: no carga.
        self._load(site, 'replace', rows)
        with self.assertRaisesRegex(UserError, 'en curso'):
            self._load(site, 'replace', rows)

    def test_capture_fails(self):
        """Criterio 9: la aprobación y la carga siguen; nota con la causa."""
        site, plan = build_carga(self.env, **self.people)
        with patch.object(type(self.env['project.project']), '_construction_capture_baseline',
                          side_effect=ValueError('sin espacio')):
            plan._write_approved()
            taller, _tasks = self._taller()
        self.assertEqual(plan.state, 'approved')
        for record in (site, taller):
            self.assertIn('sin espacio', ' '.join(record.message_ids.mapped('body')))
        self.assertFalse(site.construction_stage_baseline_id | taller.construction_task_baseline_id)

    def test_switch_off(self):
        self.env.company.construction_auto_baseline = False
        site, plan = build_carga(self.env, **self.people)
        plan._write_approved()
        taller, _tasks = self._taller()
        self.assertFalse(site.construction_stage_baseline_id | taller.construction_task_baseline_id)
        # La primera que se guarda a mano queda como referencia.
        saved = taller.with_user(self.resident).action_construction_save_baseline('tasks', 'Inicial')
        self.assertTrue(saved['is_reference'])
        self.assertEqual(taller.construction_task_baseline_id.name, 'Inicial')

    def test_propose(self):
        """Criterio 10: propone el residente; coordinador, gerente y rechazo."""
        site, tasks = self._taller()
        reference = site.construction_task_baseline_id
        self._cell(tasks[20])
        mine = site.with_user(self.resident)
        saved = mine.action_construction_save_baseline('tasks', 'Tras la reunión')
        self.assertFalse(saved['is_reference'])
        self.assertEqual(site.construction_task_baseline_id, reference)
        with self.assertRaisesRegex(UserError, 'motivo'):
            mine.action_construction_propose_baseline(saved['id'], ' ')
        with self.assertRaises(AccessError):
            site.with_user(self.other_manager).action_construction_propose_baseline(saved['id'], 'x')
        with self.assertRaises(UserError):
            mine.write({'construction_task_baseline_id': saved['id']})
        mine.action_construction_propose_baseline(saved['id'], 'Terreno entregado tarde')
        change = self._change(site)
        self.assertEqual(self._data(site)['construction']['baseline']['change']['id'], change.id)
        with self.assertRaisesRegex(UserError, 'en curso'):
            mine.action_construction_propose_baseline(saved['id'], 'Otra vez')
        self._review(change, self.coordinator)
        self._review(change, self.manager, accept=False, comment='Falta el sustento')
        self.assertEqual((change.state, change.refuse_reason), ('refused', 'Falta el sustento'))
        self.assertEqual(site.construction_task_baseline_id, reference)
        activity = change.activity_ids.filtered(lambda a: a.user_id == self.resident)
        self.assertIn('Falta el sustento', activity.note)
        # Se puede volver a proponer y cancelar.
        mine.action_construction_propose_baseline(saved['id'], 'Con sustento')
        change = self._change(site)
        self.assertEqual(change.state, 'to_approve')
        action = change.with_user(self.resident).action_compare()
        self.assertEqual(action['context']['construction_baseline_id'], saved['id'])
        change.with_user(self.resident).action_cancel()
        self.assertEqual(change.state, 'cancel')

    def test_without_manager(self):
        site, tasks = self._taller()
        self._cell(tasks[20])
        saved = site.with_user(self.resident).action_construction_save_baseline('tasks', 'B')
        site.construction_operations_manager_id = False
        self.env.company.construction_default_operations_manager_id = False
        with self.assertRaisesRegex(UserError, 'Gerente de operaciones'):
            site.with_user(self.resident).action_construction_propose_baseline(saved['id'], 'x')

    def test_choice(self):
        """La elección es de cada usuario; el contexto manda sobre ella."""
        site, tasks = self._taller()
        reference = site.construction_task_baseline_id
        self._cell(tasks[20])
        saved = site.with_user(self.resident).action_construction_save_baseline('tasks', 'B')
        Project = self.env['project.project'].with_user(self.resident)
        key = '%s:tasks' % site.id
        Project.set_gantt_view('construction_schedule', {'baselines': {key: saved['id']}})
        self.assertEqual(self._data(site)['construction']['baseline']['deviation'], 0)
        self.assertEqual(self._data(site, user=self.coordinator)['construction']['baseline']['id'], reference.id)
        self.assertEqual(self._data(site, construction_baseline_id='reference')[
            'construction']['baseline']['deviation'], 2)
        Project.set_gantt_view('construction_schedule', {'baselines': {key: 0}})
        self.assertFalse(self._data(site)['construction']['baseline']['id'])
        self.assertNotIn('base_end', self._data(site)['tasks'][0])

    def test_other_gantt(self):
        """Criterio 11: el proyecto que no es obra sigue en días calendario."""
        project = self.env['project.project'].create({'name': 'ZZ-OFICINA'})
        task = self.env['project.task'].create({
            'name': 'Informe', 'project_id': project.id, 'date_deadline': '2026-07-24 22:00:00'})
        Data = self.env['al.gantt.data'].with_user(self.resident)
        saved = Data.create_baseline([project.id], 'Base')['baselines'][0]
        task.date_deadline = '2026-07-27 22:00:00'
        data = Data.get_data([project.id], {'baseline_id': saved['id']})
        self.assertEqual(data['tasks'][0]['baseline_variance_days'], 3.0)
        # En una obra, hábiles; y sin las líneas base de sus etapas.
        site, plan = build_carga(self.env, **self.people)
        plan._write_approved()
        self.assertFalse(Data.get_data([site.id], {})['baselines'])

    def test_hidden_tasks(self):
        """Punto 11: la automática guarda todas las filas; leer sigue permisos."""
        site, _tasks = self._taller()
        user = new_test_user(self.env, 'p23_sin_acceso', groups='al_project_gantt_base.group_gantt_user')
        site.privacy_visibility = 'followers'
        self.assertFalse(self._data(site, user=user)['baselines'])
        with self.assertRaises(AccessError):
            self.env['construction.baseline.stage.line'].with_user(user).search_read([], ['name'])

    def test_time(self):
        """600 tareas: la captura no se nota en la carga."""
        site = self.env['project.project'].create({
            'name': 'ZZ-GRANDE', 'is_construction_site': True, 'date_start': '2026-07-13', **self.people})
        self.env['project.task'].create([{
            'name': 'Tarea %s' % n, 'project_id': site.id, 'gantt_number': n,
            'date_deadline': '2026-07-24 22:00:00'} for n in range(1, 601)])
        self.env.flush_all()
        start = time.time()
        with self.assertQueryCount(__system__=80):
            saved = site._construction_capture_baseline('tasks', 'Grande')
            self.env.flush_all()
        self.assertEqual(saved.task_count, 600)
        self.assertLess(time.time() - start, 5)


@tagged('post_install', '-at_install')
class TestBaselineApprovals(BaselineCommon):
    """El mismo cambio con la aplicación Aprobaciones."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        if 'construction.approval.route' not in cls.env:
            cls.skipTest(cls, 'Sin el puente de Aprobaciones')
        cls.env['construction.approval.route'].search([]).active = False
        cls.env.company.construction_approval_engine = 'approvals'
        cls.env['construction.approval.route'].create([{
            'name': 'Tramo %s' % role, 'document_type': 'baseline_change', 'change_type': 'all',
            'basis': 'amount', 'threshold': 0.0, 'sequence': index * 10,
            'company_id': cls.env.company.id, 'approver_ids': [(0, 0, {'document_role': role})],
        } for index, role in enumerate(('coordinator', 'operations_manager'), start=1)])

    def _propose(self):
        site, tasks = self._taller()
        self._cell(tasks[20])
        mine = site.with_user(self.resident)
        saved = mine.action_construction_save_baseline('tasks', 'Nueva ZZ')
        mine.action_construction_propose_baseline(saved['id'], 'Terreno tarde')
        return site, self._change(site)

    def _approve(self, change, user):
        change.invalidate_recordset()
        change.with_user(user).action_construction_approve()
        self.env.flush_all()
        change.invalidate_recordset()

    def test_approve(self):
        site, change = self._propose()
        self.assertEqual((change.state, change.review_ids), ('to_approve', change.review_ids.browse()))
        self.assertIn('en espera', change.steps_html)
        self._approve(change, self.coordinator)
        self.assertEqual(change.state, 'to_approve')
        self.assertIn('visto bueno', change.steps_html)
        with self.assertRaises(UserError):
            change.construction_approval_id.with_user(self.other_manager).action_approve()
        self._approve(change, self.manager)
        self.assertEqual(change.state, 'approved')
        self.assertEqual(site.construction_task_baseline_id.name, 'Nueva ZZ')

    def test_refuse_and_cancel(self):
        site, change = self._propose()
        self._approve(change, self.coordinator)
        self.env['construction.approval.refuse.wizard'].with_user(self.manager).create({
            'approval_ids': [(6, 0, change.with_user(self.manager).construction_approval_id.ids)],
            'reason': 'Falta sustento'}).action_refuse()
        change.invalidate_recordset()
        self.assertEqual((change.state, change.refuse_reason), ('refused', 'Falta sustento'))
        self.assertIn('rechazado', change.steps_html)
        mine = site.with_user(self.resident)
        mine.action_construction_propose_baseline(change.baseline_to_id.id, 'Otra')
        again = self._change(site)
        again.with_user(self.resident).action_cancel()
        self.assertEqual(again.state, 'cancel')
        self.assertEqual(again.construction_approval_ids.request_status, 'cancel')
