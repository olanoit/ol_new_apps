# -*- coding: utf-8 -*-
"""Documento de una obra con sus tres responsables (paquete 23, CR-182). Va
antes que los documentos, que lo heredan."""
from odoo import fields, models


class ConstructionResponsiblesMixin(models.AbstractModel):
    """Documento de una obra: los tres responsables, tomados de su obra."""
    _name = 'construction.responsibles.mixin'
    _description = 'Documento con los responsables de su obra'

    project_id = fields.Many2one('project.project')
    construction_resident_id = fields.Many2one(
        related='project_id.construction_resident_id', string='Residente de obra',
        store=True, index='btree_not_null')
    # Conserva el nombre técnico: lo usan las reglas de aprobación.
    project_manager_id = fields.Many2one(
        related='project_id.user_id', string='Coordinador de obra', store=True, index=True)
    construction_operations_manager_id = fields.Many2one(
        related='project_id.construction_operations_manager_id',
        string='Gerente de operaciones', store=True, index='btree_not_null')
