# -*- coding: utf-8 -*-
"""Deductivo de contrata de una reposición (paquete 1.36, M136-04)."""
from odoo import api, fields, models
from odoo.exceptions import UserError

DAMAGE_TYPE = 'al_construction_planner_subcontract.deduction_type_damage'


class ConstructionReplacementCostMixin(models.AbstractModel):
    _inherit = 'construction.replacement.cost.mixin'

    charge_contractor = fields.Boolean(
        string='Descontar a la contrata', compute='_compute_charge_contractor', store=True,
        readonly=False, copy=False, help='Se propone con el motivo.')
    contractor_order_id = fields.Many2one(
        'purchase.order', string='Orden de contrata', compute='_compute_charge_contractor',
        store=True, readonly=False, copy=False, index='btree_not_null')
    deduction_id = fields.Many2one(
        'construction.contract.deduction', string='Deductivo de contrata', readonly=True,
        copy=False, index='btree_not_null')

    def _replacement_contractor_orders(self):
        """Órdenes de contrata abiertas de la obra."""
        # sudo: quien pide la reposición no lee Compras; solo se ofrece la
        # orden de su obra.
        return self.env['purchase.order'].sudo().search([
            ('construction_is_service_order', '=', True),
            ('construction_project_id', '=', self.project_id._origin.id),
            ('state', 'in', ('purchase', 'done')), ('construction_closed', '=', False)],
            order='id') if self.project_id._origin else self.env['purchase.order']

    def _replacement_proposed_order(self):
        """La única de la obra o la única que trabaja en ese departamento."""
        orders_sudo = self._replacement_contractor_orders()
        if len(orders_sudo) > 1:
            task_sudo = self._replacement_cost_level()._origin
            unit_sudo = task_sudo.construction_apartment_task_id or task_sudo
            orders_sudo = orders_sudo.filtered(lambda order: unit_sudo and (
                unit_sudo & (tasks := order.order_line.construction_allocation_ids
                             .plan_line_id.task_id)
                or unit_sudo in tasks.construction_apartment_task_id))
        return orders_sudo if len(orders_sudo) == 1 else self.env['purchase.order']

    @api.depends('reason_id', 'project_id')
    def _compute_charge_contractor(self):
        for record in self:
            charged = record._replacement_cost_reason().charged_to == 'contractor'
            record.charge_contractor = charged and bool(record._replacement_contractor_orders())
            record.contractor_order_id = record._replacement_proposed_order() \
                if record.charge_contractor else False

    @api.model
    def _replacement_decision_fields(self):
        return super()._replacement_decision_fields() | {
            'charge_contractor', 'contractor_order_id'}

    @api.model
    def _replacement_document_fields(self):
        return super()._replacement_document_fields() | {'deduction_id'}

    def action_set_replacement_charges(self, values):
        if values.get('charge_contractor') and not values.get('contractor_order_id'):
            order_sudo = self.sudo().contractor_order_id or self._replacement_proposed_order()
            values = dict(values, contractor_order_id=order_sudo.id)
        if values.get('contractor_order_id') and values['contractor_order_id'] \
                not in self._replacement_contractor_orders().ids:
            raise UserError(self.env._('Esa orden de contrata no es de la obra.'))
        return super().action_set_replacement_charges(values)

    def _replacement_sync_documents(self):
        res = super()._replacement_sync_documents()
        for record in self:
            if record._replacement_cost_ready():
                record._replacement_sync_deduction()
        return res

    def _replacement_sync_deduction(self):
        """El deductivo pendiente que corresponde a la casilla. Uno en una
        valorización o aplicado se corrige con otro de signo contrario."""
        self.ensure_one()
        # sudo: lo crea el sistema al terminar la orden, sea quien sea quien
        # la termine; el jefe de proyecto ya decidió la casilla.
        record_sudo = self.sudo()
        deduction_sudo = record_sudo.deduction_id
        order_sudo = record_sudo.contractor_order_id if self.charge_contractor \
            else self.env['purchase.order'].sudo()
        if deduction_sudo and deduction_sudo.state != 'cancel':
            if deduction_sudo.purchase_order_id == order_sudo:
                return
            if deduction_sudo.state != 'pending':
                raise UserError(self.env._(
                    'El deductivo %s ya está en una valorización: corríjalo con otro de signo '
                    'contrario.', deduction_sudo.name))
            deduction_sudo.action_cancel()
        if not self.charge_contractor:
            return
        if not order_sudo:
            record_sudo.message_post(body=self.env._(
                'Falta elegir la orden de contrata para descontar la reposición.'))
            return
        company = record_sudo.company_id
        amount = company.currency_id._convert(
            self._replacement_cost_amount(), order_sudo.currency_id, company,
            fields.Date.context_today(self))
        if order_sudo.currency_id.compare_amounts(amount, 0.0) <= 0:
            record_sudo.message_post(body=self.env._(
                'La reposición no tiene costo: no se descuenta nada a la contrata.'))
            return
        photos = self.env['ir.attachment'].sudo()
        for photo_sudo in self._replacement_cost_photos().sudo():
            photos |= photo_sudo.copy({'res_model': False, 'res_id': False})
        record_sudo.deduction_id = self.env['construction.contract.deduction'].sudo().create({
            'purchase_order_id': order_sudo.id, 'type_id': self.env.ref(DAMAGE_TYPE).id,
            'description': self.env._(
                'Reposición %(name)s · %(reason)s', name=self.name,
                reason=self._replacement_cost_reason().sudo().name),
            'amount': amount, 'task_id': self._replacement_cost_task().id,
            'reference': '%s,%s' % (self._name, self.id),
            'attachment_ids': [(6, 0, photos.ids)]}).id

    def get_replacement_cost_data(self):
        data = super().get_replacement_cost_data()

        def label(order):
            return '%s · %s' % (order.name, order.partner_id.name)
        # sudo: quien pidió la reposición ve su deductivo sin leer Compras.
        record_sudo = self.sudo()
        orders_sudo = self._replacement_contractor_orders() | record_sudo.contractor_order_id
        order_sudo, deduction_sudo = record_sudo.contractor_order_id, record_sudo.deduction_id
        data['contractor'] = {
            'field': 'charge_contractor', 'order_field': 'contractor_order_id',
            'value': self.charge_contractor, 'order_id': order_sudo.id,
            'order_name': label(order_sudo) if order_sudo else '',
            'orders': [{'id': order.id, 'name': label(order)} for order in orders_sudo]}
        row = {'model': 'construction.contract.deduction',
               'title': self.env._('Deductivo de contrata'), 'id': False,
               'detail': self.env._('Se crea pendiente al terminar la orden.')
               if self.charge_contractor else self.env._('No se descuenta a la contrata.')}
        if deduction_sudo and (deduction_sudo.state != 'cancel' or not self.charge_contractor):
            pending = deduction_sudo.state == 'pending'
            row.update({
                'id': deduction_sudo.id, 'name': deduction_sudo.name,
                'kind': deduction_sudo.type_id.name, 'open': pending,
                'state': dict(deduction_sudo._fields['state']._description_selection(
                    self.env)).get(deduction_sudo.state, ''),
                'detail': ' · '.join(filter(None, [
                    deduction_sudo.currency_id.format(deduction_sudo.signed_amount),
                    pending and self.env._('entra a la próxima valorización')]))})
        data['documents'].append(row)
        return data
