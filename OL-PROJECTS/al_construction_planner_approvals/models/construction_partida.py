# -*- coding: utf-8 -*-
"""La partida nueva del catálogo en la tabla de rutas (paquete 30 de CREVAL,
CR-226): el jefe de presupuestos y después el gerente de operaciones de la
compañía. No es de una obra: sus responsables son los de la compañía."""
from markupsafe import Markup

from odoo import Command, api, fields, models
from odoo.exceptions import UserError

from odoo.addons.al_approval_route.models.approval_route_mixin import APPROVAL_GRANTED

DOCUMENT = 'catalog_partida'
# Función en la ruta: campo de la compañía.
COMPANY_ROLES = {
    'budget_chief': 'construction_budget_chief_id',
    'operations_manager': 'construction_default_operations_manager_id',
}


class ConstructionApprovalRoute(models.Model):
    _inherit = 'construction.approval.route'

    document_type = fields.Selection(
        selection_add=[(DOCUMENT, 'Partida del catálogo')], ondelete={DOCUMENT: 'cascade'})

    @api.model
    def _construction_document_changes(self):
        return {**super()._construction_document_changes(), DOCUMENT: ('all',)}

    @api.model
    def _construction_create_partida_routes(self, companies):
        """Los dos tramos de partida de cada compañía que aún no tiene ruta
        para las partidas nuevas (ni una archivada)."""
        for company in companies:
            if self.with_context(active_test=False).search_count([
                    ('company_id', '=', company.id), ('document_type', '=', DOCUMENT)], limit=1):
                continue
            category = self.env['approval.category']._approval_route_category(DOCUMENT, company)
            self.create([{
                'name': name, 'company_id': company.id, 'document_type': DOCUMENT,
                'change_type': 'all', 'basis': 'amount', 'threshold': 0.0, 'approval_rule': 'any',
                'sequence': sequence, 'category_id': category.id,
                'approver_ids': [Command.create({'document_role': role})],
            } for sequence, role, name in (
                (10, 'budget_chief', self.env._('Partida nueva: jefe de presupuestos')),
                (20, 'operations_manager', self.env._('Partida nueva: gerente de operaciones')))])


class ConstructionApprovalRouteApprover(models.Model):
    _inherit = 'construction.approval.route.approver'

    document_role = fields.Selection(selection_add=[('budget_chief', 'Jefe de presupuestos')])


class ConstructionPartida(models.Model):
    _name = 'construction.partida'
    _inherit = ['construction.partida', 'construction.approval.mixin']

    _construction_approval_document_type = DOCUMENT
    _construction_approval_pending_state = 'proposed'

    approval_steps_html = fields.Html(
        string='Tramos', compute='_compute_approval_steps_html', compute_sudo=True, sanitize=False)
    can_correct = fields.Boolean(compute='_compute_can_correct')

    # ------------------------------------------------------------------
    # Los responsables son los de la compañía
    # ------------------------------------------------------------------
    def _construction_project(self):
        return self.env['project.project']

    def _construction_role_user(self, role):
        self.ensure_one()
        if role in COMPANY_ROLES:
            # sudo: quien cotiza puede no leer los ajustes de la compañía.
            return self.company_id.sudo()[COMPANY_ROLES[role]].sudo(False)
        return self.env['res.users']

    def _construction_requester_roles(self, user):
        """Lo que propone el jefe de presupuestos ya tiene su visto bueno; lo
        que propone el gerente, el de los dos."""
        self.ensure_one()
        if self._construction_role_user('operations_manager') == user:
            return {'budget_chief', 'operations_manager'}
        return {'budget_chief'} if self._construction_role_user('budget_chief') == user else set()

    def _construction_role_skipped(self, role):
        return False

    def _construction_fulfilled_note(self, owner, roles):
        self.ensure_one()
        return self.env._('Cumplido: la propuso %s', owner.name)

    def _construction_escalation_role(self, user):
        return False

    def _construction_raise_no_approver(self, route):
        missing = [approver.document_role for approver in route.approver_ids
                   if approver.document_role in COMPANY_ROLES
                   and not self._construction_role_user(approver.document_role)]
        if missing:
            labels = dict(
                self.env['construction.approval.route.approver']._selection_document_role())
            raise UserError(self.env._(
                'Para aprobar partidas nuevas falta decir quién es: %(who)s. Se indica en Ajustes '
                '› Planificación de obra › Obras, o se desactiva su tramo en Aprobaciones › '
                'Configuración › Rutas de aprobación.',
                who=', '.join(labels[role].lower() for role in missing)))
        return super()._construction_raise_no_approver(route)

    def _construction_approval_summary(self, ladder):
        self.ensure_one()
        return self.env._(
            '%(doc)s · %(uom)s · %(steps)s tramo(s): %(names)s.', doc=self.display_name,
            uom=self.uom_id.name, steps=len(ladder), names=', '.join(ladder.mapped('name')))

    # ------------------------------------------------------------------
    # Envío y resultado
    # ------------------------------------------------------------------
    def _construction_submit_proposal(self):
        """Con Aprobaciones, la propuesta sigue su ruta; sin tramos que
        apliquen, entra aprobada."""
        approvals = self.browse()
        for partida in self:
            # Una compañía sin catálogo (mobiliario) sigue como siempre.
            if partida.company_id.sudo().construction_approval_engine == 'approvals' \
                    and self._construction_homologation_applies(partida.company_id):
                approvals |= partida
        approvals._construction_set_approval_engine()
        submitted = approvals._construction_submit_approval()
        ready = (approvals - submitted).filtered('group_id')
        ready.with_context(
            construction_approval_granted=APPROVAL_GRANTED)._construction_approve()
        # Sin tramos y sin sub-especialidad, la completa quien administra el catálogo.
        others = self - submitted - ready
        return super(ConstructionPartida, others)._construction_submit_proposal()

    def _construction_approval_info(self):
        self.ensure_one()
        lines = [
            ' › '.join(filter(None, [self.specialty_account_id.name, self.group_id.name])),
            ' · '.join(filter(None, [self.proposed_from, self.proposed_item])),
        ]
        return {'values': {'all': {'percent': 0.0, 'amount': 0.0}}, 'lines': [], 'amount': 0.0,
                'percent': 0.0, 'reason': '. '.join(filter(None, lines))}

    def write(self, vals):
        # El estado escrito a mano aprobaría la partida sin su ruta.
        if vals.get('state') == 'approved' and not self.env.su \
                and not self._construction_is_approval_granted() \
                and self.filtered(lambda p: p.state == 'proposed' and p.construction_approval_id):
            raise UserError(self.env._(
                'La partida se aprueba con su solicitud de aprobación.'))
        return super().write(vals)

    def _construction_approval_release(self):
        self._construction_approve()

    def _construction_approval_back(self):
        self._construction_reject(self.env._('La solicitud se canceló.'))

    def _construction_approval_refused(self, request):
        """Rechazada: la fila vuelve a homologarse, con el motivo."""
        self.ensure_one()
        if not self._construction_awaiting_approval():
            return
        self._construction_reject(
            request.construction_refuse_reason or self.env._('sin motivo')
            if request.request_status == 'refused' else self.env._('La solicitud se canceló.'))

    # ------------------------------------------------------------------
    # Quién resuelve
    # ------------------------------------------------------------------
    def _construction_open_request(self):
        """La solicitud abierta, que quien cotiza o administra quizá no lee."""
        self.ensure_one()
        # sudo: solo se mira quién tiene el turno.
        return self.sudo().construction_approval_id

    def _construction_resolvers(self):
        self.ensure_one()
        request_sudo = self._construction_open_request()
        if not request_sudo:
            return super()._construction_resolvers()
        return request_sudo._construction_active_approvers().user_id.sudo(False)

    def _construction_can_resolve(self):
        self.ensure_one()
        if self.env.su or not self._construction_open_request():
            return super()._construction_can_resolve()
        return self.construction_approval_can_review

    @api.model
    def _construction_approval_people(self, company):
        if company.sudo().construction_approval_engine != 'approvals':
            return super()._construction_approval_people(company)
        roles = dict(self.env['construction.approval.route.approver']._selection_document_role())
        # sudo: la tabla de rutas la administra la jefatura; aquí solo se nombra.
        routes_sudo = self.env['construction.approval.route'].sudo()._construction_ladder(
            company, DOCUMENT, {'all': {'percent': 0.0, 'amount': 0.0}})
        return [', '.join(
            self.env._('el %s', roles[approver.document_role].lower()) if approver.document_role
            else approver.display_name for approver in route.approver_ids) or route.name
            for route in routes_sudo]

    def _construction_pending_text(self):
        self.ensure_one()
        request_sudo = self._construction_open_request()
        if not request_sudo or request_sudo.construction_step_count < 2:
            return super()._construction_pending_text()
        step = request_sudo.construction_current_step
        return {
            1: self.env._('Primera aprobación'), 2: self.env._('Segunda aprobación'),
            3: self.env._('Tercera aprobación'),
        }.get(step, self.env._('Aprobación %s', step))

    @api.depends_context('uid')
    @api.depends('state')
    def _compute_can_correct(self):
        """El jefe de presupuestos corrige en su turno, y cualquiera a quien le
        toque una sin sub-especialidad; quien administra el catálogo ya edita la
        ficha."""
        for partida in self:
            partida.can_correct = bool(partida.id) and partida.can_resolve and \
                not partida._construction_is_admin() and \
                (not partida.group_id
                 or partida._construction_role_user('budget_chief') == self.env.user)

    @api.depends('state')
    def _compute_approval_steps_html(self):
        roles = dict(self.env['construction.approval.route.approver']._selection_document_role())
        for partida in self:
            request = partida.construction_approval_ids.sorted('id')[-1:]
            chips, waiting = [], request.request_status == 'pending'
            for number, step in enumerate(request._construction_step_results() if request else [], 1):
                names = [roles[approver.document_role] or '' if approver.document_role
                         else approver.display_name for approver in step['route'].approver_ids]
                if step['user']:
                    state, style = self.env._('aprobada'), 'text-bg-success'
                elif waiting:
                    state, style = self.env._('por aprobar'), 'text-bg-warning'
                    waiting = False
                else:
                    state, style = self.env._('espera'), 'text-bg-secondary'
                    if request.request_status in ('refused', 'cancel'):
                        continue
                chips.append(Markup('<span class="badge rounded-pill %s">%s · %s: %s</span>') % (
                    style, number, ', '.join(filter(None, names)) or step['route'].name, state))
            partida.approval_steps_html = Markup(' › ').join(chips) if chips else False

    # ------------------------------------------------------------------
    # Botones
    # ------------------------------------------------------------------
    def action_approve(self):
        """Con solicitud, «Aprobar» cumple el tramo de quien aprueba."""
        requested = self.filtered(lambda p: p.state == 'proposed'
                                  and p._construction_open_request())
        requested._construction_check_resolver()
        requested._construction_check_group()
        for partida in requested:
            partida.action_construction_approve()
        return super(ConstructionPartida, self - requested).action_approve() \
            if self - requested else True

    def action_reject(self, reason):
        requested = self.filtered(lambda p: p.state == 'proposed'
                                  and p._construction_open_request())
        requested._construction_check_resolver()
        if requested:
            self.env['construction.approval.refuse.wizard'].create({
                'approval_ids': [Command.set([p._construction_open_request().id
                                              for p in requested])],
                'reason': (reason or '').strip() or False}).action_refuse()
        return super(ConstructionPartida, self - requested).action_reject(reason) \
            if self - requested else True

    def action_merge(self, target):
        """Unida, su solicitud se cierra sin rechazarla."""
        result = super().action_merge(target)
        self._construction_cancel_open_approvals()
        return result

    def action_archive_partida(self):
        result = super().action_archive_partida()
        self._construction_cancel_open_approvals()
        return result

    def _construction_withdraw(self, reason):
        result = super()._construction_withdraw(reason)
        self._construction_cancel_open_approvals()
        return result

    def _construction_turn_activities(self):
        self.ensure_one()
        request_sudo = self._construction_open_request()
        if not request_sudo:
            return super()._construction_turn_activities()
        request_sudo._construction_refresh_activities()
        users = request_sudo._construction_active_approvers().user_id
        return request_sudo.activity_ids.filtered(lambda a: a.user_id in users)

    def action_open_correct(self):
        self.ensure_one()
        return {'type': 'ir.actions.act_window', 'name': self.env._('Corregir la partida'),
                'res_model': 'construction.partida.correct.wizard', 'view_mode': 'form',
                'views': [(False, 'form')], 'target': 'new',
                'context': {'default_partida_id': self.id}}
