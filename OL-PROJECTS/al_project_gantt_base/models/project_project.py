# -*- coding: utf-8 -*-
"""Fachada pública del servicio de datos.

Las UIs llaman siempre a ``project.project.get_gantt_data`` (un modelo con ACL
propia y reglas de registro), nunca al ``AbstractModel`` interno.
"""
from odoo import api, fields, models


class ProjectProject(models.Model):
    _inherit = 'project.project'

    gantt_task_count = fields.Integer(
        string='Tareas planificadas',
        compute='_compute_gantt_task_count',
        help="Tareas del proyecto que tienen fecha y, por tanto, se pueden "
             "dibujar en el diagrama de Gantt.",
    )

    def _compute_gantt_task_count(self):
        field_map = self.env['al.gantt.field.map'].get_map()
        end_field = field_map['date_end']
        if not end_field:
            self.gantt_task_count = 0
            return
        counts = dict(self.env['project.task']._read_group(
            [('project_id', 'in', self.ids), (end_field, '!=', False)],
            groupby=['project_id'],
            aggregates=['__count'],
        ))
        for project in self:
            project.gantt_task_count = counts.get(project, 0)

    @api.model
    def get_gantt_data(self, project_ids=None, options=None):
        """Punto de entrada RPC de lectura. Ver ``al.gantt.data.get_data``."""
        return self.env['al.gantt.data'].get_data(project_ids=project_ids, options=options)

    @api.model
    def apply_gantt_changes(self, changeset=None):
        """Punto de entrada RPC de escritura. Ver ``al.gantt.data.apply_changes``."""
        return self.env['al.gantt.data'].apply_changes(changeset=changeset)

    @api.model
    def undo_gantt_changes(self, changes):
        """«Deshacer» del último cambio de fechas. Ver
        ``al.gantt.data.undo_changes``."""
        return self.env['al.gantt.data'].undo_changes(changes)

    @api.model
    def edit_gantt_cell(self, task_id, field, value, seen=None, chain=True):
        """Edición en la grilla. Ver ``al.gantt.data.edit_cell``."""
        return self.env['al.gantt.data'].edit_cell(task_id, field, value, seen, chain)

    # ------------------------------------------------------------------
    # Proyectos con que abre el Gantt (común a backend y sitio web)
    # ------------------------------------------------------------------
    @api.model
    def get_gantt_default_project_ids(self):
        """Proyectos con que abre el Gantt: los que el usuario eligió la
        última vez (los que aún puede ver y siguen activos); si no eligió
        ninguno, el proyecto con la tarea modificada más reciente; si no hay
        tareas, el último proyecto modificado. Nunca todos: con decenas de
        proyectos el diagrama y la barra no se leían."""
        # La preferencia es del propio usuario; se filtra con sus permisos.
        saved = self.search([('id', 'in', self.env.user.al_gantt_project_ids.ids)])
        if saved:
            return saved.ids
        task = self.env['project.task'].search(
            [('project_id', '!=', False), ('project_id.active', '=', True)],
            order='write_date desc, id desc', limit=1)
        if task:
            return task.project_id.ids
        return self.search([], order='write_date desc, id desc', limit=1).ids

    @api.model
    def set_gantt_project_ids(self, project_ids):
        """Guarda los proyectos elegidos en el Gantt como preferencia del
        usuario."""
        projects = self.search([('id', 'in', [int(i) for i in project_ids or []])])
        # sudo: es una preferencia del propio usuario; puede no tener permiso
        # de escribir en su ficha. Solo se guardan proyectos que puede ver.
        user_sudo = self.env.user.sudo()
        user_sudo.al_gantt_project_ids = [(6, 0, projects.ids)]
        return projects.ids

    # ------------------------------------------------------------------
    # Cómo dejó cada usuario la pantalla (paquete 23, CR-178)
    # ------------------------------------------------------------------
    @api.model
    def get_gantt_view(self, screen):
        """Preferencias del usuario en una pantalla del Gantt."""
        return (self.env.user.al_gantt_view or {}).get(screen) or {}

    @api.model
    def set_gantt_view(self, screen, values):
        """Guarda ``values`` (las claves que cambian); con ``None``, vuelve a
        la vista de fábrica."""
        view = dict(self.env.user.al_gantt_view or {})
        if values is None:
            view.pop(screen, None)
        else:
            view[screen] = {**(view.get(screen) or {}), **values}
        # sudo: es una preferencia del propio usuario; puede no tener permiso
        # de escribir en su ficha.
        self.env.user.sudo().al_gantt_view = view
        return view.get(screen) or {}

    # ------------------------------------------------------------------
    # Días hábiles y dependencias (paquete 20)
    # ------------------------------------------------------------------
    def _gantt_work_calendar(self):
        """Días hábiles con que se calculan las fechas de este proyecto
        (``tools.schedule_engine.WorkDays``). Punto de extensión: sin
        calendario (``None``) el Gantt trabaja en tiempo natural."""
        self.ensure_one()
        return None

    def _inverse_allow_task_dependencies(self):
        super()._inverse_allow_task_dependencies()
        # Odoo pone «En espera» toda tarea con una predecesora abierta: las que
        # pueden empezar por su tipo o su traslape vuelven a «En curso».
        waiting = self.env['project.task'].search([
            ('project_id', 'in', self.filtered('allow_task_dependencies').ids),
            ('state', '=', '04_waiting_normal')])
        waiting.filtered(lambda task: not task.is_blocked_by_dependences()).state = \
            '01_in_progress'
