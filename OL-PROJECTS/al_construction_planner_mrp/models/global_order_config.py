# -*- coding: utf-8 -*-
"""Configuración de la orden de fabricación global (paquete 1.26, M126-00):
el interruptor por compañía, los nombres que lee la planta y las familias de
material."""
from odoo import api, fields, models

PLANT_MANAGER_GROUP = 'al_construction_planner_mrp.group_plant_manager'

FAMILY_KINDS = [
    ('board', 'Tablero'),
    ('edge', 'Canto'),
    ('accessory', 'Accesorio'),
]


class ResCompany(models.Model):
    _inherit = 'res.company'

    construction_global_order = fields.Boolean(
        string='Orden de corte global por requerimiento',
        help='Los requerimientos de fabricación nuevos piden el material por etapa, en un solo '
             'bloque, con una sola orden de corte. Los requerimientos ya creados no cambian.')


class ResConfigSettings(models.TransientModel):
    _inherit = 'res.config.settings'

    construction_global_order = fields.Boolean(
        related='company_id.construction_global_order', readonly=False)


class StockWarehouse(models.Model):
    _inherit = 'stock.warehouse'

    construction_keeper_id = fields.Many2one(
        'res.users', string='Almacenero', domain=[('share', '=', False)],
        help='Recibe los avisos de los requerimientos de fabricación («Preparar material»). '
             'Vacío: el aviso va al jefe de planta de producción.')
    construction_pieces_location_id = fields.Many2one(
        'stock.location', string='Piezas cortadas', check_company=True,
        domain="[('usage', '=', 'internal'), ('company_id', 'in', [company_id, False])]",
        help='Adonde entran las piezas de la orden de corte global. Vacío: el destino del tipo '
             'de operación.')


class StockLocation(models.Model):
    _inherit = 'stock.location'

    construction_short_name = fields.Char(
        string='Nombre para planta', help='Como la dice el almacén: «Tableros · rack 3».')

    def _construction_plant_name(self):
        self.ensure_one()
        return self.construction_short_name or self.name


class ProductTemplate(models.Model):
    _inherit = 'product.template'

    construction_plant_name = fields.Char(
        string='Nombre para planta', help='Nombre corto en las pantallas de planta y almacén.')
    construction_plant_detail = fields.Char(
        string='Detalle para planta', help='Marca y espesor: «Novopan · 18 mm».')
    construction_swatch_color = fields.Char(
        string='Color de muestra', help='Color del tablero o del canto: #c9a27a.')


class ConstructionMaterialFamily(models.Model):
    """Familia de material de la planta: Tableros, Cantos, Accesorios."""
    _name = 'construction.material.family'
    _description = 'Familia de material de planta'
    _order = 'sequence, id'

    name = fields.Char(string='Nombre', required=True, translate=True)
    sequence = fields.Integer(string='Secuencia', default=10)
    kind = fields.Selection(FAMILY_KINDS, string='Comportamiento', required=True,
                            help='Tablero: en planchas, con redondeo. Canto: en metros. '
                                 'Accesorio: por producto.')
    categ_ids = fields.Many2many('product.category', string='Categorías de producto')

    @api.model
    def _by_product(self, products):
        """{producto: familia}. Sin categoría configurada, la familia sale
        del producto: el tablero indivisible, lo que se mide por longitud y
        el resto."""
        families = self.search([])
        by_kind = {}
        for family in families:
            by_kind.setdefault(family.kind, family)
        by_categ = {}
        for family in families:
            for categ in family.categ_ids:
                by_categ.setdefault(categ.id, family)
        meter = self.env.ref('uom.product_uom_meter')
        result = {}
        for product in products:
            family, categ = self.browse(), product.categ_id
            while categ and not family:
                family = by_categ.get(categ.id, family)
                categ = categ.parent_id
            if not family:
                if product.construction_is_indivisible:
                    kind = 'board'
                else:
                    kind = 'edge' if product.uom_id._has_common_reference(meter) else 'accessory'
                family = by_kind.get(kind, family)
            result[product] = family
        return result
