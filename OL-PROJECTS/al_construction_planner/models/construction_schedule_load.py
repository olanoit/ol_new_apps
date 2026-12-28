# -*- coding: utf-8 -*-
"""Cronograma de MS Project cargado en una obra (paquete 20, CR-160): las tareas
que creó cada carga, para distinguirlas de las demás y poder reemplazarlas."""
import base64
from datetime import date

from markupsafe import Markup, escape

from odoo import api, fields, models
from odoo.exceptions import UserError
from odoo.tools import SQL

from odoo.addons.al_project_gantt_base.models.project_task import KEEP_DAYS

#: Contexto de las tareas que nacen de una carga: sin avisos ni seguidores.
QUIET = {'mail_create_nosubscribe': True, 'mail_create_nolog': True, 'mail_notrack': True,
         'tracking_disable': True, 'mail_auto_subscribe_no_notify': True}


class ConstructionScheduleLoad(models.Model):
    _name = 'construction.schedule.load'
    _description = 'Carga del cronograma de Project'
    _order = 'id desc'

    project_id = fields.Many2one(
        'project.project', string='Obra', required=True, ondelete='cascade', index=True,
        readonly=True)
    company_id = fields.Many2one(related='project_id.company_id')
    active = fields.Boolean(default=True, help='Sin marcar: la reemplazó otra carga.')
    filename = fields.Char(string='Archivo', readonly=True)
    user_id = fields.Many2one('res.users', string='Cargado por', readonly=True,
                              default=lambda self: self.env.user)
    root_task_id = fields.Many2one('project.task', string='Tarea raíz', readonly=True,
                                   ondelete='set null')
    task_ids = fields.One2many(
        'project.task', 'construction_schedule_load_id', string='Tareas', readonly=True)
    # {id de la tarea: [inicio, fin]} como quedaron al cargar.
    loaded_dates = fields.Json(string='Fechas del archivo', readonly=True)

    @api.depends('filename', 'create_date')
    def _compute_display_name(self):
        for load in self:
            load.display_name = '%s · %s' % (
                load.filename or self.env._('Cronograma de Project'),
                fields.Datetime.context_timestamp(load, load.create_date).strftime('%d/%m/%Y')
                if load.create_date else '')

    def _changed_tasks(self):
        """Tareas que cambiaron de fecha en Odoo desde la carga."""
        self.ensure_one()
        start_field, end_field = self.env['project.task']._gantt_date_fields()
        loaded = self.loaded_dates or {}
        return self.task_ids.filtered(
            lambda task: str(task.id) in loaded and loaded[str(task.id)] != [
                fields.Datetime.to_string(task[name]) if name and task[name] else False
                for name in (start_field, end_field)])

    # ------------------------------------------------------------------
    # Cargar
    # ------------------------------------------------------------------
    @api.model
    def _load(self, project, data, filename, content=None):
        """Crea las tareas y dependencias de ``data``
        (``construction.schedule.file._read_book``) en la obra y reemplaza la carga
        anterior. Todo o nada: quien llama está en una sola transacción."""
        project.ensure_one()
        if data['errors']:
            raise UserError(self.env._('El archivo tiene errores: corríjalos en Project.'))
        # Dos cargas a la vez dejarían dos cronogramas.
        self.env.cr.execute(SQL(
            'SELECT id FROM project_project WHERE id = %s FOR UPDATE', project.id))
        previous = project._construction_schedule_load()
        if previous:
            previous._archive_for_new_load()
        # sudo: activar las dependencias es de la obra, que el planificador
        # puede no administrar (igual que al enviar la hoja).
        if not project.allow_task_dependencies:
            project.sudo().allow_task_dependencies = True
        # sudo: la carga es el registro de lo que hizo el usuario; se crea solo
        # por este camino.
        load = self.sudo().create({
            'project_id': project.id, 'filename': filename or self.env._('Cronograma'),
            'user_id': self.env.user.id}).with_env(self.env)
        tasks = self._create_tasks(project, data, load)
        self._create_links(data, tasks)
        start_field, end_field = self.env['project.task']._gantt_date_fields()
        load.sudo().write({
            'root_task_id': tasks[data['root'] or 0].id,
            'loaded_dates': {str(task.id): [
                fields.Datetime.to_string(task[name]) if name and task[name] else False
                for name in (start_field, end_field)] for task in tasks.values()}})
        load._post_message(data, content, previous)
        return load

    @api.model
    def _create_tasks(self, project, data, load):
        """{N° del archivo: tarea} (0: la raíz si el archivo no la trae)."""
        Task = self.env['project.task'].with_context(**QUIET, **{KEEP_DAYS: True})
        calendar = project._construction_work_days()
        start_field, end_field = Task._gantt_date_fields()

        def values(row, parent):
            milestone = not row['summary'] and not row['days']
            vals = {
                'name': row['name'], 'project_id': project.id, 'parent_id': parent,
                'user_ids': False, 'sequence': row['number'], 'gantt_number': row['number'],
                'gantt_fixed_days': -1 if row['summary'] else row['days'],
                'construction_schedule_load_id': load.id,
            }
            if 'sale_line_id' in Task._fields:
                vals['sale_line_id'] = False
            vals.update(Task._construction_project_values(row))
            if start_field and row['start']:
                vals[start_field] = calendar.to_datetime(date.fromisoformat(row['start']), False)
            if end_field and row['end']:
                vals[end_field] = calendar.to_datetime(
                    date.fromisoformat(row['end']), not milestone)
            return vals

        tasks, root = {}, data['root']
        if not root:
            summary = self.env['construction.schedule.file']._summary(data)
            tasks[0] = Task.create(values({
                'name': summary['root_name'], 'number': 0, 'summary': True, 'days': 0,
                'start': summary['start'], 'end': summary['end']}, False))
        pending = list(data['rows'])
        while pending:
            # De arriba abajo: las filas cuyo título ya existe, en un solo paso.
            ready = [row for row in pending if (
                row['number'] == root or (row['parent'] or root or 0) in tasks)]
            created = Task.create([values(
                row, False if row['number'] == root else tasks[row['parent'] or root or 0].id)
                for row in ready])
            tasks.update(zip([row['number'] for row in ready], created))
            done = {row['number'] for row in ready}
            pending = [row for row in pending if row['number'] not in done]
        return {number: task.with_env(self.env) for number, task in tasks.items()}

    @api.model
    def _create_links(self, data, tasks):
        return self.env['al.gantt.link'].with_context(**QUIET).create([
            {'predecessor_id': tasks[source].id, 'successor_id': tasks[row['number']].id,
             'link_type': kind, 'lag': lag}
            for row in data['rows'] for source, kind, lag in row['links']])

    def _post_message(self, data, content, previous):
        self.ensure_one()
        summary = self.env['construction.schedule.file']._summary(data)
        lines = [self.env._(
            '%(user)s cargó el cronograma de Project «%(file)s»: %(tasks)s tareas y %(links)s '
            'dependencias, del %(start)s al %(end)s.', user=self.env.user.name,
            file=self.filename, tasks=len(self.task_ids), links=summary['links'],
            start=date.fromisoformat(summary['start']).strftime('%d/%m/%Y'),
            end=date.fromisoformat(summary['end']).strftime('%d/%m/%Y'))]
        if previous:
            lines.append(self.env._(
                'Reemplaza el del %s, que queda archivado.', previous._loaded_day()))
        # sudo: el historial de la obra, que el planificador puede no
        # administrar; el mensaje va a su nombre y como nota (sin correos).
        self.project_id.sudo().message_post(
            body=Markup('<br/>').join(escape(line) for line in lines),
            author_id=self.env.user.partner_id.id, subtype_xmlid='mail.mt_note',
            attachments=[(self.filename, base64.b64decode(content))] if content else None)

    # ------------------------------------------------------------------
    # Segunda carga
    # ------------------------------------------------------------------
    def _loaded_day(self):
        self.ensure_one()
        return fields.Datetime.context_timestamp(self, self.create_date).strftime('%d/%m/%Y')

    def _check_replaceable(self):
        """Nombra las tareas con trabajo registrado: no se reemplazan."""
        self.ensure_one()
        used = self.task_ids._construction_schedule_in_use()
        if used:
            raise UserError(self.env._(
                'No se puede reemplazar el cronograma: estas tareas tienen horas registradas, '
                'documentos o avances: %s.', ', '.join(
                    '%s %s' % (task.gantt_number, task.name) for task in used[:10])))

    def _archive_for_new_load(self):
        self._check_replaceable()
        self.task_ids.with_context(**QUIET).write({'active': False})
        # sudo: el registro de la carga lo mantiene el sistema.
        self.sudo().active = False


class ProjectTask(models.Model):
    _inherit = 'project.task'

    construction_schedule_load_id = fields.Many2one(
        'construction.schedule.load', string='Cronograma de Project', readonly=True, copy=False,
        index='btree_not_null', ondelete='set null')

    def _construction_schedule_in_use(self):
        """Tareas de un cronograma de Project con trabajo registrado: horas,
        archivos o cerradas. Cada módulo con documentos que nombran una tarea
        suma los suyos."""
        used = self.filtered(lambda task: task.state == '1_done')
        if 'timesheet_ids' in self._fields:
            # sudo: las horas de otros también cuentan.
            used |= self.filtered(lambda task: task.sudo().timesheet_ids)
        # sudo: solo se mira si hay archivos.
        attached = self.env['ir.attachment'].sudo()._read_group(
            [('res_model', '=', self._name), ('res_id', 'in', self.ids)], ['res_id'])
        used |= self.browse([res_id for (res_id,) in attached])
        return used.sorted('gantt_number')


class ProjectProject(models.Model):
    _inherit = 'project.project'

    def _construction_schedule_load(self):
        """La carga vigente del cronograma de Project."""
        self.ensure_one()
        return self.env['construction.schedule.load'].search(
            [('project_id', '=', self.id)], limit=1)
