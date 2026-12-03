# -*- coding: utf-8 -*-
"""Material del requerimiento por etapa (paquete 1.26, M126-01 y M126-02).

Con plan, el bloque del piso (``task_id`` vacío) empieza con la suma del plan
de los ambientes. Sin plan, el material se carga en cualquier nivel del árbol.
Las líneas las escribe el requerimiento, después de comprobar quién y cuándo."""
from odoo import fields, models

REQUEST_STAGES = [('cut', 'Para corte'), ('assembly', 'Para armado')]


class ConstructionManufacturingRequestMaterial(models.Model):
    _name = 'construction.manufacturing.request.material'
    _description = 'Material del requerimiento de fabricación'
    _order = 'request_id, stage, id'

    request_id = fields.Many2one(
        'construction.manufacturing.request', string='Requerimiento', required=True,
        ondelete='cascade', index=True)
    company_id = fields.Many2one(related='request_id.company_id', store=True, index=True)
    stage = fields.Selection(REQUEST_STAGES, string='Etapa', required=True)
    task_id = fields.Many2one(
        'project.task', string='Nivel', index='btree_not_null',
        help='Vacío: todo el requerimiento.')
    product_id = fields.Many2one('product.product', string='Material', required=True)
    product_uom_id = fields.Many2one(related='product_id.uom_id', string='Unidad')
    qty = fields.Float(string='Pedido', digits='Product Unit', required=True)
    qty_plan = fields.Float(string='Plan', digits='Product Unit')

    _one_by_level = models.UniqueIndex(
        '(request_id, stage, COALESCE(task_id, 0), product_id)',
        'El material ya está cargado en ese nivel.')


class ConstructionManufacturingRequestContract(models.Model):
    """Documento de armado por contrata (M126-04, punto 3): qué muebles arma
    cada contrata del requerimiento."""
    _name = 'construction.manufacturing.request.contract'
    _description = 'Armado por contrata del requerimiento'
    _order = 'request_id, id'

    request_id = fields.Many2one(
        'construction.manufacturing.request', string='Requerimiento', required=True,
        ondelete='cascade', index=True)
    company_id = fields.Many2one(related='request_id.company_id', store=True, index=True)
    partner_id = fields.Many2one('res.partner', string='Contrata', required=True)
    space_task_ids = fields.Many2many(
        'project.task', 'construction_mrp_request_contract_space_rel', 'contract_id', 'task_id',
        string='Muebles')
