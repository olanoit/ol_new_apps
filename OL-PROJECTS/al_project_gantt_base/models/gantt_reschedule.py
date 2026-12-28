# -*- coding: utf-8 -*-
"""«Encadenar» (paquete 20, CR-161): el cambio de fechas de una tarea y lo que
arrastra, con los cuatro tipos de dependencia, el desfase y los días hábiles del
proyecto.

La cadena se calcula completa en memoria (``tools.schedule_engine``) y se guarda
al final, cada tarea una vez: o se guarda toda, o nada. Los proyectos sin
calendario siguen en tiempo natural, como siempre: una sucesora de fin a
comienzo empieza en el instante en que termina su predecesora."""
from datetime import timedelta

from odoo import _, api, models
from odoo.exceptions import AccessError, UserError
from odoo.addons.project.models.project_task import CLOSED_STATES

from ..tools.schedule_engine import Network, Node
from .project_task import KEEP_DAYS

ONE_SECOND = timedelta(seconds=1)


class GanttReschedule(models.AbstractModel):
    _inherit = 'al.gantt.data'

    # ------------------------------------------------------------------
    # Puntos de extensión
    # ------------------------------------------------------------------
    @api.model
    def _reschedule_locked(self, tasks):
        """Tareas que «Encadenar» no mueve porque sus fechas salen de otro
        lado."""
        return tasks.browse()

    @api.model
    def _reschedule_guard(self, network, by_id, changed):
        """``(tarea, inicio nuevo) -> bool`` de lo que «Encadenar» puede mover, o
        ``None`` si no hay nada que cuidar. Se llama antes de mover."""
        return None

    @api.model
    def _reschedule_check(self, network, by_id, before, changed, result):
        """Con las fechas ya calculadas y sin guardar: quien no las acepta
        levanta un error. ``before``: ``{id: (inicio, fin, días)}``."""

    @api.model
    def _reschedule_done(self, network, by_id, before, written, result):
        """Después de guardar ``written`` (ids) y de armar el mensaje."""

    @api.model
    def _reschedule_conflict_text(self, task, predecessor):
        """Aviso de una sucesora que no se movió."""
        return _("«%(task)s» depende de «%(before)s» y no se movió: está cerrada.",
                 task=task.name, before=predecessor.name)

    @api.model
    def _reschedule_log(self, project, text):
        """Un solo mensaje por acción en el proyecto (nada por defecto)."""

    # ------------------------------------------------------------------
    # La red en memoria
    # ------------------------------------------------------------------
    @api.model
    def _reschedule_projects(self, tasks):
        """Los proyectos de las tareas y los que dependen de ellos."""
        projects = tasks.project_id
        Link = self.env['al.gantt.link'].sudo()
        pending = projects
        while pending:
            # sudo: para el cálculo cuentan todas las dependencias; escribir
            # en lo que se mueva exige el permiso del usuario.
            after = Link.search([
                ('predecessor_id.project_id', 'in', pending.ids),
                ('successor_id.project_id', 'not in', projects.ids)]).successor_id.project_id
            pending = after - projects
            projects |= pending
        return projects

    @api.model
    def _schedule_day_range(self, calendar, start, end):
        """(primer día, último día). Un fin a las 00:00 es del día anterior."""
        first = calendar.to_day(start)
        last = calendar.to_day(end - ONE_SECOND) if end > start else first
        return first, max(first, last)

    @api.model
    def _reschedule_network(self, tasks, field_map):
        """Red con las tareas de los proyectos implicados.

        :return: ``(red, {id: tarea en sudo}, {proyecto: calendario})``
        """
        start_field, end_field = field_map['date_start'], field_map['date_end']
        projects_sudo = self._reschedule_projects(tasks.sudo())
        # sudo: solo para calcular (ver ``_reschedule_projects``).
        tasks_sudo = self.env['project.task'].sudo().search(
            [('project_id', 'in', projects_sudo.ids)]) | tasks.sudo()
        locked = self._reschedule_locked(tasks_sudo)
        calendars = {project.id: project._gantt_work_calendar() for project in projects_sudo}
        parents = tasks_sudo.parent_id
        nodes = []
        for task in tasks_sudo:
            calendar = calendars.get(task.project_id.id)
            start, end = task[start_field], task[end_field]
            days = None
            if calendar is not None and start and end:
                milestone = task.gantt_work_days == 0
                start, end = self._schedule_day_range(calendar, start, end)
                days = 0 if milestone and task not in parents else (
                    task.gantt_fixed_days if task.gantt_fixed_days >= 0
                    else max(calendar.count(start, end), 1))
            nodes.append(Node(
                task.id, start or None, end or None, days, calendar, task.parent_id.id or None,
                closed=task.state in CLOSED_STATES, locked=task in locked,
                group=(task.project_id.id, bool(task.gantt_number))))
        links = self.env['al.gantt.link'].sudo().search(
            [('successor_id', 'in', tasks_sudo.ids), ('predecessor_id', 'in', tasks_sudo.ids)])
        return Network(nodes, [
            (link.predecessor_id.id, link.successor_id.id, link.link_type, link.lag)
            for link in links]), {task.id: task for task in tasks_sudo}

    @api.model
    def _reschedule_place(self, node, old, new):
        """Pone la tarea movida donde se soltó.

        Mover la barra (misma duración) conserva sus días hábiles; alargarla o
        acortarla los cambia. Un día no hábil pasa al siguiente.
        """
        calendar = node.calendar
        if calendar is None:
            node.start, node.end = new
            return
        moved = not old[0] or not old[1] or new[1] - new[0] == old[1] - old[0]
        start, end = self._schedule_day_range(calendar, *new)
        node.start = calendar.on_or_after(start)
        if (moved and node.days is not None) or (node.days == 0 and end <= node.start):
            node.end = calendar.finish(node.start, node.days)
            return
        node.end = max(calendar.on_or_after(end), node.start)
        node.days = calendar.count(node.start, node.end)

    @api.model
    def _reschedule_finish(self, network, groups):
        """Fin programado: lo más tarde que termina el cronograma."""
        ends = [node.end for node in network.nodes.values() if node.end and node.group in groups]
        return max(ends) if ends and len({type(end) for end in ends}) == 1 else None

    # ------------------------------------------------------------------
    # Guardar
    # ------------------------------------------------------------------
    @api.model
    def _reschedule(self, wanted, chain, field_map, result, placed=None, notice='', title=''):
        """Mueve las tareas de ``wanted`` (``{id: (inicio, fin)}``, instantes)
        y lo que arrastran.

        :param placed: ``{id: (primer día, último día, días)}`` ya calculados,
            de lo que se escribió en la grilla (CR-179).
        :param notice: aviso que va antes del resultado.
        :param title: qué cambió, si no fueron solo las fechas.
        """
        start_field, end_field = field_map['date_start'], field_map['date_end']
        tasks = self.env['project.task'].browse(list(wanted))
        network, by_id = self._reschedule_network(tasks, field_map)
        if network.order() is None:
            raise UserError(_("Las dependencias forman un círculo: no se pueden calcular las "
                              "fechas."))
        nodes = network.nodes
        titles = [task_id for task_id in wanted if nodes[task_id].is_summary]
        changed = [task_id for task_id in wanted if task_id not in titles]
        for task_id in titles:
            result['warnings'].append(_(
                "Las fechas del título «%s» salen de sus tareas.", by_id[task_id].name))
        before = {node.id: (node.start, node.end, node.days) for node in nodes.values()}
        groups = {nodes[task_id].group for task_id in changed}
        finish = self._reschedule_finish(network, groups)
        guard = self._reschedule_guard(network, by_id, changed)
        for task_id in changed:
            task = by_id[task_id]
            if task_id in (placed or {}):
                node = nodes[task_id]
                node.start, node.end, node.days = placed[task_id]
                continue
            self._reschedule_place(
                nodes[task_id], (task[start_field], task[end_field]), wanted[task_id])
        moved, summaries, conflicts = network.push(changed, chain, guard)
        self._reschedule_check(network, by_id, before, changed, result)
        finish_after = self._reschedule_finish(network, groups)

        written = [node_id for node_id in changed + moved + summaries
                   if before[node_id] != (nodes[node_id].start, nodes[node_id].end,
                                          nodes[node_id].days)
                   or node_id in changed]
        records = self.env['project.task'].browse(written)
        forbidden = records - records._filtered_access('write')
        if forbidden:
            # sudo: se nombran las que impiden guardar.
            raise AccessError(_(
                "No se guardó ningún cambio: no tiene permiso para mover estas tareas: %s",
                ', '.join(forbidden.sudo().mapped('name'))))

        undo = []
        for node_id in written:
            node, task = nodes[node_id], by_id[node_id]
            old = {'start': self._iso(task[start_field]), 'end': self._iso(task[end_field]),
                   'days': task.gantt_fixed_days}
            values = self._reschedule_values(node, task, field_map)
            context = {KEEP_DAYS: node.calendar is not None}
            if node.calendar is not None:
                # Un solo mensaje por acción, en el proyecto.
                context['mail_notrack'] = True
            record = self.env['project.task'].browse(node_id)
            record.with_context(**context).write(values)
            undo.append({'id': node_id, 'before': old, 'after': {
                'start': self._iso(record[start_field]), 'end': self._iso(record[end_field]),
                'days': record.gantt_fixed_days}})
            result['rescheduled'].append({
                'id': node_id, 'start': self._iso(record[start_field]),
                'end': self._iso(record[end_field]), 'days': record.gantt_work_days,
                'pushed': node_id in moved})
        # Un título no se arrastra: la pantalla lo devuelve a su lugar.
        for task_id in titles:
            if task_id not in written:
                task = by_id[task_id]
                result['rescheduled'].append({
                    'id': task_id, 'start': self._iso(task[start_field]),
                    'end': self._iso(task[end_field]), 'days': task.gantt_work_days,
                    'pushed': False})
        result['warnings'] += [
            self._reschedule_conflict_text(by_id[task_id], by_id[source])
            for task_id, source in conflicts]
        titles_moved = [node_id for node_id in summaries if node_id in written]
        self._reschedule_message(
            result, chain, [by_id[task_id] for task_id in changed], len(moved),
            len(titles_moved), finish, finish_after, undo, notice=notice, title=title)
        self._reschedule_done(network, by_id, before, written, result)

    @api.model
    def _reschedule_values(self, node, task, field_map):
        """Valores del ORM de una tarea calculada."""
        if node.calendar is None:
            return {field_map['date_start']: node.start, field_map['date_end']: node.end}
        calendar = node.calendar
        values = {field_map['date_start']: calendar.to_datetime(node.start, False),
                  field_map['date_end']: calendar.to_datetime(node.end, bool(node.days))}
        if not node.is_summary and (task.gantt_fixed_days >= 0 or node.days == 0):
            values['gantt_fixed_days'] = node.days
        return values

    @api.model
    def _reschedule_message(self, result, chain, tasks, moved, titles, finish, finish_after, undo,
                            notice='', title=''):
        """Texto de la barra de «Encadenar» y lo que necesita «Deshacer»."""
        if not undo:
            return
        with_days = any(
            task.project_id._gantt_work_calendar() is not None for task in tasks)
        if not with_days and not moved:
            return
        if chain and (moved or titles):
            text = _("Encadenar movió %(tasks)s %(task_word)s y %(titles)s %(title_word)s.",
                     tasks=moved, task_word=_("tarea") if moved == 1 else _("tareas"),
                     titles=titles, title_word=_("título") if titles == 1 else _("títulos"))
        elif title:
            # Se movieron varias a la vez: el título ya dice qué se hizo.
            text = ''
        else:
            text = _("Se guardó la fecha de la tarea.") if not titles else _(
                "Se guardó la fecha de la tarea y de %(titles)s %(title_word)s.",
                titles=titles, title_word=_("título") if titles == 1 else _("títulos"))
        if finish and finish_after and finish != finish_after:
            text = ' '.join(filter(None, [text, _(
                "Fin programado: %(before)s → %(after)s.",
                before=self._reschedule_day_text(finish),
                after=self._reschedule_day_text(finish_after))]))
        text = ' '.join(filter(None, [notice, text]))
        result['chain'] = {'text': text, 'tasks': moved, 'titles': titles, 'undo': undo}
        names = ', '.join('«%s»' % task.name for task in tasks[:3])
        for project in self.env['project.project'].browse(
                list({task.project_id.id for task in tasks})):
            self._reschedule_log(project, ('%s %s' % (title, text)).strip() if title else _(
                "Cambio de fechas de %(names)s. %(text)s", names=names, text=text))

    @api.model
    def _reschedule_day_text(self, value):
        if hasattr(value, 'hour'):
            value = self._to_date(self._iso(value))
        return value.strftime('%d/%m/%Y')

    # ------------------------------------------------------------------
    # Deshacer
    # ------------------------------------------------------------------
    @api.model
    def undo_changes(self, changes):
        """Devuelve las tareas a sus fechas y días anteriores, y a sus
        dependencias si cambiaron en la grilla, en una sola operación. Si otra persona cambió alguna después, no deshace."""
        self._check_gantt_access()
        field_map = self.env['al.gantt.field.map'].get_map()
        start_field, end_field = field_map['date_start'], field_map['date_end']
        if not start_field or not end_field or not changes:
            return {'ok': True, 'rescheduled': [], 'warnings': []}
        by_id = {int(change['id']): change for change in changes}
        tasks = self.env['project.task'].browse(self._normalize_ids(list(by_id))).exists()
        self._check_writable(tasks)
        tasks.lock_for_update()
        other = tasks.filtered(lambda task: (
            self._iso(task[start_field]), self._iso(task[end_field])) != (
                by_id[task.id]['after']['start'], by_id[task.id]['after']['end'])
            or 'links' in by_id[task.id]
            and sorted(self._links_snapshot(task)) != sorted(by_id[task.id]['links']['after']))
        if other or len(tasks) != len(by_id):
            raise UserError(_(
                "No se puede deshacer: alguien cambió después estas tareas: %s.",
                ', '.join(other.mapped('name')) or _("una fue eliminada")))
        rescheduled = []
        for task in tasks:
            before = by_id[task.id]['before']
            if 'links' in by_id[task.id]:
                self._write_links(
                    task, self.env['al.gantt.link'].search([('successor_id', '=', task.id)]),
                    {int(source): (kind, int(lag))
                     for source, kind, lag in by_id[task.id]['links']['before']})
            calendar = task.project_id._gantt_work_calendar() if task.project_id else None
            values = {
                start_field: self._parse_datetime(before['start'], _("fecha de inicio")),
                end_field: self._parse_datetime(before['end'], _("fecha de fin"))}
            if calendar is not None:
                values['gantt_fixed_days'] = int(before['days'])
            task.with_context(**{KEEP_DAYS: calendar is not None,
                                 'mail_notrack': calendar is not None}).write(values)
            rescheduled.append({
                'id': task.id, 'start': self._iso(task[start_field]),
                'end': self._iso(task[end_field]), 'days': task.gantt_work_days,
                'pushed': False})
        for project in tasks.project_id:
            self._reschedule_log(project, _(
                "Se deshizo el último cambio de fechas: %s tareas volvieron a su lugar.",
                len(tasks.filtered(lambda task, project=project: task.project_id == project))))
        return {'ok': True, 'rescheduled': rescheduled, 'warnings': []}
