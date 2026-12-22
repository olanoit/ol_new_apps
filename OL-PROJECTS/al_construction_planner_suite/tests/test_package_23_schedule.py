# -*- coding: utf-8 -*-
"""Paquete 23 de CREVAL, CR-178: espacio y herramientas del Cronograma, en el
servidor. La pantalla se prueba en ``al_construction_planner/static/tests/schedule``."""
from freezegun import freeze_time

from odoo.exceptions import AccessError
from odoo.tests import TransactionCase, new_test_user, tagged

from .schedule_sites import build_carga, build_taller, forget_holidays, prepare_calendar

GROUP = 'al_construction_planner.group_planner_'


class ScheduleSitesCommon(TransactionCase):
    """Residente sin derechos de administrador."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        prepare_calendar(cls.env)
        cls.coordinator = new_test_user(
            cls.env, 'p23_coordinador', name='Coordinador ZZ',
            groups=f'{GROUP}planner,{GROUP}amounts')
        cls.resident = new_test_user(
            cls.env, 'p23_residente', name='Residente ZZ',
            groups=f'{GROUP}plan_planner,{GROUP}planner,{GROUP}amounts')
        cls.no_amounts = new_test_user(
            cls.env, 'p23_sin_montos', name='Residente sin montos ZZ', groups=f'{GROUP}plan_planner')


@tagged('post_install', '-at_install')
class TestScheduleLoad23(ScheduleSitesCommon):

    def _load(self, plan, day):
        with freeze_time('%s 15:00:00' % day):
            forget_holidays(self.env)
            return plan.with_user(self.resident).get_schedule_load()

    def test_first_day(self):
        """Criterio 5."""
        _site, plan = build_carga(self.env)
        load = self._load(plan, '2026-12-14')
        self.assertEqual((load['weeks'][0], load['week_ends'][0]), ('2026-12-14', '2026-12-20'))
        self.assertEqual(load['week_numbers'], [1, 2, 3, 4, 5, 6, 7])
        self.assertEqual(load['totals'], [5850, 1950, 0, 0, 0, 4794, 1598])
        self.assertEqual((load['total'], load['plan_to_date'], load['pct']), (14192, 0, False))
        self.assertEqual(load['current_week'], 0)

    def test_plan_to_today(self):
        """Criterio 6: los días hábiles hasta hoy, no toda la semana."""
        _site, plan = build_carga(self.env)
        load = self._load(plan, '2026-12-18')
        self.assertEqual((load['plan_to_date'], load['plan_this_week']), (3900, 3900))
        self.assertEqual(load['pct'], 0)
        self.assertEqual(load['diff'][0], -3900)
        # Cada fila y cada etapa suman lo mismo que el total.
        self.assertEqual(sum(row['plan_to_date'] for row in load['rows']), 3900)
        self.assertEqual(sum(group['plan_to_date'] for group in load['groups']), 3900)
        # Domingo: nada nuevo; después del último día, todo el plan.
        self.assertEqual(self._load(plan, '2026-12-20')['plan_to_date'], 5850)
        self.assertEqual(self._load(plan, '2027-02-01')['plan_to_date'], 14192)

    def test_holiday(self):
        """El feriado no suma ni reparte."""
        site, plan = build_carga(self.env)
        stage = self.env['construction.space.stage'].search(
            [('project_id', '=', site.id), ('stage', '=', 'assembly')])
        # 23, 24, 26 y 28 de diciembre: el 25 es feriado.
        stage.with_context(construction_stage_no_chain=True).write(
            {'date_start': '2026-12-23', 'date_end': '2026-12-28'})
        self.assertEqual(self._load(plan, '2026-12-24')['plan_to_date'], 3900)
        self.assertEqual(self._load(plan, '2026-12-25')['plan_to_date'], 3900)
        self.assertEqual(self._load(plan, '2026-12-26')['plan_to_date'], 5850)

    def test_week_from_thursday(self):
        """Criterio 7: la semana de jueves a miércoles."""
        site, plan = build_carga(self.env, week_start='3')
        load = self._load(plan, '2026-12-18')
        self.assertEqual((load['weeks'][0], load['week_ends'][0]), ('2026-12-17', '2026-12-23'))
        self.assertEqual((load['week_numbers'][0], load['totals'][0]), (1, 7800))
        self.assertEqual(load['plan_to_date'], 3900)
        data = self.env['al.gantt.data'].with_user(self.resident).get_data(
            [site.id], {'construction_schedule': True, 'construction_plan_id': plan.id,
                        'construction_rows': 'stages'})
        self.assertEqual(data['construction']['weeks']['first'], '2026-12-17')
        self.assertEqual({row['stage']: row['days'] for row in data['construction_stages']},
                         {'assembly': 4, 'installation': 4})

    def test_tasks_week_one(self):
        """En «Tareas», Sem 1 es la semana del inicio del cronograma."""
        site = build_taller(self.env, self.resident, construction_week_start_day='0')
        data = self.env['al.gantt.data'].with_user(self.resident).get_data(
            [site.id], {'construction_schedule': True, 'construction_rows': 'tasks'})
        self.assertEqual(data['construction']['weeks']['first'], '2026-07-13')

    def test_without_amounts(self):
        """Criterio 9, en el servidor."""
        _site, plan = build_carga(self.env)
        with self.assertRaises(AccessError):
            plan.with_user(self.no_amounts).get_schedule_load()

    def test_view_is_remembered(self):
        """Criterio 8: cada usuario, sus columnas; sin permisos de más."""
        Project = self.env['project.project'].with_user(self.no_amounts)
        self.assertEqual(Project.get_gantt_view('construction_schedule'), {})
        Project.set_gantt_view('construction_schedule', {'columns': {'stages': {'current': True}}})
        Project.set_gantt_view('construction_schedule', {'load': True})
        self.assertEqual(Project.get_gantt_view('construction_schedule'),
                         {'columns': {'stages': {'current': True}}, 'load': True})
        self.assertEqual(
            Project.with_user(self.resident).get_gantt_view('construction_schedule'), {})
        Project.set_gantt_view('construction_schedule', None)
        self.assertEqual(Project.get_gantt_view('construction_schedule'), {})

    def test_picker_lists_sites_without_plan(self):
        """La obra sin plan con cronograma de Project se elige en el selector."""
        taller = build_taller(self.env, self.resident, user_id=self.coordinator.id)
        _carga, plan = build_carga(self.env)
        empty = self.env['project.project'].create({
            'name': 'ZZ-VACÍA', 'is_construction_site': True})
        Plan = self.env['construction.resource.plan']

        def options(user, plan_id=False):
            result = Plan.with_user(user).get_schedule_plans(plan_id)
            return result, {
                option['project_id'][0]: option
                for group in result['groups'] for option in group['plans']}

        result, sites = options(self.resident, plan.id)
        self.assertEqual(result['plan_id'], plan.id)
        self.assertEqual(sites[taller.id], {
            'id': False, 'project_id': [taller.id, 'ZZ-TALLER'], 'state': False,
            'display_name': 'Sin plan de recursos', 'label': 'Sin plan de recursos',
            'title': 'ZZ-TALLER · Sin plan de recursos'})
        self.assertNotIn(empty.id, sites, 'Sin plan ni cronograma no hay qué ver.')
        self.assertEqual(sites[plan.project_id.id]['id'], plan.id)
        # Con un plan, la obra sale por su plan.
        own = Plan.create({'project_id': taller.id})
        self.assertEqual(options(self.resident)[1][taller.id]['id'], own.id)
        own.unlink()
        # «Ve solo sus obras»: el coordinador de la obra, sí; otro, no.
        restricted = [(4, self.env.ref(f'{GROUP}own_sites').id)]
        (self.coordinator | self.no_amounts).group_ids = restricted
        self.assertIn(taller.id, options(self.coordinator)[1])
        self.assertNotIn(taller.id, options(self.no_amounts)[1])
