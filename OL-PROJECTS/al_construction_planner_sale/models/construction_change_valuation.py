# -*- coding: utf-8 -*-
"""Adicionales y deductivos en la valorización (paquete 27 de CREVAL, CR-207).

La línea de la venta que nace de un cambio de obra (``change.sale_line_id``)
avanza por separado del contrato: no amortiza el adelanto, no mueve el pie y
mide lo que el cambio agrega. Lo que un cambio quita sigue restando en su
partida, y la línea del deductivo sigue el avance de esa partida. La
valorización por hitos de unidad queda como estaba."""
from collections import defaultdict

from markupsafe import Markup

from odoo import api, fields, models
from odoo.exceptions import ValidationError


class SaleOrderLine(models.Model):
    _inherit = 'sale.order.line'

    construction_change_ids = fields.One2many(
        'construction.change.order', 'sale_line_id', string='Cambios de obra',
        groups='al_construction_planner.group_planner_user')

    def _construction_from_change(self):
        """Las líneas de estas que nacieron de un cambio de obra."""
        # sudo: contabilidad y ventas no leen los cambios; solo se mira qué
        # líneas tienen uno.
        return self.filtered(lambda l: l.sudo().construction_change_ids)


class ProjectProject(models.Model):
    _inherit = 'project.project'

    def _construction_split_change_lines(self, partidas, ids):
        """De ``{partida: ids de líneas del plan}``, pasa a la línea de cada
        cambio lo que ese cambio agrega. Un cambio sin línea en la venta (de
        rehacer, sin precio o con la venta bloqueada) sigue en su partida."""
        changed = partidas._construction_from_change()
        if not changed:
            return ids
        PlanLine = self.env['construction.resource.plan.line']
        result = defaultdict(list)
        for sale_line, line_ids in ids.items():
            for plan_line in PlanLine.browse(line_ids):
                # sudo: solo se lee a qué línea de la venta fue el cambio.
                target = plan_line.sudo().change_id.sale_line_id.sudo(False) \
                    if plan_line.qty_planned > 0 else PlanLine.env['sale.order.line']
                result[target if target in changed else sale_line].append(plan_line.id)
        return result

    def _construction_progress_lines(self, lines_by_partida):
        """``{partida: líneas del plan con que se mide su avance}``: las suyas
        o, en un deductivo, las de las partidas que reduce. Solo para medir el
        avance: el costo de esas líneas ya está en su partida."""
        result = dict(lines_by_partida)
        SaleLine = self.env['sale.order.line']
        changed = SaleLine.union(*lines_by_partida)._construction_from_change() \
            if lines_by_partida else SaleLine
        pending = changed.filtered(lambda l: not lines_by_partida[l])
        if not pending:
            return result
        for sale_line in pending:
            # sudo: solo se compara el cambio de cada línea del plan.
            changes_sudo = sale_line.sudo().construction_change_ids
            followed = self.env['construction.resource.plan.line']
            for lines in lines_by_partida.values():
                if lines.sudo().change_id & changes_sudo:
                    followed |= lines
            result[sale_line] = followed
        return result

    def _construction_site_address_partner(self):
        """CR-208: primero la dirección de entrega de la venta de la obra, si
        no es la misma del cliente."""
        self.ensure_one()
        # sudo: la venta es de Ventas; solo se imprime la dirección.
        project_sudo = self.sudo()
        order_sudo = project_sudo.construction_sale_order_id or project_sudo.sale_order_id
        if order_sudo.partner_shipping_id and \
                order_sudo.partner_shipping_id != order_sudo.partner_id:
            return order_sudo.partner_shipping_id
        return super()._construction_site_address_partner()


class ConstructionContract(models.Model):
    _inherit = 'construction.contract'

    @api.depends('sale_order_id', 'partner_id')
    def _compute_attention_partner_id(self):
        """CR-208: la persona del cliente a la que se hizo la venta, si la
        hay; lo elegido se conserva mientras sea del mismo cliente."""
        for contract in self:
            company = contract.partner_id.commercial_partner_id
            current = contract.attention_partner_id
            if current and current.commercial_partner_id == company:
                contract.attention_partner_id = current
                continue
            contact = contract.sale_order_id.partner_id
            contract.attention_partner_id = contact \
                if contact and not contact.is_company and contact != company \
                and contact.commercial_partner_id == company else False

    @api.constrains('attention_partner_id', 'partner_id')
    def _check_attention_partner_id(self):
        for contract in self:
            contact = contract.attention_partner_id
            if contact and contact.commercial_partner_id != \
                    contract.partner_id.commercial_partner_id:
                raise ValidationError(self.env._(
                    '«Atención» debe ser un contacto de %(partner)s: %(contact)s es de otro '
                    'cliente.', partner=contract.partner_id.commercial_partner_id.display_name,
                    contact=contact.display_name))


class ConstructionValuation(models.Model):
    _inherit = 'construction.valuation'

    client_warning_html = fields.Html(
        string='Avisos', compute='_compute_client_warning_html', sanitize=False)

    @api.model
    def _construction_signed_amount(self, amount, price):
        """Un importe del periodo con el signo del precio: el de un deductivo
        va entre su precio y cero (CR-207, punto 5)."""
        return min(amount, 0.0) if price < 0 else max(amount, 0.0)

    def _construction_change_valuation_lines(self):
        """Las líneas de cambios de obra. Por hitos de unidad no se separan:
        cada hito ya parte lo del contrato y lo del cambio."""
        lines = self.filtered(lambda v: not v.contract_id).line_ids
        changed = lines.sale_line_id._construction_from_change()
        return lines.filtered(lambda l: l.sale_line_id in changed)

    def _construction_changes_without_sale(self):
        """Cambios aprobados con precio al cliente que no llegaron a la venta."""
        self.ensure_one()
        return self.env['construction.change.order'].search([
            ('project_id', '=', self.project_id.id), ('state', '=', 'approved'),
            ('kind', '!=', 'rework'), ('sale_line_id', '=', False),
        ]).filtered(lambda c: not c.sale_currency_id.is_zero(c.amount_sale))

    def _construction_client_warnings(self):
        """Avisos de la ficha antes de enviar la valorización."""
        self.ensure_one()
        return [Markup(self.env._(
            '%(change)s está aprobado y no tiene línea en la venta %(order)s: no entra a esta '
            'valorización.')) % {
                'change': Markup('<a href="/odoo/construction.change.order/%s">%s</a>') % (
                    change.id, change.name),
                'order': self.sale_order_id.name or ''}
            for change in self._construction_changes_without_sale()]

    @api.depends('state', 'amount_amortization', 'cutoff_date', 'project_id')
    def _compute_client_warning_html(self):
        for valuation in self:
            warnings = valuation._construction_client_warnings() \
                if valuation.state in ('draft', 'sent', 'observed') and valuation._origin else []
            valuation.client_warning_html = Markup('').join(
                Markup('<div class="alert alert-warning mb-2" role="alert">%s</div>') % text
                for text in warnings) or False
