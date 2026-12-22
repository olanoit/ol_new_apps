# -*- coding: utf-8 -*-
"""Obras de prueba del Cronograma (paquete 23 de CREVAL): ZZ-CARGA, con un plan
de dos etapas, y ZZ-TALLER, con el cronograma de Project del paquete 20."""
from odoo import Command, fields

from odoo.addons.al_construction_planner.tests.project_file import build_file

HOLIDAYS = ('2026-07-23', '2026-07-28', '2026-07-29', '2026-08-06',
            '2026-12-25', '2027-01-01')
STAGES = (('assembly', '2026-12-17', '2026-12-21', 7800.0),
          ('installation', '2027-01-21', '2027-01-25', 6392.0))


def prepare_calendar(env):
    """Lunes a viernes y solo los feriados de la prueba (lo que ya tenga la
    base cambiaría las fechas esperadas)."""
    company = env.company
    company.resource_calendar_id = env['resource.calendar'].create({
        'name': 'Lunes a viernes (test paquete 23)', 'company_id': company.id, 'tz': 'America/Lima',
        'attendance_ids': [Command.clear()] + [Command.create({
            'name': 'Día %s' % day, 'dayofweek': str(day), 'hour_from': 8, 'hour_to': 17,
            'day_period': 'full_day'}) for day in range(5)]})
    env['resource.calendar.leaves'].search([
        ('resource_id', '=', False), ('company_id', 'in', (company.id, False)),
        ('date_from', '<', '2028-01-01'), ('date_to', '>', '2026-01-01')]).unlink()
    env['resource.calendar.leaves'].create([{
        'name': 'Feriado %s (test)' % day, 'company_id': company.id,
        'calendar_id': company.resource_calendar_id.id,
        'date_from': '%s 06:00:00' % day, 'date_to': '%s 12:00:00' % day} for day in HOLIDAYS])
    company.construction_site_calendar_id = False
    forget_holidays(env)


def forget_holidays(env):
    env.cr.cache.pop('al_construction_holidays', None)
    env.cr.cache.pop('al_construction_site_holidays', None)


def build_carga(env, week_start='0', **values):
    """Obra ZZ-CARGA: lunes a sábado, dos etapas con contrata por asignar."""
    # Etapas con contrata (la carga semanal no lleva materiales).
    env['construction.stage'].with_context(active_test=False).search(
        []).default_execution_mode = 'labor_contract'
    site = env['project.project'].create({
        'name': 'ZZ-CARGA', 'is_construction_site': True, 'construction_work_week': 'mon_sat',
        'construction_week_start_day': week_start, 'date_start': '2026-12-17',
        'date': '2027-01-25', **values})
    space = env['project.task']
    for name, level in (('Piso 01', 'floor'), ('Oficina 101', 'apartment'), ('Sala', 'space')):
        space = space.create({'name': name, 'project_id': site.id, 'construction_level': level,
                              'parent_id': space.id})
    plan = env['construction.resource.plan'].create({
        'project_id': site.id, 'date_start': '2026-12-17', 'date_end': '2027-01-25'})
    unit = env.ref('uom.product_uom_unit')
    for code, start, end, amount in STAGES:
        activity = env['construction.labor.activity'].create({
            'code': 'P23-%s-%s' % (site.id, code), 'name': 'Trabajo de %s' % code, 'stage': code,
            'uom_id': unit.id, 'default_price': amount})
        env['construction.resource.plan.line'].create({
            'plan_id': plan.id, 'task_id': space.id, 'space_task_id': space.id, 'stage': code,
            'resource_type': 'contract', 'activity_id': activity.id, 'product_uom_id': unit.id,
            'qty_planned': 1.0, 'price_unit_planned': amount})
        stage = env['construction.space.stage'].search([
            ('space_task_id', '=', space.id), ('stage', '=', code)])
        dates = {'date_start': fields.Date.to_date(start), 'date_end': fields.Date.to_date(end)}
        if stage:
            stage.with_context(construction_stage_no_chain=True).write(dates)
        else:
            stage.create({'space_task_id': space.id, 'stage': code, **dates})
    return site, plan


def build_taller(env, user, **values):
    """Obra ZZ-TALLER con sus 98 tareas, cargadas por ``user``."""
    site = env['project.project'].create({
        'name': 'ZZ-TALLER', 'is_construction_site': True, 'date_start': '2026-07-13',
        'date': '2026-08-14', 'construction_contract_days': 35, **values})
    action = site.with_user(user).action_construction_load_schedule()
    wizard = env[action['res_model']].with_user(user).browse(action['res_id'])
    wizard.write({'file': build_file(), 'filename': 'taller.xlsx'})
    wizard.action_load()
    return site
