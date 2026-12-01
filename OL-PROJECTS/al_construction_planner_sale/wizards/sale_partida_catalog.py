# -*- coding: utf-8 -*-
"""Catálogo de partidas en la venta (paquete 10 de CREVAL, CR-84, punto 10).

La línea de la cotización guarda la partida del catálogo y el ítem en campos
propios; la descripción para el cliente va en ``name``. El campo de texto
``construction_partida`` (la partida de venta de mobiliario) no cambia de
significado ni de contenido."""
from odoo import api, fields, models
from odoo.exceptions import UserError


class SaleOrderLine(models.Model):
    _inherit = 'sale.order.line'

    construction_catalog_partida_id = fields.Many2one(
        'construction.partida', string='Partida del catálogo', index='btree_not_null',
        copy=True, help='La partida del catálogo de esta línea (paquete 10, CR-84). La '
                        'descripción para el cliente es la de la línea.')
    construction_catalog_match = fields.Selection(
        [('exact', 'Exacta'), ('alias', 'Por alias'), ('similar', 'Parecida'),
         ('none', 'Sin coincidencia'), ('proposed', 'Propuesta')],
        string='Coincidencia', copy=False, readonly=True)


class SaleOrder(models.Model):
    _inherit = 'sale.order'

    def _construction_partida_values(self, line, project, own_recipes):
        """La tarea de la partida hereda la partida del catálogo y el ítem."""
        values = super()._construction_partida_values(line, project, own_recipes)
        if line.construction_catalog_partida_id:
            values['construction_partida_id'] = line.construction_catalog_partida_id.id
        if line.construction_budget_item:
            values['construction_item'] = line.construction_budget_item
        return values

    def _construction_catalog_pending(self):
        """Partidas de la venta que siguen propuestas (CR-84, punto 7.5)."""
        self.ensure_one()
        return self.order_line.construction_catalog_partida_id.filtered(
            lambda p: p.state == 'proposed')

    def _construction_check_catalog_pending(self):
        """«Traer la venta» espera a que se resuelvan las partidas propuestas."""
        for order in self:
            pending = order._construction_catalog_pending()
            if pending:
                raise UserError('\n'.join(
                    [self.env._('La venta tiene partidas propuestas sin resolver:')]
                    + [self.env._('Partida propuesta pendiente: %s', p.name) for p in pending]))


class ConstructionPartida(models.Model):
    _inherit = 'construction.partida'

    sale_line_ids = fields.One2many('sale.order.line', 'construction_catalog_partida_id',
                                    string='Líneas de cotización')

    def _construction_replace_with(self, target):
        """Al unir una propuesta, las líneas de cotización pasan a ``target``."""
        log = super()._construction_replace_with(target)
        lines = self.env['sale.order.line'].sudo().search(
            [('construction_catalog_partida_id', 'in', self.ids)])
        self._construction_log_moved(lines, 'construction_catalog_partida_id')
        lines.write({'construction_catalog_partida_id': target.id})
        return log


class ProjectTask(models.Model):
    _inherit = 'project.task'

    construction_out_of_sale = fields.Boolean(
        string='Fuera de la venta', copy=False,
        help='Partida que la obra agregó en la hoja de planificación y no estaba en la venta '
             '(paquete 10, CR-84, punto 11.5). Aparece en la asignación de la venta a las '
             'partidas.')
