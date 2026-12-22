# -*- coding: utf-8 -*-
from odoo import api, fields, models

STOCK_DOCUMENTS = ('stock_scrap', 'stock_adjustment')


class ApprovalRoute(models.Model):
    _inherit = 'construction.approval.route'

    document_type = fields.Selection(
        selection_add=[('stock_scrap', 'Baja o merma de inventario'),
                       ('stock_adjustment', 'Ajuste de inventario')],
        ondelete={'stock_scrap': 'cascade', 'stock_adjustment': 'cascade'})

    @api.onchange('document_type')
    def _onchange_document_type(self):
        super()._onchange_document_type()
        if self.document_type in STOCK_DOCUMENTS:
            # Solo se miden por su valor.
            self.basis = 'amount'


class ApprovalCategory(models.Model):
    _inherit = 'approval.category'

    @api.model
    def _approval_route_sequences(self):
        return {**super()._approval_route_sequences(),
                'stock_scrap': 1020, 'stock_adjustment': 1021}

    @api.model
    def _approval_route_category_vals(self, document_type, company):
        vals = super()._approval_route_category_vals(document_type, company)
        if document_type == 'stock_scrap':
            vals.update({
                'name': self.env._('Aprobación de baja de inventario'),
                'description': self.env._('Bajas o mermas: no mueven existencias hasta aprobarse.'),
                'has_quantity': 'optional',
            })
        elif document_type == 'stock_adjustment':
            vals.update({
                'name': self.env._('Aprobación de ajuste de inventario'),
                'description': self.env._('Diferencias de conteo: se aplican al aprobarse.'),
                'has_quantity': 'optional',
            })
        return vals
