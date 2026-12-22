# -*- coding: utf-8 -*-
"""Documentos y tipos de cambio del planificador en la tabla de rutas.

La tabla es del módulo genérico ``al_approval_route`` (paquete 1.32, M132-02);
aquí queda lo que es de obra: sus documentos, los cambios de material y de
cantidad, y el coordinador de obra como seguidor."""
from odoo import api, fields, models

CHANGE_TYPES = [
    ('all', 'Todo el documento'),
    ('material', 'Cambio de material'),
    ('quantity', 'Cambio de cantidad'),
]


class ConstructionApprovalRoute(models.Model):
    _inherit = 'construction.approval.route'

    document_type = fields.Selection(
        selection_add=[
            ('plan', 'Plan de recursos'),
            ('material_request', 'Requerimiento de obra'),
            # Paquete 1.30, M130-02: operar la obra con menos partes exigidas.
            ('operation', 'Operación de la obra'),
            # Paquete 1.32, M132-06.
            ('measurement', 'Metrado'),
            # Paquete 23 de CREVAL, CR-183.
            ('internal_request', 'Requerimiento interno'),
            ('purchase_request', 'Requerimiento de compra masiva'),
        ],
        ondelete={'plan': 'cascade', 'material_request': 'cascade', 'operation': 'cascade',
                  'measurement': 'cascade', 'internal_request': 'cascade',
                  'purchase_request': 'cascade'})
    change_type = fields.Selection(
        selection_add=[item for item in CHANGE_TYPES if item[0] != 'all'],
        ondelete={'material': 'cascade', 'quantity': 'cascade'},
        help='Todo el documento: aplica a cualquier envío (por ejemplo, el plan). Cambio de '
             'material: un material que no está en el plan o lo reemplaza. Cambio de cantidad: '
             'más de lo que queda en el plan.')
    notify_project_manager = fields.Boolean(
        string='Coordinador de obra como seguidor', default=True,
        help='El responsable de la obra sigue la solicitud y el documento.')

    @api.model
    def _construction_document_changes(self):
        """{documento del planificador: tipos de cambio que admite}; cada
        puente agrega los suyos. Estos documentos usan «Aprobación de obra»."""
        return {
            'plan': ('all',),
            'material_request': ('all', 'material', 'quantity'),
            'operation': ('all',),
            'measurement': ('all',),
            'internal_request': ('all',),
            'purchase_request': ('all',),
        }

    @api.model
    def _approval_change_types(self):
        return {**super()._approval_change_types(), **self._construction_document_changes()}

    def _construction_follower_partners(self, record):
        partners = super()._construction_follower_partners(record)
        if hasattr(record, '_construction_project'):
            project = record._construction_project()
            if project.construction_coordination_id and any(self.mapped('notify_project_manager')):
                partners |= project.construction_coordination_id.partner_id
        return partners
