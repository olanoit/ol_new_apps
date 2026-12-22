# -*- coding: utf-8 -*-
"""La programación de pagos en la tabla de rutas (paquete 23 de CREVAL, CR-183).

Con ruta, la solicitud reemplaza las firmas de Tesorería y sus grupos. Sin
ruta, la programación sigue su aprobación por importe."""
from odoo import api, fields, models
from odoo.exceptions import UserError


class L10nPeTreasuryPaymentPlan(models.Model):
    _name = 'l10n_pe.treasury.payment.plan'
    _inherit = ['l10n_pe.treasury.payment.plan', 'approval.route.mixin']

    _construction_approval_document_type = 'treasury_payment_plan'

    approval_level = fields.Selection(selection_add=[('route', 'Según la ruta de aprobación')])

    def _approval_route_managed(self):
        """Se aprueba con la ruta. Lo que ya se envió termina con el motor con
        que se envió."""
        self.ensure_one()
        if self.state not in ('draft', 'cancel'):
            return self.construction_approval_engine == 'approvals'
        if self.company_id.construction_approval_engine != 'approvals':
            return False
        # sudo: quien prepara no administra la tabla de rutas, solo la consulta.
        return bool(self.env['construction.approval.route'].sudo()._construction_ladder(
            self.company_id, self._construction_document_type(),
            self._construction_approval_values(), self))

    @api.depends('state', 'construction_approval_engine',
                 'company_id.construction_approval_engine')
    def _compute_approval_level(self):
        super()._compute_approval_level()
        for plan in self.filtered(lambda p: p._approval_route_managed()):
            plan.approval_level = 'route'

    # ------------------------------------------------------------------
    # Ruta
    # ------------------------------------------------------------------
    def _construction_approval_values(self):
        self.ensure_one()
        return {'all': {'percent': 0.0, 'amount': self.amount_company}}

    def _construction_approval_info(self):
        self.ensure_one()
        rate = self.amount_company / self.amount_total if self.amount_total else 1.0
        return {
            'values': self._construction_approval_values(),
            'amount': self.amount_company,
            'reason': self.env._(
                '%(count)s documentos por %(amount)s desde %(journal)s, para el %(date)s.',
                count=self.line_count, amount=self.currency_id.format(self.amount_total),
                journal=self.journal_id.display_name, date=self.date.strftime('%d/%m/%Y')),
            'lines': [{
                'description': '%s · %s' % (
                    line.partner_id.display_name, line.move_id.display_name),
                'quantity': 1.0,
                'route_subtotal': line.amount * rate,
            } for line in self.line_ids],
        }

    def _l10n_pe_request_approval(self, group_xmlid):
        """Con ruta, el aviso de «Enviar a aprobar» es la solicitud."""
        routed = self.filtered(lambda p: p.approval_level == 'route')
        rest = self - routed
        if rest:
            super(L10nPeTreasuryPaymentPlan, rest)._l10n_pe_request_approval(group_xmlid)
        for plan in routed:
            if not plan._construction_submit_approval():
                raise UserError(self.env._(
                    '%s no tiene un tramo que la apruebe: revise la ruta.', plan.name))

    def action_submit(self):
        # La programación puede volver a enviarse con el otro motor.
        self.sudo().construction_approval_engine = False
        for plan in self.filtered(lambda p: p.state == 'draft' and p._approval_route_managed()):
            plan._construction_set_approval_engine()
        self.invalidate_recordset(['approval_level'])
        return super().action_submit()

    def action_approve(self):
        """La firma de Tesorería no aprueba lo que va por ruta."""
        routed = self.filtered(lambda p: p.state == 'to_approve' and p._approval_route_managed())
        for plan in routed:
            plan.action_construction_approve()
        rest = self - routed
        return super(L10nPeTreasuryPaymentPlan, rest).action_approve() if rest else True

    def action_reject(self):
        res = super().action_reject()
        self._construction_cancel_open_approvals()
        return res

    def action_cancel(self):
        res = super().action_cancel()
        self._construction_cancel_open_approvals()
        return res

    def _construction_approval_granted(self, request):
        self.ensure_one()
        if self._construction_awaiting_approval() and self.company_currency_id.compare_amounts(
                self.amount_company, request.construction_amount) > 0:
            raise UserError(self.env._(
                'El total de %(plan)s subió de %(sent)s a %(now)s después de enviarse. Rechácela '
                'para que se envíe de nuevo.', plan=self.name,
                sent=self.company_currency_id.format(request.construction_amount),
                now=self.company_currency_id.format(self.amount_company)))
        return super()._construction_approval_granted(request)

    def _construction_approval_release(self):
        """Aprobada: quedan las personas de la ruta en «Aprobado por»."""
        self.ensure_one()
        steps = [step for step in self._construction_approval_steps() if step['user']]
        vals = {'state': 'approved'}
        if steps:
            vals.update(first_approver_id=steps[0]['user'].id,
                        first_approval_date=steps[0]['date'])
        if len(steps) > 1:
            vals.update(second_approver_id=steps[-1]['user'].id,
                        second_approval_date=steps[-1]['date'])
        self.write(vals)

    def _construction_approval_back(self):
        self.write({'state': 'draft', 'first_approver_id': False, 'first_approval_date': False,
                    'second_approver_id': False, 'second_approval_date': False})

    # ------------------------------------------------------------------
    # Mientras espera y aprobada
    # ------------------------------------------------------------------
    @api.model_create_multi
    def create(self, vals_list):
        if not self.env.su:
            # Toda programación nace en borrador: el estado no se escribe a mano.
            vals_list = [{**vals, 'state': 'draft'} for vals in vals_list]
        return super().create(vals_list)

    def write(self, vals):
        if not self.env.su:
            # El estado es de solo lectura en la vista: escrito a mano pagaría
            # sin la aprobación de su ruta.
            if vals.get('state') == 'approved' and any(
                    p.state != 'approved' and p._approval_route_managed() for p in self):
                raise UserError(self.env._('La programación necesita la aprobación de su ruta.'))
            if 'journal_id' in vals:
                self._check_route_locked()
        return super().write(vals)

    def _check_route_locked(self):
        """Lo que se envió por ruta no cambia: se devuelve a borrador."""
        for plan in self:
            if plan.state in ('to_approve', 'approved') and plan._approval_route_managed():
                raise UserError(self.env._(
                    '%s ya se envió a aprobar: devuélvala a borrador para cambiarla.', plan.name))


class L10nPeTreasuryPaymentPlanLine(models.Model):
    _inherit = 'l10n_pe.treasury.payment.plan.line'

    @api.model_create_multi
    def create(self, vals_list):
        lines = super().create(vals_list)
        if not self.env.su:
            lines.plan_id._check_route_locked()
        return lines

    def write(self, vals):
        if not self.env.su and {'move_line_id', 'amount', 'plan_id'} & set(vals):
            self.plan_id._check_route_locked()
        return super().write(vals)

    @api.ondelete(at_uninstall=False)
    def _unlink_except_route_locked(self):
        if not self.env.su:
            self.plan_id._check_route_locked()
