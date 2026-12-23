# -*- coding: utf-8 -*-
"""Quien registra un avance no lo valida (paquete 26 de CREVAL, CR-201).

La regla es una función del perfil de vertical de la obra (o de la compañía,
si la obra no tiene perfil). El control vive en ``_check_validator`` del avance,
así que vale para la aplicación y para el portal de obra, uno o varios.

El aviso es una sola actividad por obra y persona, «Validar avances: ‹n› por
validar», que sigue a los avances reportados: cambia de número y se cierra
sola."""
from collections import defaultdict

from markupsafe import Markup

from odoo import SUPERUSER_ID, api, fields, models
from odoo.exceptions import UserError

from .common import EXEC_VALIDATOR_GROUP

VALIDATE_ACTIVITY = 'al_construction_planner.mail_activity_construction_validate_progress'
SITE_ACTION = 'al_construction_planner.action_construction_progress_to_validate_site'


class ConstructionVerticalProfile(models.Model):
    _inherit = 'construction.vertical.profile'

    # No está en FEATURES: no oculta menús ni es un ajuste de toda la base; la
    # lee cada obra de su perfil.
    feature_progress_other_validator = fields.Boolean(
        string='Quien registra un avance no lo valida', default=False,
        help='El avance lo valida o lo rechaza una persona distinta de quien lo registró, en la '
             'aplicación y en el portal de obra. El coordinador de obra (o el gerente de '
             'operaciones, si la obra no tiene coordinador) recibe una actividad con los avances '
             'que esperan su validación.')

    def write(self, vals):
        res = super().write(vals)
        if 'feature_progress_other_validator' in vals:
            # Lo que ya está por validar toma o deja la regla al cambiarla.
            # sudo: las obras y las actividades de otras personas.
            self.env['construction.task.progress'].sudo().search(
                [('state', '=', 'draft')]).project_id.filtered(
                lambda site: site._construction_feature_profile() in self
            )._construction_sync_progress_activity()
        return res


class ProjectProject(models.Model):
    _inherit = 'project.project'

    def _construction_feature_profile(self):
        """El perfil del que la obra toma sus funciones: el suyo o, si no
        tiene, el de su compañía."""
        self.ensure_one()
        # sudo: quien registra avances puede no leer los perfiles.
        site_sudo = self.sudo()
        return site_sudo.construction_profile_id \
            or (site_sudo.company_id or self.env.company.sudo()).construction_profile_id

    def _construction_progress_other_validator(self):
        """La obra pide que valide una persona distinta de quien registró."""
        self.ensure_one()
        return bool(self._construction_feature_profile().feature_progress_other_validator)

    def _construction_progress_validator(self, reporters):
        """Quién valida los avances que registraron ``reporters`` y su puesto
        en una frase: quien supervisa la obra o, si es quien registró, el
        gerente de operaciones. (vacío, '') si ninguno de los dos puede."""
        self.ensure_one()
        # sudo: solo se leen los responsables de la obra.
        site_sudo = self.sudo()
        supervisor = site_sudo._construction_supervisor()
        manager = site_sudo.construction_operations_manager_id
        coordinator_label = self.env._('el coordinador de obra')
        manager_label = self.env._('el gerente de operaciones')
        if supervisor and supervisor not in reporters:
            return supervisor, manager_label if supervisor == manager else coordinator_label
        if manager and manager not in reporters:
            return manager, manager_label
        return self.env['res.users'], ''

    def _construction_can_validate_progress(self, user):
        """Si la persona podría validar avances de la obra sin la regla. El
        portal de obra suma a los residentes."""
        self.ensure_one()
        return user.sudo().has_group(EXEC_VALIDATOR_GROUP)

    def _construction_sync_progress_activity(self):
        """Pone al día la actividad «Validar avances» de cada obra: una por
        persona que valida, con los avances reportados que la regla impide
        validar a quien los registró. Los del capataz o de la contrata, que
        nadie tiene vedado, no cuentan."""
        activity_type = self.env.ref(VALIDATE_ACTIVITY, raise_if_not_found=False)
        if not activity_type:
            return
        # sudo: quien registra (el residente, la contrata) no lee ni escribe
        # las actividades de otras personas; las lleva el sistema.
        Progress_sudo = self.env['construction.task.progress'].sudo()
        for site_sudo in self.sudo().filtered('is_construction_site'):
            activities = site_sudo.activity_ids.filtered(
                lambda a: a.activity_type_id == activity_type)
            waiting = defaultdict(lambda: Progress_sudo.browse())
            if site_sudo._construction_progress_other_validator():
                can_validate = {}
                for progress in Progress_sudo.search(
                        [('project_id', '=', site_sudo.id), ('state', '=', 'draft')], order='id'):
                    reporters = progress._construction_reporters()
                    for user in reporters:
                        if user not in can_validate:
                            can_validate[user] = site_sudo._construction_can_validate_progress(user)
                    if not any(can_validate[user] for user in reporters):
                        continue
                    user, _label = site_sudo._construction_progress_validator(reporters)
                    if user:
                        waiting[user] |= progress
            responsibles = site_sudo.user_id | site_sudo.construction_operations_manager_id
            for activity in activities:
                if activity.user_id in waiting:
                    continue
                if activity.user_id in responsibles:
                    activity.action_feedback(
                        feedback=self.env._('No quedan avances por validar.'))
                else:
                    # Dejó de ser responsable: lo pendiente pasa a la persona nueva.
                    activity.unlink()
            for user, progresses in waiting.items():
                summary = self.env._('Validar avances: %s por validar', len(progresses))
                note = site_sudo._construction_progress_activity_note(progresses)
                activity = activities.exists().filtered(
                    lambda a: a.active and a.user_id == user)[:1]
                if activity:
                    if activity.summary != summary or activity.note != note:
                        activity.write({'summary': summary, 'note': note})
                else:
                    site_sudo.with_context(mail_activity_quick_update=True).activity_schedule(
                        VALIDATE_ACTIVITY, user_id=user.id, summary=summary, note=note)

    def _construction_progress_activity_note(self, progresses):
        """«2 avances registrados por ‹persona› esperan su validación. Ver
        avances por validar», con la lista filtrada por la obra."""
        self.ensure_one()
        names = ', '.join(dict.fromkeys(progresses.reported_by_id.mapped('name')))
        text = self.env._('1 avance registrado por %s espera su validación.', names) \
            if len(progresses) == 1 else self.env._(
                '%(count)s avances registrados por %(names)s esperan su validación.',
                count=len(progresses), names=names)
        return Markup('<p>%s <a href="/odoo/%s/action-%s">%s</a></p>') % (
            text, self.id, SITE_ACTION, self.env._('Ver avances por validar'))

    def _construction_responsibles_changed(self, before):
        res = super()._construction_responsibles_changed(before)
        if not self.env.context.get('construction_responsibles_migration'):
            self._construction_sync_progress_activity()
        return res

    def write(self, vals):
        res = super().write(vals)
        if 'construction_profile_id' in vals:
            self._construction_sync_progress_activity()
        return res


class ConstructionTaskProgress(models.Model):
    _inherit = 'construction.task.progress'

    def _construction_reporters(self):
        """Quienes registraron el avance: la persona que lo reporta y, si otra
        lo escribió por ella en la aplicación, también esa. Así la regla no se
        salta cambiando «Reportado por». El sistema no cuenta."""
        self.ensure_one()
        # sudo: solo se leen los dos usuarios del avance.
        progress_sudo = self.sudo()
        return (progress_sudo.reported_by_id | progress_sudo.create_uid).filtered(
            lambda user: user.id != SUPERUSER_ID)

    def _construction_own_progress(self):
        """Los avances que la persona registró en obras donde la regla está
        encendida: no los valida ni los rechaza."""
        user = self.env.user
        rule = {site: site._construction_progress_other_validator() for site in self.project_id}
        return self.filtered(
            lambda p: rule.get(p.project_id) and user in p._construction_reporters())

    def _check_other_validator(self):
        """CR-201, punto 3. No depende del contexto, de la vista ni de sudo:
        cuenta la persona de la sesión."""
        if self._construction_own_progress():
            raise UserError(self.env._(
                'Un avance lo valida una persona distinta de quien lo registró.'))

    @api.model_create_multi
    def create(self, vals_list):
        progresses = super().create(vals_list)
        # Un avance que nace validado también lo valida otra persona.
        progresses.filtered(lambda p: p.state != 'draft')._check_other_validator()
        progresses.project_id._construction_sync_progress_activity()
        return progresses

    def write(self, vals):
        sites = self.project_id
        res = super().write(vals)
        if {'state', 'reported_by_id', 'plan_line_id', 'task_id'} & set(vals):
            (sites | self.project_id)._construction_sync_progress_activity()
        return res

    def unlink(self):
        sites = self.project_id
        res = super().unlink()
        sites._construction_sync_progress_activity()
        return res
