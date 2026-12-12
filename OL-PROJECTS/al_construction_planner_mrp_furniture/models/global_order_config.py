# -*- coding: utf-8 -*-
"""Configuración de la fabricación en bloque (paquete 1.26, M126-00, y 1.27,
M127-08): el interruptor por compañía y sus opciones, los nombres que lee la
planta y las familias de material."""
from odoo import api, fields, models

MODULE = 'al_construction_planner_mrp_furniture'
PLANT_MANAGER_GROUP = MODULE + '.group_plant_manager'

FAMILY_KINDS = [
    ('board', 'Tablero'),
    ('edge', 'Canto'),
    ('accessory', 'Accesorio'),
]


class ResCompany(models.Model):
    _inherit = 'res.company'

    # Paquete 1.27, M127-08: el interruptor de la orden global (1.26) es el de
    # toda la fabricación en bloque; mismo campo, otro rótulo.
    construction_global_order = fields.Boolean(
        string='Fabricación en bloque',
        help='Los requerimientos de fabricación de mobiliario se piden en bloque (un piso, un '
             'tipo de ambiente o una selección del plan), se analizan contra el plan y se '
             'producen por etapa con una sola orden de corte. Apagado, Manufactura trabaja como '
             'el estándar.')
    construction_block_analysis = fields.Boolean(
        string='Analizar y aprobar antes del corte', default=True,
        help='El jefe de planta de producción define el material real del requerimiento, lo '
             'compara con el plan y lo aprueba antes de pedir para corte.')
    # Paquete 1.29, M129-04.
    construction_no_stage_bom = fields.Selection([
        ('stop', 'Detener el pedido'),
        ('manual', 'Pedirlos a mano'),
    ], string='Muebles sin lista de fabricación por etapa', default='stop', required=True,
        help='Detener el pedido: un mueble sin lista de fabricación por etapa detiene el pedido '
             'para corte de todo el requerimiento. Pedirlos a mano: los demás se piden con su '
             'lista y el material de esos muebles se agrega a mano; quedan marcados «A mano».')
    construction_block_board = fields.Boolean(
        string='Tablero por etapa en Planificación de obra', default=True,
        help='Abastecimiento › Requerimientos de fabricación abre en un tablero por etapa '
             '(análisis, corte, despacho de piezas, armado, almacén e instalación).')


class ResConfigSettings(models.TransientModel):
    _inherit = 'res.config.settings'

    construction_global_order = fields.Boolean(
        related='company_id.construction_global_order', readonly=False)
    construction_block_analysis = fields.Boolean(
        related='company_id.construction_block_analysis', readonly=False)
    construction_block_board = fields.Boolean(
        related='company_id.construction_block_board', readonly=False)
    construction_no_stage_bom = fields.Selection(
        related='company_id.construction_no_stage_bom', readonly=False)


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
