# -*- coding: utf-8 -*-
"""Responsables de la obra (paquete 23 de CREVAL, CR-182).

Toda obra dice quién la ejecuta (residente), quién la supervisa (coordinador,
el ``user_id`` del proyecto) y quién da la aprobación final (gerente de
operaciones). Sus documentos llevan los tres, guardados, para usarlos como
aprobadores, filtros y permisos."""
from markupsafe import Markup

from odoo import SUPERUSER_ID, api, fields, models
from odoo.exceptions import UserError, ValidationError
from odoo.fields import Domain

ASSIGN_MANAGER_GROUP = 'al_construction_planner.group_planner_assign_manager'
OPERATIONS_GROUP = 'al_construction_planner.group_planner_operations_manager'
ASSIGN_ACTIVITY = 'al_construction_planner.mail_activity_construction_assign'

#: Las tres funciones, en el orden en que se muestran: campo de la obra y, en
#: sus documentos, el campo con que se guarda.
RESPONSIBLE_FIELDS = {
    'construction_resident_id': 'construction_resident_id',
    'user_id': 'project_manager_id',
    'construction_operations_manager_id': 'construction_operations_manager_id',
}


class ProjectProject(models.Model):
    _inherit = 'project.project'

    construction_resident_id = fields.Many2one(
        'res.users', string='Residente de obra', tracking=True, index='btree_not_null',
        copy=False, help='Planifica y ejecuta la obra: pide materiales, compra y registra '
                         'avances. Usuario interno o de portal.')
    construction_operations_manager_id = fields.Many2one(
        'res.users', string='Gerente de operaciones', tracking=True, index='btree_not_null',
        copy=False, domain=lambda self: self._construction_operations_manager_domain(),
        help='Da la aprobación final de su obra. Es un usuario del grupo «Planificación de '
             'obra: gerencia de operaciones».')
    construction_can_assign_resident = fields.Boolean(
        string='Puede asignar al residente', compute='_compute_construction_can_assign')
    construction_missing_responsibles = fields.Char(
        string='Responsables que faltan', compute='_compute_construction_missing_responsibles')
    construction_missing_effect = fields.Char(
        compute='_compute_construction_missing_responsibles')
    construction_same_resident = fields.Boolean(
        string='Residente y coordinador iguales', store=True,
        compute='_compute_construction_same_resident')
    construction_uses_supervisors = fields.Boolean(
        compute='_compute_construction_uses_supervisors')

    @api.model
    def _construction_operations_manager_domain(self):
        group = self.env.ref(OPERATIONS_GROUP, raise_if_not_found=False)
        return [('share', '=', False), ('all_group_ids', 'in', group.ids if group else [])]

    # ------------------------------------------------------------------
    # Lo que se muestra
    # ------------------------------------------------------------------
    @api.model
    def _construction_responsible_labels(self):
        return {
            'construction_resident_id': self.env._('Residente de obra'),
            'user_id': self.env._('Coordinador de obra'),
            'construction_operations_manager_id': self.env._('Gerente de operaciones'),
        }

    def _construction_responsibles_text(self):
        """«Residente de obra: …» de los tres, para la ayuda de una obra."""
        self.ensure_one()
        # sudo: solo los nombres de los responsables.
        site_sudo = self.sudo()
        return '\n'.join('%s: %s' % (label, site_sudo[name].name or self.env._('por asignar'))
                         for name, label in self._construction_responsible_labels().items())

    def _construction_is_operated(self):
        """Es una obra de verdad (no una plantilla)."""
        return self.filtered(lambda p: p.is_construction_site and not p.is_template)

    @api.depends('construction_resident_id', 'user_id', 'construction_operations_manager_id',
                 'is_construction_site', 'is_template',
                 'company_id.construction_require_resident',
                 'company_id.construction_default_operations_manager_id')
    def _compute_construction_missing_responsibles(self):
        names = {
            'user_id': self.env._('coordinador'),
            'construction_resident_id': self.env._('residente'),
            'construction_operations_manager_id': self.env._('gerente de operaciones'),
        }
        sites = self._construction_is_operated()
        (self - sites).construction_missing_responsibles = False
        (self - sites).construction_missing_effect = False
        for site in sites:
            missing = [label for name, label in names.items() if not site[name]]
            site.construction_missing_responsibles = self._construction_join_names(missing)
            company = site.company_id or self.env.company
            effects = []
            if not site.construction_resident_id and company.construction_require_resident:
                effects.append(self.env._(
                    'Sin residente no se piden materiales, no se compra ni se registran '
                    'avances. Sí se puede planificar.'))
            if site._construction_missing_for_approval() - {'construction_resident_id'}:
                effects.append(self.env._(
                    'Sus aprobaciones y el proceso de sus requerimientos están detenidos.'))
            site.construction_missing_effect = ' '.join(effects) or False

    @api.model
    def _construction_join_names(self, names):
        if len(names) < 2:
            return ''.join(names) or False
        return self.env._('%(first)s y %(last)s', first=', '.join(names[:-1]), last=names[-1])

    @api.depends('construction_resident_id', 'user_id')
    def _compute_construction_same_resident(self):
        for project in self:
            project.construction_same_resident = bool(
                project.user_id and project.construction_resident_id == project.user_id)

    def _compute_construction_uses_supervisors(self):
        # sudo: se pregunta por todas las obras, no solo por las suyas.
        used = bool(self.sudo().search_count([
            ('is_construction_site', '=', True), ('construction_supervisor_ids', '!=', False)],
            limit=1))
        self.construction_uses_supervisors = used

    @api.depends('user_id')
    @api.depends_context('uid')
    def _compute_construction_can_assign(self):
        allowed = self.env.su or self.env.user.has_group(ASSIGN_MANAGER_GROUP)
        for project in self:
            # El coordinador guardado, no el que se está escribiendo.
            project.construction_can_assign_resident = \
                allowed or project._origin.user_id == self.env.user

    # ------------------------------------------------------------------
    # Quién puede ser y quién asigna
    # ------------------------------------------------------------------
    @api.constrains('construction_resident_id', 'user_id')
    def _check_construction_distinct_resident(self):
        if self.env.su and self.env.context.get('construction_keep_repeated'):
            # Al actualizar, la obra que ya la repetía sigue operando.
            return
        for site in self._construction_is_operated():
            company = site.company_id or self.env.company
            if company.construction_distinct_resident and site.user_id \
                    and site.user_id == site.construction_resident_id:
                raise ValidationError(self.env._(
                    '%(user)s ya es el coordinador de la obra %(site)s. El residente debe ser '
                    'otra persona.', user=site.user_id.name, site=site.display_name))

    @api.constrains('construction_operations_manager_id')
    def _check_construction_operations_manager(self):
        for site in self:
            user = site.construction_operations_manager_id
            if user and (user.share or not user.has_group(OPERATIONS_GROUP)):
                raise ValidationError(self.env._(
                    '%s no es de la gerencia de operaciones: agréguelo al grupo «Planificación '
                    'de obra: gerencia de operaciones».', user.name))

    def _construction_check_responsible_change(self, vals):
        """CR-182, punto 13: el residente lo asigna el coordinador de esa obra
        o la gerencia; al coordinador y al gerente, solo la gerencia."""
        names = [name for name in RESPONSIBLE_FIELDS if name in vals]
        for site in self._construction_is_operated():
            changed = [n for n in names if site[n].id != (vals[n] or False)]
            if 'user_id' in changed and not vals['user_id']:
                raise UserError(self.env._(
                    'La obra %s necesita un coordinador de obra.', site.display_name))
            if self.env.su or self.env.user.has_group(ASSIGN_MANAGER_GROUP):
                continue
            if site.user_id == self.env.user:
                changed = [n for n in changed if n != 'construction_resident_id']
            if changed:
                raise UserError(self.env._(
                    'No puede cambiar «%(field)s» de la obra %(site)s. El residente lo asigna el '
                    'coordinador de esa obra o la gerencia de operaciones; al coordinador y al '
                    'gerente, la gerencia de operaciones.',
                    field=self._construction_responsible_labels()[changed[0]],
                    site=site.display_name))

    @api.model
    def _construction_default_responsibles(self, company):
        return {
            'construction_resident_id': company.construction_default_resident_id.id,
            'user_id': company.construction_default_manager_id.id,
            'construction_operations_manager_id':
                company.construction_default_operations_manager_id.id,
        }

    @api.model
    def _construction_set_default_responsibles(self, vals, company):
        """CR-182, punto 9: la obra nace con los responsables por defecto de
        la compañía. Odoo propone como responsable a quien crea el proyecto;
        en una obra eso no lo hace coordinador."""
        allowed = self.env.su or self.env.user.has_group(ASSIGN_MANAGER_GROUP)
        defaults = self._construction_default_responsibles(company)
        for name, default in defaults.items():
            value = vals.get(name)
            if name == 'user_id' and name not in vals and not default \
                    and self.env.uid == SUPERUSER_ID:
                # Lo que crea el sistema por código sin decirlo queda como en
                # Odoo; una persona nunca queda de coordinador por crearla.
                continue
            if not value or not allowed and name == 'user_id' and value == self.env.uid:
                vals[name] = default
            elif not allowed and value != default:
                raise UserError(self.env._(
                    '«%s» lo asigna la gerencia de operaciones: cree la obra sin ese dato.',
                    self._construction_responsible_labels()[name]))

    # ------------------------------------------------------------------
    # Lo que exige una obra para operar
    # ------------------------------------------------------------------
    def _construction_missing_for_approval(self):
        """Responsables sin los que la obra no pide aprobaciones. El gerente
        se exige desde que la compañía tiene su gerente por defecto: hasta ese
        momento no usa la función."""
        self.ensure_one()
        company = self.company_id or self.env.company
        missing = set()
        if not self.user_id:
            missing.add('user_id')
        if not self.construction_operations_manager_id \
                and company.construction_default_operations_manager_id:
            missing.add('construction_operations_manager_id')
        if not self.construction_resident_id and company.construction_require_resident:
            missing.add('construction_resident_id')
        return missing

    def _construction_raise_missing(self, missing):
        self.ensure_one()
        labels = [label for name, label in self._construction_responsible_labels().items()
                  if name in missing]
        code = self['construction_code'] if 'construction_code' in self._fields else False
        raise UserError(self.env._(
            'A la obra %(site)s le falta: %(who)s. Asígnelo en la obra para continuar.',
            site=code or self.display_name, who=', '.join(labels)))

    def _construction_check_manager(self):
        """Una obra sin coordinador, sin gerente o, si se exige, sin residente
        no pide aprobaciones ni procesa sus requerimientos."""
        # sudo: quien pide puede no leer la obra; solo se miran sus responsables.
        for site in self.sudo()._construction_is_operated():
            missing = site._construction_missing_for_approval()
            if missing:
                site._construction_raise_missing(missing)

    def _construction_check_resident(self):
        """CR-182, punto 12: sin residente la obra no pide materiales, no
        compra ni registra avances (si la compañía lo exige)."""
        # sudo: igual que el anterior.
        for site in self.sudo()._construction_is_operated():
            company = site.company_id or self.env.company
            if company.construction_require_resident and not site.construction_resident_id:
                site._construction_raise_missing({'construction_resident_id'})

    # ------------------------------------------------------------------
    # Cambio de un responsable
    # ------------------------------------------------------------------
    def _construction_responsible_values(self):
        return {site.id: {name: site[name] for name in RESPONSIBLE_FIELDS} for site in self}

    def _construction_responsibles_changed(self, before):
        """Después de escribir: lo pendiente pasa a la persona nueva y la
        actividad «Asignar responsables» queda al día. La migración que
        completa las obras no pasa por aquí: no reemplaza a nadie y los
        documentos de los puentes todavía no están cargados."""
        if self.env.context.get('construction_responsibles_migration'):
            return
        for site in self._construction_is_operated():
            old = before.get(site.id, {})
            current = {name: site[name] for name in RESPONSIBLE_FIELDS}
            for name in RESPONSIBLE_FIELDS:
                previous = old.get(name, self.env['res.users'])
                if previous != current[name]:
                    site._construction_responsible_replaced(name, previous, current[name])
        # sudo: la actividad es de otro usuario y la lleva el sistema.
        self.sudo()._construction_sync_assign_activity()

    def _construction_responsible_replaced(self, field_name, previous, user):
        """Gancho: ``user`` ocupa la función ``field_name`` en lugar de
        ``previous``. Aquí, el acceso y las revisiones por niveles; los puentes
        suman lo suyo con ``super()``."""
        self.ensure_one()
        # sudo: seguidores y revisiones de otras personas.
        site_sudo = self.sudo()
        still = previous in (site_sudo.construction_resident_id | site_sudo.user_id
                             | site_sudo.construction_operations_manager_id)
        if previous and not still:
            site_sudo.message_unsubscribe(previous.partner_id.ids)
        # Los documentos guardan a los tres: se escriben antes de buscar al revisor.
        self.env.flush_all()
        reviews_sudo = self.env['tier.review'].sudo().search([
            ('construction_project_id', '=', self.id), ('status', 'in', ('waiting', 'pending')),
            ('definition_id.review_type', '=', 'field')])
        if reviews_sudo:
            reviews_sudo._construction_reassign()

    def _construction_sync_assign_activity(self):
        """CR-182, punto 11: «Asignar responsables · ‹obra›» para el gerente;
        se cierra sola al completarse los tres."""
        activity_type = self.env.ref(ASSIGN_ACTIVITY, raise_if_not_found=False)
        if not activity_type:
            return
        for site in self._construction_is_operated():
            activities = site.activity_ids.filtered(lambda a: a.activity_type_id == activity_type)
            manager = site.construction_operations_manager_id
            if not site.construction_missing_responsibles:
                if activities:
                    activities.action_feedback(
                        feedback=self.env._('La obra tiene a sus tres responsables.'))
                continue
            activities.filtered(lambda a: a.user_id != manager).unlink()
            if manager and manager not in activities.exists().user_id:
                site.with_context(mail_activity_quick_update=True).activity_schedule(
                    ASSIGN_ACTIVITY, user_id=manager.id,
                    summary=self.env._('Asignar responsables · %s', site.display_name),
                    note=Markup('<p>%s</p>') % self.env._(
                        'Falta: %s.', site.construction_missing_responsibles))

    # ------------------------------------------------------------------
    # Alta y edición
    # ------------------------------------------------------------------
    @api.model_create_multi
    def create(self, vals_list):
        projects = super().create(vals_list)
        projects._construction_responsibles_changed({})
        return projects

    def write(self, vals):
        watched = [name for name in RESPONSIBLE_FIELDS if name in vals]
        if not watched and 'is_construction_site' not in vals:
            return super().write(vals)
        self._construction_check_responsible_change(vals)
        before = self._construction_is_operated()._construction_responsible_values()
        res = super().write(vals)
        self._construction_responsibles_changed(before)
        return res

    def copy_data(self, default=None):
        # La obra copiada nace con los responsables por defecto, salvo que la
        # copie quien los asigna.
        vals_list = super().copy_data(default=default)
        if not self.env.su and not self.env.user.has_group(ASSIGN_MANAGER_GROUP):
            for site, vals in zip(self, vals_list):
                if site.is_construction_site and 'user_id' not in (default or {}):
                    vals.pop('user_id', None)
        return vals_list

    # ------------------------------------------------------------------
    # Obras de una persona
    # ------------------------------------------------------------------
    def _construction_supervised_domain(self, user=None):
        """«Mis obras»: en las que ocupa una de las tres funciones o es
        supervisor de obra."""
        user = user or self.env.user
        return list(Domain(super()._construction_supervised_domain(user))
                    | Domain('construction_resident_id', '=', user.id)
                    | Domain('construction_operations_manager_id', '=', user.id))

    def action_construction_assign_responsibles(self):
        return {
            'type': 'ir.actions.act_window',
            'name': self.env._('Asignar responsables'),
            'res_model': 'construction.assign.responsibles.wizard',
            'view_mode': 'form',
            'target': 'new',
            'context': {'default_project_ids': [fields.Command.set(self.ids)]},
        }


class TierReview(models.Model):
    _inherit = 'tier.review'

    def _construction_reassign(self):
        """El revisor por campo cambió: el pendiente pasa a la persona nueva,
        con su actividad. Lo ya aprobado no se toca."""
        # sudo (ya viene): actividades de otras personas.
        for review in self:
            review.reviewer_ids = review._get_reviewers()
            review.construction_activity_ids.filtered(
                lambda a, r=review: a.active and a.user_id not in r.reviewer_ids).unlink()
        self._compute_todo_by()
        self._construction_sync_todo()
