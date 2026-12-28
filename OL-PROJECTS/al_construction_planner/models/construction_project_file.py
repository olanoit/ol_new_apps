# -*- coding: utf-8 -*-
"""La obra como archivo de Project (paquete 30 de CREVAL, CR-223).

Al servicio común del Gantt le agrega el calendario de la obra, el avance
validado, la línea base de referencia y, para seguir planificando en Project, la
lista del catálogo, el ítem, la unidad, el metrado, el origen y la clave de cada
fila. De ese archivo se guarda una foto: con ella se sabe, al volver, qué cambió
en Project y qué en Odoo (CR-225)."""
from odoo import api, fields, models
from odoo.exceptions import AccessError, UserError
from odoo.tools import html2plaintext

from odoo.addons.al_project_gantt_base.models.gantt_project_file import NOT_BEFORE
from odoo.addons.al_project_gantt_base.tools import project_xml

from .construction_baseline import PLANNER_GROUP, match_rows
from .construction_schedule_file import KEY_COLUMN

ORIGINS = {'title': 'Título', 'sold': 'Vendida', 'outside': 'Fuera de la venta',
           'sub': 'Subpartida', 'activity': 'Actividad', 'milestone': 'Hito', 'control': 'Control'}
#: Origen de lo que tiene metrado.
PARTIDAS = ('sold', 'outside', 'sub')
#: Con qué empieza la clave de la fila del proyecto.
ROOT_KEY = 'ODOO'
#: Restricciones de Project: «Debe comenzar el» … «No finalizar después del».
MUST_START, MUST_FINISH, START_BEFORE, FINISH_AFTER, FINISH_BEFORE = 2, 3, 5, 6, 7


class ConstructionProjectDownload(models.Model):
    _name = 'construction.project.download'
    _description = 'Descarga del cronograma para planificar en Project'
    _order = 'id desc'

    project_id = fields.Many2one(
        'project.project', string='Obra', required=True, readonly=True, ondelete='cascade',
        index=True)
    company_id = fields.Many2one(related='project_id.company_id', store=True, index=True)
    user_id = fields.Many2one('res.users', string='Descargado por', readonly=True,
                              default=lambda self: self.env.user)
    date = fields.Datetime(string='Descargado el', readonly=True, default=fields.Datetime.now)
    #: {id de la tarea: qué decía su fila}
    rows = fields.Json(string='Filas', readonly=True)


class ProjectTask(models.Model):
    _inherit = 'project.task'

    def _construction_schedule_origins(self):
        """{id: qué es cada fila del cronograma} (``ORIGINS``; vacío en
        «Hitos y controles»)."""
        result, partidas = {}, self._construction_file_partidas()
        # sudo: la actividad hereda de su partida, la vea o no el usuario.
        for task in self:
            if task.construction_schedule_row == 'group':
                result[task.id] = ''
            elif task.construction_schedule_row == 'activity' or (
                    not task.construction_level and task.construction_schedule_row != 'control'):
                result[task.id] = 'activity' if task.gantt_work_days else 'milestone'
            elif task.construction_schedule_row == 'control':
                result[task.id] = 'control' if task.gantt_work_days else 'milestone'
            elif task in partidas:
                result[task.id] = 'sub' if task.sudo().parent_id in partidas else 'sold'
            else:
                result[task.id] = 'title'
        return result

    def _construction_file_partidas(self):
        """Los niveles que llevan metrado: los del APU, los que tienen etapas y
        lo que se dividió en ellos."""
        levels = self.filtered('construction_level')
        # sudo: qué es la fila no depende de poder leer sus etapas.
        partidas = levels.filtered(
            lambda t: t.construction_has_apu or t.sudo().construction_stage_ids)
        for task in self:
            if task.construction_schedule_row == 'activity':
                partidas |= task.parent_id & levels
        # Lo que cuelga de una partida es una subpartida, aunque su APU aún no
        # haya bajado desde la hoja.
        for task in levels - partidas:
            # sudo: ídem.
            if task.sudo().parent_id.construction_has_apu:
                partidas |= task
        return partidas


class GanttData(models.AbstractModel):
    _inherit = 'al.gantt.data'

    @api.model
    def _construction_can_plan_in_project(self, project):
        """«Planificar en Project»: en una obra con un solo cronograma, para
        quien la planifica."""
        return project.construction_single_schedule and self.env.user.has_group(PLANNER_GROUP)

    @api.model
    def _project_file_code(self, project):
        if not project.is_construction_site:
            return super()._project_file_code(project)
        return project._construction_own_code() or (project.name or '').split(' ')[0]

    @api.model
    def _project_file_label(self, options):
        return 'Planificar' if options['use'] == 'plan' else super()._project_file_label(options)

    @api.model
    def _project_file_calendar(self, project, days):
        calendar = super()._project_file_calendar(project, days)
        if project.is_construction_site:
            calendar['name'] = self.env._('Calendario de la obra')
        return calendar

    @api.model
    def _project_file_keep(self, project, tasks, options):
        tasks = tasks.filtered(lambda t: not t.construction_waiting_plan_id)
        if options['use'] == 'plan':
            return tasks
        if not project.is_construction_site:
            return super()._project_file_keep(project, tasks, options)
        if options.get('detail') == 'partidas':
            origins = tasks._construction_schedule_origins()
            return tasks.filtered(lambda t: origins[t.id] in ('title', 'sold', 'outside'))
        tasks = super()._project_file_keep(project, tasks, options)
        return tasks if options.get('milestones') else tasks.filtered(
            lambda t: t.construction_schedule_row not in ('control', 'group'))

    @api.model
    def _project_file_progress(self, project, tasks):
        """El avance validado de cada partida; sus actividades llevan el mismo."""
        if not project.is_construction_site:
            return super()._project_file_progress(project, tasks)
        origins, result = tasks._construction_schedule_origins(), {}
        for task in tasks:
            if origins[task.id] in PARTIDAS:
                # sudo: el porcentaje se ve en el Cronograma; el valor con que se
                # calcula no sale de aquí.
                result[task.id] = 100 * task.sudo().construction_progress_pct
        for task in tasks:
            if origins[task.id] in ('activity', 'milestone') and task.parent_id.id in result:
                result[task.id] = result[task.parent_id.id]
        return result

    @api.model
    def _project_file_baseline(self, project, tasks):
        reference = project.is_construction_site and project._construction_reference('tasks')
        if not reference:
            return {} if project.is_construction_site \
                else super()._project_file_baseline(project, tasks)
        current = [row for row in project._construction_current_rows('tasks')
                   if row['id'] in tasks._ids]
        return {task_id: (row['start'] or row['end'], row['end'])
                for task_id, row in match_rows(reference._construction_rows(), current).items()
                if row['end']}

    # ------------------------------------------------------------------
    # Columnas
    # ------------------------------------------------------------------
    @api.model
    def _project_file_fields(self, project, options):
        fields_ = super()._project_file_fields(project, options)
        if not project.is_construction_site:
            return fields_
        text = project_xml.TEXT_FIELDS
        if options['use'] != 'plan':
            return fields_ + [{'key': 'item', 'id': text[2], 'name': 'Text2',
                               'alias': 'Ítem de partida'}]
        Reader = self.env['construction.schedule.file']
        company = project.company_id or self.env.company
        return fields_ + [
            Reader._partida_field(company),
            {'key': 'item', 'id': text[2], 'name': 'Text2', 'alias': 'Ítem'},
            {'key': 'uom', 'id': text[3], 'name': 'Text3', 'alias': 'Und'},
            {'key': 'origin', 'id': text[4], 'name': 'Text4', 'alias': 'Origen'},
            {'key': 'key', 'id': text[5], 'name': 'Text5', 'alias': KEY_COLUMN},
            Reader._qty_field()]

    @api.model
    def _project_file_columns(self, project, options):
        columns = super()._project_file_columns(project, options)
        if not project.is_construction_site:
            return columns

        def column(label, width, key, **more):
            return {'label': label, 'width': width,
                    'value': lambda row: row['fields'].get(key), **more}
        item = [column('Ítem', 12, 'item')]
        if options['use'] == 'plan':
            item += [column('Und', 8, 'uom'),
                     column('Metrado', 11, 'qty', format='#,##0.00'),
                     column('Origen', 16, 'origin')]
        return item + columns

    # ------------------------------------------------------------------
    # Lo propio de cada fila
    # ------------------------------------------------------------------
    @api.model
    def _project_file_fill(self, project, rows, links, options):
        if not project.is_construction_site:
            return super()._project_file_fill(project, rows, links, options)
        if options['use'] != 'plan':
            super()._project_file_fill(project, rows, links, options)
            for row in rows:
                if row['task'].construction_item:
                    row['fields'] = {'item': row['task'].construction_item}
            return None
        if not self._construction_can_plan_in_project(project):
            raise AccessError(self.env._(
                'Solo quien planifica descarga la obra para planificar, y solo si nació con un '
                'solo cronograma.'))
        tasks = self.env['project.task'].union(*(row['task'] for row in rows))
        origins = tasks._construction_schedule_origins()
        labels = {}
        if options['format'] == 'xml':
            company = project.company_id or self.env.company
            labels = self.env['construction.partida']._construction_project_list(
                company)._construction_project_labels()
        for row in rows:
            task = row['task']
            if not task:
                continue
            origin = origins[task.id]
            row['fields'] = {
                'partida': labels.get(task.construction_partida_id.id, ''),
                'item': task.construction_item or '', 'origin': ORIGINS.get(origin, '')}
            if origin in PARTIDAS:
                row['fields'].update(uom=task._construction_content_uom().name or '',
                                     qty=task.construction_qty or '')
            row['notes'] = html2plaintext(task.description).strip() if task.description else ''
            self._construction_file_constraint(row)
        if options['format'] == 'xml':
            self._construction_keep_download(project, rows)
        return None

    @api.model
    def _construction_file_constraint(self, row):
        """La restricción con que vino de Project, sin que cambie las fechas de
        hoy; y «No comenzar antes del» si empieza después de lo que piden sus
        predecesoras."""
        task = row['task']
        if row['summary']:
            return
        row['manual'] = row['manual'] or task.construction_project_manual
        kind, day = task.construction_project_constraint, task.construction_project_constraint_date
        later = not row['manual'] and (
            not row.get('required') or row['required'] < row['start'])
        if later and kind not in (MUST_START, MUST_FINISH) or kind == NOT_BEFORE:
            # Con una fecha anterior a su inicio, Project adelantaría la tarea.
            row.update(constraint=NOT_BEFORE, constraint_date=row['start'] if later or not day
                       else min(day, row['start']))
            return
        if not kind:
            return
        fixed = {
            MUST_START: lambda: row['start'], MUST_FINISH: lambda: row['end'],
            START_BEFORE: lambda: max(day, row['start']),
            FINISH_AFTER: lambda: min(day, row['end']),
            FINISH_BEFORE: lambda: max(day, row['end'])}.get(kind)
        row.update(constraint=kind, constraint_date=fixed() if fixed and day else day)

    @api.model
    def _construction_keep_download(self, project, rows):
        """Guarda la foto de cada fila y pone su clave."""
        # sudo: la foto solo la escribe el sistema, con lo que ya leyó el usuario.
        download_sudo = self.env['construction.project.download'].sudo().create({
            'project_id': project.id, 'user_id': self.env.user.id})
        code = self._project_file_code(project)
        moment = fields.Datetime.context_timestamp(self, download_sudo.date)
        tasks = {row['number']: row['task'].id for row in rows}
        photo = {}
        for row in rows:
            task = row['task']
            if not task:
                row['fields'] = {'key': '|'.join([
                    ROOT_KEY, code.replace('|', ' '), 'D-%s' % download_sudo.id,
                    moment.strftime('%Y-%m-%d %H:%M')])}
                continue
            row['fields']['key'] = '%s-%s' % (code, task.id)
            photo[str(task.id)] = {
                'name': row['name'], 'parent': task.parent_id.id or False,
                'number': row['number'], 'days': row['days'],
                'start': fields.Date.to_string(row['start']),
                'end': fields.Date.to_string(row['end']), 'manual': bool(row['manual']),
                'links': sorted([tasks[source], kind, lag] for source, kind, lag in row['links']),
                'constraint': row.get('constraint') or 0,
                'constraint_date': fields.Date.to_string(row.get('constraint_date') or False)
                or False, 'notes': row.get('notes') or '',
                **{key: row['fields'].get(key) or '' for key in ('partida', 'item', 'uom', 'qty')}}
        download_sudo.rows = photo
        return download_sudo

    @api.model
    def _project_file_downloaded(self, project, options, data):
        if not project.is_construction_site:
            return super()._project_file_downloaded(project, options, data)
        self._reschedule_log(project, self.env._(
            'Se descargó el cronograma para %(use)s (.%(format)s): %(count)s tareas.',
            use=self.env._('planificar en Project') if options['use'] == 'plan'
            else self.env._('el cliente'), format=options['format'], count=len(data['rows']) - 1))
        return None


class GanttProjectDownloadWizard(models.TransientModel):
    _inherit = 'al.gantt.project.download'

    use = fields.Selection(selection_add=[('plan', 'Planificar en Project'), ('client',)],
                           ondelete={'plan': 'cascade'})
    detail = fields.Selection(
        [('all', 'Partidas y actividades'), ('partidas', 'Solo partidas')], string='Detalle',
        default='all', required=True)
    is_site = fields.Boolean(related='project_id.is_construction_site')
    can_plan = fields.Boolean(compute='_compute_can_plan')

    @api.depends('project_id')
    def _compute_can_plan(self):
        for wizard in self:
            wizard.can_plan = self.env['al.gantt.data']._construction_can_plan_in_project(
                wizard.project_id)

    @api.model
    def _opening_values(self, project):
        values = super()._opening_values(project)
        if self.env['al.gantt.data']._construction_can_plan_in_project(project):
            values['use'] = 'plan'
        return values

    def _options(self):
        options = super()._options()
        if self.use == 'plan':
            options.update(progress=True, baseline=self.has_baseline, milestones=True)
            if self.file_format == 'xlsx':
                # Sus columnas para revisar son otras (punto 12).
                options['baseline'] = False
        return dict(options, detail=self.detail if self.use == 'client' else 'all')

    def _has_baseline(self):
        if self.project_id.is_construction_site:
            return bool(self.project_id._construction_reference('tasks'))
        return super()._has_baseline()

    @api.depends('detail')
    def _compute_summary(self):
        return super()._compute_summary()

    def _content_text(self):
        if not self.is_site:
            return super()._content_text()
        if self.use == 'plan':
            return self.env._(
                'Lleva el catálogo, el ítem, el metrado y la clave de cada fila.') \
                if self.file_format == 'xml' else self.env._(
                    'Lleva las columnas de Project, el ítem, la unidad, el metrado y el avance.')
        if self.file_format == 'xml':
            return self.env._('El archivo lleva el calendario de la obra.')
        return self.env._('Lleva las columnas de Project, el ítem y el avance.') \
            if self.include_progress else self.env._('Lleva las columnas de Project y el ítem.')

    def _warnings(self, data):
        lines = super()._warnings(data)
        if self.is_site and self.use == 'client' and data['omitted_links']:
            lines.append(self.env._(
                'No lleva %s predecesoras de las filas que se omiten.', data['omitted_links']))
        return lines

    @api.depends('is_site')
    def _compute_note(self):
        return super()._compute_note()

    def _note_text(self):
        if not self.is_site:
            return super()._note_text()
        if self.use == 'plan':
            return self.env._(
                'Las partidas vendidas mantienen su nombre, unidad y metrado al volver. Lleva '
                'metrados: es para uso interno. Para cargarlo de nuevo, guárdelo en Project como '
                'XML.') if self.file_format == 'xml' else self.env._(
                'Para revisar la obra en Excel. Lleva metrados: es para uso interno. Se puede '
                'cargar en una cotización; en una obra vendida, los cambios vuelven con el archivo '
                '.xml.')
        return self.env._(
            'Sin costos, metrados, contratistas ni nombres de responsables. Este archivo no se '
            'carga de regreso.')

    def action_download(self):
        if self.use == 'plan' and not self.can_plan:
            raise UserError(self.env._('Esta obra solo se descarga para el cliente.'))
        return super().action_download()
