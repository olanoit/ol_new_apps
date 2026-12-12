# -*- coding: utf-8 -*-
from odoo import fields, models

APPROVAL_ENGINES = [
    ('tier', 'Validación por niveles'),
    ('approvals', 'Aplicación Aprobaciones'),
]


class ResCompany(models.Model):
    _inherit = 'res.company'

    # Se pasa a Aprobaciones en Ajustes, por compañía: instalar el módulo no
    # cambia el flujo de quien ya aprueba de otra forma. El nombre técnico es
    # el del planificador de obra, de donde viene (lo lee el portal de obra).
    construction_approval_engine = fields.Selection(
        APPROVAL_ENGINES, string='Motor de aprobación', required=True, default='tier',
        help='Con Aprobaciones, cada envío sigue la tabla de rutas. Con la validación por '
             'niveles, cada documento conserva su aprobación propia. Lo enviado con el otro '
             'motor termina con su flujo.')
