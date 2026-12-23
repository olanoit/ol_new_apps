# -*- coding: utf-8 -*-
"""Responsables de la obra (paquete 23 de CREVAL, CR-182).

Toda obra dice quién la ejecuta (residente), quién la supervisa (coordinador,
el ``user_id`` del proyecto) y quién da la aprobación final (gerente de
operaciones). Sus documentos llevan los tres, guardados, para usarlos como
aprobadores, filtros y permisos.

La forma de trabajo (versión 2, punto 21) dice qué puesto queda vacío y quién
hace su parte: ``construction_executor_id`` es quien ejecuta y
``construction_coordination_id``, quien coordina. Los documentos, los avisos y
las aprobaciones leen esos dos campos, no los de la ficha."""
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
WORK_FORMS = [
    ('full', 'Completa'),
    ('no_coordinator', 'Sin coordinador'),
    ('coordinator_executes', 'Coordinador ejecuta'),
]
#: El puesto que cada forma deja vacío.
VACANT_FIELD = {'no_coordinator': 'user_id', 'coordinator_executes': 'construction_resident_id'}
FIELD_ROLES = {
    'construction_resident_id': 'resident',
    'user_id': 'coordinator',
    'construction_operations_manager_id': 'operations_manager',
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
    construction_work_form = fields.Selection(
        WORK_FORMS, string='Forma de trabajo', required=True, default='full', tracking=True,
        copy=False, help='Completa: ejecuta el residente y aprueban el coordinador y luego el '
                         'gerente. Sin coordinador: ejecuta el residente y aprueba el gerente. '
                         'Coordinador ejecuta: no hay residente y aprueba el gerente.')
    construction_executor_id = fields.Many2one(
        'res.users', string='Quien ejecuta la obra', store=True, index='btree_not_null',
        compute='_compute_construction_effective_responsibles')
    construction_coordination_id = fields.Many2one(
        'res.users', string='Quien coordina la obra', store=True, index='btree_not_null',
        compute='_compute_construction_effective_responsibles')
    construction_proposed_form = fields.Selection(
        WORK_FORMS, string='Forma propuesta', compute='_compute_construction_proposed_form',
        search='_search_construction_proposed_form',
        help='Según sus responsables de hoy: la misma persona en los dos puestos, «Coordinador '
             'ejecuta»; el gerente en el puesto de coordinador, «Sin coordinador».')
    # Listas para elegir (punto 20).
    construction_coordinator_domain = fields.Binary(compute='_compute_construction_people_domains')
    construction_resident_domain = fields.Binary(compute='_compute_construction_people_domains')
    construction_manager_domain = fields.Binary(compute='_compute_construction_people_domains')
    construction_all_coordinators = fields.Boolean(
        string='Ver todos los coordinadores', compute='_compute_construction_all_people',
        readonly=False)
    construction_all_residents = fields.Boolean(
        string='Ver todos los residentes', compute='_compute_construction_all_people',
        readonly=False)
    construction_resident_placeholder = fields.Char(compute='_compute_construction_placeholders')
    construction_coordinator_placeholder = fields.Char(
        compute='_compute_construction_placeholders')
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
    # Forma de trabajo (versión 2, punto 21)
    # ------------------------------------------------------------------
    @api.depends('construction_work_form', 'construction_resident_id', 'user_id',
                 'construction_operations_manager_id')
    def _compute_construction_effective_responsibles(self):
        for project in self:
            form = project.construction_work_form
            project.construction_executor_id = project.user_id \
                if form == 'coordinator_executes' else project.construction_resident_id
            project.construction_coordination_id = project.construction_operations_manager_id \
                if form == 'no_coordinator' else project.user_id

    def _construction_site_resident(self):
        """Residente de la obra para los impresos (paquete 25 de CREVAL,
        CR-193): quien la ejecuta o, si no hay, su responsable. El portal de
        obra lo extiende con el residente que aprueba en obra."""
        self.ensure_one()
        return self.construction_executor_id or self.user_id

    def _construction_site_address_partner(self):
        """Contacto con la dirección de la obra: su sede o su contacto. El
        puente de Ventas antepone la dirección de entrega de la venta."""
        self.ensure_one()
        # sudo: la sede es de Nómina; solo se imprime la dirección.
        project_sudo = self.sudo()
        if 'construction_hr_site_ids' in project_sudo._fields:
            site_sudo = project_sudo.construction_hr_site_ids[:1]
            for name in ('address_id', 'partner_id'):
                if name in site_sudo._fields and site_sudo[name]:
                    return site_sudo[name]
        return project_sudo.partner_id

    def _construction_site_address(self):
        """Dirección de la obra en los impresos (CR-191, CR-193 y CR-208):
        calle, distrito y ciudad; vacía si no hay."""
        self.ensure_one()
        partner = self._construction_site_address_partner()
        district = 'l10n_pe_district' in partner._fields and partner.l10n_pe_district.name
        return ', '.join(p for p in (partner.street, district, partner.city) if p)

    def _construction_supervisor(self):
        """Quien supervisa la obra y recibe sus avisos: el coordinador o, si
        no hay o es quien la ejecuta, el gerente."""
        self.ensure_one()
        return self.user_id if self.construction_work_form == 'full' \
            else self.construction_operations_manager_id

    @api.depends('construction_work_form')
    def _compute_construction_placeholders(self):
        pending = self.env._('Por asignar')
        for project in self:
            form = project.construction_work_form
            project.construction_coordinator_placeholder = \
                self.env._('Supervisa el gerente') if form == 'no_coordinator' else pending
            project.construction_resident_placeholder = \
                self.env._('Lo ejecuta el coordinador') if form == 'coordinator_executes' \
                else pending

    @api.depends('construction_work_form', 'construction_resident_id', 'user_id',
                 'construction_operations_manager_id')
    def _compute_construction_proposed_form(self):
        for site in self:
            coordinator, resident = site.user_id, site.construction_resident_id
            proposed = site.construction_work_form
            if proposed == 'full' and coordinator:
                if coordinator == resident:
                    proposed = 'coordinator_executes'
                elif resident and coordinator == site.construction_operations_manager_id:
                    proposed = 'no_coordinator'
            site.construction_proposed_form = proposed

    def _search_construction_proposed_form(self, operator, value):
        if operator != 'in':
            return NotImplemented
        sites = self.search([('is_construction_site', '=', True), ('is_template', '=', False)])
        return [('id', 'in', sites.filtered(lambda s: s.construction_proposed_form in value).ids)]

    def action_construction_apply_proposed_form(self):
        """La forma que proponen sus responsables de hoy, obra por obra."""
        for site in self._construction_is_operated():
            if site.construction_proposed_form != site.construction_work_form:
                site.construction_work_form = site.construction_proposed_form

    @api.onchange('construction_work_form')
    def _onchange_construction_work_form(self):
        vacant = VACANT_FIELD.get(self.construction_work_form)
        if vacant:
            self[vacant] = False

    def _construction_form_values(self, vals):
        """La forma deja vacío su puesto; y ese puesto no se llena sin
        cambiar la forma."""
        if 'construction_work_form' in vals:
            vacant = VACANT_FIELD.get(vals['construction_work_form'])
            return dict(vals, **{vacant: False}) if vacant else vals
        for site in self._construction_is_operated():
            vacant = VACANT_FIELD.get(site.construction_work_form)
            if vacant and vals.get(vacant):
                raise UserError(self.env._(
                    'La obra %(site)s trabaja con la forma «%(form)s», sin «%(field)s». Cambie '
                    'primero su forma de trabajo.', site=site.display_name,
                    form=dict(self._fields['construction_work_form']._description_selection(
                        self.env))[site.construction_work_form],
                    field=self._construction_responsible_labels()[vacant]))
        return vals

    # ------------------------------------------------------------------
    # Listas de responsables (versión 2, punto 20)
    # ------------------------------------------------------------------
    @api.model
    def _construction_function_in_use(self, role, company):
        """Las listas se filtran desde que alguien de la compañía tiene la
        función: hasta entonces no se usa."""
        # sudo: solo se pregunta si hay alguien con la función.
        return bool(self.env['res.users'].sudo().search_count([
            ('company_ids', 'in', company.id), ('construction_function_ids.role', '=', role)],
            limit=1))

    def _construction_boss_domain(self, role):
        """De quién depende quien ocupe el puesto en esta obra; todos si
        todavía no se eligió a su jefe."""
        self.ensure_one()
        manager, coordinator = self.construction_operations_manager_id, self.user_id
        if role == 'resident' and self.construction_work_form == 'full' and coordinator:
            return Domain('construction_boss_id', '=', coordinator.id)
        if role == 'operations_manager' or not manager:
            return Domain.TRUE
        # La misma persona puede ocupar los dos puestos si tiene las funciones.
        domain = Domain('construction_boss_id', '=', manager.id) | Domain('id', '=', manager.id)
        if role == 'resident':
            domain |= Domain('construction_boss_id.construction_boss_id', '=', manager.id)
        return domain

    def _construction_people_domain(self, role, everyone=False):
        self.ensure_one()
        company = self.company_id or self.env.company
        domain = Domain.TRUE if role == 'resident' else Domain('share', '=', False)
        if not self._construction_function_in_use(role, company):
            return Domain(self._construction_operations_manager_domain()) \
                if role == 'operations_manager' else domain
        domain &= Domain('construction_function_ids.role', '=', role)
        return domain if everyone else domain & self._construction_boss_domain(role)

    @api.depends('construction_work_form', 'user_id', 'construction_operations_manager_id',
                 'construction_all_coordinators', 'construction_all_residents',
                 'is_construction_site', 'company_id')
    def _compute_construction_people_domains(self):
        for project in self:
            if not project.is_construction_site:
                project.construction_coordinator_domain = [('share', '=', False)]
                project.construction_resident_domain = []
                project.construction_manager_domain = []
                continue
            project.construction_coordinator_domain = list(project._construction_people_domain(
                'coordinator', project.construction_all_coordinators))
            project.construction_resident_domain = list(project._construction_people_domain(
                'resident', project.construction_all_residents))
            project.construction_manager_domain = list(
                project._construction_people_domain('operations_manager'))

    def _compute_construction_all_people(self):
        self.construction_all_coordinators = False
        self.construction_all_residents = False

    def _construction_check_people(self, before):
        """La persona elegida tiene la función y depende de quien corresponde.
        La gerencia puede prestar a la de otro equipo. Solo se revisa a quien
        cambió: «A cargo de» no altera las obras ya asignadas."""
        if self.env.su or self.env.context.get('construction_responsibles_migration'):
            return
        manages = self.env.user.has_group(ASSIGN_MANAGER_GROUP)
        labels = self._construction_responsible_labels()
        for site in self._construction_is_operated():
            company = site.company_id or self.env.company
            for name, role in FIELD_ROLES.items():
                user = site[name]
                if not user or before.get(site.id, {}).get(name) == user \
                        or not self._construction_function_in_use(role, company):
                    continue
                # sudo: quien asigna puede no leer los datos de otros usuarios.
                user_sudo = user.sudo()
                if role not in user_sudo.construction_function_ids.mapped('role'):
                    raise UserError(self.env._(
                        '%(user)s no tiene la función «%(role)s». Se asigna en su usuario, '
                        'sección «Planificación de obra».', user=user_sudo.name,
                        role=labels[name]))
                if not manages and not user_sudo.filtered_domain(
                        site._construction_boss_domain(role)):
                    raise UserError(self.env._(
                        '%(user)s no está a cargo de usted en %(site)s. A una persona de otro '
                        'equipo la asigna la gerencia de operaciones.',
                        user=user_sudo.name, site=site.display_name))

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
        empty = {'user_id': site_sudo.construction_coordinator_placeholder,
                 'construction_resident_id': site_sudo.construction_resident_placeholder}
        return '\n'.join('%s: %s' % (label, site_sudo[name].name or (
            empty.get(name) or self.env._('Por asignar')).lower())
                         for name, label in self._construction_responsible_labels().items())

    def _construction_required_fields(self):
        """Los responsables que pide la forma de trabajo de la obra."""
        self.ensure_one()
        vacant = VACANT_FIELD.get(self.construction_work_form)
        return [name for name in RESPONSIBLE_FIELDS if name != vacant]

    def _construction_executor_field(self):
        self.ensure_one()
        return 'user_id' if self.construction_work_form == 'coordinator_executes' \
            else 'construction_resident_id'

    def _construction_is_operated(self):
        """Es una obra de verdad (no una plantilla)."""
        return self.filtered(lambda p: p.is_construction_site and not p.is_template)

    @api.depends('construction_resident_id', 'user_id', 'construction_operations_manager_id',
                 'construction_work_form', 'is_construction_site', 'is_template',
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
            required = site._construction_required_fields()
            missing = [label for name, label in names.items()
                       if name in required and not site[name]]
            site.construction_missing_responsibles = self._construction_join_names(missing)
            company = site.company_id or self.env.company
            effects = []
            if not site.construction_executor_id and company.construction_require_resident:
                effects.append(self.env._(
                    'Hasta elegir a quien ejecuta no se piden materiales, no se compra ni se '
                    'registran avances. Sí se puede planificar.'))
            if site._construction_missing_for_approval() - {site._construction_executor_field()}:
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
            form = vals.get('construction_work_form') or site.construction_work_form
            if 'user_id' in changed and not vals['user_id'] and form != 'no_coordinator':
                raise UserError(self.env._(
                    'La obra %s necesita un coordinador de obra.', site.display_name))
            if self.env.su or self.env.user.has_group(ASSIGN_MANAGER_GROUP):
                continue
            if form != site.construction_work_form:
                raise UserError(self.env._(
                    'La forma de trabajo de la obra %s la elige la gerencia de operaciones.',
                    site.display_name))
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
        form = vals.get('construction_work_form') or 'full'
        if form != 'full' and not allowed:
            raise UserError(self.env._(
                'La forma de trabajo de la obra la elige la gerencia de operaciones.'))
        vacant = VACANT_FIELD.get(form)
        if vacant:
            vals[vacant] = False
        for name, default in defaults.items():
            if name == vacant:
                continue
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
        form = self.construction_work_form
        if not self.user_id and form != 'no_coordinator':
            missing.add('user_id')
        # Sin coordinador que supervise, el gerente es el único que aprueba.
        if not self.construction_operations_manager_id and (
                form != 'full' or company.construction_default_operations_manager_id):
            missing.add('construction_operations_manager_id')
        if not self.construction_executor_id and company.construction_require_resident:
            missing.add(self._construction_executor_field())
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
        """Una obra sin los responsables que pide su forma de trabajo no pide
        aprobaciones ni procesa sus requerimientos."""
        # sudo: quien pide puede no leer la obra; solo se miran sus responsables.
        for site in self.sudo()._construction_is_operated():
            missing = site._construction_missing_for_approval()
            if missing:
                site._construction_raise_missing(missing)

    def _construction_check_resident(self):
        """CR-182, punto 12: sin quien la ejecute la obra no pide materiales,
        no compra ni registra avances (si la compañía lo exige)."""
        # sudo: igual que el anterior.
        for site in self.sudo()._construction_is_operated():
            company = site.company_id or self.env.company
            if company.construction_require_resident and not site.construction_executor_id:
                site._construction_raise_missing({site._construction_executor_field()})

    # ------------------------------------------------------------------
    # Cambio de un responsable
    # ------------------------------------------------------------------
    def _construction_responsible_values(self):
        return {site.id: {name: site[name] for name in RESPONSIBLE_FIELDS} for site in self}

    def _construction_effective_values(self):
        """Quién hace hoy la parte de cada puesto, según la forma."""
        return {site.id: {
            'construction_resident_id': site.construction_executor_id,
            'user_id': site.construction_coordination_id,
            'construction_operations_manager_id': site.construction_operations_manager_id,
        } for site in self}

    def _construction_responsibles_changed(self, before):
        """Después de escribir: lo pendiente pasa a la persona nueva y la
        actividad «Asignar responsables» queda al día. La migración que
        completa las obras no pasa por aquí: no reemplaza a nadie y los
        documentos de los puentes todavía no están cargados."""
        if self.env.context.get('construction_responsibles_migration'):
            return
        for site in self._construction_is_operated():
            old = before.get(site.id, {})
            current = site._construction_effective_values()[site.id]
            for name in RESPONSIBLE_FIELDS:
                previous = old.get(name, self.env['res.users'])
                if previous != current[name]:
                    site._construction_responsible_replaced(name, previous, current[name])
        # sudo: la actividad es de otro usuario y la lleva el sistema.
        self.sudo()._construction_sync_assign_activity()

    def _construction_responsible_replaced(self, field_name, previous, user):
        """Gancho: ``user`` ocupa la función ``field_name`` en lugar de
        ``previous``, según la forma de trabajo. Aquí, el acceso y las revisiones por niveles; los puentes
        suman lo suyo con ``super()``."""
        self.ensure_one()
        # sudo: seguidores y revisiones de otras personas.
        site_sudo = self.sudo()
        still = previous in (site_sudo.construction_resident_id | site_sudo.user_id
                             | site_sudo.construction_operations_manager_id)
        if previous and not still:
            site_sudo.message_unsubscribe(previous.partner_id.ids)
        if field_name == 'user_id' and user and site_sudo.construction_work_form != 'full':
            # Odoo suscribe al responsable del proyecto; sin él, sigue el gerente.
            site_sudo.message_subscribe(partner_ids=site_sudo._construction_supervisor().partner_id.ids)
        # Los documentos guardan a los tres: se escriben antes de buscar al revisor.
        self.env.flush_all()
        reviews_sudo = self.env['tier.review'].sudo().search([
            ('construction_project_id', '=', self.id), ('status', 'in', ('waiting', 'pending')),
            ('definition_id.review_type', '=', 'field')])
        if reviews_sudo:
            reviews_sudo._construction_reassign()

    def _construction_sync_assign_activity(self):
        """CR-182, punto 11: «Asignar responsables · ‹obra›» para el gerente;
        se cierra sola al completarse los que pide su forma de trabajo."""
        activity_type = self.env.ref(ASSIGN_ACTIVITY, raise_if_not_found=False)
        if not activity_type:
            return
        for site in self._construction_is_operated():
            activities = site.activity_ids.filtered(lambda a: a.activity_type_id == activity_type)
            manager = site.construction_operations_manager_id
            if not site.construction_missing_responsibles:
                if activities:
                    activities.action_feedback(
                        feedback=self.env._('La obra tiene a sus responsables.'))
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
        projects._construction_check_people({})
        projects._construction_responsibles_changed({})
        return projects

    def write(self, vals):
        watched = [name for name in (*RESPONSIBLE_FIELDS, 'construction_work_form') if name in vals]
        if not watched and 'is_construction_site' not in vals:
            return super().write(vals)
        vals = self._construction_form_values(vals)
        self._construction_check_responsible_change(vals)
        sites = self._construction_is_operated()
        written, before = sites._construction_responsible_values(), \
            sites._construction_effective_values()
        res = super().write(vals)
        self._construction_check_people(written)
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

    def _get_reviewers(self):
        """En una obra que ejecuta su coordinador, lo suyo lo revisa el
        gerente: no se aprueba a sí mismo."""
        reviewers = super()._get_reviewers()
        # sudo: quien envía puede no leer la obra.
        site_sudo = self.sudo().construction_project_id
        if self.review_type == 'field' and site_sudo.construction_operations_manager_id \
                and site_sudo.construction_work_form == 'coordinator_executes' \
                and reviewers == site_sudo.user_id.sudo(False):
            return site_sudo.construction_operations_manager_id.sudo(False)
        return reviewers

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
