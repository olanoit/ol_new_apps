# -*- coding: utf-8 -*-
"""Ajuste de inventario por aprobar (paquete 23 de CREVAL, CR-183).

Guarda lo contado: las existencias (``stock.quant``) se unen y se borran solas,
así que cada línea se busca otra vez por producto, ubicación, lote, paquete y
propietario al aplicarla."""
from odoo import api, fields, models
from odoo.exceptions import UserError

QUANT_KEYS = ('product_id', 'location_id', 'lot_id', 'package_id', 'owner_id')


class StockInventoryApproval(models.Model):
    _name = 'stock.inventory.approval'
    _description = 'Ajuste de inventario por aprobar'
    _inherit = ['mail.thread', 'approval.route.mixin']
    _order = 'id desc'
    _check_company_auto = True

    _construction_approval_document_type = 'stock_adjustment'

    name = fields.Char(string='Número', required=True, readonly=True, copy=False, default='/')
    company_id = fields.Many2one(
        'res.company', string='Compañía', required=True, readonly=True, index=True,
        default=lambda self: self.env.company)
    currency_id = fields.Many2one(related='company_id.currency_id')
    state = fields.Selection([
        ('to_approve', 'Por aprobar'),
        ('done', 'Aplicado'),
        ('returned', 'Devuelto a conteo'),
    ], string='Estado', required=True, readonly=True, default='to_approve', tracking=True)
    user_id = fields.Many2one(
        'res.users', string='Solicita', required=True, readonly=True,
        default=lambda self: self.env.user)
    reason = fields.Char(string='Motivo del ajuste', readonly=True)
    counting_date = fields.Datetime(
        string='Fecha del conteo', readonly=True,
        help='Fecha de los movimientos del ajuste. Vacía: la de su aplicación.')
    return_reason = fields.Char(string='Por qué se devolvió', readonly=True)
    line_ids = fields.One2many(
        'stock.inventory.approval.line', 'approval_id', string='Líneas', readonly=True)
    line_count = fields.Integer(string='N.º de líneas', compute='_compute_amounts', store=True)
    amount_diff = fields.Monetary(
        string='Valor de la diferencia', compute='_compute_amounts', store=True,
        help='Sobrantes menos faltantes, al costo del producto.')
    amount_total = fields.Monetary(
        string='Valor ajustado', compute='_compute_amounts', store=True,
        help='Suma de sobrantes y faltantes sin compensarlos. Es el monto de la ruta.')

    @api.depends('line_ids.value')
    def _compute_amounts(self):
        for approval in self:
            values = approval.line_ids.mapped('value')
            approval.line_count = len(values)
            approval.amount_diff = sum(values)
            approval.amount_total = sum(abs(value) for value in values)

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('name', '/') == '/':
                vals['name'] = self.env['ir.sequence'].with_company(
                    vals.get('company_id')).next_by_code('stock.inventory.approval') or '/'
        return super().create(vals_list)

    # ------------------------------------------------------------------
    # Ruta
    # ------------------------------------------------------------------
    def _construction_approval_info(self):
        self.ensure_one()
        return {
            'values': {'all': {'percent': 0.0, 'amount': self.amount_total}},
            'amount': self.amount_total,
            'reason': self.reason or '',
            'lines': [{
                'product_id': line.product_id.id,
                'description': self.env._(
                    '%(product)s · %(where)s · contado %(counted)s, en sistema %(system)s',
                    product=line.product_id.display_name, where=line._place_name(),
                    counted='%g' % line.quantity_counted, system='%g' % line.quantity_system),
                'quantity': line.quantity_diff,
                'product_uom_id': line.product_uom_id.id,
                'route_subtotal': line.value,
            } for line in self.line_ids],
        }

    def _outdated_lines(self):
        """Las líneas cuyas existencias ya no son las de la solicitud."""
        return self.line_ids.filtered(
            lambda l: l.product_uom_id.compare(l._current_quantity(), l.quantity_system) != 0)

    def _construction_approval_granted(self, request):
        self.ensure_one()
        if self._construction_awaiting_approval() and self._outdated_lines():
            # Aprobada por otro camino que no la devolvió antes (forzada).
            raise UserError(self.env._(
                'Las existencias de %s cambiaron desde la solicitud: rechácela para volver a '
                'contar.', self.name))
        return super()._construction_approval_granted(request)

    def _construction_approval_release(self):
        """Aprobado: se aplican todas las líneas con el inventario nativo."""
        self.ensure_one()
        quants = self.env['stock.quant']
        for line in self.line_ids:
            quant = line._quant(create=True)
            quant.write({'inventory_quantity': line.quantity_counted,
                         'accounting_date': line.accounting_date})
            quants |= quant
        context = {'inventory_mode': True}
        if self.reason:
            context['inventory_name'] = self.reason
        quants.with_context(**context).action_apply_inventory(self.counting_date or None)
        self.state = 'done'

    def _construction_approval_back(self):
        """Rechazado, cancelado o retirado: lo contado vuelve al conteo."""
        self._restore_counts()
        self.write({'state': 'returned'})

    def _construction_approval_refused(self, request):
        waiting = self._construction_awaiting_approval()
        super()._construction_approval_refused(request)
        if waiting:
            self.return_reason = request.construction_refuse_reason \
                or self.env._('Solicitud cancelada')

    def _restore_counts(self, outdated=()):
        """Deja otra vez lo contado en «Inventario físico», salvo lo que hay
        que contar de nuevo: esas líneas quedan sin conteo y asignadas."""
        for approval in self:
            for line in approval.line_ids:
                quant = line._quant(create=True)
                if quant.inventory_quantity_set:
                    # Alguien ya la contó otra vez.
                    continue
                vals = {'user_id': approval.user_id.id,
                        'inventory_date': fields.Date.context_today(approval)}
                if line not in outdated:
                    vals.update(inventory_quantity=line.quantity_counted,
                                accounting_date=line.accounting_date)
                quant.write(vals)

    def _return_outdated(self):
        """Las existencias cambiaron: la solicitud se cancela, se avisa y se
        vuelve a contar."""
        self.ensure_one()
        outdated = self._outdated_lines()
        reason = self.env._('Las existencias cambiaron desde la solicitud: %s', '; '.join(
            self.env._('%(product)s en %(where)s, de %(before)s a %(now)s',
                       product=line.product_id.display_name, where=line._place_name(),
                       before='%g' % line.quantity_system, now='%g' % line._current_quantity())
            for line in outdated))
        self._construction_cancel_open_approvals()
        self._restore_counts(outdated)
        self.write({'state': 'returned', 'return_reason': reason})
        self.construction_approval_ids[:1].message_post(body=reason)
        self.message_post(body=reason, partner_ids=self.user_id.partner_id.ids)

    def action_withdraw_approval(self):
        """Quien lo pidió (o el administrador de Inventario) lo retira."""
        self.ensure_one()
        if self.state != 'to_approve':
            return True
        if self.user_id != self.env.user and not self.env.user.has_group(
                'stock.group_stock_manager'):
            raise UserError(self.env._('Solo %s puede retirar esta solicitud.', self.user_id.name))
        # sudo: el documento lo mueve el sistema; se comprobó quién lo retira.
        approval_sudo = self.sudo()
        approval_sudo._construction_cancel_open_approvals()
        approval_sudo._construction_approval_back()
        approval_sudo.return_reason = self.env._('Retirado por %s', self.env.user.name)
        return self.env['stock.quant'].action_view_inventory()


class StockInventoryApprovalLine(models.Model):
    _name = 'stock.inventory.approval.line'
    _description = 'Línea del ajuste de inventario por aprobar'
    _order = 'approval_id, location_id, product_id, id'
    _check_company_auto = True

    approval_id = fields.Many2one(
        'stock.inventory.approval', string='Ajuste', required=True, ondelete='cascade', index=True)
    state = fields.Selection(related='approval_id.state', store=True, index=True)
    company_id = fields.Many2one(related='approval_id.company_id', store=True)
    currency_id = fields.Many2one(related='company_id.currency_id')
    product_id = fields.Many2one(
        'product.product', string='Producto', required=True, index=True, check_company=True)
    product_uom_id = fields.Many2one(related='product_id.uom_id', string='Unidad')
    location_id = fields.Many2one(
        'stock.location', string='Ubicación', required=True, check_company=True)
    lot_id = fields.Many2one('stock.lot', string='Lote o serie', check_company=True)
    package_id = fields.Many2one('stock.package', string='Paquete', check_company=True)
    owner_id = fields.Many2one('res.partner', string='Propietario', check_company=True)
    quantity_system = fields.Float(string='En sistema', digits='Product Unit')
    quantity_counted = fields.Float(string='Contado', digits='Product Unit')
    quantity_diff = fields.Float(
        string='Diferencia', digits='Product Unit', compute='_compute_value', store=True)
    unit_cost = fields.Monetary(string='Costo')
    value = fields.Monetary(string='Valor', compute='_compute_value', store=True)
    accounting_date = fields.Date(string='Fecha contable')

    @api.depends('quantity_system', 'quantity_counted', 'unit_cost')
    def _compute_value(self):
        for line in self:
            line.quantity_diff = line.quantity_counted - line.quantity_system
            line.value = line.company_id.currency_id.round(line.quantity_diff * line.unit_cost)

    def _place_name(self):
        self.ensure_one()
        return ' · '.join(filter(None, [
            self.location_id.display_name, self.lot_id.name, self.package_id.name,
            self.owner_id.name]))

    def _quant_key(self):
        self.ensure_one()
        return tuple(self[name].id for name in QUANT_KEYS)

    def _quant(self, create=False):
        """Las existencias de la línea, en el orden en que las toma Odoo."""
        self.ensure_one()
        # sudo: las existencias las mueve el sistema con lo ya aprobado.
        Quant = self.env['stock.quant'].sudo().with_context(
            inventory_mode=False, inventory_report_mode=False)
        quants = Quant.search(
            [(name, '=', self[name].id) for name in QUANT_KEYS], order='id')
        if quants:
            return quants[0]
        return Quant.create({
            name: self[name].id for name in QUANT_KEYS}) if create else Quant

    def _current_quantity(self):
        return self._quant().quantity
