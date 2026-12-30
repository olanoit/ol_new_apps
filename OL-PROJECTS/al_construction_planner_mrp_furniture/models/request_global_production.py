# -*- coding: utf-8 -*-
"""La orden de corte global en Fabricación (paquete 1.26, M126-03).

Su salida principal es la de mayor costo y las demás son subproductos: los
paquetes de piezas (o muebles de solo corte) que ya existen, sin producto
ficticio. Cada salida toma el costo de la partida del plan de sus muebles; la
diferencia con lo consumido queda en el requerimiento."""
from collections import defaultdict

from odoo import fields, models
from odoo.exceptions import UserError

# Marca del servidor: el cliente no puede mandarla.
REQUEST_CONFIRM = object()
# El exceso de la orden de armado ya se controló en el requerimiento (1.31).
ASSEMBLY_PREAPPROVED = object()


class MrpProduction(models.Model):
    _inherit = 'mrp.production'

    construction_is_global_cut = fields.Boolean(
        string='Orden de corte global', readonly=True, copy=False)
    construction_absorbed_by_id = fields.Many2one(
        'mrp.production', string='Reemplazada por', readonly=True, copy=False,
        index='btree_not_null', help='La orden de corte global que la reemplaza.')

    def _construction_order_stages(self):
        self.ensure_one()
        if self.construction_is_global_cut or self.construction_is_complement:
            return self.construction_mrp_request_id._stage_codes('cut')
        return super()._construction_order_stages()

    def _construction_cut_starts_with_excess(self):
        self.ensure_one()
        return bool(self.construction_is_global_cut or self.construction_is_complement) \
            or super()._construction_cut_starts_with_excess()

    def _construction_is_intermediate(self, move):
        if self.construction_is_global_cut or self.construction_is_complement:
            return False
        if move.construction_supply_stage == 'pieces':
            return True
        return super()._construction_is_intermediate(move)

    def _construction_get_excess(self):
        """Paquete 1.31, M131-02: al confirmar el armado desde el
        requerimiento, el exceso ya se comparó en total; la parte de una orden
        no lo vuelve a detener."""
        if self.env.context.get('construction_assembly_preapproved') is ASSEMBLY_PREAPPROVED \
                and self.construction_mrp_request_id.is_global \
                and not (self.construction_is_global_cut or self.construction_is_complement):
            return []
        return super()._construction_get_excess()

    def _construction_global_excess_pending(self):
        self.ensure_one()
        if self.construction_exceed_state != 'exceeded':
            return False
        if not self.construction_is_global_cut:
            # Paquete 1.36, M136-03: el complementario no espera a la jefatura.
            return False
        # Paquete 1.27, M127-05: con «Solo alerta» no se espera aprobación,
        # tampoco con el motor de Aprobaciones.
        return self.sudo().construction_plan_id._exceed_policy_for('production') == 'approval'

    def action_confirm(self):
        if self.env.context.get('construction_request_confirm') is not REQUEST_CONFIRM:
            loose = self.filtered(
                lambda p: p.state == 'draft' and p.construction_mrp_request_id.is_global)
            if loose:
                raise UserError(self.env._(
                    '%(orders)s: se confirma con el pedido de material del requerimiento '
                    '%(request)s.', orders=', '.join(loose.mapped('name')),
                    request=', '.join(loose.construction_mrp_request_id.mapped('name'))))
        return super().action_confirm()

    def button_mark_done(self):
        for production in self:
            if production._construction_global_excess_pending():
                raise UserError(self.env._(
                    'El exceso de %s espera la aprobación de la jefatura. Cuando la apruebe, '
                    'podrás terminar.', ', '.join(
                        product.construction_plant_name or product.name
                        for product, *_rest in production.sudo()._construction_get_excess())))
        cuts = self.filtered(
            lambda p: p.construction_is_global_cut and p.state not in ('done', 'cancel'))
        res = super().button_mark_done()
        for cut_sudo in cuts.filtered(lambda p: p.state == 'done').sudo():
            # También cuando se cierra desde su vista nativa.
            cut_sudo.construction_mrp_request_id._after_cut(cut_sudo)
        return res

    def _cal_price(self, consumed_moves):
        res = super()._cal_price(consumed_moves)
        if self.construction_is_complement:
            prices = self._construction_fixed_prices(consumed_moves)
        elif not self.construction_is_global_cut:
            return res
        outputs = self.move_finished_ids.filtered(
            lambda m: m.state not in ('done', 'cancel') and not m.construction_fixed_cost
            and m.product_uom.compare(m.quantity, 0) > 0)
        quantities = defaultdict(float)
        for move in outputs:
            quantities[move.product_id] += move.product_uom._compute_quantity(
                move.quantity, move.product_id.uom_id)
        if self.construction_is_global_cut:
            request_sudo = self.construction_mrp_request_id.sudo()
            if request_sudo._piece_mode():
                # El costo por pieza lo da al_mrp_piece_costing: solo se suma.
                request_sudo._store_piece_costs(outputs)
                return res
            prices = request_sudo._store_cut_costs(self, consumed_moves, outputs)
        for move in outputs:
            product = move.product_id
            if product.cost_method in ('fifo', 'average') and product in prices \
                    and quantities[product]:
                move.price_unit = prices[product] / quantities[product]
        return res
