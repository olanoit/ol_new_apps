# -*- coding: utf-8 -*-
"""Validación por niveles (OCA) en los documentos del planificador.

Paquete 14 de CREVAL: grupo de respaldo (CR-120), actividad y bandeja del
revisor (CR-124). Vale para los modelos ``construction.*`` que se aprueban por
niveles; los de otras aplicaciones (compras, gastos) siguen como los deja OCA."""
from datetime import timedelta

from odoo import api, fields, models

#: Los documentos del planificador que se aprueban por niveles.
PLANNER_PREFIX = 'construction.'

# Grupos de los dos ejes (CREVAL v1.0, capítulo 5) que pueden revisar: cuentan
# también quienes los tienen por otro grupo (la jefatura de proyectos, el
# administrador), no solo los miembros directos.
AXIS_REVIEW_GROUPS = (
    'al_construction_planner.group_planner_plan_planner',
    'al_construction_planner.group_planner_plan_approver',
    'al_construction_planner.group_planner_exec_validator',
    'al_construction_planner.group_planner_exec_approver',
)


class TierDefinition(models.Model):
    _inherit = 'tier.definition'

    construction_backup_group_id = fields.Many2one(
        'res.groups', string='Grupo de respaldo',
        help='Si falta la persona del campo revisor, cualquiera de este grupo aprueba el nivel. '
             'El historial dice «Aprobado por respaldo».')
    construction_activity_days = fields.Integer(
        string='Días para aprobar', default=1,
        help='Vencimiento de la actividad «Aprobar» que recibe cada revisor cuando le toca.')
    construction_is_planner = fields.Boolean(compute='_compute_construction_is_planner')

    @api.depends('model_id')
    def _compute_construction_is_planner(self):
        for definition in self:
            definition.construction_is_planner = (definition.model_id.model or '').startswith(
                PLANNER_PREFIX)

    @api.model
    def _get_tier_validation_model_names(self):
        res = super()._get_tier_validation_model_names()
        res.append('construction.resource.plan')
        res.append('construction.measurement')
        # Paquete 1.30, M130-02: autorización para operar con lo cargado.
        res.append('construction.operation.request')
        return res

    @api.model_create_multi
    def create(self, vals_list):
        # Las reglas de un documento del planificador nacen con aviso.
        for vals in vals_list:
            model = self.env['ir.model'].sudo().browse(vals.get('model_id')).model or ''
            if model.startswith(PLANNER_PREFIX):
                vals.setdefault('notify_on_pending', True)
                vals.setdefault('notify_on_accepted', True)
        return super().create(vals_list)

    @api.onchange('model_id')
    def _onchange_construction_notify(self):
        if self.construction_is_planner and not self._origin:
            self.notify_on_pending = True
            self.notify_on_accepted = True


class TierReview(models.Model):
    _inherit = 'tier.review'

    construction_by_backup = fields.Boolean(string='Por respaldo', readonly=True, copy=False)
    construction_todo = fields.Boolean(
        string='Por revisar ahora', readonly=True, copy=False, index=True,
        help='El nivel espera a su revisor. Lo lleva el sistema: de aquí salen la actividad, la '
             'bandeja «Por aprobar» y el permiso para ver el documento.')
    construction_project_id = fields.Many2one(
        'project.project', string='Obra', compute='_compute_construction_project_id',
        compute_sudo=True, store=True, index='btree_not_null')
    construction_activity_ids = fields.One2many(
        'mail.activity', 'construction_review_id', string='Actividades')
    construction_document = fields.Char(
        string='Documento', compute='_compute_construction_document', compute_sudo=True)
    construction_document_type = fields.Char(
        string='Tipo', compute='_compute_construction_document', compute_sudo=True)
    construction_deadline = fields.Date(
        string='Vence', compute='_compute_construction_deadline', compute_sudo=True)

    # ------------------------------------------------------------------
    # Documento
    # ------------------------------------------------------------------
    def _construction_record(self):
        """El documento de la revisión, o vacío si no es del planificador."""
        self.ensure_one()
        if not (self.model or '').startswith(PLANNER_PREFIX) or self.model not in self.env:
            return None
        return self.env[self.model].browse(self.res_id).exists()

    @api.depends('model', 'res_id')
    def _compute_construction_project_id(self):
        for review in self:
            record = review._construction_record()
            field = record is not None and record._fields.get('project_id')
            review.construction_project_id = record.project_id \
                if record and field and field.comodel_name == 'project.project' else False

    @api.depends('model', 'res_id')
    @api.depends_context('uid')
    def _compute_construction_document(self):
        for review in self:
            record = review._construction_record()
            # El nombre del documento, solo para quien lo revisa.
            visible = record and (self.env.user in review.reviewer_ids)
            review.construction_document = record.display_name if visible else False
            review.construction_document_type = record._description if visible else False

    @api.depends('construction_activity_ids.date_deadline', 'construction_activity_ids.active')
    @api.depends_context('uid')
    def _compute_construction_deadline(self):
        for review in self:
            mine = review.construction_activity_ids.filtered(
                lambda a: a.user_id == self.env.user)
            review.construction_deadline = mine[:1].date_deadline

    def action_construction_open_document(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window', 'res_model': self.model, 'res_id': self.res_id,
            'view_mode': 'form', 'views': [(False, 'form')],
        }

    # ------------------------------------------------------------------
    # Revisores
    # ------------------------------------------------------------------
    @api.model
    def _get_reviewer_fields(self):
        return super()._get_reviewer_fields() + [
            'definition_id.construction_backup_group_id',
            'definition_id.construction_backup_group_id.user_ids',
        ]

    def _get_reviewers(self):
        reviewers = super()._get_reviewers()
        group = self.reviewer_group_id
        extra = self.env['res.users']
        if group and group.get_external_id().get(group.id) in AXIS_REVIEW_GROUPS:
            extra |= group.all_user_ids.filtered(lambda user: not user.share)
        if not self.env.context.get('construction_without_backup'):
            extra |= self._construction_backup_users()
        if self.definition_id.exclude_requester and self.requested_by:
            extra -= self.requested_by
        return reviewers | extra

    def _construction_backup_users(self):
        """CR-120: con revisor por campo, también los del grupo de respaldo."""
        self.ensure_one()
        definition = self.definition_id
        if definition.review_type != 'field' or not definition.construction_backup_group_id:
            return self.env['res.users']
        return definition.construction_backup_group_id.all_user_ids.filtered(
            lambda user: not user.share)

    def _construction_is_backup(self, user):
        """``user`` revisa por el grupo de respaldo, no por ser la persona del
        campo."""
        self.ensure_one()
        return user in self._construction_backup_users() and \
            user not in self.with_context(construction_without_backup=True)._get_reviewers()

    @api.depends('reviewer_ids')
    def _compute_todo_by(self):
        res = super()._compute_todo_by()
        for review in self:
            group = review._construction_backup_users() \
                and review.definition_id.construction_backup_group_id
            if group:
                main = review.with_context(construction_without_backup=True)._get_reviewers()
                review.todo_by = ' · '.join(filter(None, [
                    ', '.join(main.mapped('name')), self.env._('respaldo: %s', group.name)]))
        return res

    # ------------------------------------------------------------------
    # Actividad del revisor (CR-124)
    # ------------------------------------------------------------------
    def write(self, vals):
        if vals.get('status') in ('approved', 'rejected') and vals.get('done_by'):
            user = self.env['res.users'].browse(vals['done_by'])
            backups = self.filtered(lambda r: r._construction_is_backup(user))
            if backups:
                backups._construction_mark_backup(user, vals['status'])
        res = super().write(vals)
        if 'status' in vals:
            self._construction_sync_todo()
        return res

    def unlink(self):
        # sudo: las actividades son de cada revisor; caen con su revisión.
        self.sudo().with_context(active_test=False).construction_activity_ids.filtered(
            'active').unlink()
        return super().unlink()

    def _construction_mark_backup(self, user, status):
        for review in self:
            label = self.env._('Aprobado por respaldo') if status == 'approved' \
                else self.env._('Rechazado por respaldo')
            review.write({
                'construction_by_backup': True,
                'comment': ' · '.join(filter(None, [label, review.comment]))})
            record = review._construction_record()
            if record and hasattr(record, 'message_post'):
                # sudo: lo anota el sistema; quien revisa quizá no edita.
                record.sudo().message_post(body='%s: %s (%s).' % (review.name, label, user.name))

    def _construction_sync_todo(self):
        """Deja ``construction_todo`` y las actividades según el estado de
        todas las revisiones de cada documento: solo el nivel que toca."""
        documents = {(r.model, r.res_id) for r in self
                     if (r.model or '').startswith(PLANNER_PREFIX) and r.model in self.env}
        for model, res_id in documents:
            # sudo: la actividad es de otro usuario y la escribe el sistema.
            reviews_sudo = self.env['tier.review'].sudo().search([
                ('model', '=', model), ('res_id', '=', res_id)])
            rejected = any(r.status == 'rejected' for r in reviews_sudo)
            for review_sudo in reviews_sudo:
                todo = review_sudo.status == 'pending' and review_sudo.can_review and not rejected
                if review_sudo.construction_todo != todo:
                    review_sudo.construction_todo = todo
                if todo:
                    review_sudo._construction_open_activities()
                else:
                    review_sudo._construction_close_activities()

    def _construction_open_activities(self):
        self.ensure_one()
        record = self._construction_record()
        if not record or 'activity_ids' not in record._fields:
            return
        # La regla «Revisor pendiente» lee estos campos en la base.
        self.env.flush_all()
        days = max(self.definition_id.construction_activity_days, 0)
        deadline = fields.Date.context_today(self) + timedelta(days=days)
        for user in self.reviewer_ids - self.construction_activity_ids.user_id:
            # Sin acceso al documento, la actividad no se podría abrir.
            if user.share or not user.active or not record.with_user(user).has_access('read'):
                continue
            record.with_context(mail_activity_quick_update=True).activity_schedule(
                'mail.mail_activity_data_todo', date_deadline=deadline, user_id=user.id,
                summary=self.env._('Aprobar (%s)', self.name), construction_review_id=self.id)

    def _construction_close_activities(self):
        self.ensure_one()
        activities = self.construction_activity_ids.filtered('active')
        if not activities:
            return
        if self.status not in ('approved', 'rejected'):
            activities.unlink()
            return
        label = self.env._('Aprobado') if self.status == 'approved' else self.env._('Rechazado')
        feedback = self.env._('%(label)s por %(user)s', label=label, user=self.done_by.name)
        # Un solo mensaje en el historial; las de los demás quedan hechas.
        main = activities.filtered(lambda a: a.user_id == self.done_by)[:1] or activities[:1]
        main._action_done(feedback=feedback)
        rest = activities - main
        rest.feedback = feedback
        rest.action_archive()


class MailActivity(models.Model):
    _inherit = 'mail.activity'

    construction_review_id = fields.Many2one(
        'tier.review', string='Revisión por niveles', index='btree_not_null',
        ondelete='set null')


class TierValidation(models.AbstractModel):
    _inherit = 'tier.validation'

    def _construction_reviewing(self):
        """El documento con el que sigue quien revisa. Con «Ve solo sus obras»
        y un documento de otra obra, deja de verlo en cuanto aprueba: lo que
        sigue a su aprobación lo hace el sistema (sudo), ya comprobado que es
        revisor. Igual con quien revisa sin poder editar el documento: los
        avisos lo suscriben y Odoo pide escritura para eso."""
        self.ensure_one()
        if self.env.su or not self._name.startswith(PLANNER_PREFIX) or not self.can_review:
            return self
        self.check_access('read')
        own = self.env.user._construction_sees_site(self.sudo()) and self.has_access('write')
        return self if own else self.sudo()

    def _construction_reviewed(self, res):
        """Si ya no ve el documento, vuelve a su bandeja."""
        self.ensure_one()
        if res or self.env.su or not self._name.startswith(PLANNER_PREFIX):
            return res
        self.env.flush_all()
        if self.has_access('read'):
            return res
        return self.env['ir.actions.act_window']._for_xml_id(
            'al_construction_planner.action_construction_to_approve')

    def _validate_tier(self, tiers=False):
        res = super()._validate_tier(tiers)
        if self._name.startswith(PLANNER_PREFIX):
            # El nivel siguiente pasa a pendiente aquí, también cuando aprueba
            # un botón propio del documento (tareo, consumo) y no el de OCA.
            self.review_ids._update_review_status()
        return res

    def validate_tier(self):
        self.ensure_one()
        target = self._construction_reviewing()
        return self._construction_reviewed(super(TierValidation, target).validate_tier())

    def reject_tier(self):
        self.ensure_one()
        target = self._construction_reviewing()
        return self._construction_reviewed(super(TierValidation, target).reject_tier())


class CommentWizard(models.TransientModel):
    _inherit = 'comment.wizard'

    def add_comment(self):
        self.ensure_one()
        record = self.env[self.res_model].browse(self.res_id)
        if not self.res_model.startswith(PLANNER_PREFIX):
            return super().add_comment()
        target = record._construction_reviewing()
        res = super(CommentWizard, self.with_env(target.env)).add_comment()
        return record._construction_reviewed(res)
