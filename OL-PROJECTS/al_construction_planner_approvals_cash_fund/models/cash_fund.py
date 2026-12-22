# -*- coding: utf-8 -*-
"""Caja chica y entrega a rendir de una obra (paquete 23 de CREVAL, CR-183,
punto 12): la aprueban los responsables de la obra; el dinero lo entrega
Contabilidad, como siempre."""
from odoo import api, fields, models
from odoo.exceptions import UserError


class L10nPeCashFund(models.Model):
    _name = 'l10n_pe.cash.fund'
    _inherit = ['l10n_pe.cash.fund', 'construction.site.document.mixin',
                'construction.approval.roles.mixin']

    _construction_approval_document_type = 'cash_fund'
    # El fondo no tiene un estado propio para la espera: sigue en borrador.
    _construction_approval_pending_state = 'draft'
    _construction_approval_buttons = True

    construction_project_id = fields.Many2one(
        'project.project', string='Obra', check_company=True, tracking=True,
        index='btree_not_null',
        domain="[('is_construction_site', '=', True)]",
        help='Con obra, el fondo lo aprueban sus responsables según la ruta de la compañía.')
    # sudo: quien ve el fondo de su obra ve cuánto se entregó y se rindió, sin
    # leer los pagos ni los comprobantes de Contabilidad.
    payment_count = fields.Integer(compute_sudo=True)
    settlement_count = fields.Integer(compute_sudo=True)
    amount_delivered = fields.Monetary(compute_sudo=True)
    amount_settled = fields.Monetary(compute_sudo=True)
    amount_returned = fields.Monetary(compute_sudo=True)
    amount_balance = fields.Monetary(compute_sudo=True)
    construction_route_managed = fields.Boolean(compute='_compute_construction_route_managed')

    @api.model
    def _construction_site_depends(self):
        return super()._construction_site_depends() + ['construction_project_id']

    def _construction_document_sites(self):
        return super()._construction_document_sites() | self.construction_project_id

    def _construction_project(self):
        self.ensure_one()
        return self.construction_project_id

    @api.depends('construction_project_id', 'state', 'amount', 'currency_id')
    def _compute_construction_route_managed(self):
        for fund in self:
            fund.construction_route_managed = fund._construction_follows_route()

    def _construction_follows_route(self):
        self.ensure_one()
        if self.construction_approval_id:
            return True
        if not self.construction_project_id \
                or self.company_id.construction_approval_engine != 'approvals':
            return False
        # sudo: quien pide el fondo no administra las rutas.
        return bool(self.env['construction.approval.route'].sudo()._construction_ladder(
            self.company_id, 'cash_fund', self._construction_approval_info()['values'], self))

    def action_construction_request_approval(self):
        self._check_state(('draft',))
        for fund in self:
            fund.check_access('write')
            if fund.construction_approval_id:
                raise UserError(self.env._('%s ya está en aprobación.', fund.display_name))
            if not fund._construction_follows_route():
                raise UserError(self.env._(
                    '%s no tiene una ruta de aprobación.', fund.display_name))
            fund.construction_project_id._construction_check_manager()
        self._construction_set_approval_engine()
        self._construction_submit_approval()
        return True

    def action_approve(self):
        if not self._construction_is_approval_granted():
            routed = self.filtered(
                lambda f: f.state == 'draft' and f._construction_follows_route())
            if routed:
                raise UserError(self.env._(
                    '%s es de una obra: la aprueban sus responsables con «Solicitar '
                    'aprobación».', ', '.join(routed.mapped('display_name'))))
        return super().action_approve()

    def action_cancel(self):
        self._construction_cancel_open_approvals()
        return super().action_cancel()

    @api.model_create_multi
    def create(self, vals_list):
        if not self.env.su and any(vals.get('state', 'draft') != 'draft' for vals in vals_list):
            raise UserError(self.env._('El fondo nace en borrador.'))
        return super().create(vals_list)

    def write(self, vals):
        # El estado es de solo lectura en la vista: escrito a mano saltaría la
        # ruta de la obra. Y lo que se aprueba no cambia mientras se aprueba.
        if not self.env.su and not self._construction_is_approval_granted():
            if vals.get('state') == 'approved' and self.filtered(
                    lambda f: f.state == 'draft' and f._construction_follows_route()):
                raise UserError(self.env._('El fondo de una obra se aprueba con su solicitud.'))
            if 'state' in vals \
                    and (vals['state'] not in ('draft', 'cancel')
                         or self.filtered(lambda f: f.state in ('open', 'closed'))) \
                    and not self.env.user.has_groups('account.group_account_invoice'):
                raise UserError(self.env._('El dinero del fondo lo mueve Contabilidad.'))
            watched = {'amount', 'currency_id', 'partner_id', 'construction_project_id',
                       'fund_type', 'purpose', 'company_id'}
            touched = self if watched & set(vals) else self.browse()
            approved = touched.filtered(
                lambda f: f.state == 'approved' and f._construction_follows_route())
            if approved:
                raise UserError(self.env._(
                    '%s ya está aprobado: vuelva a borrador para cambiarlo y pida otra vez su '
                    'aprobación.', ', '.join(approved.mapped('display_name'))))
            waiting = touched.filtered('construction_approval_id')
            if waiting:
                raise UserError(self.env._(
                    '%s está en aprobación: para cambiarlo, primero se rechaza o se cancela su '
                    'solicitud.', ', '.join(waiting.mapped('display_name'))))
        return super().write(vals)

    # ------------------------------------------------------------------
    # Ruta
    # ------------------------------------------------------------------
    def _construction_approval_info(self):
        self.ensure_one()
        amount = self.currency_id._convert(
            self.amount, self.company_id.currency_id, self.company_id,
            self.date or fields.Date.context_today(self)) if self.currency_id else self.amount
        return {'values': {'all': {'percent': 0.0, 'amount': amount}}, 'amount': amount,
                'percent': 0.0, 'lines': [], 'reason': self.purpose or '',
                'extra_vals': {'partner_id': self.partner_id.id}}

    def _construction_approval_release(self):
        # sudo: quien aprueba por la obra no es de Contabilidad.
        self.sudo().action_approve()

    def _construction_approval_back(self):
        """Sigue en borrador: se corrige y se pide otra vez."""
