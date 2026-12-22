# -*- coding: utf-8 -*-
"""Documento de una obra con sus tres responsables (paquete 23, CR-182). Va
antes que los documentos, que lo heredan."""
from odoo import api, fields, models


class ConstructionResponsiblesMixin(models.AbstractModel):
    """Documento de una obra: los tres responsables, tomados de su obra.
    Con la forma de trabajo de la obra, el residente es quien la ejecuta y el
    coordinador, quien coordina."""
    _name = 'construction.responsibles.mixin'
    _description = 'Documento con los responsables de su obra'

    project_id = fields.Many2one('project.project')
    construction_resident_id = fields.Many2one(
        related='project_id.construction_executor_id', string='Residente de obra',
        store=True, index='btree_not_null')
    # Conserva el nombre técnico: lo usan las reglas de aprobación.
    project_manager_id = fields.Many2one(
        related='project_id.construction_coordination_id', string='Coordinador de obra', store=True, index=True)
    construction_operations_manager_id = fields.Many2one(
        related='project_id.construction_operations_manager_id',
        string='Gerente de operaciones', store=True, index='btree_not_null')


class ConstructionSiteDocumentMixin(models.AbstractModel):
    """Documento de otra aplicación que puede ser de una obra, de varias o de
    ninguna (orden de compra, traslado, fondo). Con una sola obra lleva a sus
    responsables; con varias dice «Varias obras»."""
    _name = 'construction.site.document.mixin'
    _description = 'Documento de otra aplicación con su obra'

    construction_site_id = fields.Many2one(
        'project.project', string='Obra del documento', store=True, index='btree_not_null',
        compute='_compute_construction_site_id', compute_sudo=True)
    construction_site_label = fields.Char(
        string='Obra o varias', store=True, compute='_compute_construction_site_id',
        compute_sudo=True)
    construction_resident_id = fields.Many2one(
        related='construction_site_id.construction_executor_id', string='Residente de obra',
        store=True, index='btree_not_null')
    construction_coordinator_id = fields.Many2one(
        related='construction_site_id.construction_coordination_id', string='Coordinador de obra',
        store=True, index='btree_not_null')
    construction_operations_manager_id = fields.Many2one(
        related='construction_site_id.construction_operations_manager_id',
        string='Gerente de operaciones', store=True, index='btree_not_null')

    @api.model
    def _construction_site_depends(self):
        """Gancho: de qué campos sale la obra."""
        return []

    def _construction_document_sites(self):
        """Gancho: las obras del documento."""
        self.ensure_one()
        return self.env['project.project']

    @api.depends(lambda self: self._construction_site_depends())
    def _compute_construction_site_id(self):
        for record in self:
            sites = record._construction_document_sites().filtered('is_construction_site')
            record.construction_site_id = sites if len(sites) == 1 else False
            record.construction_site_label = self.env._('Varias obras') if len(sites) > 1 \
                else sites.display_name or False
