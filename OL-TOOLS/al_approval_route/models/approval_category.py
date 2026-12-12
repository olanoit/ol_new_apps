# -*- coding: utf-8 -*-
from odoo import api, fields, models


class ApprovalCategory(models.Model):
    _inherit = 'approval.category'

    approval_type = fields.Selection(
        selection_add=[('route', 'Rutas de aprobación')])
    # Documento de la tabla de rutas para el que se creó el tipo.
    route_document_type = fields.Char(readonly=True, copy=False)
    route_managed = fields.Boolean(
        string='Usa rutas', compute='_compute_route_managed', search='_search_route_managed',
        help='Sus solicitudes nacen de un documento y sus aprobadores salen de la tabla de rutas.')

    @api.model
    def _route_approval_types(self):
        """Tipos de categoría que pueden usar las rutas."""
        return ['route']

    @api.depends('approval_type')
    def _compute_route_managed(self):
        types = self._route_approval_types()
        for category in self:
            category.route_managed = category.approval_type in types

    def _search_route_managed(self, operator, value):
        if operator != 'in':
            return NotImplemented
        types = self._route_approval_types()
        if set(value) == {True}:
            return [('approval_type', 'in', types)]
        if set(value) == {False}:
            return ['|', ('approval_type', '=', False), ('approval_type', 'not in', types)]
        return [(1, '=', 1)]

    @api.depends_context('uid')
    def _compute_request_to_validate_count(self):
        """La tarjeta cuenta lo mismo que el aviso de actividades: en los
        tipos con rutas, solo las solicitudes en que le toca el tramo vigente."""
        super()._compute_request_to_validate_count()
        managed = self.filtered('route_managed')
        counts = dict(self.env['approval.request']._read_group([
            ('category_id', 'in', managed.ids), ('construction_res_model', '!=', False),
            ('construction_my_turn', '=', True)], ['category_id'], ['__count']))
        manual = dict(self.env['approval.request']._read_group([
            ('category_id', 'in', managed.ids), ('construction_res_model', '=', False),
            ('request_status', '=', 'pending'), ('approver_ids.user_id', '=', self.env.uid),
        ], ['category_id'], ['__count']))
        for category in managed:
            category.request_to_validate_count = counts.get(category, 0) + manual.get(category, 0)

    @api.model
    def _approval_route_sequences(self):
        """{documento: secuencia de su tipo}: las tarjetas de los tipos con
        rutas van juntas, después de las nativas. Cada puente agrega la suya."""
        return {}

    @api.model
    def _approval_route_sync_sequences(self):
        """Al actualizar: secuencia de los tipos creados sin ella."""
        for document, sequence in self._approval_route_sequences().items():
            self.search([('route_document_type', '=', document),
                         ('sequence', 'in', (False, 0))]).sequence = sequence

    @api.model
    def _approval_route_category_vals(self, document_type, company):
        """Valores del tipo de aprobación de un documento. Cada puente pone
        los suyos (nombre, campos que pide)."""
        labels = dict(self.env['construction.approval.route']._fields[
            'document_type']._description_selection(self.env))
        return {
            'name': self.env._('Aprobación: %s', labels.get(document_type, document_type)),
            'approval_type': 'route',
            'route_document_type': document_type,
            'sequence': self._approval_route_sequences().get(document_type, 1000),
            'company_id': company.id,
            'has_product': 'optional',
            'has_reference': 'optional',
            'approval_minimum': 1,
        }

    @api.model
    def _approval_route_category(self, document_type, company):
        """Tipo de aprobación del documento en la compañía; se crea la
        primera vez."""
        # sudo: quien envía un documento no administra Aprobaciones.
        Category_sudo = self.sudo()
        category_sudo = Category_sudo.search([
            ('route_document_type', '=', document_type), ('company_id', '=', company.id)],
            order='id', limit=1)
        if not category_sudo:
            category_sudo = Category_sudo.create(
                self._approval_route_category_vals(document_type, company))
        return category_sudo.sudo(False)
