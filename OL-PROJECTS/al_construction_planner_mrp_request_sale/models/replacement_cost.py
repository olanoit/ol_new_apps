# -*- coding: utf-8 -*-
"""Cambio de obra de una reposición (paquete 1.36, M136-04)."""
from odoo import Command, api, fields, models
from odoo.exceptions import UserError

REQUESTED_BY = {'client': 'client', 'contractor': 'contractor'}


class ConstructionReplacementCostMixin(models.AbstractModel):
    _inherit = 'construction.replacement.cost.mixin'

    charge_client = fields.Boolean(
        string='Cobrar al cliente', compute='_compute_charge_client', store=True, readonly=False,
        copy=False, help='Se propone con el motivo. El cambio de obra pasa a «Adicional».')
    change_order_id = fields.Many2one(
        'construction.change.order', string='Cambio de obra', readonly=True, copy=False,
        index='btree_not_null')

    @api.depends('reason_id')
    def _compute_charge_client(self):
        for record in self:
            record.charge_client = record._replacement_cost_reason().charged_to == 'client'

    @api.model
    def _replacement_decision_fields(self):
        return super()._replacement_decision_fields() | {'charge_client'}

    @api.model
    def _replacement_document_fields(self):
        return super()._replacement_document_fields() | {'change_order_id'}

    def _replacement_sync_documents(self):
        res = super()._replacement_sync_documents()
        for record in self:
            if record._replacement_cost_ready():
                record._replacement_sync_change()
        return res

    def _replacement_sync_change(self):
        """El cambio en borrador que corresponde a la casilla. Uno aprobado o
        en aprobación no cambia solo; uno anulado no se vuelve a crear."""
        self.ensure_one()
        # sudo: lo crea el sistema al terminar la orden, sea quien sea quien
        # la termine; lo aprueba la jefatura.
        change_sudo = self.sudo().change_order_id
        kind = 'additional' if self.charge_client else 'rework'
        if change_sudo:
            if change_sudo.kind == kind or change_sudo.state == 'cancel':
                return
            if change_sudo.state != 'draft' or change_sudo.review_ids:
                raise UserError(self.env._(
                    'El cambio de obra %s ya se aprobó o está en aprobación: corríjalo ahí.',
                    change_sudo.name))
            change_sudo.kind = kind
            for line_sudo in change_sudo.line_ids:
                line_sudo.sale_price_unit = line_sudo.price_unit if self.charge_client else 0.0
            return
        task_sudo = self._replacement_cost_task()
        if not task_sudo:
            self.sudo().message_post(body=self.env._(
                'La reposición no tiene nivel: registre su cambio de obra a mano.'))
            return
        cost = self._replacement_cost_amount()
        reason_sudo = self._replacement_cost_reason().sudo()
        product_sudo = self._replacement_done_orders()[:1].product_id
        change_sudo = self.env['construction.change.order'].sudo().create({
            'project_id': self.project_id.id, 'kind': kind,
            'requested_by': REQUESTED_BY.get(reason_sudo.charged_to, 'internal'),
            'contract_id': task_sudo.construction_contract_id.id,
            'reason': self.env._('Reposición · %s', reason_sudo.name),
            'construction_origin_ref': '%s,%s' % (self._name, self.id),
            'line_ids': [Command.create({
                'task_id': task_sudo.id, 'resource_type': 'material',
                'product_id': product_sudo.id, 'product_uom_id': product_sudo.uom_id.id,
                'qty': 1.0, 'price_unit': cost,
                # Se propone cobrar el costo: la jefatura pone el precio antes
                # de aprobar.
                'sale_price_unit': cost if self.charge_client else 0.0})],
        })
        self.sudo().change_order_id = change_sudo.id

    def get_replacement_cost_data(self):
        data = super().get_replacement_cost_data()
        # sudo: quien pidió la reposición ve su cambio sin leer los de la obra.
        change_sudo = self.sudo().change_order_id
        data['client'] = {'field': 'charge_client', 'value': self.charge_client}
        row = {'model': 'construction.change.order', 'title': self.env._('Cambio de obra'),
               'id': False, 'detail': self.env._('Se crea en borrador al terminar la orden.')}
        if change_sudo:
            money = change_sudo.currency_id.format

            def label(name):
                return dict(change_sudo._fields[name]._description_selection(self.env)).get(
                    change_sudo[name], '')
            row.update({
                'id': change_sudo.id, 'name': change_sudo.name, 'kind': label('kind'),
                'state': label('state'), 'open': change_sudo.state == 'draft',
                'detail': ' · '.join(filter(None, [
                    self.env._('Costo %s', money(change_sudo.amount_cost)), label('billing'),
                    self.env._('Efecto en el margen %s', money(change_sudo.amount_margin))]))})
        data['documents'].insert(0, row)
        return data


class ConstructionChangeOrder(models.Model):
    _inherit = 'construction.change.order'

    construction_origin_ref = fields.Reference(
        selection='_selection_construction_origin', string='Origen', readonly=True, copy=False,
        help='La reposición de la que nace el cambio.')

    @api.model
    def _selection_construction_origin(self):
        """Los documentos de reposición instalados."""
        return [(name, self.env[name]._description)
                for name in sorted(self.env.registry.descendants(
                    ['construction.replacement.cost.mixin'], '_inherit'))
                if not self.env[name]._abstract]
