# -*- coding: utf-8 -*-
"""Aviso de desvío del fin programado (paquete 23 de CREVAL, CR-181).

Las fechas de un cronograma cambian por muchos caminos (la grilla, el arrastre,
«Desplazar fechas», la hoja, las dependencias, la ficha, otra carga de Project).
Todos escriben en la tarea o en la etapa: aquí se anota el fin programado de
antes la primera vez que se toca un cronograma con línea base, y se compara una
sola vez, al terminar la operación. Las pantallas que muestran el resultado lo
piden al final de su llamada; los demás caminos se miden antes de confirmar la
transacción.

El aviso es una actividad en la obra para su coordinador y su gerente de
operaciones. No aprueba ni detiene nada: si falla, las fechas se guardan."""
import logging

from markupsafe import Markup

from odoo import api, fields, models
from odoo.exceptions import ValidationError

from .construction_baseline import REFERENCE_FIELDS, SCHEDULES

_logger = logging.getLogger(__name__)

ACTIVITY = 'al_construction_planner.mail_activity_construction_deviation'
#: Lo anotado en la transacción: {(obra, cronograma): {...} o None}.
WATCH = 'al_construction_planner.deviation'
OPEN_ACTIONS = {
    'stages': 'al_construction_planner.action_open_site_schedule_stages',
    'tasks': 'al_construction_planner.action_open_site_schedule_tasks',
}


class ResCompany(models.Model):
    _inherit = 'res.company'

    construction_deviation_alert = fields.Boolean(
        string='Avisar el desvío contra la línea base', default=True,
        help='Cuando el fin programado de una obra queda después del de su línea base, su '
             'coordinador y su gerente de operaciones reciben una actividad.')
    construction_deviation_days = fields.Integer(
        string='Días hábiles de desvío para avisar', default=1)
    construction_deviation_mail = fields.Boolean(
        string='Enviar también por correo',
        help='Un correo por persona al día, con lo acumulado.')

    @api.constrains('construction_deviation_days')
    def _check_construction_deviation_days(self):
        if any(company.construction_deviation_days < 1 for company in self):
            raise ValidationError(self.env._('El desvío se avisa desde 1 día hábil o más.'))


class ResConfigSettings(models.TransientModel):
    _inherit = 'res.config.settings'

    construction_deviation_alert = fields.Boolean(
        related='company_id.construction_deviation_alert', readonly=False)
    construction_deviation_days = fields.Integer(
        related='company_id.construction_deviation_days', readonly=False)
    construction_deviation_mail = fields.Boolean(
        related='company_id.construction_deviation_mail', readonly=False)


class MailActivity(models.Model):
    _inherit = 'mail.activity'

    construction_schedule = fields.Selection(SCHEDULES, string='Cronograma', readonly=True)
    # {'from': fin antes del primer cambio, 'days': [[día, [cambios]]]}
    construction_deviation = fields.Json(readonly=True)
    construction_mail_pending = fields.Boolean(
        string='Falta en el correo del día', readonly=True)

    @api.model
    def _cron_construction_deviation_mail(self):
        """Un correo por persona con sus desvíos del día. Los que ya cerró o se
        corrigieron no salen."""
        activities = self.search([
            ('construction_mail_pending', '=', True)]).filtered('construction_schedule')
        sites = {site.id: site for site in self.env['project.project'].browse(
            activities.mapped('res_id')).exists()}
        for user, own in activities.grouped('user_id').items():
            own = own.filtered(lambda a: a.res_id in sites and sites[
                a.res_id]._construction_calendar_company().construction_deviation_mail)
            if own and user.active and user.email:
                self.env['mail.mail'].create({
                    'subject': own.summary if len(own) == 1 else self.env._(
                        'Desvío del cronograma de %s obras', len(own.mapped('res_id'))),
                    'body_html': Markup('<hr/>').join(
                        Markup('<h3>%s</h3>%s') % (activity.summary, activity.note)
                        for activity in own),
                    'email_to': user.email_formatted, 'auto_delete': True})
        activities.construction_mail_pending = False


class ProjectProject(models.Model):
    _inherit = 'project.project'

    # ------------------------------------------------------------------
    # Anotar
    # ------------------------------------------------------------------
    def _construction_watch(self, schedule):
        """Se llama antes de cambiar una fecha. Devuelve lo anotado o ``None``
        si ese cronograma no se avisa."""
        self.ensure_one()
        watched = self.env.cr.precommit.data.setdefault(WATCH, {})
        key = (self.id, schedule)
        if key not in watched:
            watched[key] = self._construction_watch_start(schedule)
        return watched[key]

    def _construction_watch_start(self, schedule):
        # sudo: el parámetro y la referencia no dependen de quien cambia.
        site_sudo = self.sudo()
        if not site_sudo.is_construction_site or not site_sudo._construction_calendar_company(
                ).construction_deviation_alert or not site_sudo[REFERENCE_FIELDS[schedule]]:
            return None
        self.env.cr.precommit.add(self.env['project.project']._construction_watch_done)
        return {'finish': self._construction_schedule_finish(schedule), 'user': self.env.uid,
                'rows': {}, 'notes': [], 'load': False}

    @api.model
    def _construction_watch_done(self):
        """Fin de la operación: mide y avisa. Devuelve el texto para la
        pantalla, por cronograma: ``{(obra, cronograma): texto}``."""
        watched = self.env.cr.precommit.data.pop(WATCH, None) or {}
        result = {}
        for (site_id, schedule), entry in watched.items():
            if not entry:
                continue
            site = self.with_user(entry['user']).browse(site_id)
            try:
                with self.env.cr.savepoint():
                    if site.sudo().exists():
                        result[site_id, schedule] = site._construction_measure(schedule, entry)
            except Exception:  # noqa: BLE001 (avisar nunca impide guardar las fechas)
                _logger.warning('Obra %s: no se pudo avisar el desvío', site_id, exc_info=True)
        return result

    def _construction_set_reference(self, baseline):
        res = super()._construction_set_reference(baseline)
        schedule = baseline.construction_schedule
        # Lo anotado se medía contra la anterior.
        self.env.cr.precommit.data.get(WATCH, {}).pop((self.id, schedule), None)
        try:
            with self.env.cr.savepoint():
                self._construction_measure_reference(schedule)
        except Exception:  # noqa: BLE001 (ver ``_construction_watch_done``)
            _logger.warning('Obra %s: no se pudo medir el desvío', self.id, exc_info=True)
        return res

    # ------------------------------------------------------------------
    # Medir
    # ------------------------------------------------------------------
    def _construction_deviation_state(self, schedule):
        """(línea base, fin de hoy, desvío, ¿se avisa?)"""
        self.ensure_one()
        reference = self._construction_reference(schedule)
        finish = self._construction_schedule_finish(schedule)
        days = self._construction_deviation(
            self.sudo()._construction_work_days(),
            reference and reference._construction_finish_date(), finish)
        # sudo: parámetro de la compañía.
        minimum = self.sudo()._construction_calendar_company().construction_deviation_days
        return reference, finish, days, days is not None and days >= max(minimum, 1)

    def _construction_measure(self, schedule, entry):
        """Una operación terminada: crea, actualiza o cierra el aviso."""
        self.ensure_one()
        reference, finish, days, late = self._construction_deviation_state(schedule)
        if finish == entry['finish'] or days is None:
            return ''
        activities_sudo = self._construction_deviation_activities(schedule)
        if not late:
            if activities_sudo and finish:
                activities_sudo.action_feedback(feedback=self.env._(
                    'El fin programado volvió a %s.', finish.strftime('%d/%m/%Y')))
            return self.env._('Desvío contra la línea base: %s.', self._construction_deviation_text(
                days)) if days else ''
        change = self._construction_change_text(schedule, entry)
        people = self._construction_deviation_people()
        notified = []
        for user, label in people:
            activity_sudo = activities_sudo.filtered(lambda a, user=user: a.user_id == user)[:1]
            if user == self.env.user and not activity_sudo:
                continue
            self._construction_deviation_notify(
                schedule, user, activity_sudo, reference, finish, days, entry['finish'], change)
            if user != self.env.user:
                notified.append(label)
        # Quien dejó la función conserva su aviso al día mientras lo tenga.
        for activity_sudo in activities_sudo.filtered(
                lambda a: a.user_id not in [user for user, _label in people]):
            self._construction_deviation_notify(
                schedule, activity_sudo.user_id, activity_sudo, reference, finish, days,
                entry['finish'], change)
        text = self.env._('Desvío contra la línea base: %s.', self._construction_deviation_text(days))
        if notified:
            text += ' ' + self.env._('Se avisó %s.', self.env._(' y ').join(notified))
        return text

    def _construction_measure_reference(self, schedule):
        """Con otra línea base de referencia, el aviso abierto se actualiza o
        se cierra."""
        activities_sudo = self._construction_deviation_activities(schedule)
        if not activities_sudo:
            return
        reference, finish, days, late = self._construction_deviation_state(schedule)
        if not late:
            activities_sudo.action_feedback(feedback=self.env._(
                'La línea base de referencia ahora es «%(name)s». Fin programado: %(finish)s.',
                name=reference.name, finish=finish.strftime('%d/%m/%Y') if finish else '—'))
            return
        change = self.env._('Nueva línea base de referencia: «%(name)s», por %(user)s.',
                            name=reference.name, user=self.env.user.name)
        for activity_sudo in activities_sudo:
            self._construction_deviation_notify(
                schedule, activity_sudo.user_id, activity_sudo, reference, finish, days, finish,
                change)

    def _construction_change_text(self, schedule, entry):
        """«Tarea 20: fin 21/07/2026 → 24/07/2026, por ‹autor›. Movió 20
        tareas.»: lo primero que se cambió y cuánto arrastró."""
        author = self.env.user.name
        if entry['load']:
            return self.env._('Cronograma de Project cargado de nuevo, por %s.', author)
        company = self.sudo()._construction_calendar_company()

        def day(value):
            return company._construction_site_date(value) if hasattr(value, 'hour') else value

        def text(value):
            return value.strftime('%d/%m/%Y') if value else '—'

        # sudo: el aviso resume el cambio completo, también lo que movió fuera
        # de lo que ve quien lo recibe; solo nombra la primera fila.
        if schedule == 'stages':
            names = ('date_start', 'date_end')
            rows_sudo = self.env['construction.space.stage'].sudo().browse(entry['rows']).exists()
        else:
            Task_sudo = self.env['project.task'].sudo()
            names = Task_sudo._gantt_date_fields()
            shown = set(Task_sudo.search(self.sudo()._construction_schedule_domain()).ids)
            rows_sudo = Task_sudo.browse(entry['rows']).exists().filtered(
                lambda t: t.id in shown and not t.child_ids)
        changed = []
        for row in rows_sudo:
            before = [day(value) for value in entry['rows'][row.id]]
            after = [day(name and row[name]) for name in names]
            if before != after:
                changed.append((row, before, after))
        if not changed:
            return entry['notes'][0] if entry['notes'] else self.env._(
                'Cambio en el cronograma, por %s.', author)
        row, before, after = changed[0]
        if not any(before):
            result = self.env._('%(name)s: agregada, fin %(after)s, por %(user)s.',
                                name=row.display_name, after=text(after[1]), user=author)
        elif before[1] != after[1]:
            result = self.env._('%(name)s: fin %(before)s → %(after)s, por %(user)s.',
                                name=row.display_name, before=text(before[1]),
                                after=text(after[1]), user=author)
        else:
            result = self.env._('%(name)s: inicio %(before)s → %(after)s, por %(user)s.',
                                name=row.display_name, before=text(before[0]),
                                after=text(after[0]), user=author)
        moved = len(changed) - 1
        if moved:
            result += ' ' + (
                self.env._('Movió %s etapas.', moved) if schedule == 'stages' and moved > 1
                else self.env._('Movió 1 etapa.') if schedule == 'stages'
                else self.env._('Movió %s tareas.', moved) if moved > 1
                else self.env._('Movió 1 tarea.'))
        return result

    # ------------------------------------------------------------------
    # Avisar
    # ------------------------------------------------------------------
    def _construction_deviation_people(self):
        """[(usuario, cómo se le nombra)]: una vez, aunque tenga las dos
        funciones. Si falta uno, se avisa al otro."""
        self.ensure_one()
        # sudo: los responsables de la obra.
        site_sudo = self.sudo()
        manager, coordinator = site_sudo.construction_operations_manager_id, site_sudo.user_id
        people = []
        if coordinator and coordinator != manager:
            people.append((coordinator, self.env._('al coordinador')))
        if manager:
            people.append((manager, self.env._('al gerente')))
        return [(user, label) for user, label in people if user.active and not user.share]

    def _construction_deviation_activities(self, schedule):
        """Los avisos abiertos de un cronograma."""
        self.ensure_one()
        # sudo: son de otras personas y los lleva el sistema.
        return self.env['mail.activity'].sudo().search([
            ('res_model', '=', self._name), ('res_id', '=', self.id),
            ('construction_schedule', '=', schedule),
            ('activity_type_id', '=', self.env.ref(ACTIVITY).id)])

    def _construction_deviation_notify(self, schedule, user, activity_sudo, reference, finish, days,
                                       before, change):
        self.ensure_one()
        today = fields.Date.to_string(fields.Date.context_today(self))
        data = dict(activity_sudo.construction_deviation or {
            'from': fields.Date.to_string(before) if before else False, 'days': []})
        groups = [[day, list(lines)] for day, lines in data['days']]
        if not groups or groups[-1][0] != today:
            groups.append([today, []])
        groups[-1][1].append(change)
        data['days'] = groups
        # sudo: parámetro de la compañía.
        company_sudo = self.sudo()._construction_calendar_company()
        values = {
            'note': self._construction_deviation_note(schedule, reference, finish, days, data),
            'construction_deviation': data,
            'construction_mail_pending': company_sudo.construction_deviation_mail}
        if activity_sudo:
            activity_sudo.write(values)
            return
        # sudo: quien cambia una fecha puede no editar la obra. Sin el correo
        # propio de la actividad: el del día va aparte y es opcional.
        self.sudo().with_context(mail_activity_quick_update=True).activity_schedule(
            ACTIVITY, user_id=user.id, construction_schedule=schedule,
            summary=self.env._('Desvío del cronograma · %s', self.sudo().display_name), **values)

    def _construction_deviation_note(self, schedule, reference, finish, days, data):
        self.ensure_one()

        def text(value):
            return fields.Date.to_date(value).strftime('%d/%m/%Y') if value else '—'

        parts = [
            Markup('<p>%s<br/>%s') % (
                Markup(self.env._('Fin programado: %(before)s → <b>%(after)s</b>')) % {
                    'before': text(data['from']), 'after': text(finish)},
                Markup(self.env._('Desvío contra «%(name)s»: <b class="text-danger">%(days)s</b>')) % {
                    'name': reference.name, 'days': self._construction_deviation_text(days)})]
        # sudo: el plazo contractual de la obra.
        excess = self.sudo()._construction_contract_excess(finish)
        if excess:
            parts.append(Markup('<br/>%s') % (
                self.env._('Supera el plazo contractual en 1 día calendario.') if excess == 1
                else self.env._('Supera el plazo contractual en %s días calendario.', excess)))
        parts.append(Markup('</p>'))
        for day, lines in data['days']:
            parts.append(Markup('<p class="mb-0">%s</p><ol>%s</ol>') % (
                self.env._('Cambios del %s:', text(day)),
                Markup().join(Markup('<li>%s</li>') % line for line in lines)))
        parts.append(Markup('<p><a class="btn btn-primary" href="%s/odoo/%s/action-%s">%s</a></p>') % (
            self.get_base_url(), self.id, OPEN_ACTIONS[schedule],
            self.env._('Abrir cronograma')))
        return Markup().join(parts)


class ProjectTask(models.Model):
    _inherit = 'project.task'

    def _construction_watch_rows(self):
        """Anota las fechas de antes de las tareas de una obra."""
        names = self._gantt_date_fields()
        # sudo: solo se lee la obra y las fechas que ya se van a cambiar.
        for site_sudo, tasks_sudo in self.sudo().grouped('project_id').items():
            if not site_sudo.is_construction_site:
                continue
            entry = site_sudo.with_env(self.env)._construction_watch('tasks')
            if entry:
                for task in tasks_sudo:
                    entry['rows'].setdefault(
                        task.id, tuple(name and task[name] for name in names))

    @api.model_create_multi
    def create(self, vals_list):
        _start, end = self._gantt_date_fields()
        default = self.env.context.get('default_project_id')
        ids = {vals.get('project_id') or default for vals in vals_list if end and vals.get(end)}
        # sudo: solo se mira si es una obra con línea base.
        sites_sudo = self.env['project.project'].sudo().browse(
            [project_id for project_id in ids if project_id]).filtered('is_construction_site')
        entries = {site.id: site.with_env(self.env)._construction_watch('tasks') for site in sites_sudo}
        tasks = super().create(vals_list)
        if any(entries.values()):
            for task in tasks:
                entry = entries.get(task.project_id.id)
                if entry:
                    entry['rows'].setdefault(task.id, (False, False))
        return tasks

    def write(self, vals):
        if {*self._gantt_date_fields(), 'active', 'project_id'} & set(vals):
            self._construction_watch_rows()
        return super().write(vals)

    def unlink(self):
        self._construction_watch_rows()
        for site in self.project_id.filtered('is_construction_site'):
            entry = site._construction_watch('tasks')
            if entry:
                tasks = self.filtered(lambda t, site=site: t.project_id == site)
                entry['notes'].append(self.env._(
                    '%(name)s: eliminada, por %(user)s.', name=tasks[:1].display_name,
                    user=self.env.user.name))
        return super().unlink()


class ConstructionSpaceStage(models.Model):
    _inherit = 'construction.space.stage'

    @api.model_create_multi
    def create(self, vals_list):
        # sudo: solo se mira de qué obra es cada ambiente.
        sites_sudo = self.env['project.task'].sudo().browse(
            {vals['space_task_id'] for vals in vals_list if vals.get('space_task_id')}).project_id
        entries = {site.id: site.with_env(self.env)._construction_watch('stages')
                   for site in sites_sudo}
        stages = super().create(vals_list)
        for stage in stages:
            entry = entries.get(stage.project_id.id)
            if entry:
                entry['rows'].setdefault(stage.id, (False, False))
        return stages

    def write(self, vals):
        if {'date_start', 'date_end'} & set(vals):
            for stage in self:
                entry = stage.project_id and stage.project_id._construction_watch('stages')
                if entry:
                    entry['rows'].setdefault(stage.id, (stage.date_start, stage.date_end))
        return super().write(vals)

    def unlink(self):
        for stage in self:
            entry = stage.project_id and stage.project_id._construction_watch('stages')
            if entry:
                entry['notes'].append(self.env._(
                    '%(name)s: eliminada, por %(user)s.', name=stage.display_name,
                    user=self.env.user.name))
        return super().unlink()

    def action_gantt_reschedule(self, date_start, date_end, chain=False):
        """El mensaje de la etapa movida dice el desvío y a quién se avisó."""
        result = super().action_gantt_reschedule(date_start, date_end, chain=chain)
        texts = self.env['project.project']._construction_watch_done()
        result['deviation'] = texts.get((self.project_id.id, 'stages'), '')
        return result


class ConstructionScheduleLoad(models.Model):
    _inherit = 'construction.schedule.load'

    @api.model
    def _load(self, project, data, filename, content=None):
        entry = project._construction_watch('tasks')
        if entry:
            entry['load'] = True
        return super()._load(project, data, filename, content)


class GanttData(models.AbstractModel):
    _inherit = 'al.gantt.data'

    @api.model
    def _construction_result_term(self, result):
        """«Encadenar» dice el desvío y a quién se avisó."""
        texts = self.env['project.project']._construction_watch_done()
        result = super()._construction_result_term(result)
        text = ' '.join(text for (_site, schedule), text in texts.items()
                        if schedule == 'tasks' and text)
        if text and result.get('chain'):
            result['chain']['text'] = ' '.join(filter(None, [result['chain']['text'], text]))
        return result
