# -*- coding: utf-8 -*-
"""El ajuste de inventario en la tabla de rutas (paquete 23 de CREVAL, CR-183).

Todas las vías de una persona terminan en ``action_apply_inventory`` («Aplicar»,
«Aplicar todo», el lector de códigos, «Actualizar cantidad») o en
``_apply_inventory`` con el modo inventario (la cantidad a mano del producto).
Los movimientos de una recepción, un despacho, una fabricación o el punto de
venta no pasan por aquí."""
from odoo import api, fields, models
from odoo.exceptions import UserError

from odoo.addons.al_approval_route.models.approval_route_mixin import APPROVAL_GRANTED

from .stock_inventory_approval import QUANT_KEYS

COUNT_FIELDS = {'inventory_quantity', 'inventory_quantity_auto_apply', 'inventory_quantity_set'}


class StockQuant(models.Model):
    _inherit = 'stock.quant'

    inventory_approval_id = fields.Many2one(
        'stock.inventory.approval', string='Ajuste por aprobar',
        compute='_compute_inventory_approval_id', compute_sudo=True)

    @api.depends('product_id', 'location_id', 'lot_id', 'package_id', 'owner_id')
    def _compute_inventory_approval_id(self):
        lines = self.env['stock.inventory.approval.line'].search([
            ('state', '=', 'to_approve'), ('product_id', 'in', self.product_id.ids),
            ('location_id', 'in', self.location_id.ids)]) if self.product_id else ()
        by_key = {line._quant_key(): line.approval_id for line in lines}
        for quant in self:
            quant.inventory_approval_id = by_key.get(
                tuple(quant[name].id for name in QUANT_KEYS), False)

    # ------------------------------------------------------------------
    # Qué espera aprobación
    # ------------------------------------------------------------------
    def _inventory_by_person(self):
        """Lo aplica una persona. Con el modo inventario, Odoo sigue como
        superusuario (la cantidad a mano), por eso no basta con ``su``."""
        context = self.env.context
        if context.get('construction_approval_granted') is APPROVAL_GRANTED:
            return False
        return bool(not self.env.su or context.get('inventory_mode')
                    or context.get('inventory_report_mode'))

    def _inventory_approval_groups(self):
        """{compañía: existencias} de lo que la ruta de su compañía detiene."""
        result = {}
        if not self._inventory_by_person():
            return result
        # sudo: quien cuenta no administra la tabla de rutas ni ve los costos.
        Route_sudo = self.env['construction.approval.route'].sudo()
        by_company = {}
        for quant in self:
            company = quant.company_id or self.env.company
            by_company[company] = by_company.get(company, self.browse()) | quant
        for company, quants in by_company.items():
            if company.construction_approval_engine != 'approvals' or not any(
                    q.product_uom_id.compare(q.inventory_quantity, q.quantity) for q in quants):
                # Contar lo mismo que hay no cambia nada: no se aprueba.
                continue
            approval = self.env['stock.inventory.approval'].sudo().new(
                quants._inventory_approval_vals(company))
            amount = sum(abs(line.value) for line in approval.line_ids)
            if Route_sudo._construction_ladder(
                    company, 'stock_adjustment',
                    {'all': {'percent': 0.0, 'amount': amount}}, approval):
                result[company] = quants
        return result

    def _inventory_approval_vals(self, company, date=None):
        context = self.env.context
        return {
            'company_id': company.id,
            'user_id': self.env.user.id,
            'reason': context.get('inventory_name') or False,
            'counting_date': date or False,
            'line_ids': [fields.Command.create({
                **{name: quant[name].id for name in QUANT_KEYS},
                'quantity_system': quant.quantity,
                'quantity_counted': quant.inventory_quantity,
                'unit_cost': quant.product_id.sudo().with_company(company).standard_price,
                'accounting_date': quant.accounting_date,
            }) for quant in self],
        }

    def _inventory_request_approval(self, groups, date=None):
        """Una solicitud por compañía. Lo contado queda en la solicitud y sale
        del conteo: nadie lo aplica por otro lado mientras espera."""
        names = []
        for company, quants in groups.items():
            # sudo: el ajuste lo crea el sistema con lo que la persona contó.
            approval_sudo = self.env['stock.inventory.approval'].sudo().create(
                quants._inventory_approval_vals(company, date))
            approval = approval_sudo.with_env(self.env(su=False))
            approval._construction_set_approval_engine()
            approval._construction_submit_approval()
            quants_sudo = quants.sudo().with_context(
                construction_approval_granted=APPROVAL_GRANTED)
            quants_sudo.action_clear_inventory_quantity()
            quants_sudo.accounting_date = False
            names.append(approval_sudo.name)
        self.invalidate_recordset(['inventory_approval_id', 'inventory_quantity_auto_apply'])
        self.env.user._bus_send('simple_notification', {
            'title': self.env._('Ajuste enviado a aprobación'),
            'message': self.env._(
                '%s: las existencias cambian cuando se apruebe.',
                ', '.join(names)),
            'type': 'info',
        })

    # ------------------------------------------------------------------
    # Aplicar
    # ------------------------------------------------------------------
    def action_apply_inventory(self, date=None):
        if self._inventory_by_person() and self.filtered('is_outdated'):
            # Odoo pregunta primero qué conteo vale; al responder vuelve aquí.
            return super().action_apply_inventory(date)
        groups = self._inventory_approval_groups()
        if not groups:
            return super().action_apply_inventory(date)
        waiting = self.browse().union(*groups.values())
        rest = self - waiting
        if rest:
            super(StockQuant, rest).action_apply_inventory(date)
        self._inventory_request_approval(groups, date)
        return None

    def _apply_inventory(self, date=None):
        context = self.env.context
        if not (context.get('inventory_mode') or context.get('inventory_report_mode')):
            # Reconstrucciones internas de Odoo y lo que ya pasó por «Aplicar».
            return super()._apply_inventory(date)
        groups = self._inventory_approval_groups()
        if not groups:
            return super()._apply_inventory(date)
        rest = self - self.browse().union(*groups.values())
        if rest:
            super(StockQuant, rest)._apply_inventory(date)
        self._inventory_request_approval(groups, date)
        return None

    def write(self, vals):
        if COUNT_FIELDS & set(vals) and self._inventory_by_person() and self._is_inventory_mode():
            waiting = self.filtered('inventory_approval_id')
            if waiting:
                raise UserError(self.env._(
                    '%(product)s en %(location)s espera la aprobación del ajuste %(name)s. '
                    'Retírelo para contar otra vez.', product=waiting[0].product_id.display_name,
                    location=waiting[0].location_id.display_name,
                    name=waiting[0].sudo().inventory_approval_id.name))
        return super().write(vals)

    @api.ondelete(at_uninstall=False)
    def _unlink_except_wrong_permission(self):
        # Borrar existencias a mano las ajusta a cero.
        if not self.env.is_superuser() and self.env.user.has_group('stock.group_stock_manager'):
            quants = self.with_context(inventory_mode=True)
            quants.inventory_quantity = 0
            if quants._inventory_approval_groups():
                raise UserError(self.env._(
                    'Las existencias no se borran: cuente 0 y aplique el ajuste para que se '
                    'apruebe.'))
        return super()._unlink_except_wrong_permission()
