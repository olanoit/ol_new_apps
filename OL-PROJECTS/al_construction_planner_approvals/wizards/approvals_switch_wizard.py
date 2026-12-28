# -*- coding: utf-8 -*-
"""«Pasar a Aprobaciones» (paquete 23 de CREVAL, CR-183, punto 14): propone una
ruta por cada regla activa de la validación por niveles y por cada documento
que aún no tiene, crea las rutas, archiva las reglas y cambia el motor. Se
puede volver: las reglas archivadas se reactivan."""
from odoo import Command, api, fields, models
from odoo.exceptions import UserError
from odoo.fields import Domain
from odoo.tools.safe_eval import safe_eval

# Último campo del camino a la obra: función en la ruta.
FIELD_ROLES = {
    'construction_resident_id': 'resident',
    'construction_executor_id': 'resident',
    'construction_coordination_id': 'coordinator',
    'user_id': 'coordinator',
    'construction_operations_manager_id': 'operations_manager',
}
DIRECT_ROLES = {
    'construction_resident_id': 'resident',
    'construction_executor_id': 'resident',
    'construction_coordination_id': 'coordinator',
    'project_manager_id': 'coordinator',
    'construction_coordinator_id': 'coordinator',
    'construction_operations_manager_id': 'operations_manager',
    'construction_department_manager_id': 'department_manager',
}
SITE_STEPS = ('coordinator', 'operations_manager')
# Tramos iniciales de cada documento (tabla del punto 10). Un texto con punto
# es un grupo; los demás, una función de la obra.
INITIAL_STEPS = {
    'plan': SITE_STEPS,
    'baseline_change': SITE_STEPS,
    'material_request': SITE_STEPS,
    'purchase_request': ('operations_manager',),
    'contract_order': SITE_STEPS,
    'contract_settlement': SITE_STEPS,
    'contract_deduction': SITE_STEPS,
    'contract_intervention': SITE_STEPS,
    'guarantee_fund': SITE_STEPS,
    'change_order': SITE_STEPS,
    'measurement': ('coordinator',),
    'site_timesheet': ('coordinator', 'hr.group_hr_manager'),
    'consumption': SITE_STEPS,
    'valuation': SITE_STEPS + ('account.group_account_manager',),
    # Paquete 30 de CREVAL, CR-226: los dos de la compañía, no de la obra.
    'catalog_partida': ('budget_chief', 'operations_manager'),
    'valuation_target': ('al_construction_planner.group_planner_project_head',),
}
# Condiciones que solo dicen qué documento es o que el aprobador existe: la
# regla corre en todos. Con otra condición, el tramo es adicional.
PLAIN_CONDITIONS = {
    'request_type', 'requested_by', 'company_id', 'project_manager_id', 'has_difference',
    'construction_coordinator_id', 'construction_department_manager_id',
    'construction_without_rule', 'construction_is_service_order',
}
# Condiciones de un tramo adicional por exceso o material extra: no reemplazan
# a la aprobación del documento.
EXTRA_CONDITIONS = {'construction_exceed_state', 'construction_exceed_policy', 'is_extra'}
# Los campos del responsable en los documentos: que exista lo exige la ruta.
ROLE_FIELDS = {'project_manager_id', 'construction_coordinator_id', 'user_id'}


class TierDefinition(models.Model):
    _inherit = 'tier.definition'

    construction_replaced_by_route = fields.Boolean(
        string='Archivada al pasar a Aprobaciones', readonly=True, copy=False)


class ConstructionApprovalsSwitchWizard(models.TransientModel):
    _name = 'construction.approvals.switch.wizard'
    _description = 'Pasar a Aprobaciones'

    company_id = fields.Many2one(
        'res.company', string='Compañía', required=True, readonly=True,
        default=lambda self: self.env.company)
    line_ids = fields.One2many(
        'construction.approvals.switch.wizard.line', 'wizard_id', string='Rutas propuestas')
    replace_routes = fields.Boolean(
        string='Archivar las rutas que ya existen de estos documentos', default=True,
        help='Las rutas de hoy no se usan todavía: el motor es la validación por niveles.')
    rule_count = fields.Integer(string='Reglas activas', compute='_compute_counts')
    missing_count = fields.Integer(string='Por completar', compute='_compute_counts')
    missing_documents = fields.Char(string='Reglas sin ruta', compute='_compute_counts')

    @api.depends('line_ids.definition_id', 'line_ids.include', 'line_ids.missing')
    def _compute_counts(self):
        for wizard in self:
            rules = wizard.line_ids.filtered('definition_id')
            covered = rules.filtered(
                lambda l: l.redundant or l.include and not l.missing).definition_id
            wizard.rule_count = len(rules.definition_id)
            wizard.missing_count = len(wizard.line_ids.filtered(lambda l: l.include and l.missing))
            wizard.missing_documents = ', '.join(
                (rules.definition_id - covered).mapped('name')) or False

    @api.model
    def default_get(self, fields_list):
        res = super().default_get(fields_list)
        if 'line_ids' in fields_list:
            company = self.env['res.company'].browse(
                res.get('company_id') or self.env.company.id)
            res['line_ids'] = [Command.create(vals)
                               for vals in self._construction_proposals(company)]
        return res

    # ------------------------------------------------------------------
    # Propuesta
    # ------------------------------------------------------------------
    @api.model
    def _construction_rules(self, company):
        """Las reglas activas de documentos que tienen ruta."""
        names = set(self.env['construction.approval.route']._approval_document_models().values())
        # sudo: quien configura la obra no administra la validación por niveles.
        return self.env['tier.definition'].sudo().search([
            ('model_id.model', 'in', list(names)), ('company_id', 'in', (company.id, False))],
        ).sorted(lambda d: (d.model_id.model, -d.sequence, d.id))

    @api.model
    def _construction_rule_domain(self, definition):
        """El filtro de la regla, o None si no se puede leer."""
        if definition.definition_type != 'domain':
            return None
        try:
            return list(safe_eval(definition.definition_domain or '[]', {
                'uid': self.env.uid, 'user': self.env.user}))
        except Exception:  # noqa: BLE001 (una regla mal escrita se marca, no detiene)
            return None

    @api.model
    def _construction_rule_documents(self, definition, domain):
        """Los documentos de la tabla de rutas a los que va la regla."""
        Route = self.env['construction.approval.route']
        model = definition.model_id.model
        documents = [d for d, name in Route._approval_document_models().items() if name == model]
        value = {leaf[0]: leaf[2] for leaf in domain or []
                 if isinstance(leaf, (list, tuple)) and len(leaf) == 3 and leaf[1] == '='}
        if model == 'construction.material.request' and value.get('request_type'):
            documents = ['internal_request' if value['request_type'] == 'internal'
                         else 'material_request']
        elif model == 'purchase.order' and 'contract_order' in documents:
            documents = ['contract_order' if value.get('construction_is_service_order')
                         else 'purchase_order']
        return documents

    @api.model
    def _construction_rule_approver(self, definition, company, documents):
        """Valores del aprobador; vacío si la regla no se puede llevar."""
        if definition.review_type == 'individual':
            return {'approver_type': 'user', 'user_id': definition.reviewer_id.id}
        if definition.review_type == 'field':
            field = definition.reviewer_field_id
            path = (field.related or '').split('.')
            role = DIRECT_ROLES.get(field.name) or (
                FIELD_ROLES.get(path[-1]) if len(path) > 1 else None)
            return {'approver_type': 'document', 'document_role': role}
        group = definition.reviewer_group_id
        # El grupo del gerente de operaciones aprueba en todas las obras; en
        # la ruta aprueba solo el de la obra.
        boss = company.construction_default_operations_manager_id
        if boss and boss in group.all_user_ids and any(
                'operations_manager' in INITIAL_STEPS.get(document, ()) for document in documents):
            return {'approver_type': 'document', 'document_role': 'operations_manager'}
        return {'approver_type': 'group', 'group_id': group.id}

    @api.model
    def _construction_proposals(self, company):
        Route = self.env['construction.approval.route']
        available = Route._approval_document_models()
        # sudo: quien configura la obra puede no administrar Aprobaciones.
        routed = set(Route.sudo().search([('company_id', '=', company.id)]).mapped(
            'document_type'))
        proposals, steps, split = [], {}, set()
        rules = self._construction_rules(company)
        domains = {rule: self._construction_rule_domain(rule) for rule in rules}
        for definition in rules:
            domain = domains[definition]
            documents = self._construction_rule_documents(definition, domain)
            approver = self._construction_rule_approver(definition, company, documents)
            for document in documents:
                rank = steps.setdefault(document, [])
                covered, others = self._construction_other_rules(definition, document, domains)
                if covered:
                    # «Sin otra regla» nunca se cumple: no necesita ruta.
                    if covered == 'split':
                        split.add(document)
                    proposals.append({
                        'definition_id': definition.id, 'name': definition.name,
                        'document_type': document, 'sequence': 100,
                        'include': False, 'redundant': True, **approver})
                    continue
                always = all(leaf[0] in PLAIN_CONDITIONS for leaf in domain or []
                             if isinstance(leaf, (list, tuple)) and len(leaf) == 3)
                rank.append((approver.get('document_role') or 'other') if always else 'extra')
                proposals.append({
                    'definition_id': definition.id, 'name': definition.name,
                    'document_type': document, 'sequence': 10 * len(rank),
                    'apply_domain': self._construction_route_domain(
                        domain, approver, company, others),
                    'unreadable': domain is None, 'include': True, **approver})
        labels = dict(Route._fields['document_type']._description_selection(self.env))
        for document in labels:
            if document not in available:
                continue
            if document in split:
                # Las reglas ya reparten todos los casos según quien solicita.
                continue
            initial = self._construction_initial_steps(document, company)
            if document in steps:
                # Con regla, se suma el responsable de la tabla que hoy no
                # aprueba siempre; el gerente, si nadie más ocupa ese paso.
                missing = [step for step in initial if step not in steps[document]
                           and (step == 'coordinator' or step == 'operations_manager'
                                and 'other' not in steps[document])]
            else:
                missing = [] if document in routed and document not in INITIAL_STEPS else initial
            for index, step in enumerate(missing):
                vals = self._construction_step_values(step)
                if vals:
                    proposals.append({
                        'name': '%s: %s' % (labels[document], vals.pop('label')),
                        'document_type': document, 'include': True,
                        'sequence': (5 if step == 'coordinator' else 90)
                        if document in steps else 10 * (index + 1), **vals})
        order = list(labels)
        return sorted(proposals, key=lambda p: (order.index(p['document_type']), p['sequence']))

    @api.model
    def _construction_initial_steps(self, document, company):
        """Gancho: los tramos iniciales de un documento."""
        return INITIAL_STEPS.get(document, ())

    @api.model
    def _construction_other_rules(self, definition, document, domains):
        """Para una regla «sin otra regla», lo que cubren las demás del mismo
        documento.

        :return: ``(cubierto, condiciones)``. ``cubierto`` es 'always' si otra
            regla corre siempre, 'split' si entre todas cubren todos los casos
            y False si queda alguno; ``condiciones`` son las de las demás, que
            la ruta excluye.
        """
        own = [tuple(leaf) for leaf in domains[definition] or [] if not isinstance(leaf, str)]
        if ('construction_without_rule', '=', True) not in own:
            return False, []
        others, rest = [], Domain.TRUE
        for rule, domain in domains.items():
            if rule == definition or domain is None or rule.model_id != definition.model_id \
                    or document not in self._construction_rule_documents(rule, domain) \
                    or any(leaf in ('|', '!') for leaf in domain):
                continue
            leaves = [tuple(leaf) for leaf in domain if not isinstance(leaf, str)]
            if any(leaf[0] in EXTRA_CONDITIONS for leaf in leaves):
                continue
            leaves = [leaf for leaf in leaves if leaf not in own and leaf[0] != 'company_id'
                      and not (leaf[0] in ROLE_FIELDS and leaf[1] == '!=')]
            if not leaves:
                return 'always', []
            others.append(leaves)
            rest &= ~Domain(leaves)
        if others and rest.optimize(self.env[definition.model_id.model]).is_false():
            return 'split', []
        return False, others

    @api.model
    def _construction_route_domain(self, domain, approver, company, others=()):
        """«Aplica a» de la ruta: el dominio de la regla sin lo que la ruta ya
        resuelve. Son la compañía, «sin otra regla» (las reglas se archivan)
        y que haya responsable: si falta, el envío se detiene y lo dice."""
        if not domain:
            return False
        if any(isinstance(leaf, str) and leaf != '&' for leaf in domain):
            return repr(domain)
        leaves = []
        for leaf in domain:
            if leaf == '&':
                continue
            field, operator, value = leaf
            if field == 'company_id' and operator in ('=', 'in') \
                    and value in (company.id, [company.id], (company.id,)) \
                    or field == 'construction_without_rule' and operator == '=' and value is True \
                    or field in ROLE_FIELDS and operator == '!=' and not value \
                    and approver.get('approver_type') == 'document':
                continue
            leaves.append(tuple(leaf))
        for other in others:
            leaves += ['!'] + ['&'] * (len(other) - 1) + list(other)
        return repr(leaves) if leaves else False

    @api.model
    def _construction_step_values(self, step):
        if '.' in step:
            group = self.env.ref(step, raise_if_not_found=False)
            return group and {'approver_type': 'group', 'group_id': group.id,
                              'label': group.sudo().name.lower()}
        labels = dict(self.env['construction.approval.route.approver']._selection_document_role())
        return {'approver_type': 'document', 'document_role': step, 'label': labels[step].lower()}

    # ------------------------------------------------------------------
    # Cambio de motor
    # ------------------------------------------------------------------
    def _construction_check_access(self):
        if not self.env.user.has_groups(
                'al_construction_planner.group_planner_manager,approvals.group_approval_manager'):
            raise UserError(self.env._('Cambia el motor quien configura la planificación de obra.'))

    def action_apply(self):
        self.ensure_one()
        self._construction_check_access()
        lines = self.line_ids.filtered('include')
        incomplete = lines.filtered('missing')
        if incomplete or self.missing_documents:
            raise UserError(self.env._(
                'No se activa Aprobaciones: falta completar %s.', ', '.join(dict.fromkeys(
                    incomplete.mapped('name') + (self.missing_documents or '').split(', ')
                    if self.missing_documents else incomplete.mapped('name')))))
        # Una regla nueva desde que se abrió la ventana también cuenta.
        rules_sudo = self._construction_rules(self.company_id)
        new_sudo = rules_sudo - self.line_ids.definition_id.sudo()
        if new_sudo:
            raise UserError(self.env._(
                'Hay reglas nuevas sin ruta (%s). Vuelva a abrir la ventana.',
                ', '.join(new_sudo.mapped('name'))))
        # sudo: comprobado arriba quién configura.
        Route_sudo = self.env['construction.approval.route'].sudo()
        documents = set(lines.mapped('document_type'))
        if self.replace_routes:
            Route_sudo.search([('company_id', '=', self.company_id.id),
                               ('document_type', 'in', list(documents))]).active = False
        Category = self.env['approval.category']
        for line in lines:
            Route_sudo.create({
                'name': line.name, 'company_id': self.company_id.id,
                'document_type': line.document_type, 'change_type': 'all',
                'basis': 'amount', 'threshold': line.threshold, 'sequence': line.sequence,
                'apply_domain': line.apply_domain or False,
                'category_id': Category._approval_route_category(
                    line.document_type, self.company_id).id,
                'approver_ids': [Command.create({
                    'approver_type': line.approver_type,
                    'user_id': line.user_id.id if line.approver_type == 'user' else False,
                    'group_id': line.group_id.id if line.approver_type == 'group' else False,
                    'document_role': line.document_role
                    if line.approver_type == 'document' else False,
                })],
            })
        # Las reglas de todas las compañías siguen para las demás.
        own_sudo = rules_sudo.filtered(lambda d: d.company_id == self.company_id
                                       or len(self.env['res.company'].sudo().search([])) == 1)
        own_sudo.write({'active': False, 'construction_replaced_by_route': True})
        # sudo: comprobado arriba quién configura.
        self.company_id.sudo().write(self._construction_company_values())
        return self._construction_done(self.env._(
            'Aprobaciones está activo: %(routes)s rutas creadas y %(rules)s reglas archivadas.',
            routes=len(lines), rules=len(own_sudo)))

    def _construction_company_values(self):
        """Gancho: lo que cambia en la compañía al pasar a Aprobaciones."""
        values = {'construction_approval_engine': 'approvals'}
        if 'construction_request_covers_order' in self.env['res.company']._fields:
            values['construction_request_covers_order'] = True
        return values

    @api.model
    def _construction_done(self, message):
        return {
            'type': 'ir.actions.client', 'tag': 'display_notification',
            'params': {'message': message, 'type': 'success',
                       'next': {'type': 'ir.actions.client', 'tag': 'soft_reload'}},
        }

    @api.model
    def _construction_go_back(self, company):
        """Vuelve a la validación por niveles: reactiva las reglas archivadas
        por el asistente. Las rutas se conservan sin uso."""
        self._construction_check_access()
        # sudo: comprobado arriba quién configura.
        rules_sudo = self.env['tier.definition'].sudo().with_context(active_test=False).search([
            ('construction_replaced_by_route', '=', True),
            ('company_id', 'in', (company.id, False))])
        rules_sudo.write({'active': True, 'construction_replaced_by_route': False})
        company.sudo().construction_approval_engine = 'tier'
        return self._construction_done(self.env._(
            'Validación por niveles activa: %s reglas reactivadas.', len(rules_sudo)))


class ConstructionApprovalsSwitchWizardLine(models.TransientModel):
    _name = 'construction.approvals.switch.wizard.line'
    _description = 'Ruta propuesta'
    _order = 'id'

    wizard_id = fields.Many2one('construction.approvals.switch.wizard', required=True,
                                ondelete='cascade')
    definition_id = fields.Many2one('tier.definition', string='Regla de hoy', readonly=True)
    include = fields.Boolean(string='Crear', default=True)
    name = fields.Char(string='Tramo', required=True)
    document_type = fields.Selection(
        selection='_selection_document_type', string='Documento', required=True)
    document_model = fields.Char(compute='_compute_document_model')
    sequence = fields.Integer(string='Orden', default=10)
    apply_domain = fields.Char(string='Aplica a')
    threshold = fields.Float(string='Desde')
    approver_type = fields.Selection([
        ('user', 'Usuario'), ('group', 'Grupo'), ('document', 'Responsable del documento'),
    ], string='Tipo', required=True, default='document')
    document_role = fields.Selection(selection='_selection_document_role', string='Responsable')
    user_id = fields.Many2one('res.users', string='Usuario', domain=[('share', '=', False)])
    group_id = fields.Many2one('res.groups', string='Grupo')
    unreadable = fields.Boolean(readonly=True)
    redundant = fields.Boolean(
        string='Cubierta por otras reglas', readonly=True,
        help='La regla solo corre si ninguna otra aplica, y las demás cubren todos los casos.')
    missing = fields.Char(string='Falta', compute='_compute_missing')

    @api.model
    def _selection_document_type(self):
        return self.env['construction.approval.route']._fields[
            'document_type']._description_selection(self.env)

    @api.model
    def _selection_document_role(self):
        return self.env['construction.approval.route.approver']._selection_document_role()

    @api.depends('document_type')
    def _compute_document_model(self):
        names = self.env['construction.approval.route']._approval_document_models()
        for line in self:
            line.document_model = names.get(line.document_type, False)

    @api.depends('approver_type', 'document_role', 'user_id', 'group_id', 'unreadable',
                 'apply_domain', 'redundant')
    def _compute_missing(self):
        for line in self:
            approver = {'user': line.user_id, 'group': line.group_id,
                        'document': line.document_role}[line.approver_type or 'document']
            line.missing = False if line.redundant else self.env._('Aprobador') if not approver \
                else self.env._('Aplica a') if line.unreadable and not line.apply_domain else False
