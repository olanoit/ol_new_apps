# -*- coding: utf-8 -*-
"""Paquete 1.27, M127-07, punto 4: el requerimiento recuerda los tipos de
ambiente con que se pidió («Cocinas»), para su título («LAMBAYEQUE · Piso 2 ·
Cocinas») y el tablero. Si se pidió todo, no se agrega nada."""
from odoo import api, fields, models

from odoo.addons.al_construction_planner.models.common import plural_label


class ConstructionManufacturingRequest(models.Model):
    _inherit = 'construction.manufacturing.request'

    space_type_keys = fields.Char(
        string='Tipos pedidos (claves)', readonly=True, copy=False,
        help='Los tipos de ambiente del filtro del árbol de recursos al pedir.')
    space_type_label = fields.Char(
        string='Tipos de ambiente', readonly=True, copy=False,
        help='Los tipos de ambiente con que se pidió; vacío si se pidió todo.')

    @api.depends('space_type_label')
    def _compute_display_name(self):
        return super()._compute_display_name()

    def _construction_title_suffix(self):
        return self.space_type_label or super()._construction_title_suffix()

    def _title(self):
        return ' · '.join(filter(None, [super()._title(), self.space_type_label]))

    @api.model
    def _space_type_values(self, spaces, keys):
        """Claves y nombre en plural de los tipos pedidos que tienen los
        ambientes del requerimiento."""
        if not keys:
            return {}
        types = spaces._construction_space_types()
        labels = []
        for key in keys:
            label = next((name for k, name in types.values() if k == key), False)
            if label:
                labels.append(plural_label(label))
        if not labels:
            return {}
        return {'space_type_keys': ','.join(keys), 'space_type_label': ', '.join(labels)}


class ConstructionPlanProductionWizard(models.TransientModel):
    _inherit = 'construction.plan.production.wizard'

    def _prepare_request_values(self, lines):
        values = super()._prepare_request_values(lines)
        keys = [str(key) for key in
                self.env.context.get('construction_selection_space_types') or []]
        values.update(self.env['construction.manufacturing.request']._space_type_values(
            lines.space_task_ids, keys))
        return values
