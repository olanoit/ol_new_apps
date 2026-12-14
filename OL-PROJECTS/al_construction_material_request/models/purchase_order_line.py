# -*- coding: utf-8 -*-
from odoo import api, fields, models
from odoo.tools.misc import formatLang


class PurchaseOrderLine(models.Model):
    _inherit = 'purchase.order.line'

    # Partida de la línea cuando nace de un solo requerimiento de obra
    # (CR-16, criterio 8). Mismo campo que la orden de servicio de contratas.
    construction_task_id = fields.Many2one(
        'project.task', string='Partida', copy=False, index='btree_not_null', check_company=True)
    # Partidas de los requerimientos de obra que atiende la línea (CR-16).
    construction_request_task_ids = fields.Many2many(
        'project.task', string='Partidas', compute='_compute_construction_request_task_ids')

    # M117-12: para que Compras vea qué precio tiene que escribir.
    construction_no_vendor_price = fields.Boolean(
        string='Sin tarifa del proveedor', compute='_compute_construction_no_vendor_price')

    @api.depends('product_id', 'partner_id', 'product_qty', 'product_uom_id',
                 'purchase_request_lines')
    def _compute_construction_no_vendor_price(self):
        for line in self:
            line.construction_no_vendor_price = bool(
                line.product_id and line.purchase_request_lines
                and not line.product_id._select_seller(
                    partner_id=line.partner_id, quantity=line.product_qty,
                    date=line.order_id.date_order and line.order_id.date_order.date(),
                    uom_id=line.product_uom_id))

    @api.depends('purchase_request_lines.construction_request_line_id.task_id')
    def _compute_construction_request_task_ids(self):
        for line in self:
            line.construction_request_task_ids = \
                line.purchase_request_lines.construction_request_line_id.task_id

    def _prepare_stock_move_vals(self, picking, price_unit, product_uom_qty, product_uom):
        """Entrega directa en obra: la recepción de la línea va a la ubicación
        de la obra (``location_final_id``, puesto por el asistente de OCA)."""
        vals = super()._prepare_stock_move_vals(picking, price_unit, product_uom_qty, product_uom)
        site = self.location_final_id
        if site and site in self._al_direct_site_locations():
            vals['location_dest_id'] = site.id
        return vals

    def _al_direct_site_locations(self):
        """Ubicaciones de obra donde entra directamente lo que compra la
        línea. El planificador suma la compra masiva «Directo a la obra»."""
        self.ensure_one()
        # sudo: quien confirma la orden puede no leer el requerimiento.
        direct_sudo = self.sudo().purchase_request_lines.construction_request_line_id.filtered(
            lambda line: line.supply_mode == 'direct')
        locations = self.env['stock.location']
        for line in direct_sudo:
            locations |= line._get_site_location().sudo(False)
        return locations

    @api.onchange('product_qty', 'product_uom_id', 'product_id')
    def _onchange_construction_whole_sheet(self):
        """Planchas enteras (paquete 1.11, M111-12): una compra manual de un
        tablero indivisible con fracción avisa, sin impedirla."""
        product = self.product_id
        company = self.order_id.company_id or self.env.company
        if not (product and self.product_uom_id and product._construction_is_whole(company, 'purchase')):
            return None
        qty = self.product_uom_id._compute_quantity(
            self.product_qty, product.uom_id, round=False)
        whole = product._construction_whole_qty(qty, company)
        if product.uom_id.compare(qty, whole) == 0:
            return None
        return {'warning': {
            'title': self.env._('Plancha entera'),
            'message': self.env._(
                '%(product)s se compra en planchas enteras: se sugiere %(whole)s en lugar de '
                '%(qty)s.', product=product.display_name,
                whole=formatLang(self.env, whole, digits=0),
                qty=formatLang(self.env, qty, digits=2)),
        }}

    def write(self, vals):
        res = super().write(vals)
        if {'product_qty', 'product_uom_id'} & set(vals):
            # sudo: quien compra puede no leer el requerimiento.
            self.sudo().purchase_request_lines.request_id._al_sync_closed_state()
        return res

    def unlink(self):
        requests_sudo = self.sudo().purchase_request_lines.request_id
        res = super().unlink()
        requests_sudo.exists()._al_sync_closed_state()
        return res


class PurchaseOrder(models.Model):
    _inherit = 'purchase.order'

    def _al_requests_origin(self):
        """Origen de una orden que atiende solicitudes de compra: todas las
        solicitudes con su obra, por ejemplo «PR00005 (ACACIAS 353), PR00006
        (TORRE A)» (compra masiva consolidada, v1.6, M16-01)."""
        self.ensure_one()
        labels = []
        for request in self.order_line.purchase_request_lines.request_id.sorted('name'):
            site = request._al_site_name()
            labels.append('%s (%s)' % (request.name, site) if site else request.name)
        return ', '.join(labels)

    def _al_set_request_project(self):
        """«Proyecto» de la orden (nativo, ``project_purchase``) con la obra de
        sus requerimientos, si es una sola y la compra lleva su analítica
        (CR-16, criterio 8). La analítica de cada línea se conserva: la de un
        requerimiento interno es la de gastos generales de la obra."""
        self.ensure_one()
        if 'project_id' not in self._fields or self.project_id:
            return
        lines = self.order_line.filtered('purchase_request_lines')
        projects = lines.purchase_request_lines.request_id.construction_project_id
        if len(projects) != 1 or not all(lines.mapped('analytic_distribution')):
            return
        distributions = {line: line.analytic_distribution for line in self.order_line}
        self.project_id = projects
        for line, distribution in distributions.items():
            if line.analytic_distribution != distribution:
                line.analytic_distribution = distribution

    def _al_purchase_requests(self):
        # sudo: quien compra puede no leer el requerimiento.
        return self.sudo().order_line.purchase_request_lines.request_id

    def write(self, vals):
        res = super().write(vals)
        if 'state' in vals:
            # Confirmar, cancelar o devolver a borrador cierra o reabre el
            # requerimiento de compra (paquete 14, CR-117).
            self._al_purchase_requests()._al_sync_closed_state()
        return res

    def unlink(self):
        requests_sudo = self._al_purchase_requests()
        res = super().unlink()
        requests_sudo.exists()._al_sync_closed_state()
        return res
