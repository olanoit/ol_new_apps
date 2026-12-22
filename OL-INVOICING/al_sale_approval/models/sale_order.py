# -*- coding: utf-8 -*-
from odoo import _, api, fields, models
from odoo.exceptions import UserError

APPROVAL_STATES = [
    ('not_required', 'No requiere'),
    ('to_request', 'Por solicitar'),
    ('pending', 'En aprobación'),
    ('refused', 'Rechazada'),
    ('approved', 'Aprobada'),
]


class SaleOrder(models.Model):
    _name = 'sale.order'
    _inherit = ['sale.order', 'approval.route.mixin']

    _construction_approval_document_type = 'sale_order'

    sale_approval_exempt = fields.Boolean(
        string='Sin aprobación (carga histórica)', copy=False,
        groups='sales_team.group_sale_manager',
        help='Orden cargada de otro sistema: se confirma sin solicitud aprobada.')
    sale_approval_required = fields.Boolean(
        string='Requiere aprobación', compute='_compute_sale_approval')
    sale_approval_state = fields.Selection(
        APPROVAL_STATES, string='Aprobación', compute='_compute_sale_approval')
    sale_approval_request_count = fields.Integer(compute='_compute_sale_approval')
    # M123-13: con el parámetro de la compañía, «Confirmar» no se ve mientras
    # la aprobación no esté aprobada.
    sale_approval_hide_confirm = fields.Boolean(compute='_compute_sale_approval')

    def _sale_approval_domain(self):
        """Solicitudes de la orden: las enlazadas y las anteriores al módulo
        con el número de la orden como referencia."""
        self.ensure_one()
        category = self.company_id.sale_approval_category_id
        domain = [('sale_order_id', '=', self.id)]
        if self.name and category:
            domain = ['|'] + domain + ['&', ('category_id', '=', category.id),
                                       ('reference', '=', self.name)]
        return domain

    def _sale_approval_requests(self):
        # sudo: el vendedor puede no ver las solicitudes de otros en Aprobaciones;
        # solo se lee su estado.
        return self.env['approval.request'].sudo().search(self._sale_approval_domain()) \
            if self.id else self.env['approval.request']

    @api.depends('order_line.product_id', 'amount_total', 'company_id', 'name', 'sale_approval_exempt',
                 'company_id.sale_approval_hide_confirm')
    @api.depends_context('uid')
    def _compute_sale_approval(self):
        for order in self:
            exempt = order.sudo().sale_approval_exempt
            required = not exempt and any(
                order.order_line.product_id.product_tmpl_id.mapped('sale_approval_required')) \
                and not order._sale_approval_under_routes()
            requests_sudo = order._sale_approval_requests()
            order.sale_approval_required = required
            order.sale_approval_request_count = len(requests_sudo)
            statuses = set(requests_sudo.mapped('request_status'))
            if not required:
                state = 'not_required'
            elif 'approved' in statuses and not order._sale_approval_outdated(requests_sudo):
                state = 'approved'
            elif statuses & {'new', 'pending'}:
                state = 'pending'
            elif 'refused' in statuses:
                state = 'refused'
            else:
                state = 'to_request'
            order.sale_approval_state = state
            order.sale_approval_hide_confirm = bool(
                order.company_id.sale_approval_hide_confirm and required and state != 'approved')

    def action_confirm(self):
        for order in self:
            if order.sale_approval_required and order.sale_approval_state != 'approved':
                raise UserError(_(
                    'La orden %(order)s necesita una solicitud aprobada en Aprobaciones '
                    '(«Solicitar aprobación») antes de confirmarse.', order=order.name))
        return super().action_confirm()

    def _sale_approval_check_request(self):
        """Gancho: comprobaciones de otros módulos antes de crear la
        solicitud (p. ej. el código de obra del planificador)."""
        self.ensure_one()

    def action_request_sale_approval(self):
        """Crea la solicitud con los tramos que apliquen por su monto."""
        self.ensure_one()
        self._sale_approval_check_request()
        if self.sale_approval_state not in ('to_request', 'refused'):
            raise UserError(_('La orden %s no tiene una aprobación por solicitar.', self.name))
        if not self._sale_approval_ladder():
            raise UserError(_(
                'No hay rutas de aprobación para las órdenes de venta. Configúrelas en '
                'Aprobaciones › Configuración › Rutas de aprobación.'))
        self._construction_submit_approval()
        return True

    # ------------------------------------------------------------------
    # Rutas (paquete 1.32, M132-04)
    # ------------------------------------------------------------------
    def _sale_approval_amount(self):
        """Total de la orden en la moneda de la compañía."""
        self.ensure_one()
        return self.currency_id._convert(
            self.amount_total, self.company_id.currency_id, self.company_id,
            self.date_order or fields.Date.today())

    def _sale_approval_ladder(self):
        self.ensure_one()
        # sudo: el vendedor no administra la tabla de rutas, solo la consulta.
        return self.env['construction.approval.route'].sudo()._construction_ladder(
            self.company_id, 'sale_order',
            {'all': {'percent': 0.0, 'amount': self._sale_approval_amount()}}, self)

    def _sale_approval_under_routes(self):
        """Hay rutas de venta en la compañía, pero el monto no llega a ninguna."""
        self.ensure_one()
        # sudo: lo mismo que al armar la escalera.
        return not self._sale_approval_ladder() and bool(
            self.env['construction.approval.route'].sudo().search_count([
                ('company_id', '=', self.company_id.id), ('document_type', '=', 'sale_order')],
                limit=1))

    def _sale_approval_outdated(self, requests_sudo):
        """El monto subió después de aprobarse y pide un tramo que esa
        solicitud no tuvo."""
        self.ensure_one()
        approved = requests_sudo.filtered(lambda r: r.request_status == 'approved').sorted('id')[-1:]
        if not approved.construction_res_model:
            return False
        if self.company_id.currency_id.compare_amounts(
                self._sale_approval_amount(), approved.construction_amount) <= 0:
            return False
        routes = self.env['construction.approval.route'].sudo()
        for step in approved._construction_step_results():
            routes |= step['route']
        return bool(self._sale_approval_ladder() - routes)

    def _construction_awaiting_approval(self):
        # Aprobar no confirma la orden: mientras no se confirme, la solicitud
        # todavía se puede rechazar o retirar.
        self.ensure_one()
        return self.state in ('draft', 'sent')

    def _construction_approval_info(self):
        self.ensure_one()
        amount = self._sale_approval_amount()
        rate = amount / self.amount_total if self.amount_total else 1.0
        return {
            'values': {'all': {'percent': 0.0, 'amount': amount}},
            'amount': amount,
            'reason': '',
            'lines': [{
                'product_id': line.product_id.id,
                'description': line.name,
                'quantity': line.product_uom_qty,
                'product_uom_id': line.product_uom_id.id,
                'route_subtotal': line.price_subtotal * rate,
            } for line in self.order_line.filtered(lambda l: not l.display_type)],
            'extra_vals': {'sale_order_id': self.id, 'partner_id': self.partner_id.id},
        }

    def _construction_approval_release(self):
        """Aprobada: se habilita «Confirmar»; la confirma quien vende."""

    def _construction_approval_back(self):
        """Rechazada: la cotización sigue igual, con el motivo en su historial."""

    def _action_cancel(self):
        res = super()._action_cancel()
        self._construction_cancel_open_approvals()
        return res

    def action_view_sale_approvals(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': _('Aprobaciones'),
            'res_model': 'approval.request',
            'view_mode': 'list,form',
            'domain': self._sale_approval_domain(),
        }
