# -*- coding: utf-8 -*-
"""Paquete 23 de CREVAL, CR-181: aviso de desvío del fin programado, por cada
camino de cambio. Usuarios sin derechos de administrador."""
import time
from datetime import date
from unittest.mock import patch

from odoo.exceptions import ValidationError
from odoo.tests import Form, new_test_user, tagged

from odoo.addons.al_construction_planner.tests.project_file import taller_rows

from .schedule_sites import build_carga
from .test_package_23_baseline import BaselineCommon, TODAY
from .test_package_23_schedule import GROUP

DEVIATION = ' Desvío contra la línea base: +2 días hábiles.'


@tagged('post_install', '-at_install')
class TestDeviation(BaselineCommon):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        # El coordinador, con «Ve solo sus obras».
        cls.coordinator.group_ids = [(4, cls.env.ref(
            'al_construction_planner.group_planner_own_sites').id)]

    def _alerts(self, site, schedule='tasks', active=True):
        return self.env['mail.activity'].with_context(active_test=False).search([
            ('res_model', '=', 'project.project'), ('res_id', '=', site.id),
            ('construction_schedule', '=', schedule), ('active', '=', active)])

    def _lines(self, activity):
        return [line for _day, lines in activity.construction_deviation['days'] for line in lines]

    def _commit(self):
        """Lo que hace la transacción al terminar."""
        self.env.flush_all()
        self.env.cr.precommit.run()

    def _site(self):
        site, tasks = self._taller()
        self._commit()
        self.assertFalse(self._alerts(site))
        return site, tasks

    def _carga(self):
        site, plan = build_carga(self.env, **self.people)
        plan._write_approved()
        self._commit()
        return site, plan, self.env['construction.space.stage'].search(
            [('project_id', '=', site.id)], order='date_start')

    # ------------------------------------------------------------------
    def test_alert_and_undo(self):
        """Criterios 1 y 2."""
        site, tasks = self._site()
        mails = self.env['mail.mail'].search_count([])
        result = self._cell(tasks[20])
        self.assertEqual(
            result['chain']['text'], 'Encadenar movió 20 tareas y 8 títulos. Fin programado: '
            '14/08/2026 → 18/08/2026.' + DEVIATION + ' Se avisó al coordinador y al gerente.')
        alerts = self._alerts(site)
        self.assertEqual(alerts.user_id, self.coordinator | self.manager)
        self.assertEqual(len(alerts), 2)
        self.assertEqual(alerts[0].summary, 'Desvío del cronograma · %s' % site.display_name)
        note = alerts[0].note
        for text in ('14/08/2026 → <b>18/08/2026</b>', '«Carga del %s»: <b class="text-danger">+2 días hábiles</b>' % TODAY,
                     'Supera el plazo contractual en 2 días calendario.', 'Cambios del %s:' % TODAY,
                     'Tarea 20: fin 21/07/2026 → 24/07/2026, por Residente ZZ. Movió 20 tareas.',
                     'Abrir cronograma'):
            self.assertIn(text, note)
        # Quien lo recibe lo ve y lo abre comparando con la referencia.
        own = alerts.filtered(lambda a: a.user_id == self.coordinator).with_user(self.coordinator)
        self.assertIn('Tarea 20', own.note)
        action = self.env.ref(
            'al_construction_planner.action_open_site_schedule_tasks').with_user(
            self.coordinator).with_context(active_id=site.id).run()
        self.assertEqual((action['context']['construction_rows'],
                          action['context']['construction_baseline_id']), ('tasks', 'reference'))
        self.env['project.project'].with_user(self.resident).undo_gantt_changes(
            result['chain']['undo'])
        self.assertFalse(self._alerts(site))
        self.assertIn('El fin programado volvió a 14/08/2026.',
                      ' '.join(site.message_ids.mapped('body')))
        self._commit()
        self.assertEqual(self.env['mail.mail'].search_count([]), mails)

    def test_same_finish(self):
        """Criterio 3: la tarea se atrasa sin mover el fin programado."""
        site, tasks = self._site()
        result = self._cell(tasks[15], '4')
        self.assertNotIn('Desvío', result['chain']['text'])
        self.assertFalse(self._alerts(site))

    def test_two_changes(self):
        """Criterio 4; si ya la marcó como hecha, otra nueva."""
        site, tasks = self._site()
        self._cell(tasks[20])
        self._cell(tasks[20], '5')
        alerts = self._alerts(site)
        self.assertEqual(len(alerts), 2)
        for alert in alerts:
            self.assertEqual(len(self._lines(alert)), 2)
            self.assertEqual(alert.construction_deviation['from'], '2026-08-14')
            self.assertEqual(alert.note.count('Cambios del'), 1)
        alerts.filtered(lambda a: a.user_id == self.manager).with_user(self.manager).action_feedback()
        self._cell(tasks[20], '6')
        alerts = {alert.user_id: alert for alert in self._alerts(site)}
        self.assertEqual(len(self._lines(alerts[self.coordinator])), 3)
        self.assertEqual(len(self._lines(alerts[self.manager])), 1)

    def test_threshold_and_switch(self):
        """Criterio 5."""
        company = self.env.company
        company.construction_deviation_days = 3
        site, tasks = self._site()
        self.assertIn('+2 días hábiles.', self._cell(tasks[20])['chain']['text'])
        self.assertFalse(self._alerts(site))
        self._cell(tasks[20], '5')
        self.assertEqual(len(self._alerts(site)), 2)
        self._alerts(site).unlink()
        company.construction_deviation_alert = False
        self.assertNotIn('Desvío', self._cell(tasks[20], '6')['chain']['text'])
        self.assertFalse(self._alerts(site))
        with self.assertRaises(ValidationError):
            company.construction_deviation_days = 0

    def test_people(self):
        """Criterio 6 y punto 10: ni al autor, ni dos veces, ni a nadie de más."""
        site, tasks = self._site()
        project = self.env['project.project'].with_user(self.coordinator)
        text = project.edit_gantt_cell(tasks[20].id, 'days', '4', None, True)['chain']['text']
        self.assertTrue(text.endswith('Se avisó al gerente.'), text)
        self.assertEqual(self._alerts(site).user_id, self.manager)
        self._alerts(site).unlink()
        site.construction_operations_manager_id = False
        self._cell(tasks[20], '5')
        self.assertEqual(self._alerts(site).user_id, self.coordinator)
        self._alerts(site).unlink()
        self.manager.group_ids = [(4, self.env.ref(f'{GROUP}planner').id)]
        site.write({'user_id': self.manager.id, 'construction_operations_manager_id': self.manager.id})
        self._cell(tasks[20], '6')
        self.assertEqual(len(self._alerts(site)), 1)

    def test_mail(self):
        """Criterio 7: encendido, un correo por persona al día."""
        self.env.company.construction_deviation_mail = True
        site, tasks = self._site()
        Mail = self.env['mail.mail']
        before = Mail.search([])
        self._cell(tasks[20])
        self._cell(tasks[20], '5')
        self.env['mail.activity']._cron_construction_deviation_mail()
        mails = Mail.search([]) - before
        self.assertEqual(sorted(mails.mapped('email_to')), sorted(
            [self.coordinator.email_formatted, self.manager.email_formatted]))
        self.assertEqual(mails[0].body_html.count('Tarea 20: fin'), 2)
        self.env['mail.activity']._cron_construction_deviation_mail()
        self.assertEqual(Mail.search([]) - before, mails)

    def test_stages(self):
        """Criterio 8: la barra, la ficha, «Desplazar fechas» y un guardado
        cualquiera (así escribe la hoja)."""
        site, plan, stages = self._carga()
        last = stages[-1].with_user(self.resident)
        result = last.action_gantt_reschedule('2027-01-27', '2027-01-30')
        self.assertEqual(result['deviation'], 'Desvío contra la línea base: +5 días hábiles. '
                                              'Se avisó al coordinador y al gerente.')
        alert = self._alerts(site, 'stages')[0]
        self.assertEqual(self._lines(alert), [
            '%s: fin 25/01/2027 → 30/01/2027, por Residente ZZ.' % last.display_name])
        self.assertIn('action_open_site_schedule_stages', alert.note)
        last.action_gantt_reschedule('2027-01-21', '2027-01-25')
        self.assertFalse(self._alerts(site, 'stages'))
        # Ficha o hoja: se mide antes de confirmar, una vez.
        last.write({'date_end': date(2027, 1, 27)})
        last.write({'date_end': date(2027, 1, 28)})
        self.assertFalse(self._alerts(site, 'stages'))
        self._commit()
        alerts = self._alerts(site, 'stages')
        self.assertEqual(len(alerts), 2)
        self.assertEqual(self._lines(alerts[0]), [
            '%s: fin 25/01/2027 → 28/01/2027, por Residente ZZ.' % last.display_name])
        # «Desplazar fechas».
        wizard = self.env['construction.plan.reschedule.wizard'].with_user(self.resident).with_context(
            active_model='construction.resource.plan', active_id=plan.id, active_ids=plan.ids)
        form = Form(wizard)
        self._shift(form)
        form.save().action_apply()
        self._commit()
        self.assertEqual(len(self._lines(self._alerts(site, 'stages')[0])), 2)

    def _shift(self, form):
        form.mode = 'shift'
        form.days = 7

    def test_without_baseline(self):
        """Criterio 9."""
        self.env.company.construction_auto_baseline = False
        site, tasks = self._site()
        self.assertNotIn('Desvío', self._cell(tasks[20])['chain']['text'])
        self._commit()
        self.assertFalse(self._alerts(site))

    def test_two_sites(self):
        """Criterio 10."""
        first, tasks = self._site()
        second, others = self._site()
        second.construction_operations_manager_id = self.other_manager
        self._cell(tasks[20])
        self._cell(others[20])
        self.assertEqual(self._alerts(first).user_id, self.coordinator | self.manager)
        self.assertEqual(self._alerts(second).user_id, self.coordinator | self.other_manager)

    def test_second_load(self):
        """Otra carga de Project avisa una vez, y la nueva referencia lo cierra."""
        site, _tasks = self._site()
        rows = taller_rows()
        rows[-1].update(end=date(2026, 8, 18), start=date(2026, 8, 18), preds='')
        self._load(site, 'replace', rows)
        self._commit()
        alerts = self._alerts(site)
        self.assertEqual(len(alerts), 2)
        self.assertEqual(self._lines(alerts[0]), [
            'Cronograma de Project cargado de nuevo, por Residente ZZ.'])
        change = self._change(site)
        self._review(change, self.coordinator)
        self._review(change, self.manager)
        self.assertEqual(change.state, 'approved')
        self.assertFalse(self._alerts(site))
        self.assertIn('La línea base de referencia ahora es',
                      ' '.join(site.message_ids.mapped('body')))

    def test_error(self):
        """Punto 11: las fechas se guardan aunque falle el aviso."""
        site, tasks = self._site()
        with patch.object(type(self.env['project.project']), '_construction_deviation_notify',
                          side_effect=ValueError('sin actividad')), self.assertLogs(
                              'odoo.addons.al_construction_planner.models.construction_deviation',
                              'WARNING'):
            result = self._cell(tasks[20])
        self.assertTrue(result['ok'])
        self.assertEqual(tasks[20].gantt_work_days, 4)
        self.assertFalse(self._alerts(site))

    def test_long_chain(self):
        """Criterio 11: 600 tareas en cadena, un aviso por persona."""
        site = self.env['project.project'].create({
            'name': 'ZZ-GRANDE', 'is_construction_site': True, 'date_start': '2026-07-13', **self.people})
        calendar = site._construction_work_days()
        start_field, end_field = self.env['project.task']._gantt_date_fields()
        days = [calendar.add(date(2026, 7, 13), n // 5) for n in range(600)]
        tasks = self.env['project.task'].create([{
            'name': 'Tarea %s' % (n + 1), 'project_id': site.id, 'gantt_number': n + 1,
            start_field: calendar.to_datetime(day, False), end_field: calendar.to_datetime(day, True),
        } for n, day in enumerate(days)])
        site.allow_task_dependencies = True
        self.env['al.gantt.link'].create([{
            'predecessor_id': tasks[n].id, 'successor_id': tasks[n + 5].id, 'link_type': 'FS'}
            for n in range(595)])
        site._construction_capture_baseline('tasks', 'Inicial')
        self._commit()
        begin = time.time()
        self._cell(tasks[0], '3')
        self._commit()
        self.assertLess(time.time() - begin, 60)
        alerts = self._alerts(site)
        self.assertEqual(len(alerts), 2)
        self.assertEqual(len(self._lines(alerts[0])), 1)

    def test_settings(self):
        """Punto 1: valores al instalar."""
        fresh = self.env['res.company'].create({'name': 'Compañía nueva ZZ'})
        self.assertEqual(
            (fresh.construction_auto_baseline, fresh.construction_deviation_alert,
             fresh.construction_deviation_days, fresh.construction_deviation_mail),
            (True, True, 1, False))
