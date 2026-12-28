# -*- coding: utf-8 -*-
"""Línea base de una obra (paquete 23 de CREVAL, CR-180).

La obra tiene dos cronogramas, el de sus etapas y el de sus tareas, y cada uno
su línea base de referencia. La automática se guarda al aprobar un plan (las
etapas) y al cargar el cronograma de Project (las tareas) y queda como
referencia; las anteriores se conservan. El desvío se mide en días hábiles de la
obra. La línea base de un proyecto que no es obra sigue igual: a mano y en días
calendario.

Las líneas no tienen acceso directo (ver ``al.gantt.baseline``): se leen por el
servicio del Gantt, que solo las cruza con las filas que ve cada usuario."""
import logging
from datetime import timedelta

from markupsafe import Markup

from odoo import api, fields, models
from odoo.exceptions import AccessError, UserError

from .common import stage_selection

_logger = logging.getLogger(__name__)

SCHEDULES = [('stages', 'Etapas'), ('tasks', 'Tareas')]
#: Campo de la obra con la referencia de cada cronograma.
REFERENCE_FIELDS = {
    'stages': 'construction_stage_baseline_id',
    'tasks': 'construction_task_baseline_id',
}
#: Título del que cuelga la tarea raíz del cronograma: así la raíz se empareja
#: solo con la raíz.
ROOT_PATH = '/'
PATH_SEPARATOR = ' › '
PLANNER_GROUP = 'al_construction_planner.group_planner_plan_planner'


def match_rows(base, current):
    """Empareja las filas de hoy con las de una línea base.

    Primero, la misma tarea o etapa. Las demás (otra carga de Project), por su
    nombre y sus títulos; si hay repetidas, por N°: en su orden si hay las mismas
    a los dos lados y, si no, primero las que conservan el número.

    :param base, current: ``[{'id', 'number', 'name', 'path'}]``.
    :return: ``{id de hoy: fila de la línea base}``; las que faltan son nuevas.
    """
    by_id = {row['id']: row for row in base if row['id']}
    result = {row['id']: by_id[row['id']] for row in current if row['id'] in by_id}
    used = {row['id'] for row in result.values()}

    def group(rows):
        groups = {}
        for row in sorted(rows, key=lambda r: r['number'] or 0):
            key = tuple(' '.join((row[name] or '').split()).casefold() for name in ('path', 'name'))
            groups.setdefault(key, []).append(row)
        return groups

    left = group(row for row in base if not row['id'] or row['id'] not in used)
    for key, rows in group(row for row in current if row['id'] not in result).items():
        options = left.get(key, [])
        if len(options) != len(rows):
            by_number = {row['number']: row for row in options if row['number']}
            for row in rows:
                same = by_number.pop(row['number'], None)
                if same:
                    result[row['id']] = same
                    options = [option for option in options if option is not same]
            rows = [row for row in rows if row['id'] not in result]
        result.update((row['id'], option) for row, option in zip(rows, options))
    return result


class GanttBaseline(models.Model):
    _inherit = 'al.gantt.baseline'

    construction_schedule = fields.Selection(
        SCHEDULES, string='Cronograma', readonly=True,
        help='El cronograma de la obra que guarda: sus etapas o sus tareas.')
    construction_automatic = fields.Boolean(string='Automática', readonly=True)
    construction_finish = fields.Date(string='Fin programado', readonly=True)
    construction_stage_line_ids = fields.One2many(
        'construction.baseline.stage.line', 'baseline_id', string='Etapas', readonly=True)

    @api.depends('construction_stage_line_ids')
    def _compute_task_count(self):
        super()._compute_task_count()
        counts = dict(self.env['construction.baseline.stage.line']._read_group(
            [('baseline_id', 'in', self.ids)], groupby=['baseline_id'], aggregates=['__count']))
        for baseline, count in counts.items():
            baseline.task_count += count

    def _construction_rows(self):
        """Las filas guardadas, como las de ``_construction_current_rows``."""
        self.ensure_one()
        if self.construction_schedule == 'stages':
            return [{
                'id': line.stage_id.id, 'number': line.number, 'name': line.name,
                'path': line.path, 'start': line.date_start, 'end': line.date_end,
                'space_id': line.space_task_id.id, 'stage': line.stage,
            } for line in self.construction_stage_line_ids]
        calendar = self.project_id._construction_calendar_company()
        return [{
            'id': line.task_id.id, 'number': line.construction_number or line.task_id.gantt_number,
            # Las guardadas antes del paquete 23 solo tienen su tarea.
            'name': line.construction_name or line.task_id.name, 'path': line.construction_path,
            'start': line.date_start and calendar._construction_site_date(line.date_start),
            'end': line.date_end and calendar._construction_site_date(line.date_end),
            'date_start': line.date_start, 'date_end': line.date_end,
        } for line in self.line_ids]

    def _construction_finish_date(self):
        self.ensure_one()
        if self.construction_finish:
            return self.construction_finish
        ends = [row['end'] for row in self._construction_rows() if row['end']]
        return max(ends) if ends else False


class GanttBaselineLine(models.Model):
    _inherit = 'al.gantt.baseline.line'

    construction_number = fields.Integer(string='N°', readonly=True)
    construction_name = fields.Char(string='Nombre guardado', readonly=True)
    construction_path = fields.Char(string='Títulos', readonly=True)


class ConstructionBaselineStageLine(models.Model):
    _name = 'construction.baseline.stage.line'
    _description = 'Línea base: etapa de la obra'
    _order = 'number, id'

    baseline_id = fields.Many2one(
        'al.gantt.baseline', string='Línea base', required=True, ondelete='cascade', index=True)
    company_id = fields.Many2one(related='baseline_id.company_id')
    stage_id = fields.Many2one(
        'construction.space.stage', string='Etapa del ambiente', ondelete='set null',
        index='btree_not_null')
    space_task_id = fields.Many2one(
        'project.task', string='Ambiente', ondelete='set null', index='btree_not_null')
    stage = fields.Selection(stage_selection, string='Etapa', readonly=True)
    number = fields.Integer(string='N°', readonly=True)
    name = fields.Char(string='Nombre guardado', readonly=True)
    path = fields.Char(string='Títulos', readonly=True)
    date_start = fields.Date(string='Inicio planificado', readonly=True)
    date_end = fields.Date(string='Fin planificado', readonly=True)

    def write(self, vals):
        raise UserError(self.env._(
            'Las líneas de una línea base no se pueden modificar. Guarde otra si el plan cambió.'))


class ProjectProject(models.Model):
    _inherit = 'project.project'

    # Solo las escribe el sistema (ver ``write``).
    construction_stage_baseline_id = fields.Many2one(
        'al.gantt.baseline', string='Línea base de referencia de las etapas', copy=False,
        readonly=True, ondelete='set null', groups='base.group_user')
    construction_task_baseline_id = fields.Many2one(
        'al.gantt.baseline', string='Línea base de referencia de las tareas', copy=False,
        readonly=True, ondelete='set null', groups='base.group_user')

    @api.model_create_multi
    def create(self, vals_list):
        if not self.env.su:
            vals_list = [{key: value for key, value in vals.items()
                          if key not in REFERENCE_FIELDS.values()} for vals in vals_list]
        return super().create(vals_list)

    def write(self, vals):
        if not self.env.su and set(REFERENCE_FIELDS.values()) & set(vals):
            raise UserError(self.env._(
                'La línea base de referencia cambia con la aprobación del gerente de '
                'operaciones: use «Proponer como referencia…» en el Cronograma.'))
        return super().write(vals)

    # ------------------------------------------------------------------
    # El cronograma de hoy
    # ------------------------------------------------------------------
    def _construction_schedule_domain(self):
        """Las tareas del cronograma: las de la carga de Project o, sin ella,
        las de la obra."""
        self.ensure_one()
        load = self._construction_schedule_load()
        return [('project_id', '=', self.id), ('construction_waiting_plan_id', '=', False)] + (
            [('construction_schedule_load_id', '=', load.id)] if load else [])

    def _construction_current_rows(self, schedule):
        """Todas las filas con fecha de un cronograma de la obra, con el N°, el
        nombre y los títulos a los que pertenecen."""
        self.ensure_one()
        # sudo: una línea base es el cronograma completo, lo vea o no quien
        # aprueba o compara; la pantalla solo muestra las filas de cada usuario.
        site_sudo = self.sudo()
        if schedule == 'stages':
            return site_sudo._construction_stage_rows()
        Task_sudo = self.env['project.task'].sudo()
        start_field, end_field = Task_sudo._gantt_date_fields()
        if not end_field:
            return []
        tasks_sudo = Task_sudo.search(
            site_sudo._construction_schedule_domain(), order='gantt_number, sequence, id')
        paths = site_sudo._construction_task_paths(tasks_sudo)
        company = site_sudo._construction_calendar_company()
        return [{
            'id': task.id, 'number': task.gantt_number, 'name': task.name, 'path': paths[task.id],
            'date_start': start_field and task[start_field], 'date_end': task[end_field],
            'start': start_field and task[start_field]
            and company._construction_site_date(task[start_field]),
            'end': company._construction_site_date(task[end_field]),
        } for task in tasks_sudo if task[end_field]]

    def _construction_task_paths(self, tasks):
        """{tarea: «Título › Subtítulo»}, sin la raíz del archivo de Project,
        que puede llamarse distinto en cada carga."""
        self.ensure_one()
        root = self._construction_schedule_load().root_task_id
        paths = {}

        def path(task):
            if task.id not in paths:
                parent = task.parent_id
                paths[task.id] = ROOT_PATH if root and task == root else '' \
                    if not parent or parent == root else PATH_SEPARATOR.join(
                        filter(None, [path(parent), parent.name]))
            return paths[task.id]

        return {task.id: path(task) for task in tasks}

    def _construction_stage_rows(self):
        self.ensure_one()
        stages = self.env['construction.space.stage'].search([('project_id', '=', self.id)])
        labels = dict(stages._fields['stage']._description_selection(self.env))
        paths = self._construction_task_paths(stages.space_task_id)
        return [{
            'id': stage.id, 'number': number, 'name': labels.get(stage.stage, stage.stage),
            'path': PATH_SEPARATOR.join(filter(None, [
                paths[stage.space_task_id.id], stage.space_task_id.name])),
            'start': stage.date_start, 'end': stage.date_end,
            'space_id': stage.space_task_id.id, 'stage': stage.stage,
        } for number, stage in enumerate(stages, start=1)]

    def _construction_schedule_finish(self, schedule):
        """Fin programado de un cronograma de la obra."""
        self.ensure_one()
        # sudo: el fin de la obra es el de todas sus filas.
        site_sudo = self.sudo()
        if schedule == 'stages':
            return self.env['construction.space.stage'].sudo().search(
                [('project_id', '=', self.id)], order='date_end desc', limit=1).date_end
        Task_sudo = self.env['project.task'].sudo()
        _start_field, end_field = Task_sudo._gantt_date_fields()
        if not end_field:
            return False
        last = Task_sudo.search(
            site_sudo._construction_schedule_domain() + [(end_field, '!=', False)],
            order='%s desc' % end_field, limit=1)
        return last and site_sudo._construction_calendar_company()._construction_site_date(
            last[end_field])

    # ------------------------------------------------------------------
    # Desvío
    # ------------------------------------------------------------------
    @api.model
    def _construction_deviation(self, calendar, base, current):
        """Días hábiles de ``base`` a ``current``, con signo."""
        if not base or not current:
            return None
        one = timedelta(days=1)
        return calendar.count(base + one, current) if current >= base \
            else -calendar.count(current + one, base)

    @api.model
    def _construction_deviation_text(self, days):
        """«+2 días hábiles», «−1 día hábil», «0 días hábiles»."""
        sign = '+' if days > 0 else '−' if days < 0 else ''
        return self.env._('%s día hábil', '%s1' % sign) if abs(days) == 1 \
            else self.env._('%s días hábiles', '%s%s' % (sign, abs(days)))

    # ------------------------------------------------------------------
    # Guardar
    # ------------------------------------------------------------------
    def _construction_reference(self, schedule):
        """La línea base de referencia, para leerla desde el servicio."""
        self.ensure_one()
        # sudo: las líneas base no tienen acceso directo.
        return self.sudo()[REFERENCE_FIELDS[schedule]]

    def _construction_capture_baseline(self, schedule, name, automatic=False, reference=None):
        """Guarda el cronograma de hoy.

        :param reference: si queda como referencia; por defecto, la automática
            y la primera de un cronograma sin ella.
        """
        self.ensure_one()
        rows = self._construction_current_rows(schedule)
        if not rows:
            return self.env['al.gantt.baseline'].sudo()
        # sudo: las líneas base solo se crean por este camino (ver el inicio).
        baseline_sudo = self.env['al.gantt.baseline'].sudo().create({
            'name': name, 'project_id': self.id, 'user_id': self.env.user.id,
            'construction_schedule': schedule, 'construction_automatic': automatic,
            'construction_finish': max(row['end'] for row in rows)})
        if schedule == 'stages':
            self.env['construction.baseline.stage.line'].sudo().create([{
                'baseline_id': baseline_sudo.id, 'stage_id': row['id'],
                'space_task_id': row['space_id'], 'stage': row['stage'],
                'number': row['number'], 'name': row['name'], 'path': row['path'],
                'date_start': row['start'], 'date_end': row['end'],
            } for row in rows])
        else:
            field_map = self.env['al.gantt.field.map'].get_map()
            progress = field_map['progress']
            factor = self.env['al.gantt.field.map'].get_progress_factor(field_map)
            tasks_sudo = self.env['project.task'].sudo().browse([row['id'] for row in rows])
            self.env['al.gantt.baseline.line'].sudo().create([{
                'baseline_id': baseline_sudo.id, 'task_id': row['id'],
                'date_start': row['date_start'], 'date_end': row['date_end'],
                'progress': (task[progress] or 0.0) * factor if progress else 0.0,
                'construction_number': row['number'], 'construction_name': row['name'],
                'construction_path': row['path'],
            } for row, task in zip(rows, tasks_sudo)])
        if reference is None:
            reference = automatic or not self._construction_reference(schedule)
        if reference:
            self._construction_set_reference(baseline_sudo)
        return baseline_sudo

    def _construction_set_reference(self, baseline):
        self.ensure_one()
        # sudo: la referencia la cambia el sistema, con la línea base
        # automática o con la aprobación del gerente.
        self.sudo()[REFERENCE_FIELDS[baseline.construction_schedule]] = baseline.id
        # El cambio propuesto dirá a cuál reemplaza de verdad.
        self.env['construction.baseline.change'].sudo().search([
            ('project_id', '=', self.id), ('state', 'in', ('draft', 'to_approve')),
            ('schedule', '=', baseline.construction_schedule)]).baseline_from_id = baseline.id

    def _construction_auto_baseline(self, schedule, name, reference=None):
        """La automática: no detiene la aprobación ni la carga. Si falla, la
        obra recibe una nota con la causa."""
        self.ensure_one()
        if not self.is_construction_site \
                or not self._construction_calendar_company().construction_auto_baseline:
            return self.env['al.gantt.baseline'].sudo()
        try:
            with self.env.cr.savepoint():
                return self._construction_capture_baseline(
                    schedule, name, automatic=True, reference=reference)
        except Exception as error:  # noqa: BLE001 (la captura nunca detiene la operación)
            _logger.info('Línea base de la obra %s sin guardar', self.id, exc_info=True)
            self._construction_baseline_failed(name, error)
            return self.env['al.gantt.baseline'].sudo()

    def _construction_baseline_failed(self, name, error):
        self.ensure_one()
        # sudo: la nota va en la obra, que quien aprueba puede no editar.
        self.sudo().message_post(
            body=self.env._('No se guardó la línea base «%(name)s»: %(cause)s', name=name,
                            cause=str(error) or type(error).__name__),
            author_id=self.env.user.partner_id.id, subtype_xmlid='mail.mt_note')

    # ------------------------------------------------------------------
    # Desde el Cronograma
    # ------------------------------------------------------------------
    def _construction_can_save_baseline(self):
        """El planificador que ve la obra o su residente."""
        self.ensure_one()
        return self.has_access('read') and (
            self.env.su or self.env.user.has_group(PLANNER_GROUP)
            or self.sudo().construction_executor_id == self.env.user)

    def _construction_check_save_baseline(self):
        for site in self:
            if not site._construction_can_save_baseline():
                raise AccessError(self.env._(
                    'La línea base la guardan y la proponen el residente de la obra o el '
                    'planificador.'))

    def action_construction_save_baseline(self, schedule, name):
        """«Guardar la planificación de hoy…». No cambia la referencia, salvo
        que el cronograma no tenga ninguna."""
        self.ensure_one()
        self._construction_check_save_baseline()
        if schedule not in REFERENCE_FIELDS:
            raise UserError(self.env._('Elija el cronograma: etapas o tareas.'))
        had = bool(self._construction_reference(schedule))
        baseline_sudo = self._construction_capture_baseline(schedule, (name or '').strip() or (
            self.env._('Planificación del %s', self._construction_today_text())))
        if not baseline_sudo:
            raise UserError(self.env._('El cronograma no tiene filas con fecha: no hay nada que '
                                       'guardar.'))
        return {'id': baseline_sudo.id, 'name': baseline_sudo.name,
                'count': baseline_sudo.task_count, 'is_reference': not had}

    def _construction_today_text(self):
        return fields.Date.context_today(self).strftime('%d/%m/%Y')

    def action_construction_open_schedule_in(self, schedule, baseline_id=False):
        """El Cronograma de la obra, en el modo pedido y comparando con una
        línea base (sin ella, con la referencia)."""
        self.ensure_one()
        self.check_access('read')
        Plan = self.env['construction.resource.plan']
        plan = self._construction_current_plan()
        action = plan.action_open_schedule() if plan else Plan.action_open_schedule_for(self)
        action['context'] = dict(action['context'], construction_rows=schedule,
                                 construction_baseline_id=baseline_id or 'reference')
        return action


class ConstructionResourcePlan(models.Model):
    _inherit = 'construction.resource.plan'

    construction_baseline_note = fields.Html(
        string='Línea base al aprobar', compute='_compute_construction_baseline_note')

    @api.depends('state', 'project_id')
    def _compute_construction_baseline_note(self):
        for plan in self:
            plan.construction_baseline_note = plan._construction_baseline_note() \
                if plan.state == 'to_approve' and plan.project_id else False

    def _construction_baseline_note(self):
        """Aviso del plan por aprobar: la referencia que se reemplaza."""
        self.ensure_one()
        # sudo: quien aprueba puede no leer la obra ni todas sus etapas.
        site = self.project_id.sudo()
        if not site._construction_calendar_company().construction_auto_baseline:
            return False
        reference = site._construction_reference('stages')
        finish = reference and site._construction_schedule_finish('stages')
        if not finish:
            return False
        before = reference._construction_finish_date()
        days = site._construction_deviation(site._construction_work_days(), before, finish)
        return Markup('<p class="mb-0">%s</p><p class="mb-0">%s</p>') % (
            Markup(self.env._(
                'Al aprobar se guarda la línea base <b>«%(new)s»</b>, que reemplaza como '
                'referencia a «%(old)s».')) % {
                    'new': self.env._('%s · aprobado', self._construction_short_name()),
                    'old': reference.name},
            Markup(self.env._('Fin programado: %(before)s → <b>%(after)s</b> (%(days)s).')) % {
                'before': before.strftime('%d/%m/%Y'), 'after': finish.strftime('%d/%m/%Y'),
                'days': self.env['project.project']._construction_deviation_text(days)})

    def _write_approved(self):
        res = super()._write_approved()
        for plan in self.filtered(lambda p: p.state == 'approved'):
            plan.project_id._construction_auto_baseline('stages', self.env._(
                '%(plan)s · aprobado %(day)s', plan=plan._construction_short_name(),
                day=plan.project_id._construction_today_text()))
        return res


class ConstructionScheduleLoad(models.Model):
    _inherit = 'construction.schedule.load'

    @api.model
    def _load(self, project, data, filename, content=None):
        load = super()._load(project, data, filename, content)
        if not project._construction_reference('tasks'):
            project._construction_auto_baseline('tasks', load._construction_baseline_name())
        return load

    def _construction_baseline_name(self):
        self.ensure_one()
        return self.env._('Carga del %s', self._loaded_day())

    def _construction_propose_baseline(self):
        """Segunda carga, «Reemplazarla por este cronograma»: guarda la nueva y
        propone el cambio. Una falla no deshace la carga."""
        self.ensure_one()
        site, name = self.project_id, self._construction_baseline_name()
        try:
            with self.env.cr.savepoint():
                baseline_sudo = site._construction_capture_baseline(
                    'tasks', name, automatic=True, reference=False)
                return self.env['construction.baseline.change']._construction_propose(
                    site, baseline_sudo, self.env._(
                        'Cronograma de Project cargado de nuevo: %s.', self.filename))
        except Exception as error:  # noqa: BLE001 (la captura nunca detiene la carga)
            _logger.info('Línea base de la obra %s sin guardar', site.id, exc_info=True)
            site._construction_baseline_failed(name, error)
            return self.env['construction.baseline.change'].sudo()


class ResCompany(models.Model):
    _inherit = 'res.company'

    construction_auto_baseline = fields.Boolean(
        string='Línea base automática al aprobar el plan y al cargar de Project', default=True,
        help='Al aprobar un plan de recursos se guardan las etapas de su obra y, en la primera '
             'carga del cronograma de Project, sus tareas. Contra ellas se mide el desvío.')


class ResConfigSettings(models.TransientModel):
    _inherit = 'res.config.settings'

    construction_auto_baseline = fields.Boolean(
        related='company_id.construction_auto_baseline', readonly=False)
