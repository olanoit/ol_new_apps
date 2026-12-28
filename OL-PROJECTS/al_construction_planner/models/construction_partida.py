# -*- coding: utf-8 -*-
"""Catálogo de partidas con alias (paquete 10 de CREVAL, CR-84).

Tres nombres por partida de una obra: la partida del catálogo (el nombre con
que la empresa analiza), el alias del cliente (cómo la llama un cliente,
reutilizable) y la descripción para el cliente (el texto de esa línea en esa
obra, que imprime la cotización y queda como nombre de la tarea).

El catálogo es común a las obras de la compañía. Cada partida tiene una
unidad; una línea con otra unidad que no se convierte usa una variante de la
partida con el código base y el sufijo de la unidad. «pto» y «und» son la
misma unidad cuando la base las tiene con el mismo factor (configuración de
unidades, no código).

Código: el prefijo de la especialidad principal (campo de la cuenta analítica
de la especialidad) y un correlativo de cuatro cifras (ARQ-0001); la
sub-especialidad lleva «S» y dos cifras (ARQ-S01). El código no cambia si la
partida se mueve. El ítem del presupuesto no es código del catálogo.

El sistema crea y mantiene la cuenta analítica de cada partida aprobada en el
plan del nivel de la plantilla marcado como «Partida del catálogo» (y la de
la sub-especialidad en el marcado como «Sub-especialidad del catálogo»).

Todo se enciende con la función «Catálogo de partidas» del perfil."""
import difflib
import re
import unicodedata

from markupsafe import Markup

from odoo import api, fields, models
from odoo.exceptions import AccessError, UserError, ValidationError
from odoo.fields import Domain

from .common import PLAN_FORCE

FEATURE_GROUP = 'al_construction_planner.group_planner_feature_partida_catalog'
ADMIN_GROUP = 'al_construction_planner.group_planner_catalog_admin'
MANAGER_GROUP = 'al_construction_planner.group_planner_manager'
PARTIDA_STATES = [('proposed', 'Propuesta'), ('approved', 'Aprobada'), ('archived', 'Archivada')]
ALIAS_ORIGINS = [
    ('manual', 'Manual'),
    ('import', 'Importación'),
    ('sheet', 'Hoja de presupuesto'),
    ('merge', 'Unión de una propuesta'),
    ('migration', 'Del paso al catálogo'),
]
CATALOG_ROLES = [
    ('specialty', 'Especialidad del catálogo'),
    ('group', 'Sub-especialidad del catálogo'),
    ('partida', 'Partida del catálogo'),
]
#: Similitud mínima por defecto para «Parecida» (CR-73 y CR-84).
DEFAULT_SIMILARITY = 0.85
# Ítem al inicio del nombre: con niveles («1.01», «01.02.03», «2.0105») o un
# número seguido de un separador («3) », «12 - »). Un número suelto es parte
# del nombre («2 capas de impermeabilizante»).
ITEM_PREFIX = re.compile(r'^\s*(?:\d+(?:[.\-]\d+)+\.?|\d+\s*[-–.:)])\s*')


def normalize_name(name):
    """Nombre para comparar: sin el ítem al inicio, sin tildes ni
    mayúsculas, sin espacios dobles."""
    text = ITEM_PREFIX.sub('', name or '')
    text = unicodedata.normalize('NFKD', text)
    text = ''.join(c for c in text if not unicodedata.combining(c)).lower()
    text = re.sub(r'[^\w%/]+', ' ', text)
    return re.sub(r'\s+', ' ', text).strip()


def similarity(first, second):
    """Similitud 0..1 entre dos nombres ya normalizados."""
    if not first or not second:
        return 0.0
    return difflib.SequenceMatcher(None, first, second).ratio()


def unit_suffix(uom):
    """Sufijo de la variante: el nombre de la unidad en mayúsculas, sin
    signos (m² → M2, mes → MES)."""
    text = unicodedata.normalize('NFKD', uom.name or '')
    text = text.replace('²', '2').replace('³', '3')
    return re.sub(r'[^A-Za-z0-9]', '', text).upper() or str(uom.id)


def same_unit(first, second):
    """¿Son la misma unidad? Lo son si convierten con factor 1 («pto» y
    «und» con el mismo factor en la base)."""
    if not first or not second:
        return first == second
    if first == second:
        return True
    return first._has_common_reference(second) and \
        abs(first.factor - second.factor) < 1e-9


class AccountAnalyticAccount(models.Model):
    _inherit = 'account.analytic.account'

    construction_prefix = fields.Char(
        string='Prefijo del catálogo', size=3,
        help='Tres letras de la especialidad (ARQ, IEE, ISA…). Da el código de las partidas del '
             'catálogo cuya especialidad principal es esta cuenta (paquete 10, CR-73 y CR-84).')

    @api.constrains('construction_prefix')
    def _check_construction_prefix(self):
        for account in self.filtered('construction_prefix'):
            if not re.fullmatch(r'[A-Z]{3}', account.construction_prefix):
                raise ValidationError(self.env._(
                    'El prefijo de %s son tres letras en mayúscula.', account.display_name))


class ConstructionLevelTemplateLine(models.Model):
    _inherit = 'construction.level.template.line'

    construction_catalog_role = fields.Selection(
        CATALOG_ROLES, string='Nivel del catálogo',
        help='Con la función «Catálogo de partidas»: qué nivel del catálogo es este nivel de la '
             'plantilla. Su plan analítico recibe las cuentas que el catálogo crea.')


class ConstructionPartidaGroup(models.Model):
    """Sub-especialidad del catálogo (ARQ-S01)."""
    _name = 'construction.partida.group'
    _description = 'Sub-especialidad del catálogo de partidas'
    _order = 'code, name'
    _check_company_auto = True

    name = fields.Char(string='Sub-especialidad', required=True)
    code = fields.Char(string='Código', readonly=True, copy=False, index=True)
    company_id = fields.Many2one('res.company', string='Compañía', required=True,
                                 default=lambda self: self.env.company, index=True)
    specialty_account_id = fields.Many2one(
        'account.analytic.account', string='Especialidad principal', required=True,
        check_company=True, domain="[('construction_prefix', '!=', False)]")
    analytic_account_id = fields.Many2one(
        'account.analytic.account', string='Cuenta analítica', readonly=True, copy=False,
        check_company=True)
    partida_ids = fields.One2many('construction.partida', 'group_id', string='Partidas')
    active = fields.Boolean(default=True)

    _code_company_unique = models.Constraint(
        'unique(company_id, code)', 'El código de la sub-especialidad ya existe.')

    @api.depends('code', 'name')
    def _compute_display_name(self):
        for group in self:
            group.display_name = '%s · %s' % (group.code, group.name) if group.code \
                else group.name

    @api.model_create_multi
    def create(self, vals_list):
        groups = super().create(vals_list)
        for group in groups.filtered(lambda g: not g.code):
            group.code = group._construction_next_code()
        groups._construction_sync_account()
        return groups

    def write(self, vals):
        result = super().write(vals)
        if {'name', 'code', 'active'} & set(vals):
            self._construction_sync_account()
        return result

    def _construction_next_code(self):
        self.ensure_one()
        prefix = self.specialty_account_id.construction_prefix
        if not prefix:
            raise UserError(self.env._('La especialidad %s no tiene prefijo del catálogo.',
                                       self.specialty_account_id.display_name))
        codes = self.with_context(active_test=False).search([
            ('company_id', '=', self.company_id.id), ('code', '=like', '%s-S__' % prefix)
        ]).mapped('code')
        numbers = [int(code[-2:]) for code in codes if code[-2:].isdigit()]
        return '%s-S%02d' % (prefix, max(numbers, default=0) + 1)

    def _construction_sync_account(self):
        Partida = self.env['construction.partida']
        for group in self:
            plan = Partida._construction_catalog_plan('group', group.company_id)
            Partida._construction_sync_one_account(group, plan)


class ConstructionPartida(models.Model):
    _name = 'construction.partida'
    _description = 'Partida del catálogo'
    _inherit = ['mail.thread', 'mail.activity.mixin']
    _order = 'code, name'
    _check_company_auto = True

    name = fields.Char(string='Partida', required=True, tracking=True)
    code = fields.Char(string='Código', copy=False, index=True, tracking=True,
                       help='Prefijo de la especialidad principal y correlativo (ARQ-0001). Una '
                            'propuesta lleva un código provisional (PROP-0001).')
    company_id = fields.Many2one('res.company', string='Compañía', required=True,
                                 default=lambda self: self.env.company, index=True)
    uom_id = fields.Many2one('uom.uom', string='Unidad', required=True, tracking=True)
    specialty_account_id = fields.Many2one(
        'account.analytic.account', string='Especialidad principal', check_company=True,
        tracking=True, domain="[('construction_prefix', '!=', False)]",
        help='Solo da el prefijo del código: la partida es transversal y en cada obra va bajo '
             'la especialidad de la sección del presupuesto del cliente.')
    group_id = fields.Many2one('construction.partida.group', string='Sub-especialidad',
                               check_company=True, tracking=True)
    base_id = fields.Many2one(
        'construction.partida', string='Partida base', check_company=True, index=True,
        ondelete='restrict', domain="[('base_id', '=', False)]",
        help='Si es una variante de unidad, la partida a la que suma en los reportes.')
    variant_ids = fields.One2many('construction.partida', 'base_id', string='Variantes')
    is_variant = fields.Boolean(string='Variante', compute='_compute_is_variant', store=True)
    recipe_id = fields.Many2one('construction.execution.template',
                                string='Análisis de precios unitarios base', check_company=True)
    state = fields.Selection(PARTIDA_STATES, string='Estado', required=True, default='approved',
                             tracking=True, index=True)
    proposed_by_id = fields.Many2one('res.users', string='Propuesta por', readonly=True)
    proposed_from = fields.Char(string='Propuesta desde', readonly=True,
                                help='La cotización o la importación que la propuso.')
    proposed_ref = fields.Reference(
        selection='_selection_proposed_ref', string='Documento de origen', readonly=True)
    merged_into_id = fields.Many2one('construction.partida', string='Unida a', readonly=True,
                                     check_company=True)
    # Paquete 10, CR-84, punto 7: lo que la unión movió, para que «Separar
    # como partida» lo devuelva. {modelo: {'field': campo, 'ids': [...]},
    # 'analytic': {modelo: [...]}, 'state': estado previo}.
    merge_log = fields.Json(string='Registro de la unión', readonly=True, copy=False)
    rejection_reason = fields.Text(string='Motivo del rechazo', readonly=True)
    alias_ids = fields.One2many('construction.partida.alias', 'partida_id', string='Alias')
    alias_count = fields.Integer(compute='_compute_alias_count')
    analytic_account_id = fields.Many2one(
        'account.analytic.account', string='Cuenta analítica', readonly=True, copy=False,
        check_company=True)
    task_ids = fields.One2many('project.task', 'construction_partida_id', string='Tareas')
    project_count = fields.Integer(string='Obras', compute='_compute_usage')
    usage_html = fields.Html(string='Se usa en', compute='_compute_usage', sanitize=False)
    normalized_name = fields.Char(compute='_compute_normalized_name', store=True, index=True)

    _code_company_unique = models.Constraint(
        'unique(company_id, code)', 'El código ya existe en el catálogo.')

    # ------------------------------------------------------------------
    # Cálculos
    # ------------------------------------------------------------------
    @api.model
    def _selection_proposed_ref(self):
        return [('sale.order', 'Cotización'), ('project.project', 'Obra')]

    @api.depends('base_id')
    def _compute_is_variant(self):
        for partida in self:
            partida.is_variant = bool(partida.base_id)

    @api.depends('name')
    def _compute_normalized_name(self):
        for partida in self:
            partida.normalized_name = normalize_name(partida.name)

    @api.depends('alias_ids')
    def _compute_alias_count(self):
        for partida in self:
            partida.alias_count = len(partida.alias_ids)

    @api.depends('code', 'name', 'uom_id')
    def _compute_display_name(self):
        for partida in self:
            name = '%s · %s' % (partida.code, partida.name) if partida.code else partida.name
            if self.env.context.get('construction_partida_uom') and partida.uom_id:
                name = '%s · %s' % (name, partida.uom_id.name)
            partida.display_name = name

    @api.model
    def _search_display_name(self, operator, value):
        """Se busca por nombre, código o alias."""
        if operator in ('ilike', 'like', '=ilike', '=like', '=') and value:
            return Domain.OR([
                [('name', operator, value)], [('code', operator, value)],
                [('alias_ids.name', operator, value)]])
        return super()._search_display_name(operator, value)

    def _compute_usage(self):
        """«Se usa en»: las especialidades y secciones de los presupuestos
        donde aparece, con su número de obras (informativo)."""
        Task = self.env['project.task']
        for partida in self:
            if not partida.id:
                partida.project_count = 0
                partida.usage_html = False
                continue
            tasks = Task.sudo().search([('construction_partida_id', '=', partida.id)])
            partida.project_count = len(tasks.project_id)
            sections = {}
            for task in tasks:
                section = task._construction_catalog_section() or self.env._('Sin sección')
                sections.setdefault(section, set()).add(task.project_id.id)
            rows = Markup('').join(Markup('<li>%s · %s</li>') % (
                name, self.env._('%s obras', len(projects)) if len(projects) != 1
                else self.env._('1 obra')) for name, projects in sorted(sections.items()))
            partida.usage_html = Markup('<ul class="mb-0">%s</ul>') % rows if rows else False

    # ------------------------------------------------------------------
    # Permisos y altas
    # ------------------------------------------------------------------
    @api.model
    def _construction_catalog_active(self):
        """¿Está encendida la función en la base?"""
        group = self.env.ref(FEATURE_GROUP, raise_if_not_found=False)
        return bool(group) and group in self.env.ref('base.group_user').sudo().implied_ids

    @api.model
    def _construction_is_admin(self, user=None):
        user = user or self.env.user
        return user.has_group(ADMIN_GROUP) or user.has_group(MANAGER_GROUP)

    def _construction_check_admin(self):
        if not self.env.su and not self._construction_is_admin():
            raise AccessError(self.env._(
                'Resuelve las partidas propuestas quien administra el catálogo de partidas.'))

    @api.model_create_multi
    def create(self, vals_list):
        partidas = super().create(vals_list)
        for partida in partidas:
            if not partida.code:
                partida.code = partida._construction_proposal_code() \
                    if partida.state == 'proposed' else partida._construction_next_code()
        partidas.filtered(lambda p: p.state == 'approved')._construction_sync_account()
        return partidas

    def write(self, vals):
        result = super().write(vals)
        if {'name', 'code', 'state', 'active'} & set(vals):
            self.filtered(lambda p: p.state != 'proposed')._construction_sync_account()
        return result

    def _construction_proposal_code(self):
        return self.env['ir.sequence'].sudo().next_by_code('construction.partida.proposal') \
            or 'PROP'

    def _construction_next_code(self):
        """Correlativo siguiente de la especialidad principal (ARQ-0001) o,
        si es una variante, el código base con el sufijo de su unidad."""
        self.ensure_one()
        if self.base_id:
            return '%s-%s' % (self.base_id.code, self._construction_unit_suffix(self.uom_id))
        prefix = self.specialty_account_id.construction_prefix
        if not prefix:
            raise UserError(self.env._(
                'La partida %s necesita una especialidad principal con prefijo del catálogo.',
                self.name))
        codes = self.with_context(active_test=False).search([
            ('company_id', '=', self.company_id.id), ('code', '=like', '%s-____' % prefix)
        ]).mapped('code')
        numbers = [int(code[-4:]) for code in codes if code[-4:].isdigit()]
        return '%s-%04d' % (prefix, max(numbers, default=0) + 1)

    @api.model
    def _construction_unit_suffix(self, uom):
        """Sufijo de la variante: la forma escrita más corta de la unidad en
        la tabla de equivalencias («und» → UND) o, sin ella, su nombre."""
        Alias = self.env.get('construction.uom.alias')
        if Alias is not None:
            names = Alias.sudo().search([('uom_id', '=', uom.id)]).mapped('name')
            names = [n for n in names if re.sub(r'[^A-Za-z0-9]', '', n)]
            if names:
                return re.sub(r'[^A-Za-z0-9]', '', min(names, key=len)).upper()
        return unit_suffix(uom)

    # ------------------------------------------------------------------
    # Cuenta analítica
    # ------------------------------------------------------------------
    @api.model
    def _construction_catalog_plan(self, role, company):
        """Plan analítico del nivel de la plantilla de la compañía marcado con
        ``role``."""
        template = company.construction_level_template_id
        line = template.line_ids.filtered(lambda l: l.construction_catalog_role == role)[:1]
        return line.analytic_plan_id

    @api.model
    def _construction_sync_one_account(self, record, plan):
        """Crea o actualiza la cuenta del registro del catálogo en ``plan``,
        con su código y su nombre; la archiva si el registro se archiva y
        ninguna tarea la usa."""
        account_sudo = record.analytic_account_id.sudo()
        archived = ('active' in record._fields and not record.active) or \
            ('state' in record._fields and record.state == 'archived')
        if archived:
            if account_sudo and not self.env['project.task'].sudo().search_count(
                    [('construction_analytic_account_id', '=', account_sudo.id)], limit=1):
                account_sudo.active = False
            return
        if not plan:
            return
        values = {'name': record.name, 'code': record.code}
        if account_sudo:
            account_sudo.write(dict(values, active=True))
        else:
            # La cuenta es configuración contable: la crea el sistema, nadie la
            # crea a mano (CR-84, punto 5).
            account_sudo = self.env['account.analytic.account'].sudo().create(dict(
                values, plan_id=plan.id, company_id=record.company_id.id))
            record.sudo().analytic_account_id = account_sudo

    def _construction_sync_account(self):
        for partida in self:
            plan = self._construction_catalog_plan('partida', partida.company_id)
            self._construction_sync_one_account(partida, plan)

    # ------------------------------------------------------------------
    # Búsqueda por nombre y unidad
    # ------------------------------------------------------------------
    @api.model
    def _construction_threshold(self, company=None):
        company = company or self.env.company
        return (company.construction_catalog_similarity or DEFAULT_SIMILARITY * 100) / 100.0

    @api.model
    def _construction_match(self, name, uom=None, partner=None, company=None, section=None,
                            similar=True):
        """(partida, coincidencia) para un nombre de presupuesto.

        Compara con todas las partidas y sus alias (la partida es
        transversal); la sección del cliente solo desempata. Coincidencia:
        'exact', 'alias', 'similar' o 'none'. Con otra unidad que no se
        convierte devuelve la variante de esa unidad o, si no existe, la
        partida base (quien llama la propone)."""
        company = company or self.env.company
        key = normalize_name(name)
        if not key:
            return self.browse(), 'none'
        domain = [('company_id', '=', company.id), ('state', '!=', 'archived'),
                  ('merged_into_id', '=', False)]
        candidates = self.search(domain)
        exact = candidates.filtered(lambda p: p.normalized_name == key)
        if exact:
            return self._construction_pick(exact, uom, section), 'exact'
        Alias = self.env['construction.partida.alias']
        aliases = Alias.search([('partida_id', 'in', candidates.ids)])
        by_alias = aliases.filtered(
            lambda a: normalize_name(a.name) == key
            and (not a.partner_id or not partner
                 or a.partner_id == partner.commercial_partner_id))
        if by_alias:
            return self._construction_pick(by_alias.partida_id, uom, section), 'alias'
        if not similar:
            # Paquete 30, CR-226: lo parecido lo decide quien cotiza.
            return self.browse(), 'none'
        threshold = self._construction_threshold(company)
        scored = []
        for partida in candidates:
            score = similarity(key, partida.normalized_name)
            if score >= threshold:
                scored.append((score, partida))
        for alias in aliases:
            score = similarity(key, normalize_name(alias.name))
            if score >= threshold:
                scored.append((score, alias.partida_id))
        if not scored:
            return self.browse(), 'none'
        best = max(score for score, _p in scored)
        tied = self.browse([p.id for score, p in scored if best - score < 0.02])
        return self._construction_pick(tied, uom, section), 'similar'

    @api.model
    def _construction_pick(self, partidas, uom, section):
        """Entre partidas con el mismo nombre, la de la unidad (o su variante)
        y, si aún hay varias, la de la especialidad de la sección."""
        bases = (partidas.base_id | partidas.filtered(lambda p: not p.base_id))
        if uom:
            for partida in partidas | bases.variant_ids | bases:
                if same_unit(partida.uom_id, uom):
                    return partida
        if section and len(bases) > 1:
            norm = normalize_name(section)
            for partida in bases:
                if normalize_name(partida.specialty_account_id.name) == norm:
                    return partida
        return bases[:1]

    def _construction_variant(self, uom, create=True, values=None):
        """La partida para la unidad ``uom``: ella misma, su variante o una
        variante nueva con el código base y el sufijo de la unidad."""
        self.ensure_one()
        base = self.base_id or self
        for partida in base | base.variant_ids:
            if same_unit(partida.uom_id, uom):
                return partida
        if not create:
            return self.browse()
        vals = {
            'name': '%s (%s)' % (base.name, uom.name), 'uom_id': uom.id,
            'base_id': base.id, 'specialty_account_id': base.specialty_account_id.id,
            'group_id': base.group_id.id, 'recipe_id': base.recipe_id.id,
            'company_id': base.company_id.id, 'state': 'approved',
        }
        vals.update(values or {})
        return self.sudo().create(vals).sudo(False)

    # ------------------------------------------------------------------
    # Propuestas
    # ------------------------------------------------------------------
    @api.model
    def _construction_propose(self, values, origin=None):
        """Partida nueva desde la hoja o la importación (CR-84, punto 7). Con
        «Aprobar partidas nuevas» nace «Propuesta» con código provisional y
        quien administra el catálogo recibe una actividad; sin él entra
        «Aprobada» y recibe un aviso para unirla si repite otra. Un reenvío
        reutiliza la propuesta del mismo origen, nombre y unidad."""
        company = self.env['res.company'].browse(values.get('company_id')) or self.env.company
        origin_ref = '%s,%s' % (origin._name, origin.id) if origin else False
        if origin:
            uom = self.env['uom.uom'].browse(values.get('uom_id'))
            previous = self._construction_origin_proposals(origin).filtered(
                lambda p: p.state != 'archived' and p._construction_is_for(
                    values.get('name'), uom))[:1]
            if previous:
                return previous
        approve = company.construction_catalog_approve_new
        vals = dict(values, company_id=company.id, proposed_by_id=self.env.uid,
                    state='proposed' if approve else 'approved',
                    proposed_from=origin.display_name if origin else False,
                    proposed_ref=origin_ref)
        # sudo: quien cotiza propone partidas sin administrar el catálogo.
        partida_sudo = self.sudo().create(dict(vals, proposed_uom_id=vals.get('uom_id')))
        partida = partida_sudo.sudo(False).with_env(self.env)
        if approve:
            partida._construction_submit_proposal()
        else:
            partida._construction_notify_admins(
                self.env._('Revisar la partida nueva %s (¿repite otra?)', partida_sudo.name))
        return partida

    def _construction_submit_proposal(self):
        """Gancho (paquete 30, CR-226): se pide resolver la propuesta; aquí, a
        quien administra el catálogo."""
        for partida in self:
            partida._construction_notify_admins(self.env._(
                'Resolver la partida propuesta %s', partida.name))

    def _construction_admin_users(self):
        group = self.env.ref(ADMIN_GROUP)
        # sudo: los usuarios del grupo se leen para avisarles.
        return group.sudo().all_user_ids.filtered(lambda u: u.active and not u.share)

    def _construction_notify_admins(self, summary):
        todo = self.env.ref('mail.mail_activity_data_todo', raise_if_not_found=False)
        for partida in self:
            for user in self._construction_admin_users():
                partida.sudo().activity_schedule(
                    activity_type_id=todo.id if todo else False, user_id=user.id,
                    summary=summary)

    def _construction_close_activities(self, feedback):
        self.sudo().activity_ids.action_feedback(feedback=feedback)

    def _construction_check_group(self):
        """Sin sub-especialidad, la partida no tiene título en el presupuesto
        (paquete 30, correcciones, punto 2)."""
        for partida in self:
            if partida.state == 'proposed' and not partida.group_id:
                raise UserError(self.env._(
                    'Elija la sub-especialidad de «%s» antes de aprobarla.', partida.name))

    def action_approve(self):
        """«Aprobar», de quien tiene el turno."""
        self._construction_check_resolver()
        self._construction_approve()
        return True

    def _construction_check_resolver(self):
        """Resuelve una propuesta quien administra el catálogo o, con ruta de
        aprobación, quien tiene el turno (paquete 30, CR-226)."""
        for partida in self:
            if not partida._construction_can_resolve():
                raise AccessError(self.env._(
                    'Ahora le toca resolver %(name)s a: %(who)s.', name=partida.name,
                    who=partida._construction_pending_who()))

    def _construction_approve(self):
        """Código definitivo siguiente de su especialidad principal y cuenta
        analítica."""
        for partida in self:
            if partida.state != 'proposed':
                raise UserError(self.env._('%s no está propuesta.', partida.display_name))
            if not partida.specialty_account_id:
                raise UserError(self.env._(
                    'Elija la especialidad principal de %s antes de aprobarla.', partida.name))
            partida._construction_check_group()
            partida.sudo().write({'state': 'approved',
                                  'code': partida._construction_next_code()})
            partida._construction_close_activities(self.env._('Aprobada.'))
            partida._construction_tell_proposer(self.env._(
                'La partida %(name)s quedó aprobada con el código %(code)s.',
                name=partida.name, code=partida.code))

    def action_merge(self, target):
        """«Unir a una partida existente»: la propuesta pasa a ser alias de
        ``target`` y lo que la usa queda apuntando a ``target``."""
        proposed = self.filtered(lambda p: p.state == 'proposed')
        proposed._construction_check_resolver()
        if self - proposed:
            self._construction_check_admin()
        target.ensure_one()
        for partida in self:
            if partida == target:
                raise UserError(self.env._('Una partida no se une a sí misma.'))
            if partida.state == 'archived':
                raise UserError(self.env._('%s ya está archivada.', partida.display_name))
            destination = target
            if not same_unit(partida.uom_id, target.uom_id):
                destination = target._construction_variant(partida.uom_id)
            partner = partida._construction_origin_partner()
            self.env['construction.partida.alias'].sudo().create({
                'partida_id': destination.id, 'name': partida.name,
                'partner_id': partner.id if partner else False, 'origin': 'merge'})
            # Los otros nombres de la propuesta (el que se corrigió) también
            # siguen reconociéndose (paquete 30, CR-226).
            for alias in partida.alias_ids:
                destination._construction_add_alias(alias.name, alias.partner_id, alias.origin)
            previous = partida.state
            log = partida.with_context(construction_merge_log={})._construction_replace_with(
                destination)
            partida.sudo().write({'state': 'archived', 'merged_into_id': destination.id,
                                  'merge_log': dict(log or {}, state=previous)})
            partida._construction_close_activities(self.env._('Unida a %s.',
                                                              destination.display_name))
            partida._construction_tell_proposer(self.env._(
                'La partida %(name)s se unió a %(target)s.', name=partida.name,
                target=destination.display_name))
        return True

    def action_reject(self, reason):
        """«Rechazar» con motivo, que llega a quien la propuso."""
        self._construction_check_resolver()
        if not (reason or '').strip():
            raise UserError(self.env._('Escriba el motivo del rechazo.'))
        self._construction_reject(reason)
        return True

    def _construction_reject(self, reason):
        for partida in self:
            partida.sudo().write({'state': 'archived', 'rejection_reason': reason})
            partida._construction_close_activities(self.env._('Rechazada: %s', reason))
            partida._construction_tell_proposer(self.env._(
                'La partida %(name)s fue rechazada: %(reason)s', name=partida.name,
                reason=reason))

    def action_archive_partida(self):
        self._construction_check_admin()
        self.sudo().write({'state': 'archived'})
        return True

    def _construction_origin_partner(self):
        self.ensure_one()
        ref = self.sudo().proposed_ref
        if ref and 'partner_id' in ref._fields:
            return ref.partner_id.commercial_partner_id
        return self.env['res.partner']

    def _construction_tell_proposer(self, body):
        self.ensure_one()
        proposer = self.sudo().proposed_by_id
        partner_ids = proposer.partner_id.ids if proposer else []
        self.sudo().message_post(body=body, partner_ids=partner_ids,
                                 subtype_xmlid='mail.mt_comment')

    def _construction_replace_with(self, target):
        """Gancho: lo que usa la partida pasa a ``target``. El núcleo mueve las
        tareas; los puentes (venta) mueven lo suyo con ``super()``."""
        tasks = self.env['project.task'].sudo().search(
            [('construction_partida_id', 'in', self.ids)])
        self._construction_log_moved(tasks, 'construction_partida_id')
        tasks.write({'construction_partida_id': target.id})
        tasks._construction_apply_catalog_account()
        # Paquete 10, CR-84, punto 7: la analítica de la partida unida (planes,
        # apuntes contables y analíticos) pasa a la cuenta de ``target``.
        for partida in self:
            partida._construction_move_analytic(target)
        return self.env.context.get('construction_merge_log')

    def _construction_log_moved(self, records, field):
        """Anota en el registro de la unión (contexto) los ``records`` cuyo
        ``field`` pasa a la partida destino."""
        log = self.env.context.get('construction_merge_log')
        if log is None or not records:
            return
        entry = log.setdefault(records._name, {'field': field, 'ids': []})
        entry['ids'] += records.ids

    def _construction_undo_merge(self, target):
        """Devuelve a esta partida (archivada por la unión) lo que la unión
        movió a ``target``, según su registro."""
        self.ensure_one()
        log = dict(self.merge_log or {})
        # sudo: la separación la decide quien administra el catálogo; los
        # registros movidos son de otras áreas.
        self_sudo = self.sudo()
        self_sudo.write({'state': log.get('state') or 'proposed', 'merged_into_id': False,
                         'merge_log': False})
        self_sudo.analytic_account_id.active = True
        for model, entry in log.items():
            if model in ('state', 'analytic') or model not in self.env:
                continue
            records = self.env[model].sudo().browse(entry['ids']).exists().filtered(
                lambda r, f=entry['field']: r[f] == target)
            records.with_context(construction_allocation_confirm=True).write(
                {entry['field']: self.id})
            if model == 'project.task':
                records._construction_apply_catalog_account()
        if log.get('analytic'):
            target._construction_move_analytic(self, only=log['analytic'])

    def _construction_log_analytic(self, records):
        log = self.env.context.get('construction_merge_log')
        if log is not None and records:
            log.setdefault('analytic', {}).setdefault(records._name, []).extend(records.ids)

    def _construction_move_analytic(self, target, only=None):
        """Cambia la cuenta analítica de esta partida por la de ``target`` en
        las distribuciones (líneas de plan y apuntes contables) y en los
        apuntes analíticos que quedan. Sin cuenta en alguna de las dos, no hace
        nada."""
        self.ensure_one()
        old, new = self.analytic_account_id, target.analytic_account_id
        if not old or not new or old == new:
            return
        old_key, new_key = str(old.id), str(new.id)

        def swap(distribution):
            result = {}
            for key, value in (distribution or {}).items():
                ids = [new_key if part == old_key else part for part in key.split(',')]
                key = ','.join(dict.fromkeys(ids))
                result[key] = result.get(key, 0.0) + value
            return result
        # sudo: la unión la decide quien administra el catálogo; la analítica
        # de planes y asientos la cambia el sistema, sin tocar importes.
        for model in ('construction.resource.plan.line', 'account.move.line'):
            Model = self.env[model].sudo().with_context(construction_plan_force=PLAN_FORCE,
                                                        check_move_validity=False)
            records = Model.search([('analytic_distribution', 'in', [old.id])])
            if only is not None:
                records = records.filtered(lambda r, m=model: r.id in only.get(m, []))
            for record in records:
                record.analytic_distribution = swap(record.analytic_distribution)
            self._construction_log_analytic(records)
        column = old.plan_id._column_name() if old.plan_id else 'account_id'
        if column == (new.plan_id._column_name() if new.plan_id else 'account_id'):
            lines = self.env['account.analytic.line'].sudo().search([(column, '=', old.id)])
            if only is not None:
                lines = lines.filtered(lambda r: r.id in only.get('account.analytic.line', []))
            lines.write({column: new.id})
            self._construction_log_analytic(lines)
        self.message_post(body=self.env._(
            'Analítica movida de %(old)s a %(new)s al unir la partida.',
            old=old.display_name, new=new.display_name))

    # ------------------------------------------------------------------
    # Acciones de pantalla
    # ------------------------------------------------------------------
    def action_open_merge(self):
        return self._construction_wizard('merge')

    def action_open_reject(self):
        return self._construction_wizard('reject')

    def _construction_wizard(self, kind):
        self._construction_check_resolver()
        wizard = self.env['construction.partida.resolve.wizard'].create({
            'kind': kind, 'partida_ids': [(6, 0, self.ids)]})
        return {'type': 'ir.actions.act_window',
                'name': self.env._('Unir a una partida existente') if kind == 'merge'
                else self.env._('Rechazar la partida'),
                'res_model': wizard._name, 'res_id': wizard.id, 'view_mode': 'form',
                'views': [(False, 'form')], 'target': 'new'}

    def action_open_tasks(self):
        self.ensure_one()
        return {'type': 'ir.actions.act_window', 'name': self.env._('Usada en'),
                'res_model': 'project.task', 'view_mode': 'list,form',
                'views': [(False, 'list'), (False, 'form')],
                'domain': [('construction_partida_id', '=', self.id)],
                'context': {'create': False}}


class ConstructionPartidaAlias(models.Model):
    """Otro nombre de una partida para un cliente (patrón de «Otro nombre de
    la tipología»)."""
    _name = 'construction.partida.alias'
    _description = 'Alias de una partida del catálogo'
    _order = 'partida_id, partner_id, name'

    partida_id = fields.Many2one('construction.partida', string='Partida', required=True,
                                 ondelete='cascade', index=True)
    company_id = fields.Many2one(related='partida_id.company_id', store=True, index=True)
    name = fields.Char(string='Alias', required=True)
    partner_id = fields.Many2one(
        'res.partner', string='Cliente', domain="[('is_company', '=', True)]",
        help='Vacío: todos los clientes.')
    customer_code = fields.Char(string='Código del cliente')
    origin = fields.Selection(ALIAS_ORIGINS, string='Origen', required=True, default='manual')

    def action_split(self):
        """«Separar como partida»: deshace una unión equivocada. Si el alias
        viene de una unión con registro, la partida unida vuelve a su estado
        anterior y recupera lo que la unión movió (tareas, líneas de venta,
        contratos y analítica); si no, el alias pasa a ser una partida
        propuesta nueva."""
        Partida = self.env['construction.partida']
        Partida._construction_check_admin()
        for alias in self:
            partida = alias.partida_id
            original = Partida.sudo().search([
                ('merged_into_id', '=', partida.id), ('name', '=', alias.name),
                ('state', '=', 'archived'), ('merge_log', '!=', False)], limit=1) \
                if alias.origin == 'merge' else Partida
            if original:
                original._construction_undo_merge(partida)
                partida.message_post(body=self.env._(
                    'Unión deshecha: %s vuelve a ser una partida con lo que se le había movido.',
                    original.display_name))
                continue
            Partida.sudo().create({
                'name': alias.name, 'uom_id': partida.uom_id.id,
                'specialty_account_id': partida.specialty_account_id.id,
                'group_id': partida.group_id.id, 'company_id': partida.company_id.id,
                'state': 'proposed', 'proposed_by_id': self.env.uid,
                'proposed_from': self.env._('Separada de %s', partida.display_name)})
            partida.message_post(body=self.env._('Alias separado como partida: %s', alias.name))
        self.sudo().unlink()
        return True


class ProjectTask(models.Model):
    _inherit = 'project.task'

    construction_partida_id = fields.Many2one(
        'construction.partida', string='Partida del catálogo', index='btree_not_null',
        copy=True, help='La partida del catálogo de esta tarea (paquete 10, CR-84).')
    construction_partida_group_id = fields.Many2one(
        'construction.partida.group', string='Sub-especialidad del catálogo',
        index='btree_not_null', copy=True)
    construction_item = fields.Char(
        string='Ítem del presupuesto', copy=True,
        help='El número de ítem del presupuesto del cliente. No es código del catálogo.')

    def write(self, vals):
        result = super().write(vals)
        if {'construction_partida_id', 'construction_partida_group_id'} & set(vals):
            self._construction_apply_catalog_account()
        return result

    @api.model_create_multi
    def create(self, vals_list):
        tasks = super().create(vals_list)
        tasks.filtered(lambda t: t.construction_partida_id or t.construction_partida_group_id) \
            ._construction_apply_catalog_account()
        return tasks

    def _construction_catalog_record(self):
        """Partida o sub-especialidad del catálogo que da la cuenta del nivel
        de la tarea, según el nivel del catálogo de su nivel."""
        self.ensure_one()
        role = self.construction_level_line_id.construction_catalog_role
        if role == 'partida':
            return self.construction_partida_id
        if role == 'group':
            return self.construction_partida_group_id
        return False

    def _construction_apply_catalog_account(self):
        """Con la función encendida y el nivel en «Catálogo» o «Mixto», la
        cuenta del nivel es la del catálogo (CR-73, punto 7)."""
        if not self.env['construction.partida']._construction_catalog_active():
            return
        for task in self:
            level = task.construction_level_line_id
            if level.analytic_mode not in ('catalog', 'mixed') or not level.analytic_plan_id:
                continue
            record = task._construction_catalog_record()
            account = record.analytic_account_id if record else False
            if account and task.construction_analytic_account_id != account:
                previous = task.construction_analytic_account_id if \
                    task.construction_analytic_own else self.env['account.analytic.account']
                super(ProjectTask, task).write({'construction_analytic_account_id': account.id,
                                                'construction_analytic_own': False})
                if previous:
                    task._construction_archive_unused(previous)

    def _construction_archive_unused(self, accounts):
        used = self.sudo().search([('construction_analytic_account_id', 'in', accounts.ids)])
        (accounts - used.construction_analytic_account_id).sudo().active = False

    def _construction_ensure_level_account(self):
        """Con la función encendida, la tarea con partida del catálogo usa su
        cuenta y no crea una por obra."""
        # Solo con el nivel en «Catálogo» o «Mixto»: en «Por obra» la tarea
        # sigue creando su cuenta, tenga o no partida del catálogo.
        with_catalog = self.filtered(
            lambda t: t.construction_level_line_id.analytic_mode in ('catalog', 'mixed')
            and t._construction_catalog_record()) \
            if self.env['construction.partida']._construction_catalog_active() else self.browse()
        with_catalog._construction_apply_catalog_account()
        return super(ProjectTask, self - with_catalog)._construction_ensure_level_account()

    def _construction_catalog_section(self):
        """Nombre de la especialidad de la tarea en su obra (la sección del
        presupuesto del cliente)."""
        self.ensure_one()
        node = self.parent_id
        while node:
            if node.construction_level_line_id.construction_catalog_role == 'specialty':
                return node.name
            node = node.parent_id
        return False


class ResCompany(models.Model):
    _inherit = 'res.company'

    construction_catalog_approve_new = fields.Boolean(
        string='Aprobar partidas nuevas', default=True,
        help='Encendido: una partida que no está en el catálogo nace «Propuesta» y la resuelve '
             'quien administra el catálogo. Apagado: entra «Aprobada» con su código.')
    construction_catalog_similarity = fields.Integer(
        string='Similitud para «Parecida» (%)', default=85,
        help='Desde qué similitud dos nombres se proponen como la misma partida.')
