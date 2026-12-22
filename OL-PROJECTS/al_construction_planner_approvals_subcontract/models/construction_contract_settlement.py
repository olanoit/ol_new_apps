# -*- coding: utf-8 -*-
"""La valorización de contrata en la tabla de rutas (paquete 1.32, M132-05).

«Validar» la deja en «Validada» y crea la solicitud; el pago repetido o el
porcentaje manual sobre el avance validado agrega su tramo, en lugar de la
autorización previa de la jefatura."""
from odoo import api, fields, models
from odoo.exceptions import UserError


class ConstructionContractSettlement(models.Model):
    _name = 'construction.contract.settlement'
    _inherit = ['construction.contract.settlement', 'construction.approval.mixin']

    _construction_approval_document_type = 'contract_settlement'
    _construction_approval_pending_state = 'validated'

    construction_repeat_notice = fields.Char(
        string='Aviso de pago repetido', compute='_compute_needs_head_authorization')

    def _compute_need_validation(self):
        # Con Aprobaciones no se piden revisiones por niveles.
        approvals = self._construction_uses_approvals()
        super(ConstructionContractSettlement, self - approvals)._compute_need_validation()
        approvals.need_validation = False

    def _construction_designated_tiers(self):
        # La tabla de rutas no designa a quien valida: sigue el supervisor.
        if self._construction_routes_apply():
            return self.env['tier.definition']
        return super()._construction_designated_tiers()

    @api.depends('state', 'construction_approval_engine',
                 'company_id.construction_approval_engine')
    def _compute_needs_head_authorization(self):
        super()._compute_needs_head_authorization()
        self.construction_repeat_notice = False
        for settlement in self._construction_routes_apply().filtered('needs_head_authorization'):
            # La autorización es un tramo de la solicitud, no un paso previo.
            settlement.needs_head_authorization = False
            if settlement.state in ('draft', 'submitted', 'validated'):
                names = settlement._construction_repeat_routes().mapped('name')
                settlement.construction_repeat_notice = self.env._(
                    'Tiene pagos repetidos o porcentajes manuales sobre el avance validado: la '
                    'solicitud incluye el tramo «%s».', '», «'.join(names)) if names \
                    else self.env._(
                        'Tiene pagos repetidos o porcentajes manuales sobre el avance validado y '
                        'no hay un tramo «Pago repetido o % manual» en las rutas de aprobación.')

    def _construction_needs_repeat_step(self):
        """Con pago repetido, porcentaje manual o exceso sobre lo contratado
        sin autorizar (lo que sin rutas espera a la jefatura)."""
        self.ensure_one()
        return bool(self.construction_repeat_notice)

    def _construction_repeat_routes(self):
        """Los tramos de pago repetido que pide el documento."""
        self.ensure_one()
        # sudo: quien valida no administra la tabla de rutas.
        return self.env['construction.approval.route'].sudo()._construction_ladder(
            self.company_id, self._construction_approval_document_type,
            {'repeat': self._construction_repeat_value()}, self)

    def _construction_repeat_value(self):
        self.ensure_one()
        amount = sum(
            (line.qty_repeat if line.is_repeat else 0.0) * line.price_unit
            + ((line.qty_settle - line.qty_period) if line.manual_over else 0.0) * line.price_unit
            for line in self.line_ids)
        percent = amount / self.amount_gross * 100 if self.amount_gross else 0.0
        return {'percent': percent, 'amount': amount}

    # ------------------------------------------------------------------
    # Flujo
    # ------------------------------------------------------------------
    def action_validate(self):
        self.filtered(lambda s: s.state == 'submitted')._construction_set_approval_engine()
        return super().action_validate()

    def _action_approve(self):
        if self._construction_is_approval_granted():
            return super()._action_approve()
        submitted = self._construction_uses_approvals()._construction_submit_approval()
        return super(ConstructionContractSettlement, self - submitted)._action_approve()

    def _construction_submit_approval(self):
        for settlement in self:
            if settlement._construction_needs_repeat_step() \
                    and not settlement._construction_repeat_routes():
                raise UserError(self.env._(
                    '%s tiene pagos repetidos o porcentajes manuales sobre el avance validado y '
                    'ningún tramo los aprueba. Agregue uno de «Valorización de contrata» con tipo '
                    'de cambio «Pago repetido o %% manual», desde 0, en Aprobaciones › '
                    'Configuración › Rutas de aprobación.', settlement.display_name))
        return super()._construction_submit_approval()

    def _construction_approval_info(self):
        self.ensure_one()
        values = {'all': {'percent': 0.0, 'amount': self.amount_gross}}
        if self._construction_needs_repeat_step():
            values['repeat'] = self._construction_repeat_value()
        return {
            'values': values,
            'amount': self.amount_gross,
            'percent': 0.0,
            'reason': '',
            'lines': [{
                'description': line.activity_id.display_name,
                'quantity': line.qty_settle,
                'product_uom_id': line.uom_id.id,
            } for line in self.line_ids],
            'extra_vals': {'partner_id': self.partner_id.id},
        }

    def _construction_approval_release(self):
        self.ensure_one()
        # Quien aprobó el tramo de pago repetido es quien lo autoriza.
        users = [step['user'] for step in self._construction_approval_steps()
                 if step['route'].change_type == 'repeat' and step['user']]
        if users and not self.head_authorized_by:
            self._construction_record_head_authorization(users[-1])
        self._action_approve()

    def _construction_approval_back(self):
        """Rechazada: vuelve a «Presentada», como en la validación por niveles."""
        # sudo: lo escribe el sistema; quien rechaza no edita la valorización.
        self.sudo().with_context(skip_validation_check=True).write({'state': 'submitted'})

    def action_cancel(self):
        waiting = self.filtered(lambda s: s.state == 'validated')
        res = super().action_cancel()
        waiting._construction_cancel_open_approvals()
        return res

    # ------------------------------------------------------------------
    # Documento impreso
    # ------------------------------------------------------------------
    def _construction_review_boxes(self, role=None):
        """Una firma por tramo de la solicitud, con quien lo aprobó."""
        self.ensure_one()
        steps = self._construction_approval_steps() \
            if self.construction_approval_engine == 'approvals' else []
        if not steps:
            return super()._construction_review_boxes(role=role)
        role = role or self.env._('Aprobó')
        boxes = []
        for index, step in enumerate(steps, 1):
            label = role if len(steps) == 1 else '%s · %s' % (role, index)
            if step['user']:
                boxes.append(self._construction_sign_box(label, step['user'], step['date']))
            else:
                boxes.append(self._construction_sign_box(label, name='', job=''))
        return boxes
