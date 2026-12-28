# -*- coding: utf-8 -*-
"""Paquete 12 de CREVAL, CR-101: los nodos de nivel de la obra no heredan su
línea de venta.

Odoo (sale_project) da a una tarea sin línea de venta la de su padre o la del
proyecto. En una obra que nace de sus partidas (paquete 11, CR-99) el
proyecto lleva como «Línea de venta» la primera partida, y los nodos de nivel
(especialidad, sub-especialidad…) la heredaban: el envío del libro los tomaba
por esa partida. Un nodo de nivel que no lleva APU ni cuelga de uno no hereda;
la partida recibe la suya al enviar, y sus subpartidas la heredan de ella."""
from odoo import api, models


class ProjectTask(models.Model):
    _inherit = 'project.task'

    def _construction_is_level_node(self):
        """Nodo que solo agrupa: tiene nivel de plantilla, no lleva APU y
        ninguno de sus padres lo lleva."""
        self.ensure_one()
        if not self.construction_level_line_id or self.construction_has_apu \
                or self._construction_is_own_partida():
            return False
        node, seen = self.parent_id, set()
        while node and node.id not in seen:
            seen.add(node.id)
            if node.construction_has_apu:
                return False
            node = node.parent_id
        return True

    def _construction_is_own_partida(self):
        """¿Es la partida de su línea de venta? Dividida en subpartidas ya no
        lleva el APU (paquete 24 de CREVAL, CR-186), y sigue siendo ella."""
        item = self.sale_line_id.construction_budget_item
        return bool(item) and item == self.construction_item

    def _construction_is_outside(self):
        """¿Está fuera de la venta, ella o la partida de la que cuelga?"""
        node, seen = self, set()
        while node and node.id not in seen:
            if node.construction_out_of_sale:
                return True
            seen.add(node.id)
            node = node.parent_id
        return False

    def _construction_file_partidas(self):
        """Dividida en subpartidas, la partida vendida ya no lleva el APU
        (paquete 24, CR-186), y sigue siendo una partida."""
        # sudo: quien planifica puede no leer ventas; solo se mira si es suya.
        return super()._construction_file_partidas() | self.filtered(
            lambda t: t.construction_level and (
                t.construction_out_of_sale or t.sudo()._construction_is_own_partida()))

    def _construction_schedule_origins(self):
        result = super()._construction_schedule_origins()
        for task in self:
            if result[task.id] == 'sold' and task.construction_out_of_sale:
                result[task.id] = 'outside'
        return result

    def _construction_clear_level_sale_line(self):
        """CR-101: el nodo de nivel de una obra cargada antes del paquete 12
        suelta la línea de venta que heredó del proyecto."""
        for task in self.filtered('sale_line_id'):
            if task._construction_is_level_node():
                task.sale_line_id = False

    @api.depends('sale_line_id.product_uom_id')
    def _compute_construction_driver_uom_id(self):
        super()._compute_construction_driver_uom_id()
        for task in self.filtered(lambda t: not t.construction_driver_uom_id):
            # Dividida en subpartidas, la partida se mide en la unidad en que
            # se vendió (paquete 24, CR-187): su avance es el de las suyas.
            if task._construction_is_own_partida():
                task.construction_driver_uom_id = task.sale_line_id.product_uom_id

    def _construction_control_items(self):
        """Ítems de la hoja a los que va el costo de la tarea en CONTROL: el
        suyo, el de las subpartidas de las que cuelga y el de su partida, de la
        venta o fuera de ella (paquete 24 de CREVAL, CR-187)."""
        self.ensure_one()
        items, node, seen = [], self, set()
        while node and node.id not in seen:
            seen.add(node.id)
            if node.construction_level == 'space' or node.construction_out_of_sale:
                item = node.sale_line_id.construction_budget_item or node.construction_item
                return set(items + [item]) - {False, ''}
            items.append(node.construction_item)
            node = node.parent_id
        # Un árbol sin nivel de partida: la línea de venta más cercana.
        node = self
        while node and not node.sale_line_id:
            node = node.parent_id
        return {node.sale_line_id.construction_budget_item} - {False, ''}

    @api.depends('construction_has_apu', 'construction_level_line_id', 'construction_schedule_row')
    def _compute_sale_line(self):
        # Una actividad lleva solo tiempo (paquete 30, CR-222): lo vendido es su
        # partida.
        # Una partida fuera de la venta y las suyas no toman la línea de la
        # obra: entrarían a la valorización (paquete 24, CR-188).
        level_nodes = self.filtered(lambda t: not t.sale_line_id and (
            t.construction_schedule_row or t._construction_is_level_node()
            or t._construction_is_outside()))
        super(ProjectTask, self - level_nodes)._compute_sale_line()
        level_nodes.sale_line_id = False

    @api.model
    def _construction_partida_by_line(self, project, lines):
        """Nodo de la partida de cada línea de venta de la obra.

        Una subpartida hereda la línea de venta de su partida (Proyectos): la
        partida es la tarea más alta entre las que llevan esa línea. CR-101,
        punto 3: si alguna lleva APU, solo cuentan esas, para que un nodo de
        nivel con la línea (obras cargadas antes del paquete 12) no se tome
        por la partida."""
        tasks = self.search([('project_id', '=', project.id),
                             ('sale_line_id', 'in', lines.ids)], order='id')
        by_line = {}
        for line in lines:
            pool = tasks.filtered(lambda t: t.sale_line_id == line)
            pool = pool.filtered(lambda t: t._construction_is_own_partida()) \
                or pool.filtered('construction_has_apu') or pool
            top = pool.filtered(lambda t: t.parent_id not in pool)
            if top:
                by_line[line] = top[0]
        return by_line
