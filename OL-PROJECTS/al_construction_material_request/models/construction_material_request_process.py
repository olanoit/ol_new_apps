# -*- coding: utf-8 -*-
from collections import defaultdict
from datetime import datetime, time

import pytz


from odoo import Command, _, fields, models
from odoo.tools import formatLang
from odoo.exceptions import UserError


class ConstructionMaterialRequest(models.Model):
    _inherit = 'construction.material.request'

    # ------------------------------------------------------------------
    # Procesar: división stock / compra (plan §6.4, decisión D4)
    # ------------------------------------------------------------------
    def action_process(self):
        """Divide cada línea entre lo libre en el almacén central (transferencia
        interna reservada) y el faltante (requerimiento de compra aprobado).

        Todo ocurre en la transacción de la llamada: si algo falla no queda
        nada a medias."""
        self._check_state(('approved',))
        for request in self:
            request.company_id._al_construction_ensure_setup()
            request._check_ready_to_submit()
            request._process_split()
        self.write({'state': 'in_progress'})
        return True

    def _get_free_qty_by_product(self, products, location=None):
        """Cantidad libre (UdM de cada producto) en ``location`` (por defecto,
        el almacén por defecto) y sus sububicaciones, leída en lote como
        stock.move._prepare_procurement_qty."""
        self.ensure_one()
        products = products.with_context(location=(location or self.location_src_id).id)
        return {product.id: product.free_qty for product in products}

    def _process_split(self):
        """Reparte cada línea entre stock y compra con el mismo algoritmo que
        la regla nativa «tomar de stock; si no hay, activar otra regla»
        (stock.move._prepare_procurement_qty): todo en la UdM del producto,
        lo ya asignado a líneas anteriores se descuenta por producto y solo
        la cantidad a comprar se convierte a la UdM de la línea (HALF-UP)."""
        self.ensure_one()
        lines = self.line_ids.filtered(lambda l: not l.cancelled)
        # Lo libre se lee en el origen de cada línea (M111-20 C).
        free_by_source = {}
        for source in lines.mapped(lambda l: l._get_source_location()):
            free_by_source[source] = self._get_free_qty_by_product(
                lines.filtered(lambda l: l._get_source_location() == source).product_id, source)
        consumed = defaultdict(float)  # por (producto, origen), en su UdM
        for line in lines:
            product = line.product_id
            source = line._get_source_location()
            key = (product.id, source.id)
            free = max(free_by_source[source].get(product.id, 0.0) - consumed[key], 0.0)
            if product._construction_is_whole(self.company_id, 'request'):
                consumed[key] += line._construction_split_whole(free)
                continue
            to_purchase = max(line.product_uom_qty - free, 0.0)
            qty_to_purchase = product.uom_id._compute_quantity(
                to_purchase, line.product_uom_id, rounding_method='HALF-UP')
            line.write({
                'qty_available_at_approval': product.uom_id._compute_quantity(
                    free, line.product_uom_id, rounding_method='HALF-UP'),
                'qty_to_purchase': qty_to_purchase,
                'qty_to_dispatch': line.product_qty - qty_to_purchase,
            })
            consumed[key] += min(line.product_uom_qty, free)

        picking = self._create_dispatch_picking(
            lines.filtered(lambda l: not l.product_uom_id.is_zero(l.qty_to_dispatch)))
        shortages = picking and self._reserve_and_adjust(picking) or {}
        purchase_request, pending_picking = self._create_purchase_request(
            lines.filtered(lambda l: not l.product_uom_id.is_zero(l.qty_to_purchase)))
        self._post_split_message(lines, picking, purchase_request, pending_picking, shortages)

    # --- transferencia de lo disponible ---------------------------------
    def _date_required_datetime(self):
        """Fecha requerida como inicio del día en la zona del usuario (en UTC).
        Medianoche UTC se mostraría como el día anterior en Lima."""
        self.ensure_one()
        if not self.date_required:
            return fields.Datetime.now()
        tz = pytz.timezone(self.env.user.tz or 'America/Lima')
        local = tz.localize(datetime.combine(self.date_required, time.min))
        return local.astimezone(pytz.utc).replace(tzinfo=None)

    def _get_stock_reference(self):
        """Referencia de inventario del requerimiento, creada la primera vez
        (patrón de purchase.order._prepare_picking)."""
        self.ensure_one()
        if not self.stock_reference_id:
            self.stock_reference_id = self.env['stock.reference'].create({'name': self.name})
        return self.stock_reference_id

    def _prepare_picking_vals(self, location_dest=None, location_src=None):
        self.ensure_one()
        source = location_src or self.location_src_id
        picking_type = self._get_dispatch_picking_type_for(
            source, location_dest or self.location_dest_id)
        vals = {
            'picking_type_id': picking_type.id,
            'location_id': source.id,
            'location_dest_id': (location_dest or self.location_dest_id).id,
            'origin': self.name,
            'construction_request_id': self.id,
            'project_id': self.project_id.id,
            'company_id': self.company_id.id,
            'scheduled_date': self._date_required_datetime(),
        }
        # GRE nativa (l10n_pe_edi_stock): traslado entre establecimientos de la
        # misma empresa. Sin dependencia dura. El consumo interno no sale del
        # almacén: no lleva guía.
        if self.request_type == 'site' \
                and 'l10n_pe_edi_reason_for_transfer' in self.env['stock.picking']._fields:
            vals['l10n_pe_edi_reason_for_transfer'] = '04'
        # Paquete 1.21, M121-01: si el tipo de despacho del almacén tiene un
        # tránsito como destino, la salida va al tránsito con la dirección de
        # la obra para la guía; la obra queda como ubicación final de cada
        # movimiento (_prepare_move_vals) y la regla de empuje del almacén
        # crea la recepción en obra. Sin tránsito, un paso como antes.
        transit = self._construction_dispatch_transit(picking_type, location_dest or self.location_dest_id)
        if transit:
            vals['location_dest_id'] = transit.id
            partner = self.project_id._construction_delivery_partner()
            if partner:
                vals['partner_id'] = partner.id
        return vals

    def _construction_dispatch_transit(self, picking_type, site):
        """Tránsito del despacho (M121-01): el destino por defecto del tipo,
        si es una ubicación de tránsito y la obra no está dentro de él. Solo en
        los requerimientos de obra: el consumo interno no sale del almacén."""
        self.ensure_one()
        transit = picking_type.default_location_dest_id
        if self.request_type != 'site' or not site or transit.usage != 'transit' \
                or site._child_of(transit):
            return self.env['stock.location']
        return transit

    def _get_dispatch_picking_type(self, warehouse=None):
        """Despacho a obra del almacén de origen (o el de la compañía) o, en un
        interno, el «Consumo interno» del almacén."""
        self.ensure_one()
        warehouse = warehouse or self.location_src_id.warehouse_id
        if self.request_type == 'internal':
            if not warehouse.construction_internal_type_id:
                warehouse.sudo()._construction_ensure_internal_consumption()
            return warehouse.construction_internal_type_id
        return warehouse.construction_dispatch_type_id or self.company_id.construction_dispatch_type_id

    def _get_dispatch_picking_type_for(self, source, destination):
        """Tipo del despacho de ``source`` a ``destination``: el del almacén
        de origen. Los puentes lo cambian según el destino (paquete 1.11,
        M111-22: la preproducción de una planta)."""
        self.ensure_one()
        return self._get_dispatch_picking_type(source.warehouse_id)

    def _get_dispatch_picking_types(self):
        """Todos los tipos de despacho que puede usar el requerimiento (uno
        por almacén de origen de sus líneas)."""
        self.ensure_one()
        sources = self.location_src_id | self.line_ids.location_src_id
        types = self.env['stock.picking.type']
        for warehouse in sources.warehouse_id or self.location_src_id.warehouse_id:
            types |= self._get_dispatch_picking_type(warehouse)
        return types

    def _prepare_move_vals(self, line, qty, picking, procure_method='make_to_stock'):
        # Campos como purchase.order.line._prepare_stock_move_vals.
        return {
            'product_id': line.product_id.id,
            'product_uom': line.product_uom_id.id,
            'product_uom_qty': qty,
            'location_id': picking.location_id.id,
            'location_dest_id': picking.location_dest_id.id,
            'picking_id': picking.id,
            'picking_type_id': picking.picking_type_id.id,
            'company_id': self.company_id.id,
            'origin': self.name,
            'procure_method': procure_method,
            'date': picking.scheduled_date,
            'date_deadline': self.date_required and picking.scheduled_date,
            'warehouse_id': picking.picking_type_id.warehouse_id.id,
            # En 19.0 picking.reference_ids es related de los movimientos.
            'reference_ids': [Command.set(self._get_stock_reference().ids)],
            'sequence': line.sequence,
            'construction_request_line_id': line.id,
            'construction_analytic_distribution': line.analytic_distribution,
            # M121-01: con tránsito, la obra es la ubicación final.
            'location_final_id': picking.location_dest_id.usage == 'transit'
            and line._get_site_location() != picking.location_dest_id
            and line._get_site_location().id,
        }

    def _group_by_destination(self, lines):
        """[((origen, destino), líneas)]: una transferencia por origen y destino
        (M111-20 C), el almacén por defecto y la obra primero."""
        self.ensure_one()
        groups = {}
        for line in lines:
            key = (line._get_source_location(), line._get_site_location())
            groups[key] = groups.get(key, line.browse()) | line
        return sorted(groups.items(), key=lambda item: (
            item[0][0] != self.location_src_id, item[0][1] != self.location_dest_id))

    def _create_dispatch_picking(self, lines):
        """Transferencias de lo disponible: una por destino de las líneas."""
        self.ensure_one()
        pickings = self.env['stock.picking']
        for (source, location), group in self._group_by_destination(lines):
            picking = self.env['stock.picking'].create(
                self._prepare_picking_vals(location, source))
            self.env['stock.move'].create([
                self._prepare_move_vals(line, line.qty_to_dispatch, picking) for line in group
            ])._construction_set_request_need()
            pickings |= picking
        if pickings:
            pickings.action_confirm()
            pickings.action_assign()
        return pickings

    def _reserve_and_adjust(self, picking):
        """Condición de carrera: si se reservó menos de lo previsto (otro
        documento tomó el stock), la diferencia pasa a compra."""
        shortages = {}
        for move in picking.move_ids:
            line = move.construction_request_line_id
            reserved = move.quantity
            if move.product_uom.compare(reserved, move.product_uom_qty) >= 0:
                continue
            shortage = move.product_uom_qty - reserved
            shortages[line] = shortage
            line.write({
                'qty_to_dispatch': line.qty_to_dispatch - shortage,
                'qty_to_purchase': line.qty_to_purchase + shortage,
            })
            if move.product_uom.is_zero(reserved):
                move._action_cancel()
            else:
                move.product_uom_qty = reserved
                # La necesidad sigue a lo que se despacha: el resto va a compra.
                if move.construction_need_qty:
                    move.construction_need_qty = 0.0
                    move._construction_set_request_need()
        return shortages

    # --- requerimiento de compra del faltante ----------------------------
    def _prepare_purchase_request_vals(self):
        self.ensure_one()
        return {
            'origin': self.name,
            # Paquete 14, CR-123: solicita quien pidió en la obra; compra quien
            # procesa (logística escribe todos los requerimientos de compra).
            'requested_by': self.requested_by.id or self.env.user.id,
            'construction_buyer_id': self.env.user.id,
            'company_id': self.company_id.id,
            'picking_type_id': self.company_id.construction_pr_picking_type_id.id,
            'description': _('Área %(area)s — solicitado por %(user)s',
                             area=self.area_id.display_name, user=self.requested_by.name)
            if self.request_type == 'internal' else
            _('Obra %(project)s — solicitado por %(user)s',
              project=self.project_id.display_name, user=self.requested_by.name),
            'construction_request_id': self.id,
        }

    def _prepare_purchase_request_line_vals(self, line):
        return {
            'product_id': line.product_id.id,
            'name': line.product_id.display_name,
            'product_uom_id': line.product_uom_id.id,
            'product_qty': line.qty_to_purchase,
            'date_required': self.date_required or fields.Date.context_today(self),
            'analytic_distribution': line.analytic_distribution,
            'construction_request_line_id': line.id,
        }

    def _create_purchase_request(self, lines):
        self.ensure_one()
        if not lines:
            return self.env['purchase.request'], self.env['stock.picking']
        if not self.company_id.construction_pr_picking_type_id:
            raise UserError(_(
                'Configure la recepción de los requerimientos de compra en '
                'Inventario ▸ Ajustes ▸ Requerimientos de obra.'))
        # Un requerimiento de compra por almacén de origen: la compra se recibe
        # donde espera la salida a obra, si no la cadena no reserva (M111-20 C).
        vals_list = []
        for picking_type, group in self._group_by_receipt_type(lines):
            vals = self._prepare_purchase_request_vals()
            vals['picking_type_id'] = picking_type.id
            vals['line_ids'] = [
                (0, 0, self._prepare_purchase_request_line_vals(line)) for line in group]
            vals_list.append(vals)
        purchase_request = self.env['purchase.request'].create(vals_list)
        # Ya se aprobó el requerimiento de obra: no se vuelve a aprobar
        # (plan §F1.3, punto 6).
        # sudo: logística no aprueba requerimientos de compra; este ya pasó por
        # los aprobadores del requerimiento de obra.
        purchase_request.sudo().button_approved()
        central_lines = lines.filtered(lambda l: l.supply_mode == 'central')
        pending_picking = self.env['stock.picking']
        if central_lines:
            pending_picking = self._create_pending_purchase_picking(
                central_lines, purchase_request)
        return purchase_request, pending_picking

    def _group_by_receipt_type(self, lines):
        """[(tipo de recepción, líneas)]: la recepción de la compañía para su
        almacén y la del almacén de origen de la línea para los demás."""
        self.ensure_one()
        default_type = self.company_id.construction_pr_picking_type_id
        groups = {}
        for line in lines:
            warehouse = line._get_source_location().warehouse_id
            picking_type = default_type
            if warehouse and warehouse.in_type_id and warehouse != default_type.warehouse_id:
                picking_type = warehouse.in_type_id
            groups[picking_type] = groups.get(picking_type, line.browse()) | line
        return sorted(groups.items(), key=lambda item: item[0] != default_type)

    def _create_pending_purchase_picking(self, lines, purchase_request):
        """Vía almacén central: movimiento central → obra que espera la compra.
        El asistente de OCA copia ``move_dest_ids`` a la línea de OC y, al
        recibir, este movimiento reserva exactamente lo recibido."""
        pr_line_by_line = {
            pr_line.construction_request_line_id: pr_line
            for pr_line in purchase_request.line_ids
        }
        pickings = self.env['stock.picking']
        move_vals = []
        for (source, location), group in self._group_by_destination(lines):
            picking = self.env['stock.picking'].create(
                self._prepare_picking_vals(location, source))
            pickings |= picking
            for line in group:
                vals = self._prepare_move_vals(
                    line, line.qty_to_purchase, picking, procure_method='make_to_order')
                vals['created_purchase_request_line_id'] = pr_line_by_line[line].id
                move_vals.append(vals)
        moves = self.env['stock.move'].create(move_vals)
        moves._construction_set_request_need()
        # Sin abastecimiento: la compra la gestiona el requerimiento de compra.
        moves._action_confirm(merge=False, create_proc=False)
        return pickings

    def _format_qty(self, value, uom):
        # En el idioma del requerimiento (el de quien pide), no en el de quien
        # valida: «Unidades», no «Units» (verificación del 24-oct, M111-20 F).
        env = self.with_context(lang=self._construction_lang()).env
        return f'{formatLang(env, value, digits=2)} {uom.with_env(env).name}'

    def _construction_lang(self):
        self.ensure_one()
        return self.requested_by.lang or self.company_id.partner_id.lang or self.env.lang

    def _post_split_message(self, lines, picking, purchase_request, pending_picking, shortages):
        modes = dict(self.env['construction.material.request.line']._fields['supply_mode']
                     ._description_selection(self.env))
        def picking_of(line):
            moves = picking.move_ids.filtered(
                lambda m: m.construction_request_line_id == line and m.state != 'cancel')
            return ', '.join(moves.picking_id.mapped('name'))

        def source_of(line):
            source = line._get_source_location()
            return source.warehouse_id.name or source.display_name

        rows = [{
            'product': line.product_id.display_name,
            'source': source_of(line),
            'picking': picking_of(line),
            'ordered': self._format_qty(line.product_qty, line.product_uom_id),
            'available': self._format_qty(line.qty_available_at_approval, line.product_uom_id),
            'dispatch': not line.product_uom_id.is_zero(line.qty_to_dispatch),
            'dispatch_txt': self._format_qty(line.qty_to_dispatch, line.product_uom_id),
            'purchase': not line.product_uom_id.is_zero(line.qty_to_purchase),
            'purchase_txt': self._format_qty(line.qty_to_purchase, line.product_uom_id),
            'mode': modes[line.supply_mode].lower(),
        } for line in lines]
        self.message_post_with_source(
            'al_construction_material_request.message_process_result',
            render_values={
                'rows': rows,
                'picking': picking.filtered(lambda p: p.state != 'cancel'),
                'pending_picking': pending_picking,
                'purchase_request': purchase_request,
                'shortages': ', '.join(
                    f'{line.product_id.display_name} ({self._format_qty(short, line.product_uom_id)})'
                    for line, short in shortages.items()),
            },
            subtype_xmlid='mail.mt_note',
        )

    # ------------------------------------------------------------------
    # Cierre y cancelación
    # ------------------------------------------------------------------
    def _check_done(self):
        """Pasa a «Hecho» cuando todo lo pedido está en la obra."""
        for request in self.filtered(lambda r: r.state == 'in_progress'):
            open_lines = request.line_ids.filtered(lambda l: not l.cancelled)
            if open_lines and all(l.line_state == 'done' for l in open_lines):
                # sudo: «Hecho» lo decide el sistema al completarse las líneas,
                # sea quien sea el que validó la recepción o cerró la línea.
                request.sudo().state = 'done'

    def _construction_notify_return(self):
        """Una actividad por requerimiento, mientras no se atienda la anterior."""
        summary = self.env._('Devolución desde la obra: cierre con lo recibido')
        for request in self:
            if not request.activity_ids.filtered(lambda a: a.summary == summary):
                request.activity_schedule(
                    'mail.mail_activity_data_todo', summary=summary,
                    user_id=(request.requested_by or request.create_uid).id)

    def action_close_with_received(self):
        """«Cerrar con lo recibido»: las líneas con diferencia, para marcarlas."""
        self.ensure_one()
        lines = self.line_ids.filtered(
            lambda l: not l.cancelled and not l.closed_with_received and l.product_id
            and l.product_uom_id.compare(l.qty_received_on_site, l.product_qty) < 0)
        if not lines:
            raise UserError(self.env._('Ninguna línea tiene diferencia entre lo pedido y lo recibido.'))
        wizard = self.env['construction.request.close.wizard'].create({
            'request_id': self.id,
            'line_ids': [Command.create({'line_id': line.id, 'selected': True}) for line in lines],
        })
        return {'type': 'ir.actions.act_window', 'res_model': wizard._name, 'res_id': wizard.id,
                'name': self.env._('Cerrar con lo recibido'), 'view_mode': 'form',
                'views': [(False, 'form')], 'target': 'new'}

    def action_cancel(self):
        self._check_state(('draft', 'to_approve', 'approved', 'rejected', 'in_progress'))
        self._construction_check_state_change('cancel')
        for request in self.filtered(lambda r: r.state == 'in_progress'):
            request._cancel_pending_supply()
        return super().action_cancel()

    def _cancel_pending_supply(self):
        """Cancela movimientos no hechos y líneas de compra sin OC. Lo ya
        despachado o ya pedido al proveedor se conserva."""
        self.ensure_one()
        moves = self.line_ids.move_ids.filtered(lambda m: m.state not in ('done', 'cancel'))
        moves._action_cancel()
        # La regla OCA solo deja editar el PR a quien lo creó (el usuario de
        # logística que procesó); cualquier otro de logística puede cancelar.
        purchase_requests_sudo = self.purchase_request_ids.sudo()
        pr_lines = purchase_requests_sudo.line_ids
        with_po = pr_lines.filtered('purchase_lines')
        (pr_lines - with_po).filtered(lambda l: not l.cancelled).do_cancel()
        purchase_requests_sudo.check_auto_reject()
        for line in self.line_ids:
            if line.product_uom_id.compare(line.qty_received_on_site, line.product_qty) < 0:
                line.cancelled = True
        if with_po:
            self.message_post(body=_(
                'Hay compras ya convertidas en OC que no se cancelaron: %s',
                ', '.join(with_po.purchase_lines.order_id.mapped('name'))))
