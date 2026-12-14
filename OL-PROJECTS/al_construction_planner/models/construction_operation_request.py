# -*- coding: utf-8 -*-
"""Solicitud para operar una obra con menos partes de las que exige la
empresa (paquete 1.30, M130-02).

Se aprueba con el motor de la compañía: la validación por niveles (aquí) o
la aplicación Aprobaciones (puente ``al_construction_planner_approvals``,
documento «Operación de la obra»). Al aprobarse, la obra queda con su
excepción; al rechazarse, nada cambia y el motivo queda en el historial."""
from markupsafe import Markup

from odoo import api, fields, models
from odoo.exceptions import UserError

from .construction_planning_parts import PART_CODES, format_parts, parse_parts

STATES = [
    ('draft', 'Borrador'),
    ('to_approve', 'En aprobación'),
    ('approved', 'Aprobada'),
    ('refused', 'Rechazada'),
    ('cancel', 'Cancelada'),
]


class ConstructionOperationRequest(models.Model):
    _name = 'construction.operation.request'
    _description = 'Solicitud para operar la obra con lo cargado'
    _inherit = ['mail.thread', 'mail.activity.mixin', 'tier.validation']
    _order = 'id desc'
    _check_company_auto = True

    # Validación por niveles (OCA base_tier_validation), como el plan.
    _state_field = 'state'
    _state_from = ['draft', 'to_approve']
    _state_to = ['approved']
    _cancel_state = 'cancel'
    _tier_validation_manual_config = False

    name = fields.Char(string='Número', required=True, copy=False, readonly=True,
                       default=lambda self: self.env._('Nueva'))
    project_id = fields.Many2one(
        'project.project', string='Obra', required=True, index=True, check_company=True,
        domain=[('is_construction_site', '=', True)], readonly=True)
    company_id = fields.Many2one(
        'res.company', string='Compañía', required=True, index=True, readonly=True,
        default=lambda self: self.env.company)
    waived_parts = fields.Char(string='Opera sin', required=True, readonly=True)
    waived_parts_label = fields.Char(string='Partes', compute='_compute_waived_parts_label')
    reason = fields.Text(string='Motivo', required=True, readonly=True)
    state = fields.Selection(STATES, string='Estado', default='draft', required=True,
                             tracking=True, copy=False, readonly=True)
    user_id = fields.Many2one('res.users', string='Solicitó', readonly=True,
                              default=lambda self: self.env.user)
    approved_by_id = fields.Many2one('res.users', string='Autorizó', readonly=True, copy=False)
    date_approved = fields.Datetime(string='Autorizada el', readonly=True, copy=False)
    refuse_reason = fields.Text(string='Motivo del rechazo', readonly=True, copy=False)

    @api.depends('waived_parts')
    def _compute_waived_parts_label(self):
        Project = self.env['project.project']
        labels = Project._construction_part_labels()
        for request in self:
            parts = parse_parts(request.waived_parts) - {'scope'}
            request.waived_parts_label = Project._construction_join(
                labels[code] for code in PART_CODES if code in parts)

    @api.model_create_multi
    def create(self, vals_list):
        Sequence = self.env['ir.sequence']
        for vals in vals_list:
            if vals.get('name', self.env._('Nueva')) == self.env._('Nueva'):
                vals['name'] = Sequence.next_by_code('construction.operation.request') \
                    or self.env._('Nueva')
            if vals.get('waived_parts'):
                vals['waived_parts'] = format_parts(parse_parts(vals['waived_parts']) - {'scope'})
        return super().create(vals_list)

    # ------------------------------------------------------------------
    # Ruta
    # ------------------------------------------------------------------
    @api.model
    def _construction_approvers_label(self):
        """Quién aprueba según la ruta: aquí, las reglas de validación por
        niveles del modelo. El puente de Aprobaciones lo cambia por su tabla."""
        # sudo: quien solicita no administra las reglas de validación; solo se
        # leen los nombres de los revisores.
        definitions_sudo = self.env['tier.definition'].sudo().search([
            ('model', '=', self._name), ('active', '=', True),
            ('company_id', 'in', (False, self.env.company.id))])
        names = []
        for definition in definitions_sudo:
            names += definition.reviewer_ids.mapped('name')
            names += definition.reviewer_group_id.mapped('name')
        return ', '.join(dict.fromkeys(names))

    @api.model
    def _construction_route_action(self):
        """«Cambiar la ruta de aprobación»: las reglas del modelo."""
        return {
            'type': 'ir.actions.act_window',
            'name': self.env._('Quién autoriza operar con menos'),
            'res_model': 'tier.definition',
            'view_mode': 'list,form',
            'views': [(False, 'list'), (False, 'form')],
            'domain': [('model', '=', self._name)],
            'context': {'default_model_id': self.env['ir.model']._get_id(self._name)},
        }

    # ------------------------------------------------------------------
    # Flujo
    # ------------------------------------------------------------------
    def action_request_approval(self):
        """Pide las revisiones que apliquen; sin ninguna regla, aprueba (como
        el plan de recursos)."""
        self.project_id._construction_check_manager()
        for request in self:
            if request.state != 'draft':
                raise UserError(self.env._('La solicitud %s ya se envió.', request.name))
        self.write({'state': 'to_approve'})
        for request in self:
            # sudo: quien solicita (la jefatura) deja la nota en la obra aunque
            # no edite su ficha.
            request.project_id.sudo().message_post(body=Markup('<p>%s</p>') % self.env._(
                'Solicitó operar sin %(parts)s (%(request)s): %(reason)s',
                parts=request.waived_parts_label, request=request.name, reason=request.reason))
            reviews = request.request_validation() if request.need_validation else False
            if not reviews:
                request._write_approved()
        return True

    def _write_approved(self):
        """Última aprobación: la obra queda con su excepción."""
        self.invalidate_recordset(['need_validation', 'review_ids', 'validation_status'])
        now = fields.Datetime.now()
        for request in self:
            approver = self.env.user
            # sudo: quien da la última aprobación (la gerencia) solo lee la
            # solicitud; el estado lo escribe el sistema tras su revisión.
            request.sudo().with_context(al_construction_approving=True).write({
                'state': 'approved', 'approved_by_id': approver.id, 'date_approved': now})
            # sudo: quien aprueba (la gerencia) no edita la obra; la excepción
            # la escribe el sistema con la solicitud aprobada.
            project_sudo = request.project_id.sudo()
            project_sudo.write({
                'construction_waived_parts': request.waived_parts,
                'construction_waiver_reason': request.reason,
                'construction_waiver_user_id': approver.id,
                'construction_waiver_date': now,
                'construction_operation_request_id': request.id,
            })
            project_sudo.message_post(body=Markup('<p>%s</p>') % self.env._(
                '%(user)s autorizó operar sin %(parts)s (%(request)s).',
                user=approver.name, parts=request.waived_parts_label, request=request.name))

    def _write_refused(self, reason=False):
        for request in self:
            request.with_context(al_construction_approving=True).write({
                'state': 'refused', 'refuse_reason': reason or False})
            # sudo: el aprobador que rechaza no edita la obra; solo se deja la
            # nota en su historial.
            request.project_id.sudo().message_post(body=Markup('<p>%s</p>') % self.env._(
                '%(user)s rechazó operar sin %(parts)s (%(request)s): %(reason)s',
                user=self.env.user.name, parts=request.waived_parts_label, request=request.name,
                reason=reason or self.env._('sin motivo')))

    def _validate_tier(self, tiers=False):
        res = super()._validate_tier(tiers)
        if not self.env.context.get('al_construction_approving'):
            for request in self:
                if request.state == 'to_approve' and request.validation_status == 'validated':
                    request._write_approved()
        return res

    def _rejected_tier(self, tiers=False):
        res = super()._rejected_tier(tiers)
        for request in self:
            if request.state == 'to_approve' and request.validation_status == 'rejected':
                comment = request.review_ids.filtered(
                    lambda r: r.status == 'rejected').mapped('comment')
                # sudo: lo escribe el sistema tras el rechazo que OCA comprobó.
                request.sudo().with_context(skip_validation_check=True)._write_refused(
                    next((c for c in comment if c), False))
        return res

    def action_cancel(self):
        """Antes de aprobar, el solicitante la cancela."""
        for request in self:
            if request.state not in ('draft', 'to_approve'):
                raise UserError(self.env._('Solo se cancela una solicitud sin resolver.'))
        self.filtered(lambda r: r.state == 'to_approve').restart_validation()
        self.with_context(skip_validation_check=True).write({'state': 'cancel'})
        for request in self:
            # sudo: la nota de la cancelación en la obra, como al solicitar.
            request.project_id.sudo().message_post(body=self.env._(
                'Canceló la solicitud %s para operar con lo cargado.', request.name))
        return True


class ConstructionOperationRequestWizard(models.TransientModel):
    """Diálogo «Operar con lo cargado»: un interruptor por parte que la
    empresa exige y la obra no tiene aprobada."""
    _name = 'construction.operation.request.wizard'
    _description = 'Operar con lo cargado'

    project_id = fields.Many2one('project.project', string='Obra', required=True)
    show_time = fields.Boolean(compute='_compute_show')
    show_cost = fields.Boolean(compute='_compute_show')
    show_materials = fields.Boolean(compute='_compute_show')
    show_labor = fields.Boolean(compute='_compute_show')
    waive_time = fields.Boolean(string='Operar sin Tiempo', default=True)
    waive_cost = fields.Boolean(string='Operar sin Costo', default=True)
    waive_materials = fields.Boolean(string='Operar sin Materiales', default=True)
    waive_labor = fields.Boolean(string='Operar sin Mano de obra', default=True)
    skipped_note = fields.Char(compute='_compute_show')
    reason = fields.Char(string='Motivo')
    approvers = fields.Char(string='Aprueba', compute='_compute_approvers')
    can_send = fields.Boolean(compute='_compute_can_send')

    @api.depends('project_id')
    def _compute_show(self):
        labels = self.env['project.project']._construction_part_labels()
        for wizard in self:
            project = wizard.project_id
            waivable = set()
            if project:
                summary = project._construction_planning_summary()
                company = project._construction_company_parts()
                waivable = {p['code'] for p in summary['parts']
                            if p['code'] in company and p['code'] != 'scope'
                            and p['state'] != 'approved'}
            for code in ('time', 'cost', 'materials', 'labor'):
                wizard['show_%s' % code] = code in waivable
            company = project._construction_company_parts() if project else set()
            free = [labels[c] for c in PART_CODES if c not in company]
            note = ''
            if free:
                note = self.env._('%s no se exigen en esta empresa.', self.env[
                    'project.project']._construction_join(free)) if len(free) > 1 else \
                    self.env._('%s no se exige en esta empresa.', free[0])
            wizard.skipped_note = ' '.join(filter(None, [
                note, self.env._('El Alcance siempre se exige.')]))

    @api.depends('project_id')
    def _compute_approvers(self):
        Request = self.env['construction.operation.request']
        for wizard in self:
            wizard.approvers = Request.with_company(
                wizard.project_id.company_id or self.env.company)._construction_approvers_label() \
                or self.env._('Se aprueba al enviar (sin ruta configurada)')

    @api.depends('waive_time', 'waive_cost', 'waive_materials', 'waive_labor', 'show_time',
                 'show_cost', 'show_materials', 'show_labor')
    def _compute_can_send(self):
        for wizard in self:
            wizard.can_send = any(wizard['show_%s' % c] and wizard['waive_%s' % c]
                                  for c in ('time', 'cost', 'materials', 'labor'))

    def _waived(self):
        self.ensure_one()
        return {c for c in ('time', 'cost', 'materials', 'labor')
                if self['show_%s' % c] and self['waive_%s' % c]}

    def action_send(self):
        self.ensure_one()
        project = self.project_id
        if not self.reason or not self.reason.strip():
            raise UserError(self.env._('Escriba el motivo.'))
        waived = self._waived()
        if not waived:
            raise UserError(self.env._('Prenda al menos una parte.'))
        # Lo que la empresa ya autorizó sigue sin exigirse.
        waived |= parse_parts(project.construction_waived_parts) - {'scope'} \
            if project.construction_waived_parts else set()
        request = self.env['construction.operation.request'].create({
            'project_id': project.id, 'company_id': project.company_id.id or self.env.company.id,
            'waived_parts': format_parts(waived), 'reason': self.reason.strip(),
        })
        request.action_request_approval()
        return {'type': 'ir.actions.client', 'tag': 'soft_reload'}
