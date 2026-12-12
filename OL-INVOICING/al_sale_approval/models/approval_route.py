# -*- coding: utf-8 -*-
import logging

from odoo import Command, api, fields, models

_logger = logging.getLogger(__name__)


class ApprovalRoute(models.Model):
    _inherit = 'construction.approval.route'

    document_type = fields.Selection(
        selection_add=[('sale_order', 'Orden de venta')],
        ondelete={'sale_order': 'cascade'})

    @api.onchange('document_type')
    def _onchange_document_type(self):
        super()._onchange_document_type()
        if self.document_type == 'sale_order':
            # La orden solo se mide por su monto.
            self.basis = 'amount'

    @api.model
    def _sale_approval_routes_from_categories(self):
        """Migración (paquete 1.32, M132-04): una ruta desde 0 por compañía con
        los aprobadores de su categoría de ventas. La categoría es la misma,
        así que su tarjeta y sus solicitudes siguen igual."""
        routes = self.browse()
        for company in self.env['res.company'].search([('sale_approval_category_id', '!=', False)]):
            if self.with_context(active_test=False).search_count([
                    ('company_id', '=', company.id), ('document_type', '=', 'sale_order')]):
                continue
            category = company.sale_approval_category_id
            category.write({'approval_type': 'route', 'route_document_type': 'sale_order'})
            approvers = category.approver_ids
            # Los obligatorios aprueban todos; sin obligatorios, el mínimo.
            required = approvers.filtered('required')
            if required and len(required) >= category.approval_minimum:
                approvers, rule = required, 'all'
            else:
                rule = 'any' if category.approval_minimum <= 1 and not required else 'all'
            if not approvers:
                _logger.warning('Ventas de %s: la categoría %s no tiene aprobadores; configure '
                                'su ruta.', company.name, category.name)
                continue
            if len(approvers) == 1:
                rule = 'any'
            routes |= self.create({
                'name': 'Venta: %s' % category.name,
                'company_id': company.id,
                'document_type': 'sale_order',
                'basis': 'amount',
                'threshold': 0.0,
                'category_id': category.id,
                'approval_rule': rule,
                'approver_ids': [Command.create({'user_id': approver.user_id.id})
                                 for approver in approvers],
            })
        return routes


class ApprovalCategory(models.Model):
    _inherit = 'approval.category'

    @api.model
    def _approval_route_sequences(self):
        return {**super()._approval_route_sequences(), 'sale_order': 1040}

    @api.model
    def _approval_route_category_vals(self, document_type, company):
        vals = super()._approval_route_category_vals(document_type, company)
        if document_type == 'sale_order':
            vals.update({
                'name': self.env._('Aprobación de orden de venta'),
                'description': self.env._('Órdenes de venta con productos que requieren aprobación.'),
                'has_partner': 'optional',
                'has_quantity': 'optional',
            })
        return vals
