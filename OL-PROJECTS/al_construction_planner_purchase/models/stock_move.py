# -*- coding: utf-8 -*-
from collections import defaultdict

from odoo import fields, models
from odoo.fields import Domain

from odoo.addons.al_construction_planner.models.construction_resource_plan import OPEN_STATES
from odoo.addons.al_construction_planner.models.common import PLAN_FORCE


class StockMove(models.Model):
    _inherit = 'stock.move'

    # Paquete 14, CR-115. Se copia para que lo lleven las entregas parciales.
    construction_direct_purchase = fields.Boolean(
        string='Traslado de compra directa',
        help='Lleva a la obra lo que la compra masiva «Directo a la obra» recibió en el almacén. '
             'El costo ya entró a la obra con la orden de compra.')

    def _get_analytic_distribution(self):
        """El traslado de la compra directa no vuelve a cargar el costo: la
        orden de compra ya lleva la analítica de la partida."""
        if self.construction_direct_purchase:
            return {}
        return super()._get_analytic_distribution()

    def _construction_direct_header(self):
        """La recepción que va entera a una obra dice la obra en su destino."""
        for picking in self.picking_id:
            locations = picking.move_ids.filtered(lambda m: m.state != 'cancel').location_dest_id
            if len(locations) == 1 and picking.location_dest_id != locations:
                picking.location_dest_id = locations

    def _construction_chain_direct_purchase(self):
        """Traslado central → obra de lo que compró la compra masiva «Directo a
        la obra» cuando la compañía recibe en el almacén: espera la recepción
        (mismo encadenado que el requerimiento de obra vía central)."""
        groups = defaultdict(lambda: self.env['stock.move'])
        for move in self.filtered('purchase_line_id'):
            company = move.company_id
            if not company.construction_direct_purchase_in_warehouse or move.move_dest_ids:
                continue
            project = move.purchase_line_id._al_plan_direct_lines().request_id.construction_project_id
            site = project[:1].construction_location_id
            if not site or len(project) > 1 or move.location_dest_id._child_of(site):
                continue
            groups[(project, move.location_dest_id, move.picking_id)] |= move
        for (project, source, receipt), moves in groups.items():
            company = moves.company_id
            site = project.construction_location_id
            picking_type = source.warehouse_id.construction_dispatch_type_id \
                or company.construction_dispatch_type_id
            if not picking_type:
                continue
            # Con tránsito en el tipo de despacho, la obra es la ubicación
            # final y la regla de empuje crea la recepción en obra (1.21).
            transit = picking_type.default_location_dest_id
            destination = transit if transit.usage == 'transit' and not site._child_of(transit) \
                else site
            # sudo: confirma la orden quien puede no tener permisos de
            # inventario; como las recepciones que crea Compras.
            picking_sudo = self.env['stock.picking'].sudo().create({
                'picking_type_id': picking_type.id,
                'location_id': source.id,
                'location_dest_id': destination.id,
                'origin': receipt.origin,
                'project_id': project.id,
                'company_id': company.id,
                'scheduled_date': receipt.scheduled_date,
                **({'l10n_pe_edi_reason_for_transfer': '04'}
                   if 'l10n_pe_edi_reason_for_transfer' in self.env['stock.picking']._fields
                   else {}),
            })
            chained_sudo = self.env['stock.move'].sudo().create([{
                'product_id': move.product_id.id,
                'product_uom': move.product_uom.id,
                'product_uom_qty': move.product_uom_qty,
                'location_id': source.id,
                'location_dest_id': destination.id,
                'location_final_id': site.id if destination != site else False,
                'picking_id': picking_sudo.id,
                'picking_type_id': picking_type.id,
                'warehouse_id': picking_type.warehouse_id.id,
                'company_id': company.id,
                'origin': receipt.origin,
                'procure_method': 'make_to_order',
                'date': move.date,
                'move_orig_ids': [(4, move.id)],
                'construction_direct_purchase': True,
                'construction_analytic_distribution': move.purchase_line_id.analytic_distribution,
            } for move in moves])
            chained_sudo._action_confirm(merge=False, create_proc=False)

    def _construction_plan_allocation_domain(self):
        """Asignaciones del plan que cambian al terminar estos movimientos.
        Aquí, las de los requerimientos de obra; los consumos de las OF los
        agrega al_construction_planner_mrp_request (este módulo no depende de
        Fabricación, CR-16)."""
        return Domain('kind', '=', 'material_request') \
            & Domain('plan_line_id.product_id', 'in', self.product_id.ids)

    def _action_done(self, cancel_backorder=False):
        moves = super()._action_done(cancel_backorder=cancel_backorder)
        # Llegadas a obra, consumos en obra y consumos de las OF cambian lo
        # despachado y consumido de las líneas del plan. Quien valida en el
        # almacén no ve el plan: solo se actualiza su control.
        done = moves.filtered(lambda m: m.state == 'done')
        if done:
            allocations_sudo = self.env['construction.resource.plan.allocation'].sudo().search(
                Domain('plan_id.state', 'in', OPEN_STATES)
                & done._construction_plan_allocation_domain())
            allocations_sudo._refresh_plan_lines()
            done._construction_client_supply_received()
        return moves

    def _construction_client_supply_received(self):
        """Lo que el cliente entrega en la obra suma a «Recibido del cliente»
        de las líneas de suministro del cliente del plan; lo que se le
        devuelve, resta (CR-06)."""
        Project = self.env['project.project'].sudo()
        # Esto corre con cada entrega de venta, recepción de compra y ticket
        # del punto de venta: la obra se busca una vez por ubicación, no por
        # movimiento.
        project_by_location = {}
        for move in self:
            partner = move.picking_id.partner_id.commercial_partner_id
            if move.location_id.usage in ('customer', 'supplier'):
                site_location, sign = move.location_dest_id, 1
            elif move.location_dest_id.usage in ('customer', 'supplier'):
                site_location, sign = move.location_id, -1
            else:
                continue
            if site_location not in project_by_location:
                # sudo: quien valida en el almacén no ve las obras ni el plan.
                project_by_location[site_location] = Project.search([
                    ('construction_location_id', 'parent_of', site_location.id)], limit=1)
            project = project_by_location[site_location]
            if not project:
                continue
            from_client = (move.location_id if sign > 0 else move.location_dest_id).usage \
                == 'customer' or (partner and partner == project.partner_id.commercial_partner_id)
            if not from_client:
                continue
            lines = project._construction_current_plan().line_ids.filtered(
                lambda l: l.is_client_supply and l.product_id == move.product_id)
            if lines:
                lines._construction_add_client_received(
                    move.product_uom._compute_quantity(
                        move.quantity, lines[0].product_uom_id or move.product_uom,
                        round=False) * sign)


class ConstructionResourcePlanLine(models.Model):
    _inherit = 'construction.resource.plan.line'

    def _construction_add_client_received(self, qty):
        """Reparte lo recibido del cliente (o, negativo, lo devuelto) entre
        estas líneas de suministro del cliente, en orden, hasta lo
        planificado; lo que sobra va a la última (CR-06)."""
        # El plan aprobado admite este control (lo escribe el almacén).
        lines = self.with_context(construction_plan_force=PLAN_FORCE)
        if qty < 0:
            for line in reversed(lines):
                take = min(-qty, line.qty_client_received)
                line.qty_client_received -= take
                qty += take
                if qty >= 0:
                    break
            return
        for index, line in enumerate(lines):
            room = max(line.qty_planned - line.qty_client_received, 0.0)
            take = qty if index == len(lines) - 1 else min(qty, room)
            line.qty_client_received += take
            qty -= take
            if qty <= 0:
                break
