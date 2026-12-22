# -*- coding: utf-8 -*-
"""El Cronograma contra su línea base (paquete 23 de CREVAL, CR-180): «Fin
base», «Desvío» en días hábiles y la barra gris de cada fila.

La comparación es la que eligió cada usuario o, si no eligió, la referencia. El
servicio empareja con todas las filas de la obra y entrega solo las del
usuario."""
from odoo import api, fields, models

from .construction_baseline import match_rows

#: Pantalla del Cronograma en las preferencias del usuario (schedule_action.js).
VIEW_KEY = 'construction_schedule'


class GanttData(models.AbstractModel):
    _inherit = 'al.gantt.data'

    @api.model
    def get_data(self, project_ids=None, options=None):
        schedule = self._construction_options(options)
        if not schedule:
            return super().get_data(project_ids, options)
        options = dict(options)
        # La del Gantt mide en días calendario y solo conoce tareas.
        options.pop('baseline_id', None)
        asked = options.pop('construction_baseline_id', None)
        payload = super().get_data(project_ids, options)
        self._construction_apply_baseline(payload, schedule, asked)
        return payload

    @api.model
    def _construction_chosen_baseline(self, site, schedule, asked=None):
        """La que se compara: la que pide la pantalla, la que dejó el usuario
        o la referencia (``0`` o «ninguna» es ninguna)."""
        reference = site._construction_reference(schedule)
        chosen = asked
        if chosen is None:
            view = self.env['project.project'].get_gantt_view(VIEW_KEY)
            chosen = (view.get('baselines') or {}).get('%s:%s' % (site.id, schedule))
        if chosen in (None, 'reference'):
            return reference
        try:
            chosen = int(chosen)
        except (TypeError, ValueError):
            return reference
        if not chosen:
            return reference.browse()
        # sudo: sin acceso directo; la obra ya se leyó con sus permisos.
        return self.env['al.gantt.baseline'].sudo().search(
            [('id', '=', chosen)] + self._construction_baseline_domain(site, schedule)) or reference

    @api.model
    def _construction_baseline_domain(self, site, schedule):
        # Las que se guardaron antes del paquete 23 son de tareas.
        return [('project_id', '=', site.id), ('construction_schedule', 'in', (
            [schedule] if schedule == 'stages' else [schedule, False]))]

    @api.model
    def _construction_apply_baseline(self, payload, schedule, asked=None):
        site = self.env['project.project'].browse([p['id'] for p in payload['projects']])[:1]
        payload['baselines'] = []
        info = payload['construction']['baseline'] = {'id': False, 'reference_id': False}
        if not site.is_construction_site:
            return
        rows = schedule['rows']
        reference = site._construction_reference(rows)
        chosen = self._construction_chosen_baseline(site, rows, asked)
        # sudo: ver ``_construction_chosen_baseline``.
        saved_sudo = self.env['al.gantt.baseline'].sudo().search(
            self._construction_baseline_domain(site, rows))
        company = site._construction_calendar_company()
        payload['baselines'] = [{
            'id': baseline.id, 'name': baseline.name, 'project_id': site.id,
            'date': self._iso(baseline.date_captured),
            'day': company._construction_site_date(baseline.date_captured).strftime('%d/%m/%Y'),
            'task_count': baseline.task_count, 'is_reference': baseline == reference,
            'automatic': baseline.construction_automatic,
            'can_propose': bool(baseline.construction_schedule),
        } for baseline in saved_sudo]
        # sudo: el que está en curso lo ve quien ve la obra.
        change_sudo = self.env['construction.baseline.change'].sudo().search([
            ('project_id', '=', site.id), ('schedule', '=', rows),
            ('state', 'in', ('draft', 'to_approve'))], limit=1)
        info.update(
            reference_id=reference.id or False, can_save=site._construction_can_save_baseline(),
            change={'id': change_sudo.id, 'name': change_sudo.name} if change_sudo else False)
        payload['meta']['baseline'] = {'applied': False}
        if not chosen:
            return
        self._construction_compare(payload['tasks'], site, chosen, payload['construction_stages'],
                                   payload['construction_stage_groups'])
        info.update(self._construction_baseline_summary(site, chosen))
        payload['meta']['baseline'] = {
            'applied': True, 'id': chosen.id, 'name': chosen.name, 'unit': 'work_days'}

    @api.model
    def _construction_baseline_summary(self, site, baseline):
        """El fin programado del cronograma contra el de la línea base: se
        compara siempre, aunque ninguna fila se empareje."""
        schedule = baseline.construction_schedule or 'tasks'
        before = baseline._construction_finish_date()
        finish = site._construction_schedule_finish(schedule)
        days = site._construction_deviation(site._construction_work_days(), before, finish)
        return {
            'id': baseline.id, 'name': baseline.name,
            'finish': before.strftime('%d/%m/%Y') if before else '',
            'deviation': days or 0,
            'deviation_text': site._construction_deviation_text(days) if days else '',
        }

    @api.model
    def _construction_compare(self, tasks, site, baseline, stages=(), groups=()):
        """Escribe en cada fila su fin base y su desvío."""
        calendar = site._construction_work_days()
        base = baseline._construction_rows()
        if (baseline.construction_schedule or 'tasks') == 'tasks':
            current = site._construction_schedule_rows('tasks')
            matched = match_rows(base, current)
            ends = {row['id']: row['end'] for row in current}
            # Los niveles de la obra no son del cronograma de Project.
            levels = set(self.env['project.task'].browse(
                [task['id'] for task in tasks]).filtered('construction_level').ids)
            for task in tasks:
                row = matched.get(task['id'])
                if row:
                    self._construction_baseline_row(
                        task, calendar, row['start'], row['end'], ends.get(task['id']))
                    task['baseline_start'] = self._iso(row['date_start'])
                    task['baseline_end'] = self._iso(row['date_end'])
                elif task.get('end') and (task['id'] in ends or task['id'] not in levels):
                    task['baseline_new'] = True
            return
        current = site._construction_schedule_rows('stages')
        matched = match_rows(base, current)
        for stage in stages:
            row = matched.get(stage['id'])
            if row:
                self._construction_baseline_row(
                    stage, calendar, row['start'], row['end'], fields.Date.to_date(stage['end']))
            else:
                stage['baseline_new'] = True
        # Un título va del menor inicio al mayor fin de sus etapas, como hoy.
        shown = {stage['stage'] for stage in stages}
        parents = {task['id']: task['parent_id'] for task in tasks}
        before, after = {}, {}

        def spread(result, rows):
            for row in rows:
                if row['stage'] not in shown:
                    continue
                node, seen = row['space_id'], set()
                while node and node not in seen:
                    seen.add(node)
                    result.setdefault(node, []).append(row)
                    node = parents.get(node)

        spread(before, base)
        spread(after, current)

        def summary(target, old, new):
            if old:
                self._construction_baseline_row(
                    target, calendar, min(row['start'] for row in old),
                    max(row['end'] for row in old),
                    max(row['end'] for row in new) if new else False)

        for task in tasks:
            summary(task, before.get(task['id']), after.get(task['id']))
        for group in groups:
            rows = [[row for row in side.get(group['space_task_id'], [])
                     if row['stage'] in group['stages']] for side in (before, after)]
            summary(group, *rows)

    @api.model
    def _construction_baseline_row(self, target, calendar, start, end, current):
        days = self.env['project.project']._construction_deviation(calendar, end, current)
        target.update(
            base_start=fields.Date.to_string(start) if start else '',
            base_end=fields.Date.to_string(end) if end else '', baseline_variance_days=days)

    @api.model
    def _construction_result_term(self, result):
        """Después de mover, el desvío de las filas que cambiaron y de sus
        títulos, para no recargar el diagrama."""
        result = super()._construction_result_term(result)
        tasks = self.env['project.task'].browse([row['id'] for row in result['rescheduled']])
        site = tasks.project_id.filtered('is_construction_site')[:1]
        baseline = site and self._construction_chosen_baseline(site, 'tasks')
        if baseline:
            node = tasks.parent_id
            while node:
                tasks |= node
                node = node.parent_id - tasks
            rows = [{'id': task.id} for task in tasks]
            self._construction_compare(rows, site, baseline)
            result['construction_baseline'] = {
                'summary': self._construction_baseline_summary(site, baseline),
                'rows': {row['id']: row.get('baseline_variance_days') or 0 for row in rows}}
        return result

    # ------------------------------------------------------------------
    # El Gantt de Proyectos en una obra
    # ------------------------------------------------------------------
    @api.model
    def _read_baselines(self, project_ids):
        """El Gantt de Proyectos muestra tareas: no lista las de etapas."""
        baselines = super()._read_baselines(project_ids)
        # sudo: sin acceso directo (ver ``al.gantt.baseline``).
        stages = set(self.env['al.gantt.baseline'].sudo().search([
            ('id', 'in', [baseline['id'] for baseline in baselines]),
            ('construction_schedule', '=', 'stages')]).ids)
        return [baseline for baseline in baselines if baseline['id'] not in stages]

    @api.model
    def _apply_baseline(self, tasks, baseline_id, project_ids=None):
        """En una obra, también el Gantt de Proyectos mide en días hábiles."""
        result = super()._apply_baseline(tasks, baseline_id, project_ids)
        if not result.get('applied'):
            return result
        # sudo: sin acceso directo; ``super`` comprobó que es de sus proyectos.
        baseline_sudo = self.env['al.gantt.baseline'].sudo().browse(result['id'])
        if baseline_sudo.project_id.is_construction_site:
            site = self.env['project.project'].browse(baseline_sudo.project_id.id)
            self._construction_compare(
                [task for task in tasks if task.get('project_id') == site.id], site, baseline_sudo)
            result['unit'] = 'work_days'
        return result

    @api.model
    def create_baseline(self, project_ids, name=None):
        """Desde el Gantt de Proyectos, la de una obra guarda su cronograma
        completo y la puede guardar quien la planifica."""
        self._check_gantt_access()
        projects = self.env['project.project'].browse(self._normalize_ids(project_ids)).exists()
        sites = projects.filtered('is_construction_site')
        if not sites:
            return super().create_baseline(project_ids, name)
        others = projects - sites
        result = super().create_baseline(others.ids, name) if others \
            else {'ok': True, 'baselines': []}
        for site in sites:
            saved = site.action_construction_save_baseline('tasks', name)
            result['baselines'].append({
                'id': saved['id'], 'name': saved['name'], 'project_id': site.id,
                'date': self._iso(fields.Datetime.now()), 'task_count': saved['count']})
        return result
