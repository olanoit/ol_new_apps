# -*- coding: utf-8 -*-
from odoo import fields, models


class SaleOrderLine(models.Model):
    _inherit = 'sale.order.line'

    construction_valuation_line_ids = fields.One2many(
        'construction.valuation.line', 'sale_line_id', string='Valorizaciones',
        readonly=True)

    def _construction_price(self, day=None, currency=None):
        """Precio de la partida (subtotal sin impuestos de la línea) en la
        moneda de la compañía de la obra o en ``currency``. En la moneda de la
        venta no hay conversión (paquete 16, CR-143)."""
        self.ensure_one()
        order = self.order_id
        company = order.company_id
        target = currency or company.currency_id
        if target == order.currency_id:
            return self.price_subtotal
        return order.currency_id._convert(
            self.price_subtotal, target, company, day or fields.Date.context_today(self))

    # ------------------------------------------------------------------
    # Paquete 17 de CREVAL, CR-130, punto 9: lo facturado por importe
    # ------------------------------------------------------------------
    def _construction_valuation_share(self, invoice_line, cache):
        """Lo que una línea de la factura de una valorización (o de su nota de
        crédito) factura de esta línea de la venta, según el registro de lo
        facturado: la factura copia importes con cantidad 1 y no el metrado.

        :return: ``None`` si la línea no viene de una valorización; si no,
            ``{'qty': metrado en la unidad de la venta, 'portion': parte del
            importe de la línea de la factura}``."""
        self.ensure_one()
        move = invoice_line.move_id
        origin = move if move.construction_valuation_id else move.reversed_entry_id
        if not origin or not origin.construction_valuation_id:
            return None
        rows = cache.get(origin.id)
        if rows is None:
            # sudo: el registro de lo facturado lo lleva el sistema; quien lee
            # la venta no siempre ve el planificador.
            rows = cache[origin.id] = self.env['construction.valuation.invoiced'].sudo().search(
                [('invoice_id', '=', origin.id)])
        mine = rows.filtered(lambda r: r.sale_line_id.id == self.id)
        if not mine:
            return None
        originals = origin.invoice_line_ids.filtered(
            lambda l: l.display_type == 'product' and not any(
                l.sale_line_ids.mapped('is_downpayment')))
        original = invoice_line if move == origin else originals.filtered(
            lambda l: l.sale_line_ids == invoice_line.sale_line_ids)[:1]

        def weight(sale_line_id, line):
            """Parte de lo facturado de una línea de la venta que va en una
            línea de la factura: con el pie «Dentro de las partidas» (paquete
            16, CR-132) la línea de la venta está en varias, en proporción a
            su importe."""
            linked = originals.filtered(lambda l: sale_line_id in l.sale_line_ids.ids)
            total = sum(linked.mapped('price_subtotal'))
            return line.price_subtotal / total if total and len(linked) > 1 else 1.0

        contributions = {
            sale_line_id: sum(rows.filtered(lambda r, s=sale_line_id: r.sale_line_id.id == s)
                              .mapped('amount')) * weight(sale_line_id, original)
            for sale_line_id in original.sale_line_ids.ids}
        total = sum(contributions.values())
        portion = contributions.get(self.id, 0.0) / total if total else 1.0
        ratio = 1.0
        if move != origin:
            base = sum(originals.filtered(
                lambda l: l.sale_line_ids == invoice_line.sale_line_ids).mapped('price_subtotal'))
            ratio = invoice_line.price_subtotal / base if base else 0.0
        return {'qty': sum(mine.mapped('qty')) * weight(self.id, original) * ratio,
                'portion': portion}

    def _prepare_qty_invoiced(self):
        result = super()._prepare_qty_invoiced()
        cache = {}
        for line in self:
            for invoice_line in line._get_invoice_lines():
                move = invoice_line.move_id
                if move.state == 'cancel' and move.payment_state != 'invoicing_legacy':
                    continue
                share = line._construction_valuation_share(invoice_line, cache)
                if share is None:
                    continue
                native = invoice_line.product_uom_id._compute_quantity(
                    invoice_line.quantity, line.product_uom_id, round=False)
                sign = {'out_invoice': 1, 'out_refund': -1}.get(move.move_type, 0)
                result[line] += sign * (share['qty'] - native)
        return result

    def _compute_qty_invoiced_posted(self):
        super()._compute_qty_invoiced_posted()
        cache = {}
        for line in self:
            delta = 0.0
            for invoice_line in line._get_invoice_lines():
                move = invoice_line.move_id
                if move.state != 'posted' and move.payment_state != 'invoicing_legacy':
                    continue
                share = line._construction_valuation_share(invoice_line, cache)
                if share is None:
                    continue
                native = invoice_line.product_uom_id._compute_quantity(
                    invoice_line.quantity, line.product_uom_id)
                delta += (share['qty'] - native) * -move.direction_sign
            if delta:
                line.qty_invoiced_posted += delta

    def _construction_amount_delta(self, field):
        """Con una línea por valorización, la línea de la factura cobra varias
        líneas de la venta: a cada una le toca su parte, no el total."""
        cache = {}
        for line in self:
            delta = 0.0
            for invoice_line in line._get_invoice_lines():
                move = invoice_line.move_id
                if move.state != 'posted' and move.payment_state != 'invoicing_legacy':
                    continue
                share = line._construction_valuation_share(invoice_line, cache)
                if share is None or share['portion'] == 1.0:
                    continue
                amount = invoice_line.currency_id._convert(
                    invoice_line[field], line.currency_id, line.company_id,
                    move.invoice_date or fields.Date.context_today(line))
                delta += amount * (share['portion'] - 1.0) * -move.direction_sign
            yield line, delta

    def _compute_untaxed_amount_invoiced(self):
        super()._compute_untaxed_amount_invoiced()
        for line, delta in self._construction_amount_delta('price_subtotal'):
            if delta:
                line.untaxed_amount_invoiced += delta

    def _compute_amount_invoiced(self):
        super()._compute_amount_invoiced()
        for line, delta in self._construction_amount_delta('price_total'):
            if delta:
                line.amount_invoiced += delta

    # ------------------------------------------------------------------
    # Paquete 17 de CREVAL, CR-138: total de la cotización = suma de líneas
    # ------------------------------------------------------------------
    def _prepare_base_line_for_taxes_computation(self, **kwargs):
        """En la venta de una obra por partidas, cada línea entra al cálculo
        de impuestos con su importe ya redondeado a dos decimales (cantidad 1
        × importe): el subtotal de la venta es la suma de las líneas y el IGV
        se calcula sobre ese subtotal. No cambia el ajuste de redondeo de la
        compañía, que comparten ventas, farmacia y punto de venta."""
        if not self.display_type and not self.is_downpayment and self.order_id \
                and not {'quantity', 'price_unit', 'discount'} & set(kwargs) \
                and not self.tax_ids.filtered('price_include') \
                and self.order_id._construction_rounds_lines():
            currency = self.order_id.currency_id or self.company_id.currency_id
            kwargs.update(
                quantity=1.0, discount=0.0,
                price_unit=currency.round(self.price_unit * self.product_uom_qty
                                          * (1 - (self.discount or 0.0) / 100.0)))
        return super()._prepare_base_line_for_taxes_computation(**kwargs)

    def _prepare_invoice_line(self, **optional_values):
        """El anticipo del cliente de una obra (y su deducción en la factura
        final) va sin analítica: no es ingreso de la obra; el ingreso entra
        con cada valorización (CREVAL v1.0, CR-13)."""
        values = super()._prepare_invoice_line(**optional_values)
        if self.is_downpayment and self.order_id._construction_is_site_order():
            values['analytic_distribution'] = False
        return values

    def _timesheet_service_generation(self):
        """Paquete 11 de CREVAL, CR-99: en una venta enlazada a una obra (su
        «Proyecto» es una obra o la venta es la «Orden de venta del contrato»
        de una), las líneas de un servicio «Crea una obra» quedan en esa obra
        y no nace otra. Sin enlace, Odoo crea una sola obra para la venta."""
        for order in self.order_id:
            site = order._construction_linked_site()
            if not site:
                continue
            lines = self.filtered(lambda l, o=order: l.order_id == o and not l.project_id
                                  and l.product_id.construction_creates_site)
            if lines:
                # sudo: quien confirma es de Ventas y puede no escribir en
                # Proyecto; solo se fija la obra de sus líneas.
                lines.sudo().project_id = site
        return super()._timesheet_service_generation()

    def _timesheet_create_project_prepare_values(self):
        """Servicio que crea una obra: el proyecto nace marcado como obra y
        con esta venta como orden de venta del contrato."""
        values = super()._timesheet_create_project_prepare_values()
        if self.product_id.construction_creates_site:
            values.update(is_construction_site=True,
                          construction_sale_order_id=self.order_id.id,
                          user_id=self.order_id.company_id.construction_default_manager_id.id)
            order = self.order_id
            if not order.construction_site_code_fixed:
                # Paquete 21, CR-164: también si la línea que crea la obra se
                # agrega a la venta ya confirmada.
                order._construction_fix_site_code()
            code = order._construction_new_site_code()
            if code:
                values['construction_code'] = code
        return values

    def _timesheet_create_project(self):
        """Con un código de obra, la obra se llama
        «<código> <nombre de la obra>» (Odoo le agrega el producto o la
        plantilla al nombre)."""
        project = super()._timesheet_create_project()
        order = self.order_id
        code = order._construction_new_site_code()
        if self.product_id.construction_creates_site and code:
            site_name = (order.construction_site_name or '').strip() or code
            project.name = '%s %s' % (code, site_name)
        return project
