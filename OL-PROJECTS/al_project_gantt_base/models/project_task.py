# -*- coding: utf-8 -*-
"""La tarea en el Gantt: dependencias con tipo y desfase, días hábiles y N° de
MS Project (paquete 20, CR-159)."""
from odoo import api, fields, models
from odoo.addons.project.models.project_task import CLOSED_STATES

from .gantt_link import SYNC

#: Marca de contexto: el cálculo escribe fechas y días a la vez.
KEEP_DAYS = 'al_gantt_keep_days'


class ProjectTask(models.Model):
    _inherit = 'project.task'

    gantt_link_ids = fields.One2many(
        'al.gantt.link', 'successor_id', string='Dependencias', copy=False,
        help='Predecesoras de la tarea con su tipo y su desfase.')
    gantt_number = fields.Integer(
        string='N° de Project', readonly=True, copy=False, index='btree_not_null',
        help='Número de la fila en el archivo de MS Project del que vino la tarea.')
    # -1: sin días propios; se cuentan entre el inicio y el fin.
    gantt_fixed_days = fields.Integer(string='Días guardados', default=-1)
    gantt_work_days = fields.Integer(
        string='Días (hábiles)', compute='_compute_gantt_work_days',
        inverse='_inverse_gantt_work_days',
        help='Días hábiles de la tarea con el calendario del proyecto. 0 es un hito.')

    # ------------------------------------------------------------------
    # Días hábiles
    # ------------------------------------------------------------------
    @api.model
    def _gantt_date_fields(self):
        """(campo de inicio, campo de fin) de las tareas en esta base."""
        field_map = self.env['al.gantt.field.map'].get_map()
        return field_map['date_start'] or None, field_map['date_end'] or None

    def _gantt_count_days(self):
        """Días entre el inicio y el fin, contados con el calendario del
        proyecto (sin él, días corridos)."""
        self.ensure_one()
        start_field, end_field = self._gantt_date_fields()
        start = self[start_field] if start_field else False
        end = self[end_field] if end_field else False
        if not start or not end:
            return 0
        if start == end:
            return 0
        calendar = self.project_id._gantt_work_calendar() if self.project_id else None
        if calendar is None:
            return max((end.date() - start.date()).days + 1, 1)
        return max(calendar.count(calendar.to_day(start), calendar.to_day(end)), 1)

    @api.depends(lambda self: [
        'gantt_fixed_days', 'project_id', 'date_deadline',
        *(['planned_date_begin'] if 'planned_date_begin' in self._fields else [])])
    def _compute_gantt_work_days(self):
        for task in self:
            task.gantt_work_days = task.gantt_fixed_days if task.gantt_fixed_days >= 0 \
                else task._gantt_count_days()

    def _inverse_gantt_work_days(self):
        """Los días escritos mandan sobre el fin de la tarea."""
        start_field, end_field = self._gantt_date_fields()
        for task in self:
            days = max(task.gantt_work_days, 0)
            vals = {'gantt_fixed_days': days}
            calendar = task.project_id._gantt_work_calendar() if task.project_id else None
            if calendar is not None and start_field and end_field and task[start_field]:
                start = calendar.on_or_after(calendar.to_day(task[start_field]))
                vals[start_field] = calendar.to_datetime(start, False)
                vals[end_field] = calendar.to_datetime(calendar.finish(start, days), days > 0)
            task.with_context(**{KEEP_DAYS: True}).write(vals)

    # ------------------------------------------------------------------
    # Estado «En espera»
    # ------------------------------------------------------------------
    def _gantt_start_blockers(self):
        """Predecesoras que impiden empezar la tarea: fin a comienzo con
        desfase 0 o positivo. Las que se traslapan o van de comienzo a comienzo,
        fin a fin o comienzo a fin no la dejan «En espera». Única regla: la usan
        el cálculo del estado y ``is_blocked_by_dependences``."""
        self.ensure_one()
        # sudo: el estado no depende de qué predecesoras puede ver el usuario.
        free = {link.predecessor_id._origin.id or link.predecessor_id.id
                for link in self.sudo().gantt_link_ids if not link._blocks_start()}
        return self.depend_on_ids.filtered(lambda task: (task._origin.id or task.id) not in free)

    def is_blocked_by_dependences(self):
        return super().is_blocked_by_dependences() and any(
            task.state not in CLOSED_STATES for task in self._gantt_start_blockers())

    @api.depends('gantt_link_ids.link_type', 'gantt_link_ids.lag', 'gantt_link_ids.predecessor_id')
    def _compute_state(self):
        super()._compute_state()
        for task in self:
            if task.state == '04_waiting_normal' and not task.is_blocked_by_dependences():
                task.state = '01_in_progress'

    # ------------------------------------------------------------------
    # Sincronía con «Bloqueada por»
    # ------------------------------------------------------------------
    def _gantt_sync_links(self):
        """Las filas de ``al.gantt.link`` siguen a ``depend_on_ids``: crea las
        que faltan (fin a comienzo, sin desfase) y borra las que sobran."""
        # sudo: quien escribió la tarea ya pasó sus permisos; las filas son el
        # reflejo del campo nativo, también con predecesoras que no ve.
        tasks_sudo = self.sudo().with_context(active_test=False, **{SYNC: True})
        Link_sudo = tasks_sudo.env['al.gantt.link']
        existing = {}
        for link in Link_sudo.search([('successor_id', 'in', tasks_sudo.ids)]):
            existing.setdefault(link.successor_id.id, {})[link.predecessor_id.id] = link
        missing, extra = [], Link_sudo
        tasks_sudo.invalidate_recordset(['depend_on_ids'])
        for task in tasks_sudo:
            rows, wanted = existing.get(task.id, {}), set(task.depend_on_ids.ids)
            missing += [{'predecessor_id': source, 'successor_id': task.id}
                        for source in task.depend_on_ids.ids if source not in rows]
            for source, link in rows.items():
                if source not in wanted:
                    extra |= link
        extra.unlink()
        Link_sudo.create(missing)

    @api.model_create_multi
    def create(self, vals_list):
        tasks = super().create(vals_list)
        if not self.env.context.get(SYNC):
            for task, vals in zip(tasks, vals_list):
                if vals.get('depend_on_ids'):
                    task._gantt_sync_links()
                if vals.get('dependent_ids'):
                    task.with_context(active_test=False).dependent_ids._gantt_sync_links()
        return tasks

    def write(self, vals):
        sync = not self.env.context.get(SYNC)
        blocked = self.with_context(active_test=False).dependent_ids \
            if sync and 'dependent_ids' in vals else self.browse()
        result = super().write(vals)
        if sync and 'depend_on_ids' in vals:
            self._gantt_sync_links()
        if sync and 'dependent_ids' in vals:
            (blocked | self.with_context(active_test=False).dependent_ids)._gantt_sync_links()
        if not self.env.context.get(KEEP_DAYS) and not {
                'gantt_fixed_days', 'gantt_work_days'} & set(vals) \
                and set(self._gantt_date_fields()) & set(vals):
            # Fechas cambiadas por otra pantalla: sus días son los nuevos.
            for task in self.filtered(lambda t: t.gantt_fixed_days >= 0):
                days = task._gantt_count_days()
                if days != task.gantt_fixed_days:
                    task.with_context(**{KEEP_DAYS: True}).gantt_fixed_days = days
        return result

    # ------------------------------------------------------------------
    # Copias
    # ------------------------------------------------------------------
    def copy_data(self, default=None):
        """Al duplicar la obra, las tareas conservan su N° de Project; una
        tarea duplicada suelta ya no es una fila del archivo."""
        vals_list = super().copy_data(default=default)
        if self.env.context.get('copy_project') or self.env.context.get('copy_from_template'):
            for task, vals in zip(self, vals_list):
                if task.gantt_number:
                    vals['gantt_number'] = task.gantt_number
        return vals_list

    def _resolve_copied_dependencies(self, copied_tasks):
        """La copia conserva el tipo y el desfase: Odoo solo rehace el par."""
        super()._resolve_copied_dependencies(copied_tasks)
        mapping, _dependencies = self._create_task_mapping(copied_tasks)
        if not mapping:
            return
        # sudo: se copian datos de dependencias que Odoo acaba de rehacer.
        Link_sudo = self.env['al.gantt.link'].sudo()
        originals = Link_sudo.search([
            '|', ('successor_id', 'in', list(mapping)), ('predecessor_id', 'in', list(mapping)),
            '|', ('link_type', '!=', 'FS'), ('lag', '!=', 0)])
        if not originals:
            return

        def copied(task):
            return mapping[task.id].id if task.id in mapping else task.id
        wanted = {(copied(link.predecessor_id), copied(link.successor_id)):
                  (link.link_type, link.lag) for link in originals}
        copies = Link_sudo.search([('successor_id', 'in', [pair[1] for pair in wanted])])
        for link in copies - originals:
            kind = wanted.get((link.predecessor_id.id, link.successor_id.id))
            if kind and kind != (link.link_type, link.lag):
                link.write({'link_type': kind[0], 'lag': kind[1]})
