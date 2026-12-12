# -*- coding: utf-8 -*-
from odoo import api, fields, models
from odoo.exceptions import ValidationError


class ProductCategory(models.Model):
    _inherit = 'product.category'

    al_stock_allow_negative = fields.Boolean(
        string='Permitir stock negativo',
        help='Excepción al bloqueo de stock negativo de la compañía para los productos de esta '
             'categoría.')


class StockQuant(models.Model):
    _inherit = 'stock.quant'

    @api.model
    def _update_available_quantity(self, product_id, location_id, quantity=False,
                                   reserved_quantity=False, lot_id=None, package_id=None,
                                   owner_id=None, in_date=None):
        """Hoja de control 2.7: con «Impedir salidas sin stock» una salida no
        deja en negativo un producto almacenable en una ubicación interna. Con
        saldo negativo, Odoo valora toda la salida con el costo de la entrada
        siguiente y el kardex deja de cuadrar con el 13.1. Solo se miran las
        salidas: una entrada que reduce un saldo ya negativo pasa."""
        result = super()._update_available_quantity(
            product_id, location_id, quantity=quantity, reserved_quantity=reserved_quantity,
            lot_id=lot_id, package_id=package_id, owner_id=owner_id, in_date=in_date)
        uom = product_id.uom_id
        if (quantity and uom.compare(quantity, 0.0) < 0
                and location_id.usage == 'internal' and product_id.is_storable
                and location_id.company_id.al_stock_block_negative
                and not product_id.categ_id.al_stock_allow_negative):
            # sudo: el saldo de la ubicación, aunque el usuario no vea todos
            # sus lotes o paquetes; solo se compara con cero.
            quants_sudo = self.sudo().search([
                ('product_id', '=', product_id.id), ('location_id', '=', location_id.id)])
            total = sum(quants_sudo.mapped('quantity'))
            if uom.compare(total, 0.0) < 0:
                raise ValidationError(self.env._(
                    'No hay stock suficiente de %(product)s en %(location)s: la operación lo '
                    'dejaría en %(qty)s %(uom)s. Registre antes la entrada o corrija la cantidad.',
                    product=product_id.display_name, location=location_id.display_name,
                    qty=total, uom=uom.name))
        return result
