# -*- coding: utf-8 -*-
"""Paquete 1.28, M128-11: en el árbol de recursos, los ambientes que ya están
en una orden de fabricación no anulada llevan «En OF»."""
from odoo import models


class ConstructionResourcePlan(models.Model):
    _inherit = 'construction.resource.plan'

    def _spaces_in_production(self, tasks):
        spaces = tasks.filtered(lambda t: t.construction_level == 'space')
        if not spaces:
            return spaces
        # sudo: el planificador ve la marca aunque no lea Fabricación; solo
        # se leen los ambientes de las órdenes.
        return self.env['mrp.production'].sudo().search([
            ('state', '!=', 'cancel'), ('construction_space_task_ids', 'in', spaces.ids),
        ]).construction_space_task_ids & spaces

    def _tree_node_marks(self, tasks):
        marks = super()._tree_node_marks(tasks)
        for space in self._spaces_in_production(tasks):
            marks.setdefault(space.id, []).append(self.env._('En OF'))
        return marks

    def _selection_marks_text(self, spaces):
        text = super()._selection_marks_text(spaces)
        count = len(self._spaces_in_production(spaces))
        if not count:
            return text
        mine = self.env._('1 ya en OF') if count == 1 else self.env._('%s ya en OF', count)
        return ' · '.join(filter(None, [text, mine]))
