# -*- coding: utf-8 -*-
"""Paquete 1.36, M136-06: avance de instalación de una obra que opera con solo
su alcance: escritorio, portal, bandeja del residente, control semanal y enlace
al plan que se aprueba después. Usuarios sin administración; datos ficticios."""
from datetime import date

from odoo import Command
from odoo.exceptions import AccessError, UserError
from odoo.tests import Form, HttpCase, new_test_user, tagged

from .common import PHOTO, PHOTOS, FurniturePortalCommon

GRP = 'al_construction_planner.group_planner_'
PROGRESS = 'construction.task.progress'


class ScopeProgress(FurniturePortalCommon):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.company.construction_required_parts = 'scope'
        cls.site = cls.env['project.project'].create({
            'name': 'Obra solo alcance (p136f)', 'is_construction_site': True,
            'company_id': cls.company.id, 'construction_profile_id': cls.profile.id})
        Task = cls.env['project.task']

        def task(name, level, parent=None):
            return Task.create({'name': name, 'project_id': cls.site.id,
                                'construction_level': level, 'parent_id': parent and parent.id})
        cls.floor_1, cls.floor_2 = task('Piso 1', 'floor'), task('Piso 2', 'floor')
        cls.dpto_101 = task('Dpto 101', 'apartment', cls.floor_1)
        cls.dpto_201 = task('Dpto 201', 'apartment', cls.floor_2)
        cls.other_floor = task('Closet 1', 'space', cls.dpto_101)
        cls.bath_8, cls.bath_7, cls.closet, cls.kitchen = (
            task(name, 'space', cls.dpto_201) for name in ('BAÑO 08', 'BAÑO 07', 'CLOSET', 'COCINA'))
        cls.reporter = new_test_user(
            cls.env, 'p136f_supervisor', name='Supervisor de obra (p136f)',
            groups=f'{GRP}user,{GRP}progress,{GRP}feature_progress')
        cls.viewer = new_test_user(
            cls.env, 'p136f_consulta', name='Consulta (p136f)', groups=f'{GRP}plan_viewer')
        cls.head = new_test_user(
            cls.env, 'p136f_jefatura', name='Jefatura (p136f)',
            groups=f'{GRP}user,{GRP}feature_control')
        cls.resident_user = new_test_user(
            cls.env, 'p136f_residente', name='Residente (p136f)', groups='base.group_portal')
        cls.env['construction.portal.member'].create([
            {'project_id': cls.site.id, 'user_id': user.id, 'role': role} for user, role in (
                (cls.office_user, 'office'), (cls.resident_user, 'resident'))])
        cls.day = date(2026, 12, 30)

    def _wizard(self, tasks, pct=100, stage='installation', user=None, project=None):
        Wizard = self.env['construction.plan.progress.wizard'].with_user(user or self.reporter)
        form = Form(Wizard)
        form.project_id = project or self.site
        for task in tasks:
            form.task_ids.add(task)
        form.stage_id = self.env['construction.stage'].search([('code', '=', stage)])
        form.scope_pct = pct
        form.date = self.day
        form.attachment_ids.add(self.env['ir.attachment'].with_user(user or self.reporter).create(
            {'name': 'foto.png', 'datas': PHOTO}))
        return form

    def _register(self, tasks, **kwargs):
        action = self._wizard(tasks, **kwargs).save().action_register()
        return self.env[PROGRESS].search(action['domain'])

    def _done(self, task, stage='installation'):
        return self.env[PROGRESS]._construction_scope_done(task).get((task.id, stage))


@tagged('post_install', '-at_install')
class TestScopeProgress(ScopeProgress):

    def test_register_and_validate(self):
        """Criterios 1, 2 y 5."""
        form = self._wizard(self.bath_8 | self.bath_7)
        self.assertEqual((form.base, form.scope_count_text), ('scope', '2 ambientes'))
        self.assertIn(self.site, form.available_project_ids)
        self.assertFalse(form.plan_id)
        progresses = self.env[PROGRESS].search(form.save().action_register()['domain'])
        self.assertEqual(progresses.task_id, self.bath_8 | self.bath_7)
        for progress in progresses:
            self.assertEqual((progress.state, progress.base, progress.scope_pct, progress.stage),
                             ('draft', 'scope', 100, 'installation'))
            self.assertFalse(progress.activity_id or progress.plan_line_id or progress.partner_id)
            self.assertEqual(
                (progress.project_id, progress.company_id, progress.floor_task_id,
                 progress.apartment_task_id, progress.space_task_id),
                (self.site, self.company, self.floor_2, self.dpto_201, progress.task_id))
            self.assertEqual(len(progress.attachment_ids), 1)
            self.assertFalse(progress.possible_duplicate)
        with self.assertRaisesRegex(UserError, 'ya tienen registrado'):
            self._register(self.bath_8)
        with self.assertRaises(UserError):
            progresses.with_user(self.reporter).action_validate()
        progresses.with_user(self.validator).action_validate()
        self.assertEqual(set(progresses.mapped('state_shown')), {'to_value'})
        self.assertFalse(self.site.construction_plan_ids, 'no se crea ningún plan')
        if 'valuation_state' in progresses._fields:
            self.assertEqual(set(progresses.mapped('valuation_state')), {'to_value'})
            self.assertFalse(progresses.construction_purchase_line_id)
            wizard = self.env['construction.progress.valuation.wizard'].with_context(
                construction_progress_ids=progresses.ids).create({})
            self.assertFalse(wizard.line_ids, 'no entra a ninguna valorización')
            self.assertEqual(len(wizard.skip_ids), 2)

    def test_route_stays_after_a_warning(self):
        """Al volver a leer el asistente, los ambientes conservan piso y departamento."""
        wizard = self._wizard(self.bath_8).save()
        row = wizard.web_read({'task_ids': {'fields': {'display_name': {}}}})[0]['task_ids'][0]
        self.assertEqual(
            row['display_name'],
            self.bath_8.with_context(construction_short_route=True).display_name)
        self.assertNotEqual(row['display_name'], self.bath_8.display_name)

    def test_whole_department(self):
        progresses = self._register(self.dpto_201, pct=50, stage='finishing')
        self.assertEqual(len(progresses), 4)
        self.assertEqual(self._done(self.kitchen, 'finishing'), (0, 50))
        self.assertEqual(len(self._register(self.kitchen, pct=80, stage='finishing')), 1)
        with self.assertRaises(UserError):
            self._register(self.kitchen, pct=60, stage='finishing')
        for pct in (0, 120):
            with self.assertRaises(UserError):
                self._register(self.bath_8, pct=pct)

    def test_who_and_where(self):
        """Criterio 8 y la obra que sí necesita plan."""
        values = {'task_id': self.bath_8.id, 'stage': 'installation', 'scope_pct': 100,
                  'attachment_ids': [Command.create({'name': 'f.png', 'datas': PHOTO})]}
        with self.assertRaises(AccessError):
            self.env[PROGRESS].with_user(self.viewer).create(values)
        with self.assertRaises(UserError):
            self.env[PROGRESS].create(dict(values, stage='production'))
        with self.assertRaises(UserError):
            self.env[PROGRESS].create(dict(values, task_id=self.dpto_201.id))
        with self.assertRaises(UserError):
            self.env[PROGRESS].create(dict(values, task_id=self.kitchen_501.id))
        with self.assertRaises(UserError):
            self.env[PROGRESS].create(dict(
                values, scope_pct=0, qty=1, activity_id=self.act_install.id))
        self.company.construction_required_parts = 'scope,cost'
        self.site.invalidate_recordset()
        with self.assertRaisesRegex(UserError, 'no opera con solo su alcance'):
            self.env[PROGRESS].create(values)
        Wizard = self.env['construction.plan.progress.wizard'].with_user(self.reporter)
        self.assertNotIn(self.site, Form(Wizard).available_project_ids)

    def test_with_plan_as_before(self):
        """Criterio 7: contra la línea, con su actividad y sus unidades."""
        Wizard = self.env['construction.plan.progress.wizard'].with_user(self.reporter)
        form = Form(Wizard)
        form.project_id = self.project
        self.assertEqual((form.base, form.plan_id), ('plan', self.plan))
        form.activity_id = self.act_install
        self.assertTrue(len(form.line_ids))
        wizard = Wizard.create({'plan_id': self.plan.id, 'whole_project': True,
                                'activity_id': self.act_install.id})
        self.assertEqual(wizard.project_id, self.project)
        with self.assertRaisesRegex(UserError, 'foto'):
            wizard.action_register()

    def test_link_when_the_plan_is_approved(self):
        """Criterio 6: toma la línea, la actividad y la contrata; cada tramo
        suma lo suyo y el que no tiene línea queda pendiente."""
        half = self._register(self.bath_8, pct=40)
        full = self._register(self.bath_8, pct=100)
        lost = self._register(self.bath_7)
        (half | full | lost).with_user(self.validator).action_validate()
        plan = self.env['construction.resource.plan'].create({'project_id': self.site.id})
        extra = self.act_install.copy({'code': 'P136F-SIL', 'name': 'Silicona (p136f)'})
        lines = self.env['construction.resource.plan.line'].create([{
            'plan_id': plan.id, 'task_id': self.bath_8.id, 'resource_type': 'contract',
            'partner_id': self.contractor.id, 'product_uom_id': self.unit.id,
            'activity_id': activity.id, 'stage': 'installation', 'qty_planned': qty,
            'price_unit_planned': 10.0} for activity, qty in ((self.act_install, 5), (extra, 10))])
        plan.action_request_approval()
        self.assertEqual(plan.state, 'approved')
        self.assertEqual(lines.mapped('qty_executed'), [5, 10])
        self.assertEqual((half | full).plan_line_id, lines[0])
        self.assertEqual((half | full).mapped('qty'), [2, 3])
        for progress in half | full:
            self.assertEqual((progress.activity_id, progress.partner_id, progress.state),
                             (self.act_install, self.contractor, 'validated'))
            self.assertEqual(progress.amount, progress.qty * 10)
            self.assertEqual(progress.state_shown, 'validated')
        self.assertFalse(lost.plan_line_id)
        view = self.env[PROGRESS].get_view(
            self.env.ref('al_construction_planner.construction_task_progress_view_search').id,
            'search')['arch']
        self.assertIn('without_line', view)
        self.assertEqual(self.env[PROGRESS].search([
            ('base', '=', 'scope'), ('plan_line_id', '=', False), ('state', '!=', 'rejected'),
            ('project_id.construction_plan_ids.state', 'in', ('approved', 'in_progress'))]), lost)
        with self.assertRaises(UserError):
            self.env[PROGRESS].create({
                'task_id': self.closet.id, 'stage': 'installation', 'scope_pct': 100,
                'attachment_ids': [Command.create({'name': 'f.png', 'datas': PHOTO})]})

    def test_portal_and_resident(self):
        """Criterio 3: los ambientes del alcance por sub etapa; el residente
        valida en su bandeja, también a la baja."""
        service = self._service(self.office_user)
        data = service.sync(self.site.id)['furniture']
        self.assertTrue(data['scope'])
        self.assertEqual({s['name'] for s in data['apartments'][self.dpto_201.id]['spaces']},
                         {'BAÑO 08', 'BAÑO 07', 'CLOSET', 'COCINA'})
        values = {'uuid': 'p136f-1', 'project_id': self.site.id, 'date': self._today(),
                  'photos': PHOTOS, 'note': 'Terminado', 'cells': [
                      {'space_id': self.bath_8.id, 'stage': 'installation', 'pct': 100},
                      {'space_id': self.kitchen.id, 'stage': 'installation', 'pct': 50}]}
        result = service.stage_progress(values)
        self.assertEqual(result['count'], 2)
        self.assertTrue(service.stage_progress(values)['duplicate'])
        spaces = {s['id']: s for s in service.sync(
            self.site.id)['furniture']['apartments'][self.dpto_201.id]['spaces']}
        self.assertEqual(spaces[self.kitchen.id]['progress'], {'installation': [0.0, 50.0]})
        with self.assertRaises(UserError):
            service.stage_progress(dict(values, uuid='p136f-2'))
        with self.assertRaises(AccessError):
            service.stage_progress(dict(values, uuid='p136f-3', cells=[
                {'space_id': self.kitchen_501.id, 'stage': 'installation', 'pct': 100}]))
        resident = self._service(self.resident_user)
        rows = {r['task_name']: r for r in resident._resident_progress_rows(self.site)}
        row = rows['BAÑO 08']
        self.assertEqual((row['qty'], row['uom'], row['planned']), (100, '%', 100))
        self.assertIn('nstalación', row['role_label'])
        self.assertNotIn('over', [w['code'] for w in row['warnings']])
        resident.resident_progress({
            'uuid': 'p136f-v1', 'project_id': self.site.id, 'action': 'validate',
            'items': [{'id': row['id'], 'seen_qty': 100}]})
        self.assertEqual(self._done(self.bath_8), (100, 100))
        correct = self.env['construction.portal.reason'].search(
            [('kind', '=', 'progress_correct')], limit=1)
        resident.resident_progress({
            'uuid': 'p136f-v2', 'project_id': self.site.id, 'action': 'validate', 'qty': 30,
            'reason_id': correct.id, 'items': [{'id': rows['COCINA']['id'], 'seen_qty': 50}]})
        self.assertEqual(self._done(self.kitchen), (30, 30))
        self.assertFalse(service.sync(self.project.id)['furniture']['scope'], 'con plan, como hoy')

    def test_weekly_board(self):
        """Criterio 4: por la semana de la fecha de ejecución."""
        if 'construction.installation.board' not in self.env:
            self.skipTest('sin asistencia')
        self._register(self.bath_8 | self.bath_7)
        self._register(self.kitchen, pct=50)
        data = self.env['construction.installation.board'].with_user(self.head).get_data(
            self.site.id)
        self.assertTrue(data['by_progress'])
        self.assertEqual(data['weeks'], [{'number': 1, 'monday': '28/12'}])
        rows = [(r['floor'], r['counts'], r['done'], r['total']) for r in data['rows']]
        self.assertEqual(rows, [('Piso 2', [2], 2, 4), ('Piso 1', [0], 0, 1)])


@tagged('post_install', '-at_install')
class TestScopeScreens(HttpCase, ScopeProgress):
    """«Registrar avance» y el portal, clic a clic."""
    browser_size = '1280x720'

    def test_tour_register(self):
        self.reporter.password = 'p136f_supervisor'
        self.start_tour('/odoo/action-al_construction_planner.action_plan_progress_wizard',
                        'package136_scope_progress', login='p136f_supervisor')
        self.assertEqual(self._done(self.bath_8), (0, 100))


for _name in dir(FurniturePortalCommon):
    if _name.startswith('test_') and callable(getattr(FurniturePortalCommon, _name)):
        setattr(ScopeProgress, _name, None)
