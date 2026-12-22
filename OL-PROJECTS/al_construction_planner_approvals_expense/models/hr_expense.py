# -*- coding: utf-8 -*-
"""El gasto de una obra (paquete 23 de CREVAL, CR-183, punto 12)."""
from odoo import api, fields, models
from odoo.exceptions import UserError


class HrExpense(models.Model):
    _name = 'hr.expense'
    _inherit = ['hr.expense', 'construction.site.document.mixin',
                'construction.approval.roles.mixin']

    _construction_approval_document_type = 'site_expense'
    _construction_approval_pending_state = 'submitted'
    _construction_approval_buttons = True

    construction_project_id = fields.Many2one(
        'project.project', string='Obra', check_company=True, tracking=True,
        index='btree_not_null', domain="[('is_construction_site', '=', True)]",
        help='Con obra, el gasto lo aprueban sus responsables según la ruta de la compañía.')

    @api.model
    def _construction_site_depends(self):
        return super()._construction_site_depends() + ['construction_project_id']

    def _construction_document_sites(self):
        return super()._construction_document_sites() | self.construction_project_id

    def _construction_project(self):
        self.ensure_one()
        return self.construction_project_id

    def _construction_follows_route(self):
        self.ensure_one()
        if self.construction_approval_id:
            return True
        if not self.construction_project_id \
                or self.company_id.construction_approval_engine != 'approvals':
            return False
        # sudo: quien envía el gasto no administra las rutas.
        return bool(self.env['construction.approval.route'].sudo()._construction_ladder(
            self.company_id, 'site_expense', self._construction_approval_info()['values'], self))

    def _can_be_autovalidated(self):
        # Con ruta, no se aprueba solo por no tener un responsable de gastos.
        return not self._construction_follows_route() and super()._can_be_autovalidated()

    def action_submit(self):
        routed = self.filtered(lambda e: e._construction_follows_route()
                               and not e.construction_approval_id)
        for expense in routed:
            expense.construction_project_id._construction_check_manager()
        res = super().action_submit()
        routed._construction_set_approval_engine()
        routed._construction_submit_approval()
        return res

    def _construction_check_route(self):
        waiting = self.filtered(
            lambda e: e.construction_approval_id) if not self._construction_is_approval_granted() \
            else self.browse()
        if waiting:
            raise UserError(self.env._(
                '%s es de una obra: se aprueba con su solicitud de aprobación.',
                ', '.join(waiting.mapped('name'))))

    def _do_approve(self, check=True):
        self._construction_check_route()
        return super()._do_approve(check=check)

    def _do_refuse(self, reason):
        self._construction_check_route()
        return super()._do_refuse(reason)

    def _do_reset_approval(self):
        res = super()._do_reset_approval()
        self._construction_cancel_open_approvals()
        return res

    # ------------------------------------------------------------------
    # Ruta
    # ------------------------------------------------------------------
    def _construction_approval_info(self):
        self.ensure_one()
        return {'values': {'all': {'percent': 0.0, 'amount': self.total_amount}},
                'amount': self.total_amount, 'percent': 0.0, 'lines': [],
                'reason': self.name or ''}

    def _construction_approval_release(self):
        # sudo: quien aprueba por la obra no administra los gastos.
        self.sudo()._do_approve()

    def _construction_approval_refused(self, request):
        self.ensure_one()
        if not self._construction_awaiting_approval():
            return
        # sudo: como el anterior.
        if request.request_status == 'refused':
            self.sudo()._do_refuse(
                request.construction_refuse_reason or self.env._('sin motivo'))
        else:
            self.sudo()._do_reset_approval()
