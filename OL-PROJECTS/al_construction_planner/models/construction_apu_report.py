# -*- coding: utf-8 -*-
"""Datos del análisis de precios unitarios impreso (paquete 22 de CREVAL,
CR-174). El grupo de cada recurso sale de su comportamiento."""
from odoo import models

from .construction_recipe_calc import PCT_METHODS

# (comportamientos del recurso, título del grupo), en el orden del documento.
APU_GROUPS = [
    (('labor',), 'Mano de obra'),
    (('material', 'production'), 'Materiales'),
    (('equipment',), 'Equipos y herramientas'),
    (('contract', 'service'), 'Subcontratas y servicios'),
]


class ConstructionExecutionTemplate(models.Model):
    _inherit = 'construction.execution.template'

    def _construction_apu_productivity(self):
        """Rendimiento por día de la receta: el de su mano de obra o, sin ella,
        el del primer recurso que lo tenga."""
        self.ensure_one()
        lines = self.line_ids.filtered(lambda l: l.productivity > 0)
        labor = lines.filtered(lambda l: l.resource_type == 'labor')
        return (labor or lines)[:1].productivity

    def _construction_apu_sheet(self, unit_cost=None, **values):
        """Hoja del análisis de una partida.

        :param unit_cost: costo unitario de la cotización; sin él, el de la
            receta.
        :param values: datos de la partida que reemplazan los de la receta
            (ítem, nombre, títulos, unidad, obra)."""
        self.ensure_one()
        currency = self.currency_id
        groups = []
        for behaviors, label in APU_GROUPS:
            # El % del costo directo de un grupo de partidas no tiene monto en
            # la receta: va en la nota del pie.
            lines = self.line_ids.filtered(
                lambda l, b=behaviors: l.resource_type in b and l.calc_method != 'pct_group')
            if lines:
                groups.append({
                    'name': label,
                    'rows': [line._construction_apu_row() for line in lines],
                    # La receta redondea una sola vez, la suma (CR-03).
                    'subtotal': currency.round(sum(lines.mapped('amount_unit')))})
        recipe_cost = self.amount_unit
        cost = recipe_cost if unit_cost is None else unit_cost
        return dict({
            'item': self.code, 'name': self.name, 'titles': '', 'uom': self.uom_id.name,
            'project': self.project_id, 'currency': currency,
            'productivity': self._construction_apu_productivity(),
            'groups': groups, 'unit_cost': currency.round(cost),
            'note': self.amount_pct_note,
            'differs': bool(currency.compare_amounts(cost, recipe_cost)),
        }, **values)


class ConstructionExecutionTemplateLine(models.Model):
    _inherit = 'construction.execution.template.line'

    def _construction_apu_row(self):
        self.ensure_one()
        name = (self.activity_id or self.product_id).name or self.note or \
            self.resource_type_id.name or ''
        if self.is_client_supply:
            name = self.env._('%s (suministro del cliente)', name)
        if self.calc_method in PCT_METHODS:
            return {'name': name, 'uom': self.env._('% MO'), 'crew': 0.0, 'qty': self.calc_pct,
                    'price': self._construction_labor_base(), 'amount': self.amount_unit}
        price = self.price_unit or self._construction_default_cost()
        return {
            'name': name, 'uom': self.product_uom_id.name,
            # «Personas» nace en 1: solo dice algo con el rendimiento.
            'crew': self.crew_size if self.productivity else 0.0,
            'qty': self.qty, 'price': self._construction_to_company(price),
            'amount': self.amount_unit}
