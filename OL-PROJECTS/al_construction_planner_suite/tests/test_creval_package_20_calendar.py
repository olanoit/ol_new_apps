# -*- coding: utf-8 -*-
"""Paquete 20 de CREVAL, CR-162: calendario y plazo contractual de la obra."""
from datetime import date

from odoo import Command
from odoo.exceptions import AccessError, ValidationError
from odoo.tests import new_test_user, tagged

from .common import PlannerCommon

HOLIDAYS = (date(2026, 7, 23), date(2026, 7, 28), date(2026, 7, 29), date(2026, 8, 6))


class SiteCalendarCommon(PlannerCommon):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        # Solo los feriados de la prueba: la base puede traer los suyos.
        cls.env['resource.calendar.leaves'].search([
            ('resource_id', '=', False), ('company_id', 'in', (cls.company.id, False)),
            ('date_from', '<', '2027-01-01'), ('date_to', '>', '2026-01-01')]).unlink()
        # (Al crearlos se pasan a la zona del horario: a media mañana, el día no cambia.)
        cls.env['resource.calendar.leaves'].create([{
            'name': 'Feriado %s (test)' % day, 'company_id': cls.company.id,
            'calendar_id': cls.company.resource_calendar_id.id,
            'date_from': '%s 06:00:00' % day, 'date_to': '%s 12:00:00' % day}
            for day in HOLIDAYS])
        # Ni horario de obra propio ni lo leído antes en esta transacción.
        cls.company.construction_site_calendar_id = False
        cls.env.cr.cache.pop('al_construction_holidays', None)
        cls.env.cr.cache.pop('al_construction_site_holidays', None)
        cls.site = cls.env['project.project'].create({
            'name': 'ZZ-TALLER (test)', 'is_construction_site': True,
            'date_start': '2026-07-13', 'date': '2026-08-14'})
        cls.resident = new_test_user(
            cls.env, 'p20_residente', name='Residente (test paquete 20)',
            groups='al_construction_planner.group_planner_plan_planner')


@tagged('post_install', '-at_install')
class TestSiteCalendar(SiteCalendarCommon):

    def _end(self, site, start, days=2):
        return site._construction_add_site_days(start, days)

    def test_contract_end(self):
        self.site.construction_contract_days = 35
        self.assertEqual(self.site.construction_contract_end, date(2026, 8, 16))
        self.assertEqual(self.site._construction_contract_excess(date(2026, 8, 20)), 4)
        self.assertEqual(self.site._construction_contract_excess(date(2026, 8, 14)), 0)
        with self.assertRaises(ValidationError):
            self.site.construction_contract_days = -1

    def test_site_days(self):
        """Criterios 4, 5 y 6."""
        other = self.project
        self.assertEqual(self._end(self.site, date(2026, 7, 22)), date(2026, 7, 24))
        self.site.construction_holiday_mode = 'work'
        self.assertEqual(self._end(self.site, date(2026, 7, 22)), date(2026, 7, 23))
        self.site.write({'construction_holiday_mode': False, 'construction_day_off_ids': [
            Command.create({'date': '2026-07-21', 'reason': 'Aniversario'})]})
        self.assertEqual(self._end(self.site, date(2026, 7, 20)), date(2026, 7, 22))
        self.assertEqual(self._end(other, date(2026, 7, 20)), date(2026, 7, 21))
        self.site.construction_work_week = 'mon_sat'
        self.assertEqual(self._end(self.site, date(2026, 7, 17)), date(2026, 7, 18))
        # Sin datos propios, la obra da las fechas de la compañía.
        for days in range(1, 25):
            self.assertEqual(self._end(other, date(2026, 7, 11), days),
                             self.company._construction_add_site_days(date(2026, 7, 11), days))
        self.assertEqual(
            other._construction_count_site_days(date(2026, 7, 13), date(2026, 8, 14)),
            self.company._construction_count_site_days(date(2026, 7, 13), date(2026, 8, 14)))

    def test_stages_use_the_site(self):
        space = self.env['project.task']
        for name, level in (('Piso', 'floor'), ('Departamento', 'apartment'),
                            ('Ambiente', 'space')):
            space = space.create({'name': '%s (test 20)' % name, 'project_id': self.site.id,
                                  'construction_level': level, 'parent_id': space.id})
        stage = self.env['construction.space.stage'].create({
            'space_task_id': space.id, 'stage': 'assembly',
            'date_start': '2026-07-17', 'date_end': '2026-07-18'})
        self.assertEqual(stage._company_for_days(), self.site)
        self.site.construction_work_week = 'mon_sat'
        self.assertEqual(self.site._construction_off_calendar()[1], self.env[
            'construction.space.stage'])
        self.site.construction_work_week = 'mon_fri'
        self.assertIn('1 etapas', self.site.construction_calendar_warning)
        action = self.site.action_construction_off_calendar()
        self.assertEqual(self.env[action['res_model']].browse(action['res_id']).stage_ids, stage)
        # La liquidación y las horas siguen con la compañía.
        self.assertEqual(self.company._construction_site_weekdays(), {0, 1, 2, 3, 4})

    def test_planner_edits_the_calendar(self):
        """El planificador, sin administrar proyectos, cambia el calendario."""
        site = self.site.with_user(self.resident)
        action = site.action_construction_edit_calendar()
        wizard = self.env[action['res_model']].with_user(self.resident).browse(action['res_id'])
        wizard.write({'contract_days': 35, 'work_week': 'mon_fri', 'holiday_mode': 'off',
                      'line_ids': [Command.create({'date': '2026-07-21', 'reason': 'Motivo'})]})
        wizard.action_save()
        self.assertEqual(self.site.construction_contract_days, 35)
        self.assertEqual(self.site.construction_work_week, 'mon_fri')
        self.assertEqual(self.site._construction_days_off(), {date(2026, 7, 21): 'Motivo'})
        with self.assertRaises(AccessError):
            self.site.with_user(self.reporter).action_construction_edit_calendar()

    def test_gantt_shading(self):
        self.site.write({'construction_work_week': 'mon_sat', 'construction_day_off_ids': [
            Command.create({'date': '2026-07-21', 'reason': 'Aniversario'})]})
        calendar = self.env['al.gantt.data']._read_calendar([self.site.id], [
            {'start': '2026-07-13T13:00:00', 'end': '2026-08-14T22:00:00'}])
        self.assertEqual(calendar['working_days'], [0, 1, 2, 3, 4, 5])
        self.assertIn('Aniversario', [day['name'] for day in calendar['holidays']])
        self.assertGreaterEqual(len(calendar['holidays']), 5)

    def test_sale_hands_over_the_calendar(self):
        order = self.env['sale.order'].create({
            'partner_id': self.contractor.id, 'construction_contract_days': 35,
            'construction_date_start': '2026-07-13', 'construction_date_end': '2026-08-14',
            'construction_work_week': 'mon_fri', 'construction_day_off_ids': [
                Command.create({'date': '2026-07-21', 'reason': 'Motivo'})]})
        self.assertEqual(order.construction_contract_end, date(2026, 8, 16))
        self.site.construction_sale_order_id = order
        self.site.construction_work_week = 'mon_sat'
        order.project_id = self.site
        order._construction_set_site_calendar()
        self.assertEqual(self.site.construction_contract_days, 35)
        self.assertEqual(self.site.construction_work_week, 'mon_sat', 'Lo que ya tenía queda.')
        self.assertEqual(list(self.site._construction_days_off()), [date(2026, 7, 21)])
        copy = order.copy()
        self.assertEqual(copy.construction_contract_days, 35)
        self.assertEqual(list(copy._construction_days_off()), [date(2026, 7, 21)])
