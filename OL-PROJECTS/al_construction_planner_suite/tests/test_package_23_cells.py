# -*- coding: utf-8 -*-
"""Paquete 23 de CREVAL, CR-179: edición de días, fechas y predecesoras en la
grilla del Cronograma, con un planificador sin derechos de administrador."""
from datetime import date

from odoo.exceptions import AccessError
from odoo.tests import BaseCase, new_test_user, tagged

from odoo.addons.al_project_gantt_base.tools.pred_notation import (
    NotationError, parse_predecessors)

from .schedule_sites import build_carga
from .test_creval_package_20_chain import TestProjectScheduleChain
from .test_package_23_schedule import ScheduleSitesCommon


@tagged('post_install', '-at_install')
class TestNotation(BaseCase):

    def test_table(self):
        for text, expected in (
                ('8', [(8, 'FS', 0)]), ('20FC+12; 23CC', [(20, 'FS', 12), (23, 'SS', 0)]),
                ('12FS-3d', [(12, 'FS', -3)]), ('5cc,7ff+1 día', [(5, 'SS', 0), (7, 'FF', 1)]),
                ('9 CF - 2 días', [(9, 'SF', -2)]), ('4+3', [(4, 'FS', 3)]), ('4SF', [(4, 'SF', 0)]),
                (' ; ', []), ('', []), (None, [])):
            self.assertEqual(parse_predecessors(text), expected, text)
        for text in ('abc', '20XX', '20FC+', 'FC20', '20 21', '20FC12', '20FC+1.5'):
            with self.assertRaises(NotationError, msg=text):
                parse_predecessors(text)


@tagged('post_install', '-at_install')
class TestTaskCells(TestProjectScheduleChain):
    """ZZ-TALLER: las 98 tareas del paquete 20."""

    def _cell(self, number, field, value, chain=True, user=None, seen=None):
        return self.env['project.project'].with_user(user or self.resident).edit_gantt_cell(
            self.by_number[number].id, field, value, seen, chain)

    def _preds(self, number):
        return self.env['al.gantt.data'].with_user(self.resident)._cell_preds_text(
            self.by_number[number].with_user(self.resident))

    def _row(self, number, **options):
        return next(task for task in self._payload(**options)['tasks']
                    if task['id'] == self.by_number[number].id)

    TWENTY = ('Encadenar movió 20 tareas y 8 títulos. '
              'Fin programado: 14/08/2026 → 18/08/2026. '
              'Desvío contra la línea base: +2 días hábiles.')

    def test_days(self):
        """Criterio 1."""
        notes = len(self.site.message_ids)
        result = self._cell(20, 'days', '4')
        self.assertEqual(self._dates(20), [('20/07', '24/07')])
        self.assertEqual(result['chain']['text'], self.TWENTY)
        self.assertEqual(result['construction_term']['finish'], '18/08/2026')
        self.assertEqual(len(self.site.message_ids), notes + 1)

    def test_end(self):
        """Criterio 2."""
        result = self._cell(20, 'end', '2026-07-24')
        self.assertEqual(self._dates(20), [('20/07', '24/07')])
        self.assertEqual(self.by_number[20].gantt_work_days, 4)
        self.assertEqual(result['chain']['text'], self.TWENTY)

    def test_start(self):
        """Criterio 3."""
        before = self._all()
        result = self._cell(40, 'start', '2026-08-12')
        self.assertEqual(self._dates(40), [('12/08', '14/08')])
        moved = {number for number, values in self._all().items() if values != before[number]}
        self.assertEqual(moved, {40, 41, 42, 37})
        self.assertNotIn('Fin programado', result['chain']['text'])
        self.assertEqual(result['construction_term']['finish'], '14/08/2026')

    def test_predecessor_and_undo(self):
        """Criterios 4 y 5."""
        before = self._all()
        self.assertEqual(self._preds(24), '20FC+12')
        result = self._cell(24, 'preds', '20FC+14')
        self.assertEqual(self._dates(24, 98), [('17/08', '18/08'), ('18/08', '18/08')])
        self.assertEqual(self._preds(24), '20FC+14')
        self.assertEqual((result['chain']['tasks'], result['chain']['titles']), (1, 5))
        self.assertEqual(result['construction_term']['finish'], '18/08/2026')
        self.env['project.project'].with_user(self.resident).undo_gantt_changes(
            result['chain']['undo'])
        self.assertEqual(self._all(), before)
        self.assertEqual(self._preds(24), '20FC+12')
        self.assertIn(self.by_number[20], self.by_number[24].depend_on_ids)

    def test_errors_do_not_save(self):
        """Criterios 6 y 7, y los demás textos."""
        before = self._preds(20)
        for value, text in (
                ('24', 'Esta dependencia forma un círculo: 20 → 24 → 20.'),
                ('120FC', 'No existe la tarea N° 120 en este cronograma.'),
                ('20', 'Una tarea no puede depender de sí misma.'),
                ('19FC; 19CC', 'La tarea N° 19 está dos veces.'),
                ('19 y 18', 'No se entiende «19 y 18». Ejemplo: 20FC+12.')):
            self.assertEqual(self._cell(20, 'preds', value), {'error': text})
        self.assertEqual(self._preds(20), before)
        self.assertIn('número entero', self._cell(20, 'days', '-1')['error'])
        self.assertIn('anterior', self._cell(20, 'end', '2026-07-01')['error'])
        self.assertEqual(self._cell(20, 'start', '')['error'], 'Escriba una fecha.')

    def test_circle_through_title(self):
        """Una tarea no depende del título que la contiene."""
        error = self._cell(20, 'preds', str(self.by_number[20].parent_id.gantt_number))['error']
        self.assertIn('círculo', error)

    def test_english_notation(self):
        """Criterio 8."""
        self._cell(13, 'preds', '')
        self.assertEqual(self._preds(13), '')
        self.assertFalse(self.by_number[13].depend_on_ids)
        self._cell(13, 'preds', '12FS-3d')
        self.assertEqual(self._row(13)['preds'], '12FC-3')

    def test_day_off(self):
        """Criterio 9."""
        result = self._cell(27, 'start', '2026-07-23')
        self.assertEqual(self._dates(27)[0][0], '24/07')
        self.assertTrue(result['chain']['text'].startswith(
            'El 23/07/2026 no es laborable: pasó al 24/07/2026.'), result['chain']['text'])

    def test_without_chain(self):
        """Criterio 10."""
        self.assertFalse([task for task in self._payload()['tasks'] if task['required_start']])
        before = self._all()
        result = self._cell(24, 'preds', '20FC+14', chain=False)
        self.assertEqual(self._all(), before)
        self.assertIn('17/08/2026', result['chain']['text'])
        self.assertEqual(self._row(24)['required_start'], '2026-08-17')
        self.env['project.project'].with_user(self.resident).undo_gantt_changes(
            result['chain']['undo'])
        self.assertEqual(self._row(24)['required_start'], '')

    def test_milestone(self):
        """Un hito tiene una sola fecha."""
        self._cell(98, 'end', '2026-08-20')
        self.assertEqual(self._dates(98), [('20/08', '20/08')])
        self.assertEqual(self.by_number[98].gantt_work_days, 0)

    def test_locked_rows(self):
        """Punto 10 y criterio 12."""
        self.assertEqual(self._cell(4, 'days', '3')['error'],
                         'Las fechas de un título salen de sus tareas.')
        self.by_number[20].state = '1_done'
        self.assertIn('terminada', self._cell(20, 'days', '3')['error'])
        self.assertIn('terminada', self._row(20)['cell_lock'])
        self.assertEqual(self._row(21)['cell_lock'], '')
        reader = new_test_user(
            self.env, 'p23_consulta', name='Consulta (test)',
            groups='al_construction_planner.group_planner_plan_viewer')
        self.assertFalse(self.by_number[21].with_user(reader).has_access('write'))
        with self.assertRaises(AccessError):
            self._cell(21, 'days', '3', user=reader)

    def test_second_person(self):
        """Punto 12: nada se guarda si la tarea cambió."""
        row = self._row(20)
        seen = {key: row[key] for key in ('start', 'end', 'preds')}
        self._cell(20, 'days', '3', user=self.env.user)
        self.assertIn('conflict', self._cell(20, 'days', '5', seen=seen))
        self.assertEqual(self.by_number[20].gantt_work_days, 3)
        row = self._row(20)
        seen = {key: row[key] for key in ('start', 'end', 'preds')}
        self.assertTrue(self._cell(20, 'days', '5', seen=seen).get('ok'))


# Las pruebas del paquete 20 ya corren en su archivo.
for _name in dir(TestProjectScheduleChain):
    if _name.startswith('test_') and _name not in vars(TestTaskCells):
        setattr(TestTaskCells, _name, None)


@tagged('post_install', '-at_install')
class TestStageCells(ScheduleSitesCommon):
    """Criterio 11, en ZZ-CARGA (lunes a sábado)."""

    def test_stage_days(self):
        site, _plan = build_carga(self.env)
        stage = self.env['construction.space.stage'].with_user(self.resident).search([
            ('project_id', '=', site.id), ('stage', '=', 'assembly')])
        notes = len(site.message_ids)
        seen = {'start': '2026-12-17', 'end': '2026-12-21'}
        stage.action_gantt_edit_cell('days', '6', seen, True)
        self.assertEqual(stage.date_end, date(2026, 12, 23))
        self.assertEqual(len(site.message_ids), notes + 1)
        self.assertIn('conflict', stage.action_gantt_edit_cell('days', '2', seen, True))
        result = stage.action_gantt_edit_cell('start', '2026-12-25', None, True)
        self.assertIn('25/12/2026 no es laborable', result['notice'])
        self.assertEqual((stage.date_start, stage.date_end), (date(2026, 12, 26), date(2027, 1, 2)))
        self.assertTrue(result['lines'])
        self.assertIn('error', stage.action_gantt_edit_cell('days', '0', None, True))
        reader = new_test_user(
            self.env, 'p23_consulta', name='Consulta (test)',
            groups='al_construction_planner.group_planner_plan_viewer')
        with self.assertRaises(AccessError):
            stage.with_user(reader).action_gantt_edit_cell('days', '3', None, True)
