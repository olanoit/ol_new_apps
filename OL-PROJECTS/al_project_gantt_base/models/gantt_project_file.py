# -*- coding: utf-8 -*-
"""Un proyecto como archivo de Microsoft Project (paquete 30, CR-223): el .xml
que Project abre o la tabla de tareas en Excel.

Lleva la situación de hoy: el árbol, las fechas, las predecesoras, el
calendario, el avance y la línea base. Nunca costos, horas ni personas. Lo que no
se puede decir con la programación automática de Project (una tarea en un día no
laborable, un título con fechas propias) va con programación manual, para que las
fechas sean las mismas al abrirlo."""
import re
from datetime import timedelta

from odoo import _, api, fields, models
from odoo.exceptions import UserError

from ..tools import project_xlsx, project_xml
from ..tools.schedule_engine import WorkDays

#: Restricción «No comenzar antes del».
NOT_BEFORE = 4
#: Marca del archivo que no vuelve: se lee en las propiedades del proyecto.
CLIENT_CATEGORY = 'Cronograma para el cliente'
EXTENSIONS = {'xml': 'application/xml',
              'xlsx': 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'}


class GanttProjectFile(models.AbstractModel):
    _inherit = 'al.gantt.data'

    # ------------------------------------------------------------------
    # Puntos de extensión
    # ------------------------------------------------------------------
    @api.model
    def _project_file_code(self, project):
        """Con qué empieza el nombre del archivo."""
        return project.name or ''

    @api.model
    def _project_file_keep(self, project, tasks, options):
        """Las tareas que van en el archivo."""
        if options.get('milestones'):
            return tasks
        start_field, end_field = tasks._gantt_date_fields()
        parents = tasks.parent_id
        return tasks.filtered(lambda task: task in parents or not (
            start_field and task[start_field] and task[start_field] == task[end_field]))

    @api.model
    def _project_file_progress(self, project, tasks):
        """{id: avance de 0 a 100}; el de un título sale de sus tareas."""
        FieldMap = self.env['al.gantt.field.map']
        field_map = FieldMap.get_map()
        factor = FieldMap.get_progress_factor(field_map)
        name = field_map['progress']
        return {task.id: self._compute_progress(
            {'state': task.state, **({name: task[name]} if name else {})}, field_map, factor)[0]
            for task in tasks}

    @api.model
    def _project_file_baseline(self, project, tasks):
        """{id: (inicio, fin)} de la línea base que se compara: la última."""
        # sudo: las líneas base no tienen acceso directo; solo se cruzan con las
        # tareas que ve el usuario.
        baseline_sudo = self.env['al.gantt.baseline'].sudo().search(
            [('project_id', '=', project.id)], limit=1)
        to_day = self._project_file_to_day(project)
        return {line.task_id.id: (to_day(line.date_start or line.date_end), to_day(line.date_end))
                for line in baseline_sudo.line_ids
                if line.date_end and line.task_id in tasks}

    @api.model
    def _project_file_fill(self, project, rows, links, options):
        """Lo propio de cada uso: columnas, notas y restricciones. ``rows`` son
        las del archivo, con ``task`` (vacía en la del proyecto)."""
        for row in rows:
            if row['task'] and not row['summary'] and not row['manual']:
                row.update(constraint=NOT_BEFORE, constraint_date=row['start'])

    @api.model
    def _project_file_fields(self, project, options):
        """Columnas propias del .xml."""
        return []

    @api.model
    def _project_file_columns(self, project, options):
        """Columnas del Excel a la derecha de las de Project."""
        columns = []
        if options.get('progress'):
            columns.append({'label': '% avance', 'width': 10, 'format': '0%',
                            'value': lambda row: (row.get('complete') or 0) / 100})
        if options.get('baseline'):
            for label, key in (('Comienzo base', 'start'), ('Fin base', 'end')):
                columns.append({
                    'label': label, 'width': 25,
                    'value': lambda row, key=key: project_xlsx.moment_text(
                        row['baseline'][key], key == 'end' or not row['days'])
                    if row.get('baseline') else ''})
        return columns

    # ------------------------------------------------------------------
    # Las filas
    # ------------------------------------------------------------------
    @api.model
    def _project_file_to_day(self, project):
        """``datetime -> date``: en la zona de la obra o, sin calendario
        propio, en la del usuario."""
        calendar = project._gantt_work_calendar()
        if calendar is not None:
            return calendar.to_day
        return lambda value: self._to_date(self._iso(value))

    @api.model
    def _project_file_calendar(self, project, days):
        """El calendario del proyecto como lo escribe Project."""
        to_day = self._project_file_to_day(project)
        moments = [{'start': '%sT12:00:00Z' % min(days), 'end': '%sT12:00:00Z' % max(days)}]
        read = self._read_calendar([project.id], moments)
        weekdays, off = set(read['working_days']), {}
        for leave in read['holidays']:
            day = to_day(self._from_iso(leave['start']))
            last = to_day(self._from_iso(leave['end']))
            while day <= last:
                if day.weekday() in weekdays:
                    off.setdefault(day, leave['name'] or _("Día no laborable"))
                day += timedelta(days=1)
        return {'name': _("Calendario del proyecto"), 'weekdays': weekdays,
                'days_off': sorted(off.items())}

    @api.model
    def _project_file_tree(self, tasks):
        """[(tarea, nivel de esquema)] en el orden del árbol; el 1 es el proyecto."""
        known, children = set(tasks.ids), {}
        for task in tasks.sorted(lambda t: (t.gantt_number or 10 ** 9, t.sequence, t.id)):
            # sudo: solo se busca de qué título cuelga; puede no verlo.
            parent = task.sudo().parent_id
            while parent and parent.id not in known:
                parent = parent.parent_id
            children.setdefault(parent.id, []).append(task)
        result, pending, seen = [], [(task, 1) for task in reversed(children.get(False, []))], set()
        while pending:
            task, level = pending.pop()
            if task.id in seen:
                continue
            seen.add(task.id)
            result.append((task, level + 1))
            pending += [(child, level + 1) for child in reversed(children.get(task.id, []))]
        return result

    @api.model
    def _project_file_data(self, project, options):
        """Las filas del archivo y lo que se dice de él.

        :param options: ``use`` (``client``), ``format``, ``progress``,
            ``baseline``, ``milestones``; con ``preview``, solo lo que muestra la
            ventana.
        :return: ``{'rows', 'calendar', 'early', 'links', 'omitted_links',
            'undated'}``
        """
        self._check_gantt_access()
        project.check_access('read')
        start_field, end_field = self.env['project.task']._gantt_date_fields()
        # Con los permisos del usuario: solo lleva las tareas que ve.
        every = self.env['project.task'].search([('project_id', '=', project.id)]) \
            if end_field else self.env['project.task']
        tasks = self._project_file_keep(project, every, options)
        to_day = self._project_file_to_day(project)
        rows, stack = [], []
        for task, level in self._project_file_tree(tasks):
            start = start_field and task[start_field] or task[end_field]
            row = {'task': task, 'level': level, 'name': task.name or '', 'children': [],
                   'start': to_day(start) if task[end_field] else None,
                   'end': to_day(task[end_field]) if task[end_field] else None,
                   'zero': bool(task[end_field]) and start == task[end_field]
                   and bool(start_field and task[start_field])}
            del stack[level - 2:]
            row['parent'] = stack[-1] if stack else None
            if stack:
                stack[-1]['children'].append(row)
            stack.append(row)
            rows.append(row)
        # Un título sin fechas toma las de sus tareas; una tarea sin fechas no
        # tiene barra: no va.
        for row in reversed(rows):
            row['children'] = [child for child in row['children'] if child['end']]
            if row['children']:
                span = (min(child['start'] for child in row['children']),
                        max(child['end'] for child in row['children']))
                row['span'] = span
                if not row['end']:
                    row['start'], row['end'] = span
        undated = [row for row in rows if not row['end']]
        rows = [row for row in rows if row['end']]
        if not rows:
            raise UserError(_("«%s» no tiene tareas con fechas.", project.display_name))
        top = {'task': self.env['project.task'], 'level': 1, 'name': project.name or '',
               'start': min(row['start'] for row in rows), 'end': max(row['end'] for row in rows),
               'children': [row for row in rows if row['level'] == 2], 'parent': None, 'zero': False}
        top['span'] = (top['start'], top['end'])
        calendar = self._project_file_calendar(project, [top['start'], top['end']])
        off = {day for day, _reason in calendar['days_off']}
        work_days = WorkDays(lambda day: day.weekday() in calendar['weekdays'] and day not in off)
        rows.insert(0, top)
        for number, row in enumerate(rows, start=1):
            self._project_file_row(row, number, work_days)
        links, omitted = self._project_file_links(rows, every)
        early = self._project_file_early(rows, work_days)
        result = {'rows': rows, 'calendar': calendar, 'early': early, 'links': links,
                  'omitted_links': omitted, 'undated': len(undated)}
        if options.get('preview'):
            return result
        if options.get('progress'):
            self._project_file_complete(rows, self._project_file_progress(project, tasks))
        if options.get('baseline'):
            self._project_file_add_baseline(rows, self._project_file_baseline(project, tasks))
        self._project_file_fill(project, rows, early, options)
        return result

    @api.model
    def _project_file_row(self, row, number, work_days):
        """Duración, tipo y modo de una fila."""
        summary = bool(row['children'])
        if summary:
            days = work_days.count(row['start'], row['end'])
            # Project calcula las fechas de un título: si aquí son otras, van
            # escritas.
            manual = (row['start'], row['end']) != row['span']
        elif row['zero']:
            days, manual = 0, not work_days.is_work_day(row['start'])
        else:
            days = work_days.count(row['start'], row['end'])
            manual = not days or not work_days.is_work_day(row['start']) \
                or not work_days.is_work_day(row['end'])
            days = max(days, 1)
        row.update(number=number, uid=number, summary=summary, days=days, manual=manual,
                   links=[], fields={})

    @api.model
    def _project_file_links(self, rows, tasks):
        """Pone las predecesoras entre las filas del archivo.

        :return: ``(cuántas van, cuántas quedaron fuera)``"""
        by_id = {row['task'].id: row for row in rows if row['task']}
        found = self._read_links(
            [{'id': task.id, 'depend_on_ids': task.depend_on_ids.ids} for task in tasks],
            set(tasks.ids))
        count = 0
        for link in found:
            source, target = by_id.get(link['source']), by_id.get(link['target'])
            if source and target and not self._project_file_inside(source, target) \
                    and not self._project_file_inside(target, source):
                target['links'].append((source['number'], link['type'], link['lag']))
                count += 1
        for row in rows:
            row['links'].sort()
        return count, len(found) - count

    @api.model
    def _project_file_inside(self, row, other):
        """¿``row`` está debajo de ``other``? Project no admite vincular un
        título con lo suyo."""
        while row:
            if row is other:
                return True
            row = row['parent']
        return False

    @api.model
    def _project_file_early(self, rows, work_days):
        """Las filas que Project correría: empiezan antes de lo que piden sus
        predecesoras o las de sus títulos. Pone en cada una ``required``."""
        by_number = {row['number']: row for row in rows}
        early = []
        for row in rows:
            if row['summary'] or row['manual']:
                continue
            starts, node = [], row
            while node:
                starts += [work_days.required_start(
                    row['days'], kind, lag, by_number[source]['start'], by_number[source]['end'])
                    for source, kind, lag in node['links']]
                node = node['parent']
            row['required'] = max(starts) if starts else None
            if starts and row['required'] > row['start']:
                early.append(row)
        return early

    @api.model
    def _project_file_complete(self, rows, progress):
        """El % de cada tarea; el de un título, el de sus tareas por sus días,
        como lo calcula Project."""
        for row in reversed(rows):
            if row['summary'] and row['task'].id not in progress or not row['task']:
                weight = sum(child['weight'] for child in row['children'])
                row['weight'] = weight
                row['done'] = sum(child['done'] for child in row['children'])
                row['complete'] = round(100 * row['done'] / weight) if weight else 0
            else:
                row['complete'] = min(max(round(progress.get(row['task'].id) or 0), 0), 100)
                row['weight'] = row['days']
                row['done'] = row['days'] * row['complete'] / 100

    @api.model
    def _project_file_add_baseline(self, rows, baseline):
        for row in reversed(rows):
            start, end = baseline.get(row['task'].id) or (None, None)
            if not end and row['summary']:
                known = [child['baseline'] for child in row['children'] if child.get('baseline')]
                if known:
                    start = min(item['start'] for item in known)
                    end = max(item['end'] for item in known)
            if end:
                row['baseline'] = {'start': start, 'end': end}

    # ------------------------------------------------------------------
    # El archivo
    # ------------------------------------------------------------------
    @api.model
    def _project_file_name(self, project, options):
        code = re.sub(r'[^\w.-]+', '_', self._project_file_code(project)).strip('_.') or 'Proyecto'
        return '%s_%s_%s.%s' % (
            code, self._project_file_label(options),
            fields.Date.context_today(self).strftime('%Y%m%d'), options['format'])

    @api.model
    def _project_file_label(self, options):
        return 'Cronograma'

    @api.model
    def _project_file(self, project, options):
        """``(nombre, contenido, tipo)`` del archivo."""
        data = self._project_file_data(project, options)
        if options['format'] == 'xlsx':
            content = project_xlsx.write_table(
                data['rows'], self._project_file_columns(project, options))
        else:
            content = project_xml.write_project(
                project.name or '', data['rows'], data['calendar'],
                self._project_file_fields(project, options),
                category=CLIENT_CATEGORY if options['use'] == 'client' else '')
        self._project_file_downloaded(project, options, data)
        return self._project_file_name(project, options), content, EXTENSIONS[options['format']]

    @api.model
    def _project_file_downloaded(self, project, options, data):
        """Después de armar el archivo: el historial del proyecto."""
        text = _("Se descargó el cronograma para Project (%s).", options['format'])
        # sudo: anotar en el historial no exige administrar el proyecto; va a
        # nombre de quien lo descargó y como nota (sin correos).
        project.sudo().message_post(
            body=text, author_id=self.env.user.partner_id.id, subtype_xmlid='mail.mt_note')
