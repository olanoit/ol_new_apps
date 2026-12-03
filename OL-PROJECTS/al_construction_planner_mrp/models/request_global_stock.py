# -*- coding: utf-8 -*-
"""Movimientos y reglas de la orden global (paquete 1.26, M126-03 y M126-04).

El componente de cada orden de armado guarda su parte del pedido («corte»,
«piezas» o «armado») y, mientras esa parte no se pide, no se abastece. La
parte viaja por las reglas nativas: los traslados de un requerimiento con
orden global se agrupan en uno por parte y, cuando la cadena llega a la regla
de fabricación, las piezas las entrega la orden global en vez de una orden de
corte nueva. El código sale enseguida en lo que no lleva la marca."""
from odoo import Command, api, fields, models

SUPPLY_STAGES = [('cut', 'Material de corte'), ('pieces', 'Piezas'),
                 ('assembly', 'Accesorios de armado')]


class StockMove(models.Model):
    _inherit = 'stock.move'

    construction_supply_stage = fields.Selection(
        SUPPLY_STAGES, string='Parte del requerimiento', readonly=True, copy=True)
    construction_supply_hold = fields.Boolean(
        string='Sin pedir todavía', readonly=True, copy=False,
        help='Componente de una orden de armado cuya parte del requerimiento aún no se pide.')

    construction_source_production_id = fields.Many2one(
        'mrp.production', string='Orden que lo entrega', readonly=True, copy=True,
        index='btree_not_null', help='El corte complementario que entrega o pide este movimiento.')
    construction_request_unit_id = fields.Many2one(
        'construction.manufacturing.request.unit', string='Mueble', readonly=True, copy=False,
        index='btree_not_null')

    def _construction_global_request(self):
        self.ensure_one()
        if not self.construction_supply_stage:
            return self.env['construction.manufacturing.request']
        # El almacén agrupa sus traslados: solo se lee a qué requerimiento van.
        return self.sudo().reference_ids.construction_mrp_request_ids.filtered(
            'is_global')[:1].sudo(False)

    def _action_confirm(self, merge=True, merge_into=False, create_proc=True):
        held = self.filtered(lambda m: m.construction_supply_hold and m.state == 'draft')
        if not held:
            return super()._action_confirm(
                merge=merge, merge_into=merge_into, create_proc=create_proc)
        moves = super(StockMove, held)._action_confirm(
            merge=False, merge_into=merge_into, create_proc=False)
        return moves | super(StockMove, self - held)._action_confirm(
            merge=merge, merge_into=merge_into, create_proc=create_proc)

    def _construction_release_supply(self):
        """Pide lo que estaba en espera, por las reglas de siempre."""
        moves = self.filtered('construction_supply_hold')
        moves.construction_supply_hold = False
        moves.filtered(lambda m: m.state not in ('draft', 'done', 'cancel'))._run_procurement()

    def _run_procurement(self, old_qties=False):
        held = self.filtered('construction_supply_hold')
        return super(StockMove, self - held)._run_procurement(old_qties)

    def _prepare_procurement_values(self):
        values = super()._prepare_procurement_values()
        if self.construction_supply_stage:
            values['construction_supply_stage'] = self.construction_supply_stage
            values['construction_source_production_id'] = \
                self.construction_source_production_id.id
        return values

    def _key_assign_picking(self):
        request = self._construction_global_request()
        if not request:
            return super()._key_assign_picking()
        return (request, self.construction_supply_stage, self._construction_picking_source(),
                self.location_id,
                self.location_dest_id, self.picking_type_id)

    def _construction_picking_source(self):
        """El material de un complementario va en su propia entrega."""
        self.ensure_one()
        return self.construction_source_production_id \
            if self.construction_supply_stage == 'cut' else self.env['mrp.production']

    def _search_picking_for_assignation_domain(self):
        request = self._construction_global_request()
        if not request:
            return super()._search_picking_for_assignation_domain()
        return [
            ('reference_ids', 'in', request.sudo().reference_id.ids),
            ('move_ids.construction_supply_stage', '=', self.construction_supply_stage),
            ('move_ids.construction_source_production_id', '=',
             self._construction_picking_source().id or False)
            if self.construction_supply_stage == 'cut' else (1, '=', 1),
            ('location_id', '=', self.location_id.id),
            ('location_dest_id', '=', self.location_dest_id.id
             or self.picking_type_id.default_location_dest_id.id),
            ('picking_type_id', '=', self.picking_type_id.id),
            ('printed', '=', False),
            ('state', 'in', ['draft', 'confirmed', 'waiting', 'partially_available', 'assigned'])]

    @api.model
    def _prepare_merge_moves_distinct_fields(self):
        result = super()._prepare_merge_moves_distinct_fields()
        # Los accesorios de todas las órdenes de armado van sumados por
        # producto en la entrega del requerimiento.
        if self and all(m.construction_supply_stage == 'assembly' and m.picking_id
                        for m in self):
            return [name for name in result if name != 'production_group_id']
        return result + ['construction_supply_stage', 'construction_source_production_id']


class StockRule(models.Model):
    _inherit = 'stock.rule'

    def _get_custom_move_fields(self):
        return super()._get_custom_move_fields() + [
            'construction_supply_stage', 'construction_source_production_id']

    @api.model
    def run(self, procurements, raise_user_error=True):
        # El producto-pieza (costeo por medida) no tiene lista de materiales:
        # Odoo no le encuentra regla de fabricación en la planta de corte.
        return super().run([
            procurement for procurement in procurements
            if not self._construction_piece_at_cut(procurement)], raise_user_error)

    @api.model
    def _construction_piece_at_cut(self, procurement):
        if procurement.values.get('construction_supply_stage') != 'pieces' \
                or procurement.product_id.bom_ids:
            return False
        group_sudo = self.env['mrp.production.group'].sudo().browse(
            procurement.values.get('production_group_id') or False)
        request_sudo = group_sudo.production_ids.construction_mrp_request_id
        warehouse = request_sudo.global_cut_id.picking_type_id.warehouse_id
        # El tránsito también puede colgar de la planta de corte: ahí manda la ruta.
        return bool(request_sudo.cut_by_piece and warehouse
                    and procurement.location_id.usage == 'internal'
                    and procurement.location_id.warehouse_id == warehouse
                    and self._construction_supply_from_global(procurement))

    @api.model
    def _run_manufacture(self, procurements):
        return super()._run_manufacture([
            (procurement, rule) for procurement, rule in procurements
            if not self._construction_supply_from_global(procurement)])

    @api.model
    def _construction_supply_from_global(self, procurement):
        """La orden de corte global entrega las piezas: se enlaza su salida
        con el movimiento que las pide."""
        if procurement.values.get('construction_supply_stage') != 'pieces':
            return False
        # El abastecimiento corre sin los permisos de quien pide.
        group_sudo = self.env['mrp.production.group'].sudo().browse(
            procurement.values.get('production_group_id') or False)
        source = procurement.values.get('construction_source_production_id')
        cut_sudo = self.env['mrp.production'].sudo().browse(source) if source else \
            group_sudo.production_ids.construction_mrp_request_id.global_cut_id
        output_sudo = cut_sudo.move_finished_ids.filtered(
            lambda m: m.product_id == procurement.product_id
            and m.state not in ('done', 'cancel'))[:1]
        if not output_sudo:
            return False
        dest = procurement.values.get('move_dest_ids') or self.env['stock.move']
        if dest:
            output_sudo.move_dest_ids = [Command.link(move.id) for move in dest]
            # Las piezas salen de donde las deja el corte.
            dest.sudo().filtered(lambda m: not m.raw_material_production_id).location_id = \
                output_sudo.location_dest_id
        cut_sudo.production_group_id.parent_ids = [Command.link(group_sudo.id)]
        return True
