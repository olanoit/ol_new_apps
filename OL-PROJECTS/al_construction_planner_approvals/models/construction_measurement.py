# -*- coding: utf-8 -*-
"""El metrado en la tabla de rutas (paquete 1.32, M132-06): los tramos se
miden con el mayor exceso de sus líneas sobre lo planificado."""
from odoo import api, fields, models
from odoo.exceptions import UserError

from odoo.addons.al_approval_route.models.approval_route_mixin import APPROVAL_GRANTED


class ConstructionMeasurement(models.Model):
    _name = 'construction.measurement'
    _inherit = ['construction.measurement', 'construction.approval.mixin']

    _construction_approval_document_type = 'measurement'
    _construction_approval_pending_state = 'submitted'

    def _compute_need_validation(self):
        # Con Aprobaciones no se piden revisiones por niveles.
        approvals = self._construction_uses_approvals()
        super(ConstructionMeasurement, self - approvals)._compute_need_validation()
        approvals.need_validation = False

    def write(self, vals):
        # El estado es de solo lectura en la vista: escrito a mano aprobaría
        # el metrado sin su ruta.
        if vals.get('state') == 'approved' and not self.env.su \
                and not self._construction_is_approval_granted() \
                and self._construction_routes_apply().filtered(lambda m: m.state != 'approved'):
            raise UserError(self.env._('El metrado se aprueba con su solicitud de aprobación.'))
        return super().write(vals)

    def action_submit(self):
        self.filtered(lambda m: m.state == 'draft')._construction_set_approval_engine()
        return super().action_submit()

    def _action_approve(self):
        if self._construction_is_approval_granted():
            return super()._action_approve()
        approvals = self._construction_uses_approvals()
        submitted = approvals.filtered('has_difference')._construction_submit_approval()
        # Sin diferencia, o sin tramo que aplique, se aprueba al enviarlo.
        super(ConstructionMeasurement, (approvals - submitted).with_context(
            construction_approval_granted=APPROVAL_GRANTED))._action_approve()
        return super(ConstructionMeasurement, self - approvals)._action_approve()

    def _construction_approval_release(self):
        self._action_approve()

    def action_draft(self):
        waiting = self.filtered(lambda m: m.state == 'submitted')
        res = super().action_draft()
        waiting._construction_cancel_open_approvals()
        return res

    def _construction_approval_info(self):
        self.ensure_one()
        percent = max(self.line_ids.mapped('excess_pct'), default=0.0)
        drivers = dict(self.line_ids._fields['driver']._description_selection(self.env))
        return {
            'values': {'all': {'percent': percent, 'amount': self.amount_difference}},
            'amount': self.amount_difference,
            'percent': percent,
            'reason': self.note or '',
            'lines': [{
                'description': drivers[line.driver],
                'quantity': line.qty_measured,
                'product_uom_id': line.uom_id.id,
                'construction_level': self.task_id.display_name,
                'construction_qty_planned': line.qty_planned,
                'construction_qty_diff': line.qty_difference,
                'construction_diff_pct': line.excess_pct,
                'construction_amount_diff': line.amount_difference,
            } for line in self.line_ids],
        }


class ConstructionMeasurementLine(models.Model):
    _inherit = 'construction.measurement.line'

    construction_over_route = fields.Boolean(
        string='Llega a un tramo', compute='_compute_construction_over_route')

    @api.depends('excess_pct', 'qty_difference', 'company_id')
    def _compute_construction_over_route(self):
        # sudo: quien mide no administra la tabla de rutas.
        Route_sudo = self.env['construction.approval.route'].sudo()
        for company, lines in self.grouped('company_id').items():
            first = Route_sudo.search([
                ('company_id', '=', company.id), ('document_type', '=', 'measurement'),
                ('basis', '=', 'percent')], order='threshold', limit=1) \
                if company.construction_approval_engine == 'approvals' else Route_sudo
            for line in lines:
                line.construction_over_route = bool(
                    first and line.qty_difference
                    and (first.threshold <= 0 or line.excess_pct > first.threshold))
