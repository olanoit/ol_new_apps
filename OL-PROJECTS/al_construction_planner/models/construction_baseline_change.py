# -*- coding: utf-8 -*-
"""«Cambio de línea base» (paquete 23 de CREVAL, CR-180, punto 9).

La referencia de un cronograma cambia solo cuando la aprueba el gerente de
operaciones de la obra: el residente o el planificador propone una línea base
guardada con su motivo, el coordinador da el visto bueno y el gerente aprueba.
Se aprueba con el motor de la compañía: la validación por niveles (aquí) o la
aplicación Aprobaciones (puente ``al_construction_planner_approvals``)."""
from markupsafe import Markup

from odoo import api, fields, models
from odoo.exceptions import AccessError, UserError

from .construction_baseline import SCHEDULES

STATES = [
    ('draft', 'Borrador'),
    ('to_approve', 'En aprobación'),
    ('approved', 'Aprobado'),
    ('refused', 'Rechazado'),
    ('cancel', 'Cancelado'),
]
OPEN_STATES = ('draft', 'to_approve')


class TierDefinition(models.Model):
    _inherit = 'tier.definition'

    @api.model
    def _get_tier_validation_model_names(self):
        res = super()._get_tier_validation_model_names()
        res.append('construction.baseline.change')
        return res


class ConstructionBaselineChange(models.Model):
    _name = 'construction.baseline.change'
    _description = 'Cambio de línea base'
    _inherit = ['construction.responsibles.mixin', 'mail.thread', 'mail.activity.mixin',
                'tier.validation']
    _order = 'id desc'
    _check_company_auto = True

    # Validación por niveles (OCA base_tier_validation), como el plan.
    _state_field = 'state'
    _state_from = ['draft', 'to_approve']
    _state_to = ['approved']
    _cancel_state = 'cancel'
    _tier_validation_manual_config = False

    name = fields.Char(string='Número', required=True, copy=False, readonly=True,
                       default=lambda self: self.env._('Nuevo'))
    project_id = fields.Many2one(
        'project.project', string='Obra', required=True, index=True, check_company=True,
        domain=[('is_construction_site', '=', True)], readonly=True, ondelete='cascade')
    company_id = fields.Many2one(
        'res.company', string='Compañía', required=True, index=True, readonly=True,
        default=lambda self: self.env.company)
    schedule = fields.Selection(SCHEDULES, string='Cronograma', required=True, readonly=True)
    # Las líneas base no tienen acceso directo: aquí se muestran sus datos.
    baseline_from_id = fields.Many2one(
        'al.gantt.baseline', string='Referencia de hoy (registro)', readonly=True,
        ondelete='set null')
    baseline_to_id = fields.Many2one(
        'al.gantt.baseline', string='Referencia propuesta (registro)', required=True,
        readonly=True, ondelete='cascade')
    baseline_from_name = fields.Char(
        string='Referencia', compute='_compute_baselines', compute_sudo=True)
    baseline_to_name = fields.Char(
        string='Referencia propuesta', compute='_compute_baselines', compute_sudo=True)
    finish_from = fields.Date(
        string='Fin programado de la referencia', compute='_compute_baselines', compute_sudo=True)
    finish_to = fields.Date(
        string='Fin programado propuesto', compute='_compute_baselines', compute_sudo=True)
    deviation_days = fields.Integer(
        string='Diferencia (días hábiles)', compute='_compute_baselines', compute_sudo=True)
    reference_html = fields.Html(
        string='Referencia y propuesta', compute='_compute_baselines', compute_sudo=True)
    finish_html = fields.Html(
        string='Fin programado', compute='_compute_baselines', compute_sudo=True)
    steps_html = fields.Html(
        string='Aprobación', compute='_compute_steps_html', compute_sudo=True)
    reason = fields.Text(string='Motivo', required=True, readonly=True)
    state = fields.Selection(STATES, string='Estado', default='draft', required=True,
                             tracking=True, copy=False, readonly=True)
    user_id = fields.Many2one('res.users', string='Propuso', readonly=True,
                              default=lambda self: self.env.user)
    approved_by_id = fields.Many2one('res.users', string='Aprobó', readonly=True, copy=False)
    date_approved = fields.Datetime(string='Aprobado el', readonly=True, copy=False)
    refuse_reason = fields.Text(string='Motivo del rechazo', readonly=True, copy=False)
    can_cancel = fields.Boolean(compute='_compute_can_cancel')

    _one_open_uniq = models.UniqueIndex(
        "(project_id, schedule) WHERE state IN ('draft', 'to_approve')",
        'La obra ya tiene un cambio de línea base en curso para ese cronograma.')

    def write(self, vals):
        """Quien revisa necesita el permiso de escritura para dar su visto
        bueno (seguidores, actividades y revisiones), pero el documento solo lo
        cambia el sistema."""
        own = {name for name, field in self._fields.items()
               if field._module == 'al_construction_planner' and field.store}
        if not self.env.su and own & set(vals):
            raise AccessError(self.env._(
                'Un cambio de línea base no se edita: cancélelo y proponga otro.'))
        return super().write(vals)

    @api.depends('name', 'project_id')
    def _compute_display_name(self):
        for change in self:
            # sudo: quien aprueba puede no ver la obra; solo su nombre.
            change.display_name = ' · '.join(filter(None, [
                change.name, change.project_id.sudo().display_name]))

    @api.depends('baseline_from_id', 'baseline_to_id')
    def _compute_baselines(self):
        arrow = Markup('%s → <b>%s</b>')
        for change in self:
            site = change.project_id
            before, after = change.baseline_from_id, change.baseline_to_id
            change.baseline_from_name, change.baseline_to_name = before.name, after.name
            change.finish_from = before and before._construction_finish_date()
            change.finish_to = after and after._construction_finish_date()
            days = site and site._construction_deviation(
                site._construction_work_days(), change.finish_from, change.finish_to)
            change.deviation_days = days or 0
            change.reference_html = arrow % (
                '«%s»' % before.name if before else self.env._('sin referencia'),
                '«%s»' % after.name)
            text = [day.strftime('%d/%m/%Y') if day else '—'
                    for day in (change.finish_from, change.finish_to)]
            change.finish_html = arrow % tuple(text) + (
                ' (%s)' % site._construction_deviation_text(days) if days is not None and site
                else '')

    # ------------------------------------------------------------------
    # Tramos
    # ------------------------------------------------------------------
    @api.model
    def _construction_step_labels(self):
        return {'pending': (self.env._('por aprobar'), 'text-warning'),
                'approved': (self.env._('visto bueno'), 'text-success'),
                'refused': (self.env._('rechazado'), 'text-danger'),
                'waiting': (self.env._('en espera'), 'text-muted')}

    def _construction_steps(self):
        """[(nombre del tramo, estado)] en su orden; el puente de Aprobaciones
        responde con los de su solicitud."""
        self.ensure_one()
        states = {'pending': 'pending', 'approved': 'approved', 'rejected': 'refused',
                  'waiting': 'waiting'}
        return [(review.name, states.get(review.status, 'waiting'))
                for review in self.review_ids.sorted('sequence')]

    @api.depends('review_ids.status', 'state')
    def _compute_steps_html(self):
        labels = self._construction_step_labels()
        for change in self:
            steps = change._construction_steps() if change.id else []
            rows = []
            for number, (name, state) in enumerate(steps, start=1):
                text, css = labels[state]
                if state == 'approved' and number == len(steps):
                    text = self.env._('aprobado')
                rows.append(Markup('<div>%s. %s: <b class="%s">%s</b></div>') % (
                    number, name, css, text))
            change.steps_html = Markup().join(rows) or False

    # ------------------------------------------------------------------
    # Proponer
    # ------------------------------------------------------------------
    @api.model
    def _construction_check_propose(self, project, schedule):
        """Uno en curso por cronograma, y una obra con quien lo apruebe."""
        # sudo: el que está en curso puede ser de otra persona.
        current_sudo = self.sudo().search([
            ('project_id', '=', project.id), ('schedule', '=', schedule),
            ('state', 'in', OPEN_STATES)], limit=1)
        if current_sudo:
            raise UserError(self.env._(
                'La obra ya tiene un cambio de línea base en curso (%(name)s, propuesto por '
                '%(user)s). Espere su aprobación o cancélelo.', name=current_sudo.name,
                user=current_sudo.user_id.name))
        project._construction_check_manager()
        # sudo: se miran los responsables, que quien propone puede no leer.
        if not project.sudo().construction_operations_manager_id:
            project._construction_raise_missing({'construction_operations_manager_id'})

    @api.model
    def _construction_propose(self, project, baseline, reason):
        """Crea el cambio y lo envía. Quien llama comprobó que puede proponer."""
        project.ensure_one()
        reason = (reason or '').strip()
        if not reason:
            raise UserError(self.env._('Escriba el motivo del cambio de línea base.'))
        schedule = baseline.construction_schedule
        reference = project._construction_reference(schedule)
        if baseline == reference:
            raise UserError(self.env._('«%s» ya es la referencia.', baseline.name))
        self._construction_check_propose(project, schedule)
        # sudo: el documento solo nace por aquí, ya comprobado quién propone; el
        # autor sigue siendo el usuario.
        change_sudo = self.sudo().create({
            'name': self.env['ir.sequence'].sudo().next_by_code('construction.baseline.change')
            or self.env._('Nuevo'),
            'project_id': project.id, 'schedule': schedule, 'reason': reason,
            'company_id': project.company_id.id or self.env.company.id,
            'baseline_from_id': reference.id, 'baseline_to_id': baseline.id})
        change_sudo._construction_request()
        return change_sudo

    def _construction_request(self):
        self.write({'state': 'to_approve'})
        for change in self:
            change._construction_note(self.env._(
                'Propuso como línea base de referencia «%(new)s» en lugar de «%(old)s» '
                '(%(change)s): %(reason)s', new=change.baseline_to_name,
                old=change.baseline_from_name or '—', change=change.name, reason=change.reason))
            reviews = change.request_validation() if change.need_validation else False
            if not reviews:
                change._write_approved()

    def _construction_note(self, text):
        """Nota en la obra a nombre de quien actúa."""
        self.ensure_one()
        # sudo: quien propone o aprueba puede no editar la obra.
        self.project_id.sudo().message_post(
            body=Markup('<p>%s</p>') % text, author_id=self.env.user.partner_id.id,
            subtype_xmlid='mail.mt_note')

    # ------------------------------------------------------------------
    # Resultado
    # ------------------------------------------------------------------
    def _write_approved(self):
        """Última aprobación: la propuesta pasa a ser la referencia."""
        self.invalidate_recordset(['need_validation', 'review_ids', 'validation_status'])
        # sudo: quien da la última aprobación solo lee el documento; el estado y
        # la referencia los escribe el sistema tras su revisión.
        for change in self.sudo().with_context(al_construction_approving=True):
            change.write({'state': 'approved', 'approved_by_id': self.env.user.id,
                          'date_approved': fields.Datetime.now()})
            change.project_id._construction_set_reference(change.baseline_to_id)
            change._construction_note(self.env._(
                'Aprobó el cambio de línea base %(change)s: la referencia es «%(new)s».',
                change=change.name, new=change.baseline_to_name))

    def _write_refused(self, reason=False):
        # sudo: lo escribe el sistema tras un rechazo ya comprobado.
        for change in self.sudo().with_context(
                al_construction_approving=True, skip_validation_check=True):
            reason_text = reason or self.env._('sin motivo')
            change.write({'state': 'refused', 'refuse_reason': reason or False})
            change._construction_note(self.env._(
                'Rechazó el cambio de línea base %(change)s: %(reason)s. Sigue la referencia '
                '«%(old)s».', change=change.name, reason=reason_text,
                old=change.baseline_from_name or '—'))
            # Quien lo propuso (y el residente) recibe el motivo, sin correo.
            for user in (change.user_id | change.construction_resident_id) - self.env.user:
                if user.share or not change.with_user(user).has_access('read'):
                    continue
                change.with_context(mail_activity_quick_update=True).activity_schedule(
                    'mail.mail_activity_data_todo', user_id=user.id,
                    summary=self.env._('Cambio de línea base rechazado'),
                    note=Markup('<p>%s</p>') % self.env._(
                        '%(user)s: %(reason)s', user=self.env.user.name, reason=reason_text))

    def _validate_tier(self, tiers=False):
        res = super()._validate_tier(tiers)
        if not self.env.context.get('al_construction_approving'):
            for change in self:
                if change.state == 'to_approve' and change.validation_status == 'validated':
                    change._write_approved()
        return res

    def _rejected_tier(self, tiers=False):
        res = super()._rejected_tier(tiers)
        for change in self:
            if change.state == 'to_approve' and change.validation_status == 'rejected':
                comments = change.review_ids.filtered(
                    lambda r: r.status == 'rejected').mapped('comment')
                change._write_refused(next((text for text in comments if text), False))
        return res

    @api.depends('state', 'user_id')
    @api.depends_context('uid')
    def _compute_can_cancel(self):
        for change in self:
            # sudo: solo se mira si puede proponer en esa obra.
            change.can_cancel = change.state in OPEN_STATES and (
                change.user_id == self.env.user
                or change.project_id.sudo().with_user(self.env.user)
                ._construction_can_save_baseline())

    def _construction_cancel_reviews(self):
        """Gancho: retira lo pendiente del motor con que se envió."""
        self.filtered('review_ids').restart_validation()

    def action_cancel(self):
        for change in self:
            if change.state not in OPEN_STATES:
                raise UserError(self.env._('Solo se cancela un cambio sin resolver.'))
            if not change.can_cancel:
                change.project_id._construction_check_save_baseline()
        # sudo: comprobado arriba; nadie edita el documento a mano.
        changes_sudo = self.sudo().with_context(skip_validation_check=True)
        changes_sudo._construction_cancel_reviews()
        changes_sudo.write({'state': 'cancel'})
        for change in changes_sudo:
            change._construction_note(self.env._(
                'Canceló el cambio de línea base %s.', change.name))
        return True

    def action_compare(self):
        """«Comparar en el Cronograma»: el de hoy contra la propuesta."""
        self.ensure_one()
        # sudo: solo el id de la línea base; el Cronograma sigue los permisos.
        return self.project_id.action_construction_open_schedule_in(
            self.schedule, self.sudo().baseline_to_id.id)


class ProjectProject(models.Model):
    _inherit = 'project.project'

    def action_construction_propose_baseline(self, baseline_id, reason):
        """«Proponer como referencia…»."""
        self.ensure_one()
        self._construction_check_save_baseline()
        # sudo: las líneas base no tienen acceso directo; se comprueba la obra.
        baseline_sudo = self.env['al.gantt.baseline'].sudo().search([
            ('id', '=', int(baseline_id)), ('project_id', '=', self.id),
            ('construction_schedule', '!=', False)])
        if not baseline_sudo:
            raise UserError(self.env._('Elija una línea base guardada de este cronograma.'))
        change_sudo = self.env['construction.baseline.change']._construction_propose(
            self, baseline_sudo, reason)
        return {'id': change_sudo.id, 'name': change_sudo.name, 'state': change_sudo.state}
