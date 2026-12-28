# -*- coding: utf-8 -*-
"""Calendario y plazo contractual de la obra (paquete 20, CR-162).

La obra puede decir sus días laborables, si trabaja los feriados y qué otros
días no trabaja. Sin esos datos responde con el calendario de la compañía, así
que las obras que no los usan dan las mismas fechas de siempre. Los métodos
llevan los nombres de los de la compañía: quien calcula fechas de una obra pide
los días a la obra. Los pagos, las liquidaciones y las horas siguen con la
compañía.
"""
from datetime import timedelta

from odoo import api, fields, models
from odoo.exceptions import ValidationError

from odoo.addons.al_project_gantt_base.tools.schedule_engine import WorkDays

WORK_WEEKS = {'mon_fri': range(5), 'mon_sat': range(6), 'mon_sun': range(7)}
#: Más días calendario que esto no es un plazo: es un número mal escrito.
MAX_CONTRACT_DAYS = 3650


class ConstructionSiteDayOff(models.Model):
    _name = 'construction.site.day.off'
    _description = 'Día no laborable de la obra'
    _order = 'date, id'
    _rec_name = 'date'

    project_id = fields.Many2one(
        'project.project', string='Obra', ondelete='cascade', index=True)
    company_id = fields.Many2one(related='project_id.company_id')
    date = fields.Date(string='Fecha', required=True)
    reason = fields.Char(string='Motivo')

    _project_date_unique = models.Constraint(
        'UNIQUE(project_id, date)', 'Ese día no laborable ya está en la lista de la obra.')


class ConstructionSiteCalendarMixin(models.AbstractModel):
    """Lo que comparten la obra y la cotización de la que nace."""
    _name = 'construction.site.calendar.mixin'
    _description = 'Calendario y plazo contractual de una obra'

    construction_contract_days = fields.Integer(
        string='Plazo contractual (días calendario)', copy=True,
        help='Los días calendario que firma el cliente, contando el primero.')
    construction_contract_end = fields.Date(
        string='Fin contractual', compute='_compute_construction_contract_end',
        help='Inicio de la obra más el plazo contractual, menos un día.')
    construction_work_week = fields.Selection(
        [('mon_fri', 'Lunes a viernes'), ('mon_sat', 'Lunes a sábado'),
         ('mon_sun', 'Lunes a domingo')],
        string='Días laborables de la obra',
        help='Vacío: los días de trabajo de la compañía.')
    construction_holiday_mode = fields.Selection(
        [('off', 'No se trabaja'), ('work', 'Se trabaja')], string='Feriados',
        help='Vacío: no se trabaja.')
    # Cada modelo pone el inverso.
    construction_day_off_ids = fields.One2many(
        'construction.site.day.off', 'project_id', string='Otros días no laborables de la obra',
        copy=True)

    @api.constrains('construction_contract_days')
    def _check_construction_contract_days(self):
        for record in self:
            if not 0 <= record.construction_contract_days <= MAX_CONTRACT_DAYS:
                raise ValidationError(self.env._(
                    'El plazo contractual va de 1 a %s días calendario.', MAX_CONTRACT_DAYS))

    def _construction_contract_start(self):
        """Fecha desde la que corre el plazo."""
        return False

    def _compute_construction_contract_end(self):
        for record in self:
            start, days = record._construction_contract_start(), record.construction_contract_days
            record.construction_contract_end = start + timedelta(days=days - 1) \
                if start and days > 0 else False

    def _construction_contract_excess(self, day):
        """Días calendario en que ``day`` pasa del fin contractual."""
        self.ensure_one()
        end = self.construction_contract_end
        return (day - end).days if day and end and day > end else 0

    # ------------------------------------------------------------------
    # Días hábiles
    # ------------------------------------------------------------------
    def _construction_calendar_company(self):
        self.ensure_one()
        return self.company_id or self.env.company

    def _construction_days_off(self):
        """{fecha: motivo} de los otros días no laborables."""
        self.ensure_one()
        # sudo: quien ve una fecha del cronograma puede no leer la lista.
        return {line.date: line.reason or '' for line in self.sudo().construction_day_off_ids
                if line.date}

    def _construction_has_calendar(self):
        self.ensure_one()
        return bool(self.construction_work_week or self.construction_holiday_mode
                    or self._construction_days_off())

    def _construction_site_weekdays(self):
        self.ensure_one()
        if self.construction_work_week:
            return set(WORK_WEEKS[self.construction_work_week])
        return self._construction_calendar_company()._construction_site_weekdays()

    def _construction_is_holiday(self, day):
        """Feriado que la obra no trabaja."""
        self.ensure_one()
        return self.construction_holiday_mode != 'work' \
            and self._construction_calendar_company()._construction_is_holiday(day)

    def _construction_work_days(self):
        """Días hábiles de la obra (``WorkDays``). El objeto guarda cada día
        que ya respondió: en un cálculo largo se pide una vez y se reusa."""
        self.ensure_one()
        company = self._construction_calendar_company()
        weekdays, days_off = self._construction_site_weekdays(), self._construction_days_off()
        works_holidays = self.construction_holiday_mode == 'work'
        return WorkDays(
            lambda day: day.weekday() in weekdays and day not in days_off
            and (works_holidays or not company._construction_is_holiday(day)),
            to_day=company._construction_site_date,
            to_datetime=lambda day, end=False: company._construction_site_datetime(day, end=end))

    def _construction_is_site_day(self, day):
        return self._construction_work_days().is_work_day(day)

    def _construction_next_site_day(self, day):
        """``day`` o el siguiente día hábil de la obra."""
        return self._construction_work_days().on_or_after(day)

    def _construction_add_site_days(self, start, days):
        """Último día de un tramo de ``days`` días hábiles desde ``start``."""
        calendar = self._construction_work_days()
        return calendar.finish(calendar.on_or_after(start), max(int(days or 1), 1))

    def _construction_count_site_days(self, start, end):
        """Días hábiles entre dos fechas, las dos incluidas (al menos 1)."""
        return max(self._construction_work_days().count(start, end), 1)

    # ------------------------------------------------------------------
    # Textos y paso de una obra a otra pantalla
    # ------------------------------------------------------------------
    def _construction_calendar_vals(self):
        """Los datos del calendario y del plazo, para pasarlos de la cotización
        a la obra o a la hoja."""
        self.ensure_one()
        return {
            'construction_contract_days': self.construction_contract_days,
            'construction_work_week': self.construction_work_week,
            'construction_holiday_mode': self.construction_holiday_mode,
            'days_off': sorted(self._construction_days_off().items()),
        }

    def _construction_calendar_changes(self, values):
        """Lo que cambiaría con ``values`` (como ``_construction_calendar_vals``;
        una clave ausente no se toca): ([(etiqueta, antes, después)], valores)."""
        self.ensure_one()
        changes, vals = [], {}
        for name in ('construction_contract_days', 'construction_work_week',
                     'construction_holiday_mode'):
            if name in values and (values[name] or False) != (self[name] or False):
                label = self._fields[name]._description_string(self.env)
                changes.append((label, self._construction_calendar_text(name, self[name]),
                                self._construction_calendar_text(name, values[name])))
                vals[name] = values[name] or False
        if 'days_off' in values:
            wanted, current = dict(values['days_off']), self._construction_days_off()
            if wanted != current:
                changes.append((
                    self._fields['construction_day_off_ids']._description_string(self.env),
                    self._construction_calendar_text('days_off', current),
                    self._construction_calendar_text('days_off', wanted)))
                vals['construction_day_off_ids'] = [(5, 0, 0)] + [
                    (0, 0, {'date': day, 'reason': reason}) for day, reason in wanted.items()]
        return changes, vals

    def _construction_set_calendar(self, values):
        """Escribe lo que cambia y devuelve [(etiqueta, antes, después)]."""
        changes, vals = self._construction_calendar_changes(values)
        if vals:
            self.write(vals)
        return changes

    def _construction_calendar_text(self, name, value):
        if name == 'days_off':
            return ', '.join(day.strftime('%d/%m/%Y') for day in sorted(value)) \
                or self.env._('(ninguno)')
        if name == 'construction_contract_days':
            return str(value) if value else self.env._('(vacío)')
        labels = dict(self._fields[name]._description_selection(self.env))
        return labels.get(value) or self.env._('(el de la compañía)')

    def _construction_calendar_summary(self, start, end):
        """Lo que muestra el asistente del cronograma sobre el calendario."""
        self.ensure_one()
        company = self._construction_calendar_company()
        weekdays = sorted(self._construction_site_weekdays())
        names = [self.env._('lunes'), self.env._('martes'), self.env._('miércoles'),
                 self.env._('jueves'), self.env._('viernes'), self.env._('sábado'),
                 self.env._('domingo')]
        week = self._construction_calendar_text('construction_work_week',
                                                self.construction_work_week) \
            if self.construction_work_week else ', '.join(names[day] for day in weekdays)
        holidays, day = [], start
        while start and end and day <= end:
            if day.weekday() in weekdays and company._construction_is_holiday(day):
                holidays.append(day)
            day += timedelta(days=1)
        return {
            'week': week, 'own_week': bool(self.construction_work_week),
            'works_holidays': self.construction_holiday_mode == 'work',
            'holidays': [day.isoformat() for day in holidays],
            'days_off': [{'date': day.isoformat(), 'reason': reason}
                         for day, reason in sorted(self._construction_days_off().items())],
            'contract_days': self.construction_contract_days or 0,
            'contract_end': self.construction_contract_end
            and self.construction_contract_end.isoformat() or False,
        }


class ProjectProject(models.Model):
    _name = 'project.project'
    _inherit = ['project.project', 'construction.site.calendar.mixin']

    construction_calendar_warning = fields.Text(
        string='Aviso del calendario', compute='_compute_construction_calendar_warning')
    construction_contract_days = fields.Integer(tracking=True)
    construction_work_week = fields.Selection(tracking=True)
    construction_holiday_mode = fields.Selection(tracking=True)

    def _construction_contract_start(self):
        return self.date_start

    @api.depends('date_start', 'construction_contract_days')
    def _compute_construction_contract_end(self):
        return super()._compute_construction_contract_end()

    def _gantt_work_calendar(self):
        """El Gantt de la suite calcula las obras con sus días hábiles."""
        self.ensure_one()
        if not self.is_construction_site:
            return super()._gantt_work_calendar()
        return self._construction_work_days()

    # ------------------------------------------------------------------
    # Cambio de calendario con fechas ya programadas
    # ------------------------------------------------------------------
    def _construction_off_calendar(self):
        """(tareas, etapas) que empiezan o terminan en un día no laborable."""
        self.ensure_one()
        calendar = self._construction_work_days()
        Task = self.env['project.task']
        start_field, end_field = Task._gantt_date_fields()
        tasks = Task
        if start_field and end_field:
            # Con un solo cronograma, una partida sin actividades también tiene
            # fechas propias.
            level = [] if self.construction_single_schedule else [('construction_level', '=', False)]
            tasks = Task.search(level + [
                ('project_id', '=', self.id), ('child_ids', '=', False), ('state', 'not in', ('1_done', '1_canceled')),
                (start_field, '!=', False), (end_field, '!=', False)]).filtered(
                    lambda t: not calendar.is_work_day(calendar.to_day(t[start_field]))
                    or not calendar.is_work_day(calendar.to_day(t[end_field])))
        stages = self.env['construction.space.stage'].search(
            [('project_id', '=', self.id)]).filtered(
                lambda s: (s.date_start and not calendar.is_work_day(s.date_start))
                or (s.date_end and not calendar.is_work_day(s.date_end)))
        return tasks, stages

    @api.depends('construction_work_week', 'construction_holiday_mode',
                 'construction_day_off_ids.date')
    def _compute_construction_calendar_warning(self):
        for project in self:
            message = False
            origin = project._origin
            if project.is_construction_site and origin and origin._construction_has_calendar():
                tasks, stages = origin._construction_off_calendar()
                if tasks or stages:
                    message = self.env._(
                        'Cambió el calendario de la obra. %(tasks)s tareas y %(stages)s etapas '
                        'empiezan o terminan en un día no laborable.',
                        tasks=len(tasks), stages=len(stages))
            project.construction_calendar_warning = message

    def action_construction_edit_calendar(self):
        self.ensure_one()
        return self.env['construction.site.calendar.wizard']._construction_open(
            {'project_id': self.id}, self)

    def action_construction_off_calendar(self):
        """Nombra las tareas y etapas que quedaron en un día no laborable."""
        self.ensure_one()
        tasks, stages = self._construction_off_calendar()
        dialog = self.env['construction.off.calendar.wizard'].create({
            'project_id': self.id,
            'task_ids': [(6, 0, tasks.ids)], 'stage_ids': [(6, 0, stages.ids)]})
        return {
            'type': 'ir.actions.act_window', 'name': self.env._('Fechas en días no laborables'),
            'res_model': dialog._name, 'res_id': dialog.id, 'view_mode': 'form', 'target': 'new',
        }


class ConstructionOffCalendarWizard(models.TransientModel):
    _name = 'construction.off.calendar.wizard'
    _description = 'Tareas y etapas en días no laborables'

    project_id = fields.Many2one('project.project', string='Obra', readonly=True)
    task_ids = fields.Many2many('project.task', string='Tareas', readonly=True)
    stage_ids = fields.Many2many('construction.space.stage', string='Etapas', readonly=True)
