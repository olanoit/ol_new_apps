# -*- coding: utf-8 -*-
"""Ruta crítica calculada en el servidor (CPM).

La edición MIT de dhtmlxGantt **no** trae ruta crítica (no es un candado de
licencia: el código no está en el paquete), así que se calcula aquí con el
método del camino crítico clásico —pasada hacia delante y hacia atrás sobre el
grafo de dependencias, con sus cuatro tipos y su desfase (paquete 20, CR-161)—
y se devuelve por tarea: ``slack_hours`` y ``slack_days`` (holgura total) y
``critical``.

Las tareas contenedoras heredan la marca de sus descendientes, como en
cualquier herramienta de planificación.
"""
import logging
from datetime import datetime, timedelta

from odoo import api, models

from ..tools.schedule_engine import Network, Node

_logger = logging.getLogger(__name__)

#: Holgura por debajo de la cual una tarea se considera crítica.
CRITICAL_TOLERANCE = timedelta(hours=1)


class GanttCriticalPath(models.AbstractModel):
    _inherit = 'al.gantt.data'

    @api.model
    def _apply_critical_path(self, tasks, links):
        """Añade ``slack_hours``, ``slack_days`` y ``critical`` a las tareas
        (las muta).

        Con días hábiles (``project._gantt_work_calendar``) la holgura va en
        días y los títulos cuentan por sus tareas; sin ellos, en horas. Cada
        cronograma se mide contra su propio fin: el de cada proyecto y, dentro
        de él, el que vino de MS Project aparte de las demás tareas.

        :return: resumen para ``meta`` (tareas críticas, fin del plan).
        """
        for task in tasks:
            task['slack_hours'] = task['slack_days'] = None
            task['critical'] = False
        empty = {'computed': False, 'critical_count': 0, 'project_finish': None}
        parents = {task['parent_id'] for task in tasks if task['parent_id']}
        projects = self.env['project.project'].browse(
            {task['project_id'] for task in tasks if task['project_id']}).exists()
        # sudo: los días hábiles del proyecto; las tareas ya llegaron filtradas.
        calendars = {project.id: project.sudo()._gantt_work_calendar() for project in projects}
        nodes = []
        for task in tasks:
            if not task['start'] or not task['end']:
                continue
            calendar = calendars.get(task['project_id'])
            start, end, days = self._from_iso(task['start']), self._from_iso(task['end']), None
            if calendar is None:
                if task['id'] in parents:
                    continue
            else:
                start, end = self._schedule_day_range(calendar, start, end)
                days = task.get('days')
                if days is None:
                    days = calendar.count(start, end)
            nodes.append(Node(
                task['id'], start, end, days, calendar, task['parent_id'] or None,
                group=(task['project_id'], bool(task.get('number')))))
        if not nodes:
            return empty
        network = Network(nodes, [
            (link['source'], link['target'], link.get('type') or 'FS', link.get('lag') or 0)
            for link in links])
        slack = network.slack()
        if slack is None:
            _logger.warning("Gantt: dependencias cíclicas; no se calcula la ruta crítica")
            return empty
        critical_count = 0
        for task in tasks:
            if task['id'] not in slack:
                continue
            value = slack[task['id']]
            if isinstance(value, timedelta):
                task['slack_hours'] = round(value.total_seconds() / 3600.0, 2)
                task['critical'] = value <= CRITICAL_TOLERANCE
            else:
                task['slack_days'], task['slack_hours'] = value, value * 24.0
                task['critical'] = value <= 0
            critical_count += task['critical']
        self._propagate_critical_to_parents(tasks)
        ends = [value for value in network.last.values() if isinstance(value, datetime)] + [
            self._from_iso(task['end']) for task in tasks
            if task['end'] and calendars.get(task['project_id']) is not None]
        return {
            'computed': True,
            'critical_count': critical_count,
            'project_finish': self._iso(max(ends)) if ends else None,
        }

    @api.model
    def _propagate_critical_to_parents(self, tasks):
        """Una tarea contenedora es crítica si lo es alguna de sus hijas."""
        by_id = {task['id']: task for task in tasks}
        for task in tasks:
            if not task['critical']:
                continue
            parent_id = task['parent_id']
            guard = 0
            while parent_id and parent_id in by_id and guard < 50:
                by_id[parent_id]['critical'] = True
                parent_id = by_id[parent_id]['parent_id']
                guard += 1

    @api.model
    def _from_iso(self, value):
        """Inverso de ``_iso``: cadena ISO en UTC -> datetime naive."""
        return datetime.fromisoformat(str(value).replace('Z', ''))
