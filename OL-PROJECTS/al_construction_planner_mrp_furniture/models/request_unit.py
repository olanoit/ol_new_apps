# -*- coding: utf-8 -*-
"""Mueble del requerimiento (paquete 1.26, M126-06 a M126-11): dónde están sus
piezas, quién lo arma y cuánto costó su corte. El stock lo llevan los
documentos nativos; esto dice a qué mueble corresponde cada paso."""
from odoo import api, fields, models

UNIT_STATES = [
    ('waiting', 'Por cortar'),
    ('cut', 'Cortado, por recibir'),
    ('received', 'En piezas cortadas'),
    ('dispatched', 'En camino'),
    ('incomplete', 'Piezas incompletas'),
    ('damaged', 'Piezas dañadas'),
    ('arrived', 'Listo para armar'),
    ('assembling', 'Armando'),
    ('assembled', 'Armado'),
    ('packed', 'Por dar conformidad'),
    ('stock', 'Listo para despacho'),
    ('to_site', 'En camino a obra'),
    ('site', 'En obra'),
]
COST_RULES = [
    ('plan', 'Por partida del plan'),
    ('equal', 'Partes iguales'),
    ('area', 'Por área de sus piezas'),
    ('piece', 'Por pieza'),
]


class ConstructionManufacturingRequestUnit(models.Model):
    _name = 'construction.manufacturing.request.unit'
    _description = 'Mueble del requerimiento de fabricación'
    _order = 'request_id, id'

    request_id = fields.Many2one(
        'construction.manufacturing.request', string='Requerimiento', required=True,
        ondelete='cascade', index=True)
    company_id = fields.Many2one(related='request_id.company_id', store=True, index=True)
    project_id = fields.Many2one(related='request_id.project_id', store=True, string='Obra')
    currency_id = fields.Many2one(related='company_id.currency_id', string='Moneda')
    task_id = fields.Many2one('project.task', string='Mueble', required=True, index=True)
    name = fields.Char(string='Nombre', compute='_compute_name')
    production_id = fields.Many2one(
        'mrp.production', string='Orden', help='La de armado o, en solo corte, la reemplazada.')
    needs_assembly = fields.Boolean(string='Se arma')
    state = fields.Selection(UNIT_STATES, string='Estado', default='waiting', required=True)
    package_count = fields.Integer(string='Bultos')
    counted_count = fields.Integer(string='Bultos contados')
    destination = fields.Selection(
        [('assembly', 'Armado'), ('site', 'Obra')], string='Destino')
    out_picking_id = fields.Many2one('stock.picking', string='Salida')
    in_move_id = fields.Many2one('stock.move', string='Recepción (solo corte)')
    base_dispatched = fields.Boolean(string='Piezas despachadas')
    base_consumed = fields.Boolean(string='Piezas en producción')
    incident_note = fields.Text(string='Incidencia')
    incident_attachment_id = fields.Many2one('ir.attachment', string='Foto')
    assembly_start = fields.Datetime(string='Armando desde')
    assembly_minutes = fields.Float(string='Minutos de armado')
    cost_rule = fields.Selection(COST_RULES, string='Regla de costo')
    area_m2 = fields.Float(string='Área de piezas (m²)', digits=(16, 3))
    edge_m = fields.Float(string='Canto (m)', digits=(16, 2))
    cost_share = fields.Float(string='Participación (%)', digits=(16, 2))
    cost = fields.Monetary(string='Costo del corte', currency_field='currency_id')
    cost_complement = fields.Monetary(
        string='Complementarios', currency_field='currency_id')

    _one_per_task = models.UniqueIndex('(request_id, task_id)',
                                       'El mueble ya está en el requerimiento.')

    def _pieces_complete(self):
        """Llegaron todas sus piezas: se arma o, en solo corte, sigue al
        packing de muebles (M134-04, punto 5)."""
        for unit in self:
            unit.state = 'arrived' if unit.needs_assembly else unit._state_packed()

    def _state_packed(self):
        """Embalado: espera la conformidad del almacén, si la compañía la pide."""
        self.ensure_one()
        return 'packed' if self.company_id.construction_finished_conformity else 'stock'

    @api.depends('task_id')
    def _compute_name(self):
        for unit in self:
            # Solo nombres: la planta puede no leer las tareas de la obra.
            task_sudo = unit.task_id.sudo()
            unit.name = ' · '.join(filter(None, [
                task_sudo.name, task_sudo.construction_apartment_task_id.name]))


class ConstructionManufacturingRequestEvent(models.Model):
    """Línea de tiempo del requerimiento (M126-11)."""
    _name = 'construction.manufacturing.request.event'
    _description = 'Evento del requerimiento de fabricación'
    _order = 'date, id'

    request_id = fields.Many2one(
        'construction.manufacturing.request', string='Requerimiento', required=True,
        ondelete='cascade', index=True)
    company_id = fields.Many2one(related='request_id.company_id', store=True, index=True)
    name = fields.Char(string='Evento', required=True)
    detail = fields.Char(string='Detalle')
    role = fields.Char(string='Rol')
    date = fields.Datetime(string='Fecha', default=fields.Datetime.now, required=True)
    user_id = fields.Many2one('res.users', string='Usuario', default=lambda self: self.env.user)
    # Paquete 1.28, M128-08: el versus del momento («ver detalle»).
    rows = fields.Json(string='Materiales del momento', readonly=True)


class ResCompany(models.Model):
    _inherit = 'res.company'

    construction_urgent_picking_type_id = fields.Many2one(
        'stock.picking.type', string='Planta de urgencias',
        domain="[('code', '=', 'mrp_operation'), ('company_id', '=', id)]",
        help='Donde se corta la reposición de una pieza dañada. Vacío: la planta de corte.')


class ResConfigSettings(models.TransientModel):
    _inherit = 'res.config.settings'

    construction_urgent_picking_type_id = fields.Many2one(
        related='company_id.construction_urgent_picking_type_id', readonly=False,
        domain="[('code', '=', 'mrp_operation'), ('company_id', '=', company_id)]")


class StockWarehouse(models.Model):
    _inherit = 'stock.warehouse'

    construction_pieces_keeper_id = fields.Many2one(
        'res.users', string='Almacenero de productos intermedios',
        domain=[('share', '=', False)],
        help='Recibe el aviso «Recibir piezas» al terminar el corte. Vacío: el almacenero.')
