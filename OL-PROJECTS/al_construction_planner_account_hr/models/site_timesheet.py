# -*- coding: utf-8 -*-
"""Tareo de obra (paquete 9, CR-86).

Uno por obra y periodo de planilla. Lo arma el sistema con la marcación en
la sede de la obra y el tareo de la cuadrilla por partida del portal. Lo
revisa quien estuvo en la obra antes de que llegue a la planilla:

1. el maestro de obra corrige con motivo y envía (portal);
2. el residente aprueba o devuelve (portal);
3. el coordinador de obra y RR. HH. aprueban con la validación por niveles
   de la compañía (ERP); una devolución lo regresa al residente con su
   motivo;
4. RR. HH. lo aplica al tareaje del periodo.

Las personas no escriben el estado ni las cifras calculadas: lo hacen las
acciones, que comprueban el papel y escriben con ``sudo`` (regla de la suite
del 16-nov-2026)."""
from collections import defaultdict
from datetime import timedelta

from dateutil.relativedelta import relativedelta

from odoo import api, fields, models
from odoo.exceptions import AccessError, UserError

STATES = [
    ('draft', 'Por enviar'),
    ('sent', 'Con el residente'),
    ('to_approve', 'En aprobación'),
    ('approved', 'Aprobado'),
    ('applied', 'Aplicado al tareaje'),
    ('cancel', 'Anulado'),
]
#: Estados que cuentan como «aprobado» para el devengado (CR-75).
APPROVED_STATES = ('approved', 'applied')
#: Campos que el maestro de obra corrige en una línea (con motivo).
EDITABLE_FIELDS = ('hours', 'he25', 'he35', 'absence', 'tardiness', 'permission', 'discount')


class ConstructionSiteTimesheet(models.Model):
    _name = 'construction.site.timesheet'
    _description = 'Tareo de obra'
    _inherit = ['mail.thread', 'mail.activity.mixin', 'tier.validation',
                'construction.accrual.dashboard.mixin', 'construction.responsibles.mixin']
    _order = 'date_from desc, project_id'
    _check_company_auto = True

    _state_from = ['to_approve']
    _state_to = ['approved']
    _cancel_state = 'cancel'
    # Paquete 10, CR-94: un solo juego de botones («Aprobar» y «Devolver»);
    # OCA no agrega su franja ni sus botones. Los niveles siguen decidiendo
    # quién aprueba y en qué orden.
    _tier_validation_manual_config = True

    name = fields.Char(string='Tareo', compute='_compute_name', store=True)
    project_id = fields.Many2one('project.project', string='Obra', required=True, index=True,
                                 readonly=True)
    company_id = fields.Many2one('res.company', string='Compañía', required=True, index=True,
                                 readonly=True)
    construction_coordinator_id = fields.Many2one(
        'res.users', string='Coordinador de obra (regla)', store=True,
        related='project_id.construction_coordination_id')
    date_from = fields.Date(string='Desde', required=True, readonly=True)
    date_to = fields.Date(string='Hasta', required=True, readonly=True)
    date_deadline = fields.Date(
        string='Fecha límite', readonly=True,
        help='Día de liquidación de la compañía después del periodo: el tareo sigue el ciclo de '
             'la planilla.')
    state = fields.Selection(STATES, string='Estado', default='draft', required=True,
                             readonly=True, tracking=True, copy=False)
    line_ids = fields.One2many('construction.site.timesheet.line', 'timesheet_id',
                               string='Días', readonly=True)
    partida_ids = fields.One2many('construction.site.timesheet.partida', 'timesheet_id',
                                  string='Reparto por partida', readonly=True)
    employee_count = fields.Integer(string='Personas', compute='_compute_totals', store=True)
    hours_total = fields.Float(string='Horas normales', compute='_compute_totals', store=True)
    he25_total = fields.Float(string='HE 25 %', compute='_compute_totals', store=True)
    he35_total = fields.Float(string='HE 35 %', compute='_compute_totals', store=True)
    absence_total = fields.Integer(string='Faltas', compute='_compute_totals', store=True)
    alert_count = fields.Integer(string='Alertas', compute='_compute_totals', store=True)
    return_reason = fields.Text(string='Motivo de la última devolución', readonly=True)
    # Paquete 10, CR-94, punto 3: la validación por niveles borra sus
    # revisiones al devolver; quién devolvió y cuándo quedan aquí.
    returned_by_id = fields.Many2one('res.users', string='Devuelto por', readonly=True,
                                     copy=False)
    returned_date = fields.Datetime(string='Devuelto el', readonly=True, copy=False)
    sent_by_id = fields.Many2one('res.users', string='Enviado por', readonly=True)
    resident_by_id = fields.Many2one('res.users', string='Aprobado por el residente',
                                     readonly=True)
    applied_by_id = fields.Many2one('res.users', string='Aplicado por', readonly=True)
    tareaje_id = fields.Many2one('hr.tareaje.manager', string='Tareaje', readonly=True)

    _project_period_unique = models.Constraint(
        'unique(project_id, date_from)', 'La obra ya tiene un tareo para ese periodo.')

    approval_label = fields.Char(string='Situación', compute='_compute_approval_label',
                                 help='Estado y, en aprobación, quién debe aprobar ahora.')

    approval_turn = fields.Char(
        string='Le toca a', compute='_compute_approval_label',
        help='Nivel pendiente de la validación por niveles y quién lo aprueba (paquete 10, '
             'CR-94).')

    @api.depends('state', 'review_ids.status', 'review_ids.sequence')
    def _compute_approval_label(self):
        labels = dict(self._fields['state'].selection)
        for record in self:
            label = labels.get(record.state, '')
            if record.state == 'to_approve':
                # Como OCA (_can_review_value): le toca al nivel «pending» de
                # secuencia de revisión más baja.
                pending = record.review_ids.filtered(
                    lambda r: r.status in ('waiting', 'pending')).sorted(
                    lambda r: (r.status != 'pending', r.sequence))[:1]
                name = pending.definition_id.name or ''
                who = name.split(':', 1)[-1].strip() if name else ''
                label = self.env._('Por aprobar: %s', who) if who else label
            turn = ''
            if record.state == 'to_approve':
                users = pending.reviewer_ids[:2]
                turn = ' · '.join(filter(None, [label, ', '.join(users.mapped('name'))]))
            record.approval_label = label
            record.approval_turn = turn

    period_label = fields.Char(string='Periodo de planilla', compute='_compute_period_label')
    person_html = fields.Html(
        string='Por persona', compute='_compute_person_html', sanitize=False,
        help='Una fila por persona y los días del periodo en columnas, con los totales y el '
             'reparto por partida (paquete 10, CR-94).')

    @api.depends('line_ids', 'partida_ids', 'date_from', 'date_to')
    def _compute_person_html(self):
        """Tabla «Por persona»: la persona fija a la izquierda y los totales
        fijos a la derecha; con periodo mensual solo se desplazan los días.
        La celda muestra las horas normales, «F» si es falta y «P» si es
        permiso; la tardanza y el descuento van en su título."""
        from markupsafe import Markup, escape
        sticky = 'position:sticky;background:var(--o-view-background-color,#fff);z-index:1;'
        for record in self:
            if not (record.date_from and record.date_to) or not record.line_ids:
                record.person_html = False
                continue
            days = [record.date_from + timedelta(days=i)
                    for i in range((record.date_to - record.date_from).days + 1)]
            by_person = {}
            for line in record.line_ids:
                by_person.setdefault(line.employee_id, {})[line.date] = line
            partidas = {}
            for row in record.partida_ids:
                partidas.setdefault(row.employee_id, []).append(
                    '%s %s h' % (row.plan_line_id.task_id.name or row.plan_line_id.display_name,
                                 ('%.1f' % row.hours).rstrip('0').rstrip('.')))
            head = Markup('').join(
                Markup('<th class="text-center" style="min-width:44px">%s</th>') % day.strftime(
                    '%d') for day in days)
            totals_head = Markup(
                '<th class="text-end" style="%(s)sright:240px">Normales</th>'
                '<th class="text-end" style="%(s)sright:180px">HE 25 %%</th>'
                '<th class="text-end" style="%(s)sright:120px">HE 35 %%</th>'
                '<th class="text-end" style="%(s)sright:60px">Faltas</th>'
                '<th style="%(s)sright:0;min-width:60px">Partidas</th>') % {'s': Markup(sticky)}
            body = Markup('')
            for employee in sorted(by_person, key=lambda e: e.name or ''):
                lines = by_person[employee]
                cells = Markup('')
                for day in days:
                    line = lines.get(day)
                    if not line:
                        cells += Markup('<td class="text-center text-muted">·</td>')
                        continue
                    text = 'F' if line.absence else 'P' if line.permission else \
                        ('%.2f' % line.hours).rstrip('0').rstrip('.') or '0'
                    title = []
                    if line.tardiness:
                        title.append(self.env._('Tardanza %s h', line.tardiness))
                    if line.discount:
                        title.append(self.env._('Descuento %s h', line.discount))
                    if line.computed_hours:
                        title.append(self.env._('Marcación %s h', line.computed_hours))
                    if line.reason:
                        title.append(self.env._('Corregido: %s', line.reason))
                    css = 'text-center'
                    if line.alert:
                        css += ' bg-warning-subtle'
                    elif line.reason:
                        css += ' bg-info-subtle'
                    cells += Markup('<td class="%s" title="%s">%s</td>') % (
                        css, ' · '.join(title), text)
                values = list(lines.values())
                fmt = lambda v: ('%.2f' % v).rstrip('0').rstrip('.') or '0'  # noqa: E731
                body += Markup(
                    '<tr><th style="%(s)sleft:0;min-width:220px;max-width:220px;overflow:hidden;'
                    'text-overflow:ellipsis" title="%(name)s">%(name)s</th>%(cells)s'
                    '<td class="text-end" style="%(s)sright:240px">%(hours)s</td>'
                    '<td class="text-end" style="%(s)sright:180px">%(he25)s</td>'
                    '<td class="text-end" style="%(s)sright:120px">%(he35)s</td>'
                    '<td class="text-end" style="%(s)sright:60px">%(absence)s</td>'
                    '<td style="%(s)sright:0;min-width:60px" title="%(partidas)s">%(count)s</td></tr>') % {
                    's': Markup(sticky), 'name': employee.name, 'cells': cells,
                    'hours': fmt(sum(l.hours for l in values)),
                    'he25': fmt(sum(l.he25 for l in values)),
                    'he35': fmt(sum(l.he35 for l in values)),
                    'absence': sum(1 for l in values if l.absence),
                    'partidas': '\n'.join(partidas.get(employee, [])),
                    'count': len(partidas.get(employee, [])) or '—'}
            record.person_html = Markup(
                '<div class="o_construction_timesheet_grid" style="overflow-x:auto;max-width:100%%">'
                '<table class="table table-sm table-bordered mb-0" style="white-space:nowrap">'
                '<thead><tr><th style="%(s)sleft:0;min-width:220px;max-width:220px">Persona</th>%(head)s%(totals)s'
                '</tr></thead><tbody>%(body)s</tbody></table></div>') % {
                's': Markup(sticky), 'head': head, 'totals': totals_head, 'body': body}

    def _compute_period_label(self):
        for record in self:
            if not (record.date_from and record.date_to):
                record.period_label = ''
            elif record.date_from.day == 1 and record.date_to.month == record.date_from.month \
                    and (record.date_to + timedelta(days=1)).day == 1:
                record.period_label = self.env._('Mes %s', record.date_from.strftime('%m/%Y'))
            else:
                record.period_label = self.env._('Semana %(start)s–%(end)s',
                                                 start=record.date_from.strftime('%d'),
                                                 end=record.date_to.strftime('%d/%m'))

    @api.model
    def _accrual_dashboard_cards(self, domain, flags):
        """Dónde está cada tareo de la lista (patrón del tablero de Compras)."""
        count = self.search_count
        return [
            self._accrual_card('draft', self.env._('Por enviar (maestro de obra)'),
                               count(domain + [('state', '=', 'draft')]), tone='info',
                               filter_name='to_send'),
            self._accrual_card('sent', self.env._('Con el residente'),
                               count(domain + [('state', '=', 'sent')]), tone='info',
                               filter_name='with_resident'),
            self._accrual_card('mine', self.env._('Por aprobar: yo'),
                               count(domain + [('state', '=', 'to_approve'),
                                               ('reviewer_ids', 'in', self.env.user.ids)]),
                               tone='warning', filter_name='to_review_me'),
            self._accrual_card('apply', self.env._('Por aplicar al tareaje'),
                               count(domain + [('state', '=', 'approved')]), tone='success',
                               filter_name='to_apply'),
            self._accrual_card('late', self.env._('Vencidos'),
                               count(domain + [('date_deadline', '<', fields.Date.context_today(self)),
                                               ('state', 'in', ('draft', 'sent', 'to_approve'))]),
                               tone='danger', filter_name='overdue'),
            self._accrual_card('alerts', self.env._('Con alertas'),
                               count(domain + [('alert_count', '>', 0)]), tone='danger',
                               filter_name='with_alerts'),
        ]

    @api.depends('project_id.name', 'date_from', 'date_to')
    def _compute_name(self):
        for record in self:
            record.name = '%s · %s – %s' % (
                record.project_id.name or '', record.date_from and record.date_from.strftime('%d/%m') or '',
                record.date_to and record.date_to.strftime('%d/%m/%Y') or '')

    @api.depends('line_ids.hours', 'line_ids.he25', 'line_ids.he35', 'line_ids.absence',
                 'line_ids.alert')
    def _compute_totals(self):
        for record in self:
            lines = record.line_ids
            record.employee_count = len(lines.employee_id)
            record.hours_total = sum(lines.mapped('hours'))
            record.he25_total = sum(lines.mapped('he25'))
            record.he35_total = sum(lines.mapped('he35'))
            record.absence_total = len(lines.filtered('absence'))
            record.alert_count = len(lines.filtered('alert'))

    # ------------------------------------------------------------------
    # Periodo y armado
    # ------------------------------------------------------------------
    @api.model
    def _accrual_period_bounds(self, project, day):
        """(desde, hasta) del periodo de planilla de ``day``: la semana de la
        obra o el mes, según la compañía."""
        company = project.company_id or project.construction_sale_order_id.company_id \
            or self.env.company
        if company.construction_timesheet_period == 'month':
            first = day.replace(day=1)
            return first, first + relativedelta(day=31)
        return project._construction_period(day)

    @api.model
    def _accrual_get_or_create(self, project, day):
        """El tareo de la obra para el periodo de ``day``; lo arma si no
        existe. Lo llaman el portal y el cierre; escribe con sudo."""
        date_from, date_to = self._accrual_period_bounds(project, day)
        Timesheet_sudo = self.sudo()
        record = Timesheet_sudo.search([('project_id', '=', project.id),
                                        ('date_from', '=', date_from)], limit=1)
        if record:
            return record
        company = project.company_id or project.construction_sale_order_id.company_id \
            or self.env.company
        deadline = False
        if company.construction_timesheet_period == 'week':
            deadline = project._construction_settlement_dates(date_from)[0]
        record = Timesheet_sudo.create({
            'project_id': project.id, 'company_id': company.id,
            'date_from': date_from, 'date_to': date_to, 'date_deadline': deadline})
        record._accrual_build()
        return record

    def _accrual_site_attendance(self):
        """{(persona, día): horas} de la marcación en las sedes de la obra
        en el periodo, más {(persona, día): otras obras} con marcación en
        otra sede el mismo día."""
        self.ensure_one()
        company = self.company_id
        # sudo: la marcación es de RR. HH.; el tareo solo suma sus horas.
        project_sudo = self.project_id.sudo()
        sites = project_sudo.construction_hr_site_ids
        start = company._construction_site_day_bounds(self.date_from)[0]
        end = company._construction_site_day_bounds(self.date_to)[1]
        Attendance_sudo = self.env['hr.attendance'].sudo()
        hours = defaultdict(float)
        if sites:
            for attendance in Attendance_sudo.search([
                    ('l10n_pe_construction_site_id', 'in', sites.ids),
                    ('check_in', '>=', start), ('check_in', '<', end)]):
                day = company._construction_site_date(attendance.check_in)
                hours[(attendance.employee_id.id, day)] += attendance.worked_hours
        others = defaultdict(set)
        employees = {employee for employee, _day in hours}
        if employees:
            for attendance in Attendance_sudo.search([
                    ('employee_id', 'in', list(employees)),
                    ('l10n_pe_construction_site_id', 'not in', sites.ids),
                    ('l10n_pe_construction_site_id', '!=', False),
                    ('check_in', '>=', start), ('check_in', '<', end)]):
                day = company._construction_site_date(attendance.check_in)
                others[(attendance.employee_id.id, day)].add(
                    attendance.l10n_pe_construction_site_id.display_name)
        return hours, others

    def _accrual_crew_tareo(self):
        """Tareo de la cuadrilla del portal en el periodo."""
        self.ensure_one()
        # sudo: el tareo de la cuadrilla lo registra el capataz.
        return self.env['construction.portal.tareo'].sudo().search([
            ('project_id', '=', self.project_id.id),
            ('date', '>=', self.date_from), ('date', '<=', self.date_to)])

    @api.model
    def _accrual_he25_limit(self, company):
        param = self.env['hr.main.parameter'].sudo().search(
            [('company_id', '=', company.id)], limit=1)
        return param.tareaje_he25_hours if param and param.tareaje_he25_hours else 2.0

    def _accrual_build(self):
        """Arma (o rehace) las líneas desde la marcación y el tareo de la
        cuadrilla. Conserva las líneas corregidas a mano."""
        Line_sudo = self.env['construction.site.timesheet.line'].sudo()
        Tareaje = self.env['hr.tareaje.manager']
        for record in self.sudo():
            if record.state != 'draft':
                continue
            company = record.company_id
            he25_limit = record._accrual_he25_limit(company)
            hours, others = record._accrual_site_attendance()
            crew = record._accrual_crew_tareo()
            crew_days = {(t.employee_id.id, t.date) for t in crew}
            kept = {(line.employee_id.id, line.date): line
                    for line in record.line_ids if line.reason}
            record.line_ids.filtered(lambda l: not l.reason).unlink()
            employees = {employee for employee, _day in hours}
            today = fields.Date.context_today(record)
            values = []
            day = record.date_from
            while day <= record.date_to:
                site_hours = company._construction_site_hours(day)
                for employee in employees:
                    if (employee, day) in kept:
                        continue
                    worked = hours.get((employee, day), 0.0)
                    # Un día sin marcación solo es falta si tenía horario y
                    # ya pasó; los días que vienen no se muestran.
                    if not worked and (not site_hours or day > today):
                        continue
                    normal = min(worked, site_hours) if site_hours else 0.0
                    he25, he35 = Tareaje._split_overtime_hours(worked - normal, he25_limit)
                    alerts = []
                    if others.get((employee, day)):
                        alerts.append(self.env._('Marcación en otra obra: %s',
                                                 ', '.join(sorted(others[(employee, day)]))))
                    if worked and (employee, day) not in crew_days:
                        alerts.append(self.env._('Sin partida en el tareo de la cuadrilla'))
                    values.append({
                        'timesheet_id': record.id, 'employee_id': employee, 'date': day,
                        'hours': normal, 'he25': he25, 'he35': he35,
                        'absence': bool(site_hours and not worked),
                        'computed_hours': normal, 'computed_he25': he25, 'computed_he35': he35,
                        'alert': '; '.join(alerts) or False,
                    })
                day += timedelta(days=1)
            Line_sudo.create(values)
            record._accrual_check_overtime_cap()
            record._accrual_build_partidas(crew)

    def _accrual_check_overtime_cap(self):
        """Alerta de horas extras sobre el tope semanal de la compañía."""
        for record in self:
            cap = record.company_id.construction_timesheet_overtime_cap
            if not cap:
                continue
            extra = defaultdict(float)
            for line in record.line_ids:
                extra[line.employee_id] += line.he25 + line.he35
            for employee, total in extra.items():
                if total > cap:
                    last = record.line_ids.filtered(
                        lambda l, e=employee: l.employee_id == e).sorted('date')[-1:]
                    note = self.env._('Horas extras sobre el tope (%(total).2f de %(cap).2f h)',
                                      total=total, cap=cap)
                    last.sudo().alert = '; '.join(filter(None, [last.alert, note]))

    def _accrual_build_partidas(self, crew=None):
        """Reparto por persona y partida: el tareo de la cuadrilla."""
        Partida_sudo = self.env['construction.site.timesheet.partida'].sudo()
        for record in self.sudo():
            crew = crew if crew is not None else record._accrual_crew_tareo()
            record.partida_ids.unlink()
            totals = defaultdict(float)
            for tareo in crew:
                totals[(tareo.employee_id.id, tareo.plan_line_id.id)] += tareo.hours
            Partida_sudo.create([{
                'timesheet_id': record.id, 'employee_id': employee, 'plan_line_id': line,
                'hours': value} for (employee, line), value in totals.items()])

    # ------------------------------------------------------------------
    # Quién hace qué
    # ------------------------------------------------------------------
    def _accrual_portal_roles(self, user=None):
        """Papeles del usuario en el portal de la obra."""
        self.ensure_one()
        user = user or self.env.user
        # sudo: los miembros del portal no son legibles para un usuario de portal.
        members = self.env['construction.portal.member'].sudo().search([
            ('project_id', '=', self.project_id.id), ('user_id', '=', user.id)])
        roles = set()
        for member in members:
            roles |= set(member._effective_roles()) if hasattr(member, '_effective_roles') \
                else {member.role}
        return roles

    def _accrual_require_role(self, role):
        """Comprueba el papel del usuario en el portal de la obra y devuelve
        los tareos con sudo: la persona del portal no tiene acceso interno y
        el paso lo escribe el servicio."""
        records_sudo = self.sudo()
        for record in records_sudo:
            if role not in record._accrual_portal_roles(self.env.user):
                raise AccessError(self.env._('Solo el %s de la obra hace este paso.',
                                             dict(ROLE_LABELS)[role]))
        return records_sudo

    def _accrual_require_scope(self):
        flags = self.env['construction.accrual.scope']._accrual_flags(company=self.company_id[:1])
        if not flags or not flags.get('approve_tareo'):
            raise AccessError(self.env._('Su puesto no aprueba el tareo de obra.'))
        return flags

    def _accrual_write_state(self, values):
        # sudo: el estado lo escribe la acción tras comprobar el papel; la
        # validación por niveles no deja escribir un documento en revisión.
        self.sudo().with_context(skip_validation_check=True).write(values)

    # ------------------------------------------------------------------
    # Pasos
    # ------------------------------------------------------------------
    def action_send(self):
        """Maestro de obra: «Enviar» al residente."""
        self = self._accrual_require_role('foreman')
        for record in self:
            if record.state != 'draft':
                raise UserError(self.env._('El tareo %s ya fue enviado.', record.name))
        self._accrual_write_state({'state': 'sent', 'sent_by_id': self.env.user.id})
        for record in self:
            record.sudo().message_post(body=self.env._('Enviado al residente.'))
        return True

    def action_resident_approve(self):
        """Residente: «Aprobar» y pasa a la validación por niveles."""
        self = self._accrual_require_role('resident')
        for record in self:
            if record.state != 'sent':
                raise UserError(self.env._('El tareo %s no está con el residente.', record.name))
        self._accrual_write_state({'state': 'to_approve', 'resident_by_id': self.env.user.id})
        for record in self.sudo():
            record.message_post(body=self.env._('Aprobado por el residente.'))
            # need_validation no tiene depends: se recalcula con el estado nuevo.
            record.invalidate_recordset(['need_validation', 'review_ids'])
            reviews = record.request_validation() if record.need_validation else False
            if not reviews:
                record._write_approved()
        return True

    def action_resident_return(self, reason):
        """Residente: «Devolver» al maestro de obra, con motivo."""
        records_sudo = self._accrual_require_role('resident')
        return records_sudo._accrual_return('sent', 'draft', reason)

    def action_rebuild(self):
        """«Actualizar» desde la marcación (solo por enviar)."""
        self._accrual_build()
        return True

    def action_approve(self):
        """Coordinador o RR. HH. en el ERP: aprueba su nivel de la validación,
        en uno o varios tareos a la vez."""
        for record in self:
            if record.state != 'to_approve':
                raise UserError(self.env._('El tareo %s no está en aprobación.', record.name))
            if not record.can_review:
                raise AccessError(self.env._('No le toca aprobar el tareo %s.', record.name))
            # El siguiente nivel puede dejar de verlo («Ve solo sus obras»).
            target = record._construction_reviewing()
            target._validate_tier(target.review_ids.filtered(
                lambda r: r.sequence in record._get_sequences_to_approve(self.env.user)))
        return True

    def action_open_return(self):
        """Lista del ERP: «Devolver» pide el motivo."""
        wizard = self.env['construction.timesheet.return.wizard'].create(
            {'timesheet_ids': [(6, 0, self.ids)]})
        return {'type': 'ir.actions.act_window', 'name': self.env._('Devolver al residente'),
                'res_model': wizard._name, 'res_id': wizard.id, 'view_mode': 'form',
                'views': [(False, 'form')], 'target': 'new'}

    def action_return(self, reason):
        """Coordinador o RR. HH.: «Devolver» al residente, con motivo."""
        for record in self:
            if record.state not in ('to_approve', 'approved'):
                raise UserError(self.env._('El tareo %s no está en aprobación.', record.name))
            if not (record.can_review or record._accrual_hr_user()):
                raise AccessError(self.env._('No le toca devolver el tareo %s.', record.name))
        for record in self.sudo():
            record.restart_validation()
        return self._accrual_return(('to_approve', 'approved'), 'sent', reason)

    def _accrual_return(self, from_states, to_state, reason):
        if not (reason or '').strip():
            raise UserError(self.env._('Escriba el motivo de la devolución.'))
        from_states = (from_states,) if isinstance(from_states, str) else from_states
        for record in self:
            if record.state not in from_states:
                raise UserError(self.env._('El tareo %s no se puede devolver ahora.', record.name))
        self._accrual_write_state({'state': to_state, 'return_reason': reason, 'returned_by_id': self.env.uid, 'returned_date': fields.Datetime.now()})
        for record in self.sudo():
            record.message_post(body=self.env._('Devuelto: %s', reason))
        return True

    def _write_approved(self):
        self.invalidate_recordset(['need_validation', 'review_ids', 'validation_status'])
        self.with_context(al_construction_approving=True)._accrual_write_state(
            {'state': 'approved'})

    def _validate_tier(self, tiers=False):
        res = super()._validate_tier(tiers)
        if not self.env.context.get('al_construction_approving'):
            if self.state == 'to_approve' and self.validation_status == 'validated':
                self._write_approved()
        return res

    def _rejected_tier(self, tiers=False):
        res = super()._rejected_tier(tiers)
        if self.state == 'to_approve' and self.validation_status == 'rejected':
            self.sudo().restart_validation()
            self._accrual_write_state({'state': 'sent'})
        return res

    def _accrual_hr_user(self):
        return self.env.user.has_group('hr.group_hr_user')

    def action_apply(self):
        """RR. HH.: «Aplicar al tareaje». Escribe los días aprobados en el
        tareaje en borrador que cubre el periodo."""
        if not self._accrual_hr_user():
            raise AccessError(self.env._('Aplica el tareo el personal de RR. HH.'))
        Tareaje_sudo = self.env['hr.tareaje.manager'].sudo()
        for record in self:
            if record.state != 'approved':
                raise UserError(self.env._('El tareo %s no está aprobado.', record.name))
            tareaje = Tareaje_sudo.search([
                ('company_id', '=', record.company_id.id), ('state', '=', 'draft'),
                ('date_start', '<=', record.date_from), ('date_end', '>=', record.date_to)],
                limit=1)
            if not tareaje:
                raise UserError(self.env._(
                    'No hay un tareaje en borrador que cubra del %(start)s al %(end)s. Genérelo '
                    'en RR. HH. y vuelva a aplicar.', start=record.date_from, end=record.date_to))
            record._accrual_apply_to(tareaje)
            record._accrual_write_state({'state': 'applied', 'applied_by_id': self.env.uid,
                                         'tareaje_id': tareaje.id})
            record.sudo().message_post(body=self.env._('Aplicado al tareaje %s.', tareaje.name))
        return True

    def _accrual_apply_to(self, tareaje):
        """Pasa lo aprobado a los días del tareaje de RR. HH. (horas diurnas,
        horas extras, falta y tardanza) y rehace los totales de cada persona.
        El cálculo del tareaje no cambia: solo se corrigen sus días."""
        self.ensure_one()
        # sudo: el tareaje es de RR. HH.; quien aplica ya se comprobó.
        tareaje_lines = tareaje.sudo().tareaje_line_ids.filtered(
            lambda l: l.employee_id in self.line_ids.employee_id)
        days = {(day.employee_id.id, day.fecha): day
                for day in tareaje_lines.attendance_line_ids}
        for line in self.line_ids:
            day = days.get((line.employee_id.id, line.date))
            if not day:
                continue
            values = {'htd': line.hours, 'he25': line.he25, 'he35': line.he35,
                      'fal': 1.0 if line.absence else 0.0, 'tar': line.tardiness}
            day.write({key: value for key, value in values.items() if key in day._fields})
        for tareaje_line in tareaje_lines:
            totals = {key: sum(tareaje_line.attendance_line_ids.mapped(key))
                      for key in ('htd', 'he25', 'he35', 'fal', 'tar')
                      if key in tareaje_line.attendance_line_ids._fields}
            tareaje_line.write(totals)


#: Papeles del portal que hacen un paso del tareo.
ROLE_LABELS = [('foreman', 'maestro de obra'), ('resident', 'residente')]


class ConstructionSiteTimesheetLine(models.Model):
    _name = 'construction.site.timesheet.line'
    _description = 'Día del tareo de obra'
    _order = 'timesheet_id, employee_id, date'

    timesheet_id = fields.Many2one('construction.site.timesheet', required=True,
                                   ondelete='cascade', index=True)
    company_id = fields.Many2one(related='timesheet_id.company_id', store=True)
    project_id = fields.Many2one(related='timesheet_id.project_id', store=True)
    state = fields.Selection(related='timesheet_id.state', store=True)
    employee_id = fields.Many2one('hr.employee', string='Persona', required=True, index=True)
    date = fields.Date(string='Día', required=True)
    hours = fields.Float(string='Horas normales', digits=(16, 2))
    he25 = fields.Float(string='HE 25 %', digits=(16, 2))
    he35 = fields.Float(string='HE 35 %', digits=(16, 2))
    absence = fields.Boolean(string='Falta')
    tardiness = fields.Float(string='Tardanza (h)', digits=(16, 2))
    permission = fields.Boolean(string='Permiso')
    discount = fields.Float(string='Descuento (h)', digits=(16, 2))
    computed_hours = fields.Float(string='Horas de la marcación', digits=(16, 2), readonly=True)
    computed_he25 = fields.Float(digits=(16, 2), readonly=True)
    computed_he35 = fields.Float(digits=(16, 2), readonly=True)
    reason = fields.Char(string='Motivo de la corrección')
    alert = fields.Char(string='Alerta', readonly=True)

    def _accrual_correct(self, values, reason):
        """Corrección del maestro de obra (o del residente), con motivo."""
        if not (reason or '').strip():
            raise UserError(self.env._('Cada corrección del tareo lleva su motivo.'))
        user = self.env.user
        # sudo: la persona del portal no tiene acceso interno; se comprueba su
        # papel en la obra antes de escribir.
        self = self.sudo()
        for line in self:
            if line.timesheet_id.state not in ('draft', 'sent'):
                raise UserError(self.env._('El tareo ya no se corrige en la obra.'))
            roles = line.timesheet_id._accrual_portal_roles(user)
            if not roles & {'foreman', 'resident'}:
                raise AccessError(self.env._('Corrige el tareo el maestro de obra o el residente.'))
        clean = {key: values[key] for key in EDITABLE_FIELDS if key in values}
        clean['reason'] = reason
        self.write(clean)
        for timesheet in self.timesheet_id:
            timesheet.sudo().message_post(body=self.env._(
                'Corrección del tareo (%(count)s días): %(reason)s', count=len(self), reason=reason))
        return True


class ConstructionSiteTimesheetPartida(models.Model):
    _name = 'construction.site.timesheet.partida'
    _description = 'Reparto del tareo de obra por partida'
    _order = 'timesheet_id, employee_id'

    timesheet_id = fields.Many2one('construction.site.timesheet', required=True,
                                   ondelete='cascade', index=True)
    company_id = fields.Many2one(related='timesheet_id.company_id', store=True)
    employee_id = fields.Many2one('hr.employee', string='Persona', required=True)
    plan_line_id = fields.Many2one('construction.resource.plan.line', string='Partida',
                                   required=True, ondelete='cascade')
    task_id = fields.Many2one(related='plan_line_id.task_id', string='Nivel')
    hours = fields.Float(string='Horas', digits=(16, 2))
