# -*- coding: utf-8 -*-
from odoo import fields, models


class ResCompany(models.Model):
    _inherit = 'res.company'

    sale_approval_category_id = fields.Many2one(
        'approval.category', string='Categoría de aprobación de ventas',
        help='Categoría de Aprobaciones con la que se piden las aprobaciones de las '
             'órdenes de venta.')
    # Paquete 1.23, M123-13: apagado por defecto.
    sale_approval_hide_confirm = fields.Boolean(
        string='Mostrar Confirmar solo con la venta aprobada',
        help='La orden que necesita aprobación muestra «Confirmar» recién cuando su solicitud '
             'está aprobada. El bloqueo al confirmar no cambia.')
