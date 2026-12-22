# -*- coding: utf-8 -*-
"""Edición en la grilla: días, inicio, fin y predecesoras de una tarea (paquete
23, CR-179).

No agrega reglas de cálculo: traduce lo escrito a días hábiles o a dependencias y
llama a «Encadenar» (``gantt_reschedule``). Lo que el usuario tiene que corregir
vuelve como ``{'error': texto}``, para mostrarlo en la misma celda."""
from odoo import _, api, fields, models
from odoo.addons.project.models.project_task import CLOSED_STATES

from ..tools.pred_notation import NotationError, parse_predecessors

#: Tope de los días que se escriben: el calendario se recorre día por día.
MAX_DAYS = 3650


class GanttCells(models.AbstractModel):
    _inherit = 'al.gantt.data'

    # ------------------------------------------------------------------
    # Puntos de extensión
    # ------------------------------------------------------------------
    @api.model
    def _cell_locks(self, tasks):
        """``{id: motivo}`` de las tareas cuya fila no se edita."""
        locks = {}
        writable = tasks._filtered_access('write')
        # sudo: solo para saber cuáles tienen tareas debajo.
        titles = tasks.browse(self.env['project.task'].sudo().search(
            [('parent_id', 'in', tasks.ids)]).parent_id.ids)
        for task in tasks:
            if task in titles:
                locks[task.id] = _("Las fechas de un título salen de sus tareas.")
            elif task.state in CLOSED_STATES:
                locks[task.id] = _("La tarea está terminada o cancelada.")
            elif task not in writable:
                locks[task.id] = _("No tiene permiso para cambiar esta tarea.")
        return locks

    @api.model
    def _cell_schedule_domain(self, task):
        """Las tareas que se nombran por su N° en las predecesoras de ``task``."""
        return [('project_id', '=', task.project_id.id), ('gantt_number', '>', 0)]

    # ------------------------------------------------------------------
    # Punto de entrada
    # ------------------------------------------------------------------
    @api.model
    def edit_cell(self, task_id, field, value, seen=None, chain=True):
        """Guarda una celda de la grilla.

        :param field: ``days``, ``start``, ``end`` o ``preds``.
        :param value: días, fecha ``AAAA-MM-DD`` o texto de predecesoras.
        :param seen: ``{'start', 'end', 'preds'}`` que mostraba la pantalla.
        :return: el de ``apply_changes``, ``{'error': texto}`` o
            ``{'conflict': texto}``.
        """
        self._check_gantt_access()
        task = self.env['project.task'].browse(int(task_id)).exists()
        if not task:
            return {'conflict': _("La tarea ya no existe.")}
        task.check_access('read')
        reason = self._cell_locks(task).get(task.id)
        if reason:
            return {'error': reason}
        self._check_writable(task)
        field_map = self.env['al.gantt.field.map'].get_map()
        start_field, end_field = field_map['date_start'], field_map['date_end']
        calendar = task.project_id._gantt_work_calendar() if task.project_id else None
        if calendar is None or not start_field or not end_field:
            return {'error': _("El proyecto no trabaja con días hábiles: mueva la barra.")}
        task.lock_for_update()
        if seen and any(seen[key] != current for key, current in {
                'start': self._iso(task[start_field]), 'end': self._iso(task[end_field]),
                'preds': self._cell_preds_text(task)}.items() if key in seen):
            return {'conflict': _("Otra persona cambió esta tarea después de abrir la pantalla.")}
        result = {'ok': True, 'updated': [task.id], 'rescheduled': [], 'warnings': []}
        if field == 'preds':
            error = self._cell_write_preds(task, value, chain, field_map, calendar, result)
        else:
            error = self._cell_write_dates(task, field, value, chain, field_map, calendar, result)
        return {'error': error} if error else result

    # ------------------------------------------------------------------
    # Días, inicio y fin
    # ------------------------------------------------------------------
    @api.model
    def _cell_dates(self, calendar, start, end, days, field, value):
        """``(inicio, fin, días, aviso, error)`` con lo escrito en la celda.
        ``days`` 0 es un hito: una sola fecha."""
        failed = (None, None, None, None)
        if field == 'days':
            text = str(value or '').strip()
            if not text.isdigit() or int(text) > MAX_DAYS:
                return *failed, _("Escriba los días hábiles con un número entero; 0 es un hito.")
            if not start:
                return *failed, _("Escriba primero el inicio.")
            days = int(text)
            start = calendar.on_or_after(start)
            return start, calendar.finish(start, days), days, '', None
        try:
            wanted = fields.Date.to_date(value)
        except (TypeError, ValueError):
            wanted = None
        if not wanted:
            return *failed, _("Escriba una fecha.")
        day = calendar.on_or_after(wanted)
        notice = '' if day == wanted else _(
            "El %(day)s no es laborable: pasó al %(next)s.",
            day=wanted.strftime('%d/%m/%Y'), next=day.strftime('%d/%m/%Y'))
        if field == 'start' or days == 0 or not start:
            days = max(days, 0) if start and end else 1
            return day, calendar.finish(day, days), days, notice, None
        if day < start:
            return *failed, _("El fin no puede ser anterior al inicio.")
        start = calendar.on_or_after(start)
        return start, day, calendar.count(start, day), notice, None

    @api.model
    def _cell_write_dates(self, task, field, value, chain, field_map, calendar, result):
        start, end = task[field_map['date_start']], task[field_map['date_end']]
        first = last = None
        if start and end:
            first, last = self._schedule_day_range(calendar, start, end)
        elif start:
            first = calendar.to_day(start)
        placed = self._cell_dates(calendar, first, last, task.gantt_work_days, field, value)
        if placed[4]:
            return placed[4]
        if placed[:3] == (first, last, task.gantt_work_days):
            return None
        self._reschedule(
            {task.id: (start, end)}, chain, field_map, result,
            placed={task.id: placed[:3]}, notice=placed[3])
        return None

    # ------------------------------------------------------------------
    # Predecesoras
    # ------------------------------------------------------------------
    @api.model
    def _cell_links(self, tasks):
        """Las dependencias que la celda muestra: las que el usuario ve y cuya
        predecesora tiene N°. Las demás se conservan."""
        return self.env['al.gantt.link'].search([('successor_id', 'in', tasks.ids)]).filtered(
            lambda link: link.predecessor_id.gantt_number)

    @api.model
    def _cell_preds_text(self, task):
        return self._cell_preds_texts(task).get(task.id, '')

    @api.model
    def _cell_preds_texts(self, tasks):
        """``{id: «20FC+12;23CC»}``: también las predecesoras que un filtro
        oculta en la pantalla."""
        texts = {}
        for link in self._cell_links(tasks):
            texts.setdefault(link.successor_id.id, []).append(link.short_name)
        return {task_id: ';'.join(names) for task_id, names in texts.items()}

    @api.model
    def _links_snapshot(self, task):
        return [[link.predecessor_id.id, link.link_type, link.lag]
                for link in self.env['al.gantt.link'].search([('successor_id', '=', task.id)])]

    @api.model
    def _write_links(self, task, current, wanted):
        """Deja ``wanted`` (``{predecesora: (tipo, desfase)}``) en lugar de
        ``current`` (filas de ``al.gantt.link``)."""
        current.filtered(lambda link: link.predecessor_id.id not in wanted).unlink()
        kept = {link.predecessor_id.id: link for link in current.exists()}
        for source, (kind, lag) in wanted.items():
            link = kept.get(source)
            if not link:
                self.env['al.gantt.link'].create({
                    'predecessor_id': source, 'successor_id': task.id,
                    'link_type': kind, 'lag': lag})
            elif (link.link_type, link.lag) != (kind, lag):
                link.write({'link_type': kind, 'lag': lag})
        self.env.flush_all()

    @api.model
    def _cell_circle(self, task, sources, field_map):
        """El círculo que formarían las predecesoras ``sources``, como lista de
        tareas que empieza y termina en ``task``."""
        network, by_id = self._reschedule_network(task, field_map)
        nodes = network.nodes
        for source in sources:
            origin, queue = {source: None}, [source]
            for node_id in queue:
                if node_id == task.id:
                    path = []
                    while node_id is not None:
                        path.append(by_id[node_id])
                        node_id = origin[node_id]
                    return path + [by_id[task.id]]
                node = nodes.get(node_id)
                if node is None:
                    continue
                needs = node.children if node.is_summary else [
                    pred[0] for pred in network.inherited_preds(node)]
                for need in needs:
                    if need not in origin:
                        origin[need] = node_id
                        queue.append(need)
        return None

    @api.model
    def _cell_write_preds(self, task, value, chain, field_map, calendar, result):
        try:
            items = parse_predecessors(value)
        except NotationError as error:
            return _("No se entiende «%s». Ejemplo: 20FC+12.", error.args[0])
        numbered = {row.gantt_number: row for row in self.env['project.task'].search(
            self._cell_schedule_domain(task) + [
                ('gantt_number', 'in', [item[0] for item in items])])}
        wanted = {}
        for number, kind, lag in items:
            source = numbered.get(number)
            if number == task.gantt_number and task.gantt_number or source == task:
                return _("Una tarea no puede depender de sí misma.")
            if not source:
                return _("No existe la tarea N° %s en este cronograma.", number)
            if source.id in wanted:
                return _("La tarea N° %s está dos veces.", number)
            wanted[source.id] = (kind, lag)
        links = self._cell_links(task)
        if {link.predecessor_id.id: (link.link_type, link.lag) for link in links} == wanted:
            return None
        new = [source for source in wanted if source not in links.predecessor_id.ids]
        circle = new and self._cell_circle(task, new, field_map)
        if circle:
            return _("Esta dependencia forma un círculo: %s.", ' → '.join(
                str(row.gantt_number or row.name) for row in circle))
        before, text = self._links_snapshot(task), self._cell_preds_text(task)
        self._write_links(task, links, wanted)
        change = _("Predecesoras de «%(task)s»: %(before)s → %(after)s.", task=task.name,
                   before=text or '—', after=self._cell_preds_text(task) or '—')
        required = self._cell_required_starts(task, field_map).get(task.id)
        start, end = task[field_map['date_start']], task[field_map['date_end']]
        if required and chain:
            days = task.gantt_work_days
            self._reschedule(
                {task.id: (start, end)}, True, field_map, result,
                placed={task.id: (required, calendar.finish(required, days), days)},
                title=change)
        else:
            dates = {'start': self._iso(start), 'end': self._iso(end),
                     'days': task.gantt_fixed_days}
            notice = _("La tarea conserva sus fechas: para cumplir debería empezar el %s.",
                       required.strftime('%d/%m/%Y')) if required else ''
            result['chain'] = {
                'text': ' '.join(filter(None, [change, notice])), 'tasks': 0, 'titles': 0,
                'undo': [{'id': task.id, 'before': dates, 'after': dict(dates)}]}
            self._reschedule_log(task.project_id, result['chain']['text'])
        for item in result['chain']['undo']:
            if item['id'] == task.id:
                item['links'] = {'before': before, 'after': self._links_snapshot(task)}
        return None

    @api.model
    def _cell_required_starts(self, tasks, field_map=None):
        """``{id: fecha}`` de las tareas abiertas que empiezan antes de lo que
        piden sus predecesoras (se guardaron sin «Encadenar»)."""
        field_map = field_map or self.env['al.gantt.field.map'].get_map()
        if not tasks or not field_map['date_start'] or not field_map['date_end']:
            return {}
        network, _by_id = self._reschedule_network(tasks, field_map)
        result = {}
        for task_id in tasks.ids:
            node = network.nodes[task_id]
            if node.calendar is None or node.is_summary or node.closed or node.locked \
                    or not node.start or not node.end:
                continue
            starts = [node.required_start(kind, lag, network.nodes[source])
                      for source, kind, lag in network.inherited_preds(node)
                      if network.nodes[source].start and network.nodes[source].end]
            if starts and max(starts) > node.start:
                result[task_id] = max(starts)
        return result
