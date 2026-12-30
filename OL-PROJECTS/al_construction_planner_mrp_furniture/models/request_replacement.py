# -*- coding: utf-8 -*-
"""Paquete 1.36, M136-02: requerimiento de fabricación de tipo «Reposición».

Vuelve a fabricar muebles ya pedidos en la planta de las reposiciones. No se
enlaza al plan, así que nada lo mide contra él: el material empieza con lo que
el plan de la obra tiene para esos muebles y lo decide la planta. Los módulos
de la obra siguen siendo los del mueble original: no dicen dónde va el nuevo."""
from collections import defaultdict

from odoo import fields, models

from odoo.addons.al_construction_planner.models.construction_resource_plan import OPEN_STATES

from .plant_heads import STAGES


class ConstructionManufacturingRequest(models.Model):
    _inherit = 'construction.manufacturing.request'

    def _is_replacement(self):
        self.ensure_one()
        return self.request_type == 'replacement'

    def _split_values(self, spaces):
        return dict(super()._split_values(spaces), request_type=self.request_type,
                    reason_id=self.reason_id.id)

    def _merge_candidates(self):
        """Una reposición solo se junta con otra del mismo motivo."""
        return super()._merge_candidates().filtered(
            lambda r: r.request_type == self.request_type and r.reason_id == self.reason_id)

    # ------------------------------------------------------------------
    # Material y fecha
    # ------------------------------------------------------------------
    def _load_plan_material(self):
        replacements = self.filtered(lambda r: r._is_replacement())
        for request in replacements.filtered('is_global'):
            request._load_replacement_material()
        return super(ConstructionManufacturingRequest, self - replacements)._load_plan_material()

    def _load_replacement_material(self):
        # sudo: la planta no ve el plan y el material lo carga el sistema.
        lines_sudo = self.env['construction.resource.plan.line'].sudo().search([
            ('plan_id.project_id', '=', self.project_id.id), ('plan_id.state', 'in', OPEN_STATES),
            ('resource_type', '=', 'material'), ('product_id', '!=', False),
            ('space_task_id', 'in', self.space_task_ids.ids)])
        values = []
        for stage in STAGES:
            if self._stage_requested(stage) or self._stage_lines(stage):
                continue
            codes, totals = self._stage_codes(stage), defaultdict(float)
            for line in lines_sudo.filtered(lambda l, c=codes: l.stage in c):
                totals[line.product_id] += line._qty_to_product_uom(line.qty_planned)
            values += [{
                'request_id': self.id, 'stage': stage, 'product_id': product.id,
                'qty': self._compare_plan(product, qty)}
                for product, qty in totals.items() if qty]
        self.env['construction.manufacturing.request.material'].sudo().create(values)

    def _needed_date(self):
        """La que se pidió: las etapas de la obra son las del original."""
        if self._is_replacement():
            return fields.Datetime.context_timestamp(self, self.date).date()
        return super()._needed_date()

    # ------------------------------------------------------------------
    # Etiquetas
    # ------------------------------------------------------------------
    def _plan_status(self):
        return 'replacement' if self._is_replacement() else super()._plan_status()

    def _cut_consumption_text(self, need, plan):
        if self._is_replacement():
            return self.env._('%s planchas · reposición', self._decimal_text(need))
        return super()._cut_consumption_text(need, plan)

    def _board_site_stages(self):
        """Al recibirse en obra se cierra: el avance del ambiente es del
        mueble original."""
        stages = super()._board_site_stages()
        return stages.browse() if self._is_replacement() else stages

    def _board_card_values(self, mine):
        values = super()._board_card_values(mine)
        if values['board_content'] and self._is_replacement():
            values['board_content'] = ' · '.join(filter(None, [
                values['board_content'], self.sudo().reason_id.name]))
        return values

    # ------------------------------------------------------------------
    # Costo
    # ------------------------------------------------------------------
    def _replacement_cost_moves(self, order_sudo):
        """Las piezas que recibe el armado ya cuentan en el corte."""
        return super()._replacement_cost_moves(order_sudo).filtered(
            lambda m: m.construction_supply_stage != 'pieces')


class ConstructionManufacturingRequestUnit(models.Model):
    _inherit = 'construction.manufacturing.request.unit'

    def _site_modules(self):
        """El mueble repuesto lleva todos sus módulos, aunque los del original
        ya estén en la obra."""
        if self.request_id._is_replacement():
            return super()._module_tasks()
        return super()._site_modules()

    def _module_tasks(self):
        own = self.filtered(lambda u: not u.request_id._is_replacement())
        return super(ConstructionManufacturingRequestUnit, own)._module_tasks()


class ConstructionPlanProductionWizard(models.TransientModel):
    _inherit = 'construction.plan.production.wizard'

    def _prepare_request_values(self, lines):
        values = super()._prepare_request_values(lines)
        if self._is_replacement():
            # M136-05: el corte también va a la planta de la reposición.
            picking_type = self.picking_type_id or self._replacement_picking_type()
            values['cut_picking_type_id'] = picking_type.id
        return values
