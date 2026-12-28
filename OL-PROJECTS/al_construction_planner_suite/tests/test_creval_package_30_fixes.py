# -*- coding: utf-8 -*-
"""Paquete 30 de CREVAL, correcciones del 28/12/2026: una prueba por corrección.
Las de la hoja (2, 3 y 9) están además en ``al_construction_planner_spreadsheet``."""
import importlib.util
from datetime import date
from pathlib import Path

from odoo.exceptions import AccessError, UserError
from odoo.tests import HttpCase, new_test_user, tagged

from odoo.addons import al_construction_planner as planner
from odoo.addons.al_construction_planner.models.construction_schedule_xml import with_unit

from .test_creval_package_30_homologation import TestCrevalPackage30Homologation
from .test_creval_package_30_load import LoadCase


@tagged('post_install', '-at_install')
class TestCrevalPackage30Fixes(LoadCase):

    # ------------------------------------------------------------------
    # 1. La unidad no se repite
    # ------------------------------------------------------------------
    def _catalog_partida(self, name, uom, base=None):
        return self.env['construction.partida'].create({
            'name': name, 'uom_id': uom.id, 'company_id': self.company.id,
            'specialty_account_id': self.specialty.id, 'base_id': base.id if base else False})

    def _choose(self, partida, text, code=True):
        """Lo que dice la carga de un archivo que eligió ``partida`` como ``text``."""
        data = {'rows': [{'partida': {
            'text': text, 'guid': partida._construction_project_guid() if code else '',
            'code': partida.code if code else ''}}]}
        notes = self.env['construction.schedule.file']._resolve_partidas(data, self.company)
        return data['rows'][0].get('partida_id'), notes

    def test_c1_unit_once(self):
        und, m2, whole = self.env['uom.uom'].create([
            {'name': name, 'relative_factor': 1.0} for name in ('und ZZ', 'm² ZZ', 'glb ZZ')])
        base = self._catalog_partida('Concreto ZZ (poyos y dados)', und)
        variant = self._catalog_partida('Concreto ZZ (poyos y dados) (m² ZZ)', m2, base)
        counted = self._catalog_partida('Mantenimiento ZZ (und ZZ)', und, base)
        single = self._catalog_partida('Limpieza ZZ', whole)
        partidas = base | variant | counted | single
        labels = partidas._construction_project_labels()
        self.assertEqual([labels[partida.id] for partida in partidas], [
            'Concreto ZZ (poyos y dados) (und ZZ)', 'Concreto ZZ (poyos y dados) (m² ZZ)',
            'Mantenimiento ZZ (und ZZ)', 'Limpieza ZZ (glb ZZ)'])
        for partida in partidas:
            self.assertEqual(self._choose(partida, labels[partida.id]), (partida.id, []))
            # Los archivos de antes repetían la unidad, con o sin clave.
            old = with_unit(partida.name, partida.uom_id)
            self.assertEqual(self._choose(partida, old), (partida.id, []))
            self.assertEqual(self._choose(partida, old, code=False), (partida.id, []))
        # La unidad escrita de otra forma no es un cambio de nombre.
        self.assertEqual(self._choose(single, 'Limpieza ZZ (global)'), (single.id, []))
        # Una renombrada sí se dice, y solo ella: también si el nombre se acorta.
        old = labels[single.id]
        single.name = 'Limpieza final ZZ'
        self.assertIn('ahora es «Limpieza final ZZ', self._choose(single, old)[1][0])
        self.assertEqual(self._choose(variant, labels[variant.id])[1], [])
        single.name = 'Limpieza'
        self.assertIn('ahora es', self._choose(single, old)[1][0])
        base.name = 'Concreto ZZ'
        self.assertTrue(self._choose(variant, 'Concreto ZZ (m² ZZ) (m² ZZ)')[1])

    # ------------------------------------------------------------------
    # 4. Carga semanal
    # ------------------------------------------------------------------
    def _contract_line(self, plan, task, amount, stage=None):
        return self.env['construction.resource.plan.line'].create({
            'plan_id': plan.id, 'task_id': task.id, 'resource_type': 'contract',
            'activity_id': self.activity.id, 'product_uom_id': self.activity.uom_id.id,
            'partner_id': self.vendor.id, 'qty_planned': 1,
            'price_unit_planned': amount, 'stage': (stage or self.works).code})

    def test_c4_weekly_load(self):
        wall = self._partida(self.taller, 'Tabique de drywall')
        plan = self.env['construction.resource.plan'].create({'project_id': self.taller.id})
        self._contract_line(plan, wall, 400)
        boss = new_test_user(
            self.env, 'c4_boss', name='Ve montos (test)', groups='project.group_project_user,'
            + ','.join('al_construction_planner.' + group for group in (
                'group_planner_plan_planner', 'group_planner_amounts')))
        self.env.flush_all()
        self.assertFalse(self.env['construction.space.stage'].search(
            [('project_id', '=', self.taller.id)]))
        # Del 22/07 al 27/07, sin el feriado del 23: cuentan los días de la obra.
        self.assertEqual(self._days(wall), (date(2026, 7, 22), date(2026, 7, 27)))

        def weeks(load):
            return {week: value for week, value in zip(load['weeks'], load['totals']) if value}

        def expected(days, share):
            result = {}
            for day in days:
                week = str(self.taller._construction_period(date(2026, 7, day))[0])
                result[week] = result.get(week, 0) + share
            return result

        def working(first, last):
            calendar = self.taller._construction_work_days()
            return [day for day in range(first, last + 1)
                    if calendar.is_work_day(date(2026, 7, day))]

        def assert_weeks(load, days, amount):
            self.assertAlmostEqual(load['total'], amount, 2)
            found, wanted = weeks(load), expected(days, amount / len(days))
            self.assertEqual(set(found), set(wanted))
            for week, value in wanted.items():
                self.assertAlmostEqual(found[week], value, 1)
        load = plan.with_user(boss).get_schedule_load()
        assert_weeks(load, working(22, 27), 400)
        [row] = load['rows']
        self.assertEqual((row['label'], row['stage']), (self.vendor.display_name, self.works.code))
        # Al mover una actividad, el panel cambia con ella.
        last = max(wall.child_ids, key=lambda task: self._days(task)[1])
        self._move(last, end=date(2026, 7, 31), chain=False)
        assert_weeks(plan.with_user(boss).get_schedule_load(), working(22, 31), 400)
        # La línea de una subpartida usa las fechas de la subpartida.
        level = self.levels.line_ids.sorted('sequence')[-1]
        names = wall._gantt_date_fields()
        company = self.taller.company_id
        zone = self.env['project.task'].create({
            'name': 'Zona A', 'project_id': self.taller.id, 'parent_id': wall.id,
            'construction_item': '02.03.01.01', 'construction_level_line_id': level.id,
            names[0]: company._construction_site_datetime(date(2026, 7, 22)),
            names[1]: company._construction_site_datetime(date(2026, 7, 22), end=True)})
        plan.line_ids.unlink()
        self._contract_line(plan, zone, 50)
        load = plan.with_user(boss).get_schedule_load()
        self.assertEqual(weeks(load), expected((22,), 50))
        # Sin contratas ni personal propio, el panel queda vacío.
        plan.line_ids.unlink()
        self.assertFalse(plan.with_user(boss).get_schedule_load()['rows'])
        with self.assertRaises(AccessError):
            plan.with_user(self.planner).get_schedule_load()

    # ------------------------------------------------------------------
    # 5 y 6. La versión del plan y las filas que entran
    # ------------------------------------------------------------------
    def test_c5_changes_on_top(self):
        line = self._approved_plan()
        wall, calendar = line.task_id, self.taller._construction_work_days()
        self._contract(line)
        rows = wall.child_ids.sorted(lambda row: self._days(row))
        file, free = self._file(), self._row(self.taller, 98)
        # La orden fija el inicio de la partida: de su primera fila cambia el fin.
        start, end = self._days(rows[0])
        file.dates(file.by_task(rows[0]), start, calendar.add(end, 1))
        last = self._days(free)
        file.dates(file.by_task(free), last[0], calendar.add(last[1], 1))
        load, payload = self._load(file)
        version = self.env['construction.resource.plan'].browse(
            load.apply_load(payload['stamp'])['plan_id'])
        self.assertEqual((version.state, load.state), ('draft', 'pending'))
        self.assertIn('Cargado desde Project, taller_Planificado.xml',
                      version.construction_project_origin)
        view = version.with_user(self.planner).get_view(
            self.env.ref('al_construction_planner.construction_resource_plan_view_form').id, 'form')
        arch = view['arch']
        places = [at for at in range(len(arch)) if arch.startswith('"construction_project_changes"', at)]
        self.assertEqual(len(places), 2)
        self.assertLess(arch.index('oe_title'), places[0])
        self.assertLess(places[0], arch.index('name="project_id"'))
        self.assertGreater(places[1], arch.index('name="version" ') if 'name="version" ' in arch
                           else arch.index('<notebook'))
        changes = version.with_user(self.head).construction_project_changes
        self.assertIn('El cronograma cambia al aprobar esta versión', changes)
        text = '%s %s' % (wall.construction_item, rows[0].name)
        self.assertIn('%s: %s' % (text, load._span({'start': str(start), 'end': str(end)})), changes)
        self.assertIn(' → ', changes)
        # Un plan sin carga se ve igual.
        self.assertFalse(line.plan_id.construction_project_changes)
        self.assertFalse(line.plan_id.construction_project_origin)
        self._approve(version)
        version.invalidate_recordset()
        self.assertIn(text, version.construction_project_changes)

    def test_c5_more_than_four(self):
        comparison_rows = list(range(6))
        load = self.Load.new({'project_id': self.taller.id})

        class Fake:
            finish, reasons, asked = (False, False), {}, []
            created = removed = kept = lambda self: []

            def written(self):
                return [{'name': str(row)} for row in comparison_rows]
        self.patch(type(load), '_written_line', lambda self, comparison, row: row['name'])
        [row] = [row for row in load._summary(Fake())['rows'] if row.get('lines')]
        self.assertEqual((row['count'], row['lines']), (6, ['0', '1', '2', '3', 'y 2 más']))

    def test_c6_units(self):
        """Una partida fuera de la venta y una subpartida entran con su unidad; las
        que entraron antes la reciben al actualizar."""
        uom = self.env['uom.uom'].create({'name': 'm² C6', 'relative_factor': 1.0})
        self.env.ref('base.group_user').implied_ids += self.env.ref(
            'al_construction_planner.group_planner_feature_partida_catalog')
        outside = self._catalog_partida('Letrero C6', uom)
        sold = self._row(self.taller, 34)[0].parent_id
        sold.construction_uom_id = uom
        file = self._file()
        title = file.by_task(sold.parent_id)
        labels = outside._construction_project_labels()
        node = file.add(title, 'Letrero C6', date(2026, 8, 11), date(2026, 8, 12))
        file.field(node, 'Partida del catálogo', labels[outside.id])
        file.add(file.by_task(sold), 'Zona C6', *self._days(sold), qty=6)
        load, payload = self._load(file)
        load.apply_load(payload['stamp'])
        found = self._find('C6').filtered(lambda task: task.construction_item)
        self.assertEqual(len(found), 2)
        self.assertEqual([(task.name, task.construction_uom_id) for task in found if
                          task.construction_uom_id != uom], [])
        # El andamio sin metrado sigue diciendo que le falta.
        self.assertFalse(found.filtered('construction_partida_id').construction_qty)
        path = Path(planner.__file__).parent / 'migrations/20261228.13/post-migrate.py'
        spec = importlib.util.spec_from_file_location('c6_migration', path)
        migration = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(migration)
        written = self._find('Letrero C6')
        (found - written).construction_uom_id = False
        written.construction_uom_id = False
        self.env.flush_all()
        migration.migrate(self.env.cr, '20261228.12')
        self.env.invalidate_all()
        self.assertEqual([task.construction_uom_id for task in found], [uom, uom])

    # ------------------------------------------------------------------
    # 7. «Se usa en»
    # ------------------------------------------------------------------
    def test_c7_usage(self):
        partida = self._catalog_partida('Tabique C7', self.board.uom_id)
        task = self._partida(self.taller, 'Tabique de drywall')
        task.construction_partida_id = partida
        self.patch(type(task), '_construction_catalog_section',
                   lambda self: 'Arquitectura & <acabados>')
        self.assertEqual(
            str(partida.usage_html),
            '<ul class="mb-0"><li>Arquitectura &amp; &lt;acabados&gt; · 1 obra</li></ul>')

    # ------------------------------------------------------------------
    # 8. La descarga
    # ------------------------------------------------------------------
    def test_c8_download(self):
        for vals in ({'use': 'plan'}, {'use': 'client'}, {'use': 'client', 'file_format': 'xlsx'}):
            wizard = self._wizard(**vals)
            action = wizard.action_download()
            self.assertEqual(action['tag'], 'al_gantt_project_download')
            attachment = self.env['ir.attachment'].search([
                ('res_model', '=', wizard._name), ('res_id', '=', wizard.id)])
            self.assertEqual(action['params'], {
                'url': '/web/content/%s?download=true' % attachment.id, 'name': attachment.name})
        plain = self.env['project.project'].create({'name': 'No es obra (test)'})
        self.env['project.task'].create({
            'name': 'Tarea', 'project_id': plain.id, 'planned_date_begin': '2026-07-20 13:00:00',
            'date_deadline': '2026-07-21 22:00:00'})
        self.assertEqual(self._wizard(plain).action_download()['tag'], 'al_gantt_project_download')


@tagged('post_install', '-at_install')
class TestCrevalPackage30FixesPartida(TestCrevalPackage30Homologation):
    """2. Sin sub-especialidad no se aprueba, en ningún tramo."""

    test_cr226_two_steps = test_cr226_merge = test_cr226_refuse_and_correct = None
    test_cr226_unit_changed = test_cr226_by_chief = test_cr226_one_step = None
    test_cr226_approval_off = test_cr226_no_steps = None

    def _refused(self, call):
        with self.assertRaisesRegex(UserError, 'Elija la sub-especialidad de «.*» antes de aprobarla'):
            call()

    def test_c2_first_step(self):
        _wizard, partida = self._propose()
        group = partida.group_id
        self.assertTrue(group)
        partida.sudo().group_id = False
        seen = partida.with_user(self.chief)
        request = partida.construction_approval_id.with_user(self.chief)
        self._refused(seen.action_approve)
        self._refused(request.action_approve)
        self._refused(request.action_construction_bulk_approve)
        self.assertEqual(self._todo(partida), self.chief)
        # Se completa con «Corregir datos» y sigue.
        self.assertTrue(seen.can_correct)
        wizard = self.env['construction.partida.correct.wizard'].with_user(self.chief).create({
            'partida_id': partida.id, 'name': partida.name, 'uom_id': partida.uom_id.id,
            'specialty_account_id': partida.specialty_account_id.id, 'group_id': group.id})
        wizard.action_save()
        request.action_construction_bulk_approve()
        # Segundo tramo: tampoco, aunque el primero ya la aprobó.
        partida.sudo().group_id = False
        last = partida.construction_approval_id.with_user(self.manager)
        self._refused(last.action_approve)
        self.assertTrue(partida.with_user(self.manager).can_correct)
        partida.with_user(self.manager)._construction_correct({'group_id': group.id})
        last.action_approve()
        self.assertEqual(partida.state, 'approved')

    def test_c2_complete_from_the_sheet(self):
        """Quien presupuesta completa el dato vacío y no cambia uno existente."""
        group = self.env['construction.partida.group'].create({
            'name': 'Obras menores (test)', 'specialty_account_id': self.arq.id})
        other = group.copy({'name': 'Otra (test)'})
        partida = self.similar.with_user(self.estimator)
        self.assertFalse(partida.group_id)
        with self.assertRaises(AccessError):
            partida.write({'group_id': group.id})
        self.assertTrue(partida._construction_complete_group(group, 'la cotización S00001'))
        self.assertEqual(partida.group_id, group)
        self.assertFalse(partida._construction_complete_group(other, 'la cotización S00001'))
        self.assertEqual(partida.group_id, group)
        message = self.similar.message_ids.filtered(lambda m: 'S00001' in (m.body or ''))
        self.assertEqual(message.author_id, self.estimator.partner_id)


@tagged('post_install', '-at_install')
class TestCrevalPackage30FixesScreen(HttpCase):

    def test_c8_screen(self):
        """La descarga cierra la ventana y avisa; si falla, la deja abierta."""
        self.browser_js(
            '/web/tests?headless&loglevel=2&preset=desktop&timeout=15000'
            '&filter=@al_construction_planner/schedule/project_download', '', '',
            login='admin', timeout=180, success_signal='[HOOT] Test suite succeeded')
