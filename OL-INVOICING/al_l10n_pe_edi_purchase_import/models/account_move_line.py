# -*- coding: utf-8 -*-
from odoo import fields, models


class AccountMoveLine(models.Model):
    _inherit = 'account.move.line'

    l10n_pe_supplier_product_code = fields.Char(
        string='Código del proveedor', copy=False,
        help='Código que el proveedor da al producto en su XML. Al publicar el '
             'comprobante se guarda en los precios de proveedor del producto, '
             'para elegirlo solo en el siguiente XML de ese proveedor.')
