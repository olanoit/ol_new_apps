# -*- coding: utf-8 -*-
"""Paquete 24 de CREVAL, CR-184 y CR-185.

* Las plantillas de construcción por partidas miden por contenido.
* El origen de las fechas que ya tienen las partidas: si coinciden con las que
  propone el sistema al crear el plan, cuentan como falta; las demás las
  escribió quien planifica."""
from datetime import timedelta

from odoo import SUPERUSER_ID, api

DEFAULT_DAYS = (4, 5)


def migrate(cr, version):
    if not version:
        return
    env = api.Environment(cr, SUPERUSER_ID, {'active_test': False})
    # Las bases tienen plantillas creadas a mano, sin identificador ni marca de
    # APU. Las de construcción no reparten la obra en unidades (departamentos):
    # la partida cuelga de la especialidad.
    env['construction.level.template'].search([]).filtered(
        lambda t: 'space' in t.line_ids.mapped('role') and 'unit' not in t.line_ids.mapped('role')
    ).planning_by_content = True
    env.flush_all()
    Stage = env['construction.space.stage']
    order = env['construction.stage']._codes()
    system, planner = [], []
    for project in env['project.project'].search([('is_construction_site', '=', True)]):
        plans = env['construction.resource.plan'].search([('project_id', '=', project.id)])
        # El sistema reparte una semana por etapa desde el inicio del plan.
        starts = set(plans.mapped('date_start'))
        by_task = {}
        for stage in Stage.search([('project_id', '=', project.id)]):
            by_task.setdefault(stage.space_task_id.id, []).append(stage)
        for task_id, stages in by_task.items():
            proposed = all(any(
                stage.date_start == start + timedelta(
                    days=7 * (order.index(stage.stage) if stage.stage in order else 0))
                and (stage.date_end - stage.date_start).days in DEFAULT_DAYS
                for start in starts) for stage in stages)
            (system if proposed else planner).append(task_id)
        # Sin etapas en el cronograma, las fechas van en la tarea.
        start_field, end_field = Stage._task_date_fields()
        if start_field and end_field:
            planner += env['project.task'].search([
                ('project_id', '=', project.id), ('construction_level', '!=', False),
                (start_field, '!=', False), (end_field, '!=', False),
                ('id', 'not in', list(by_task)), ('child_ids', '=', False)]).ids
    for source, ids in (('system', system), ('planner', planner)):
        if ids:
            cr.execute("""UPDATE project_task SET construction_date_source = %s,
                                 construction_dates_confirmed = %s WHERE id = ANY(%s)""",
                       (source, source == 'planner', ids))
    env.invalidate_all()
