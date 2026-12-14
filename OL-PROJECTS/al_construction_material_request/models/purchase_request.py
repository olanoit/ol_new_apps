# -*- coding: utf-8 -*-
from odoo import api, fields, models
from odoo.exceptions import AccessError, UserError
from odoo.tools.misc import formatLang

CLOSE_GROUP = 'al_construction_material_request.group_purchase_request_close'
MANAGER_GROUP = 'purchase_request.group_purchase_request_manager'


class PurchaseRequest(models.Model):
    _inherit = 'purchase.request'

    construction_request_id = fields.Many2one(
        'construction.material.request', string='Requerimiento de obra',
        index='btree_not_null', copy=False, readonly=True)
    # Paquete 14, CR-123: quien compra, aparte de quien pidió.
    construction_buyer_id = fields.Many2one(
        'res.users', string='Comprador', index='btree_not_null', copy=False, tracking=True,
        help='Quien procesó el requerimiento de obra, creó la compra masiva o hizo la primera '
             'solicitud de presupuesto.')
    construction_project_id = fields.Many2one(
        'project.project', string='Obra', compute='_compute_construction_project_id', store=True,
        index='btree_not_null')
    construction_approver_label = fields.Char(
        string='Aprobador (lista)', compute='_compute_construction_approver_label')
    al_to_order_label = fields.Char(
        string='Por ordenar', compute='_compute_al_to_order', compute_sudo=True,
        help='Productos del requerimiento con cantidad que aún no está en una orden de compra.')
    al_has_to_order = fields.Boolean(
        string='Queda por ordenar', compute='_compute_al_to_order', compute_sudo=True)
    # También con todo en solicitudes sin confirmar: se cotiza a otro proveedor.
    al_can_quote = fields.Boolean(
        string='Se puede cotizar', compute='_compute_al_to_order', compute_sudo=True)
    al_can_work = fields.Boolean(string='Puede trabajarlo', compute='_compute_al_can_work')
    # Paquete 14, CR-117: el cierre automático se deshace si baja una orden; el
    # que decidió una persona, no.
    al_auto_closed = fields.Boolean(string='Cerrado solo', copy=False, readonly=True)
    # Quien consulta su requerimiento no tiene por qué leer Compras ni
    # Inventario: los contadores se calculan sin sus permisos.
    purchase_count = fields.Integer(compute_sudo=True)
    move_count = fields.Integer(compute_sudo=True)

    @api.depends('construction_request_id.project_id')
    def _compute_construction_project_id(self):
        for request in self:
            request.construction_project_id = request.construction_request_id.project_id

    @api.depends('assigned_to', 'construction_request_id')
    def _compute_construction_approver_label(self):
        for request in self:
            request.construction_approver_label = request.assigned_to.name or (
                self.env._('(aprobado en el requerimiento de obra)')
                if request.construction_request_id else False)

    @api.depends('state', 'line_ids.al_qty_to_order', 'line_ids.purchase_lines.state')
    def _compute_al_to_order(self):
        for request in self:
            lines = request.line_ids.filtered(lambda line: line._al_is_to_order())
            count = len(lines.product_id) or len(lines)
            request.al_has_to_order = bool(lines)
            request.al_can_quote = bool(lines) or any(
                line._al_is_quoted() for line in request.line_ids)
            request.al_to_order_label = False if not count else (
                self.env._('1 producto') if count == 1
                else self.env._('%s productos', count))

    @api.depends_context('uid')
    def _compute_al_can_work(self):
        for request in self:
            request.al_can_work = not request._origin or request._origin.has_access('write')

    # ------------------------------------------------------------------
    # Estados (paquete 14, CR-117)
    # ------------------------------------------------------------------
    @api.model_create_multi
    def create(self, vals_list):
        if not self.env.su and not self.env.user.has_group(MANAGER_GROUP) and any(
                vals.get('state', 'draft') not in ('draft', 'to_approve') for vals in vals_list):
            raise AccessError(self.env._(
                'El requerimiento de compra lo aprueba su aprobador.'))
        return super().create(vals_list)

    def write(self, vals):
        if vals.get('state') and not self.env.su:
            self._al_check_state_change(vals['state'])
        return super().write(vals)

    def _al_check_state_change(self, state):
        """Los botones se ven según el grupo; el servidor lo exige también:
        logística escribe todos los requerimientos, pero ni los aprueba ni los
        cierra con saldo."""
        requests = self.filtered(lambda request: request.state != state)
        if not requests:
            return
        user = self.env.user
        if state == 'done':
            if not user.has_group(CLOSE_GROUP):
                raise AccessError(self.env._(
                    'Cerrar un requerimiento de compra con saldo pide el permiso «Cierra '
                    'requerimientos de compra».'))
            return
        decision = state in ('approved', 'draft') or (
            state == 'rejected' and 'to_approve' in requests.mapped('state'))
        if decision and not user.has_group(MANAGER_GROUP):
            raise AccessError(self.env._(
                'Aprobar, rechazar o devolver a borrador un requerimiento de compra le toca a su '
                'aprobador.'))

    def button_rejected(self):
        live = self.filtered(lambda request: request.state in ('approved', 'in_progress'))
        if live and not self.env.su:
            raise UserError(self.env._(
                '%s ya está aprobado: ciérrelo con «Cerrar requerimiento».',
                ', '.join(live.mapped('name'))))
        self._al_close_approver_activity(self.env._('Rechazado'))
        return super().button_rejected()

    def _al_notify_approver(self):
        """Actividad para el «Aprobador» al solicitar la aprobación (paquete 14,
        CR-116); se cierra cuando se decide."""
        for request in self.filtered('assigned_to'):
            if request.assigned_to == self.env.user:
                continue
            request.activity_schedule(
                'al_construction_material_request.mail_activity_purchase_request_approval',
                user_id=request.assigned_to.id,
                note=self.env._(
                    'Costo estimado: %s', formatLang(
                        self.env, request.estimated_cost, currency_obj=request.currency_id)))

    def _al_close_approver_activity(self, feedback):
        # sudo: cierra la actividad del aprobador quien decide o retira la
        # solicitud.
        self.sudo().activity_feedback(
            ['al_construction_material_request.mail_activity_purchase_request_approval'],
            feedback=feedback)

    def button_to_approve(self):
        res = super().button_to_approve()
        self._al_notify_approver()
        return res

    def button_approved(self):
        res = super().button_approved()
        self._al_close_approver_activity(self.env._('Aprobado'))
        return res

    def button_draft(self):
        live = self.filtered(lambda request: request.state in ('approved', 'in_progress', 'done'))
        if live and not self.env.su:
            raise UserError(self.env._(
                '%s ya está aprobado: no vuelve a borrador porque sus cantidades pueden estar '
                'pedidas al proveedor.', ', '.join(live.mapped('name'))))
        self._al_close_approver_activity(self.env._('Devuelto a borrador'))
        return super().button_draft()

    def action_al_open_close_wizard(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': self.env._('Cerrar requerimiento'),
            'res_model': 'al.purchase.request.close.wizard',
            'view_mode': 'form',
            'target': 'new',
            'context': {'default_request_id': self.id},
        }

    def _al_close(self, reason):
        """Cierra con saldo: el motivo queda en el historial y avisa al
        solicitante y al comprador."""
        self.ensure_one()
        if not (self.env.su or self.env.user.has_group(CLOSE_GROUP)):
            raise AccessError(self.env._(
                'Cerrar un requerimiento de compra con saldo pide el permiso «Cierra '
                'requerimientos de compra».'))
        if self.state not in ('approved', 'in_progress'):
            raise UserError(self.env._('Solo se cierra un requerimiento aprobado o en progreso.'))
        pending = [
            {'name': line.product_id.display_name or line.name,
             'qty': line._al_format_qty(line.al_qty_to_order)}
            for line in self.sudo().line_ids if line._al_is_to_order()]
        # sudo: el permiso de cierre (verificado arriba) no da el de editar el
        # requerimiento.
        request_sudo = self.sudo()
        request_sudo.write({'state': 'done', 'al_auto_closed': False})
        request_sudo.message_post(body=self.env['ir.qweb']._render(
            'al_construction_material_request.message_purchase_request_closed',
            {'lines': pending, 'reason': reason}), author_id=self.env.user.partner_id.id)
        for user in (self.requested_by | self.construction_buyer_id) - self.env.user:
            if user.active and not user.share:
                request_sudo.activity_schedule(
                    'mail.mail_activity_data_todo', user_id=user.id,
                    summary=self.env._('Requerimiento de compra cerrado'),
                    note=self.env._('Motivo del cierre: %s', reason))

    def _al_sync_closed_state(self):
        """Cierre automático: pasa a «Hecho» cuando no queda nada por ordenar
        y todas sus órdenes están confirmadas o canceladas. Si después se baja,
        borra o cancela una orden, vuelve a «En progreso»."""
        # sudo: lo dispara quien confirma o cambia la orden, que puede no
        # tener permiso sobre el requerimiento.
        for request in self.sudo():
            lines = request.line_ids.filtered(lambda line: not line.cancelled)
            orders = lines.purchase_lines.order_id
            complete = bool(lines) and not any(line._al_has_missing() for line in lines) \
                and any(order.state == 'purchase' for order in orders) \
                and all(order.state in ('purchase', 'cancel') for order in orders)
            if complete and request.state in ('approved', 'in_progress'):
                request.write({'state': 'done', 'al_auto_closed': True})
            elif not complete and request.state == 'done' and request.al_auto_closed:
                request.write({'state': 'in_progress', 'al_auto_closed': False})

    def _al_site_name(self):
        """Obra de la solicitud, para el origen de la orden de compra
        consolidada. El planificador agrega la obra de su plan."""
        self.ensure_one()
        request = self.construction_request_id
        return (request.area_id.name if request.request_type == 'internal'
                else request.project_id.name) or ''


class PurchaseRequestLine(models.Model):
    _inherit = 'purchase.request.line'

    construction_request_line_id = fields.Many2one(
        'construction.material.request.line', string='Línea de requerimiento de obra',
        index='btree_not_null', copy=False, readonly=True)
    # Compra masiva consolidada (v1.6, M16-01): OCA trata como pendiente lo no
    # recibido, aunque ya esté en una cotización; una segunda compra masiva lo
    # volvía a comprar.
    al_qty_to_order = fields.Float(
        string='Por ordenar', digits='Product Unit of Measure',
        compute='_compute_al_qty_to_order', store=True,
        help='Lo solicitado menos lo que ya está en órdenes de compra no canceladas, según la '
             'tabla de asignación de la solicitud.')

    # El residente lee su requerimiento sin leer Compras.
    purchased_qty = fields.Float(compute_sudo=True)
    # Paquete 15, CR-128: a quién y en qué órdenes se compra cada línea.
    al_supplier_label = fields.Char(
        string='Proveedor', compute='_compute_al_orders', compute_sudo=True,
        help='El de sus órdenes de compra; sin órdenes, el preferido del producto.')
    al_order_links = fields.Json(
        string='Órdenes de compra', compute='_compute_al_orders', compute_sudo=True)

    @api.depends('supplier_id', 'purchase_lines.order_id.name', 'purchase_lines.order_id.state',
                 'purchase_lines.order_id.partner_id')
    def _compute_al_orders(self):
        labels = {'draft': self.env._('Solicitud de presupuesto'),
                  'sent': self.env._('Solicitud de presupuesto'),
                  'purchase': self.env._('Orden de compra'),
                  'cancel': self.env._('Cancelado')}
        states = dict(self.env['purchase.order']._fields['state']._description_selection(self.env))
        for line in self:
            orders = line.purchase_lines.order_id.sorted('id')
            suppliers = orders.filtered(lambda o: o.state != 'cancel').partner_id \
                or line.supplier_id
            line.al_supplier_label = ', '.join(suppliers.mapped('display_name'))
            line.al_order_links = [{
                'id': order.id, 'name': order.name, 'state': order.state,
                'label': labels.get(order.state) or states.get(order.state),
            } for order in orders] or False

    @api.depends('product_qty', 'product_uom_id', 'cancelled', 'request_state',
                 'purchase_lines.product_qty', 'purchase_lines.product_uom_id',
                 'purchase_lines.state',
                 'purchase_request_allocation_ids.requested_product_uom_qty',
                 'purchase_request_allocation_ids.purchase_line_id',
                 'purchase_lines.purchase_request_allocation_ids.requested_product_uom_qty')
    def _compute_al_qty_to_order(self):
        for line in self:
            if line.cancelled or line.request_state in ('rejected', 'done'):
                line.al_qty_to_order = 0.0
                continue
            line.al_qty_to_order = line._al_missing_qty()

    def _al_missing_qty(self):
        """Lo pedido menos lo que está en órdenes no canceladas, en la unidad
        de la línea. Sale de la cantidad de la orden, no de lo que la tabla de
        asignación registró al crearla: si la orden compró menos, o se bajó,
        el resto vuelve a quedar por ordenar (paquete 14, CR-114)."""
        self.ensure_one()
        return max(self.product_qty - self._al_ordered_qty(), 0.0)

    def _al_has_missing(self):
        self.ensure_one()
        missing = self._al_missing_qty()
        return not self.product_uom_id.is_zero(missing) if self.product_uom_id else missing > 0

    def _al_is_to_order(self):
        self.ensure_one()
        qty = self.al_qty_to_order
        return not self.product_uom_id.is_zero(qty) if self.product_uom_id else qty > 0

    def _al_is_quoted(self):
        """Está en alguna solicitud de presupuesto sin confirmar."""
        self.ensure_one()
        return not self.cancelled and any(
            state in ('draft', 'sent', 'to approve')
            for state in self.purchase_lines.mapped('state'))

    def _al_format_qty(self, qty):
        self.ensure_one()
        return f"{formatLang(self.env, qty, digits=2)} {self.product_uom_id.name or ''}".strip()

    def _al_ordered_qty(self, states=None):
        """Parte de la línea en órdenes de compra, en su unidad.

        Una línea de OC que atiende a varias solicitudes (compra masiva
        consolidada) se reparte en proporción a lo que la tabla de asignación
        de OCA registra para cada una: con 165 para 100, 40 y 25, cada
        solicitud se lleva su parte. Si la atiende sola, se lleva toda la
        línea (como OCA). Las líneas de OC enlazadas sin asignación cuentan
        enteras.

        :param tuple states: solo las OC en estos estados; por defecto, las no
            canceladas.
        """
        self.ensure_one()
        return sum(
            self._al_ordered_from(po_line) for po_line in self.purchase_lines
            if po_line.state != 'cancel' and (not states or po_line.state in states))

    def _al_ordered_from(self, po_line):
        """Parte de la línea en ``po_line``, en su unidad."""
        self.ensure_one()
        uom = self.product_uom_id or po_line.product_uom_id
        po_qty = po_line.product_uom_id._compute_quantity(po_line.product_qty, uom)
        # Con entregas parciales, OCA pasa parte de la asignación al movimiento
        # pendiente y deja de apuntar a la línea de OC.
        allocations = po_line.purchase_request_allocation_ids \
            | po_line.move_ids.purchase_request_allocation_ids
        own = allocations.filtered(lambda a: a.purchase_request_line_id == self)
        total = sum(a.product_uom_id._compute_quantity(a.requested_product_uom_qty, uom)
                    for a in allocations)
        if not own or not total:
            return po_qty
        share = sum(a.product_uom_id._compute_quantity(a.requested_product_uom_qty, uom)
                    for a in own)
        return po_qty * share / total

    # OCA no declara de qué depende: leído dos veces en la misma operación
    # devolvía la cifra anterior.
    @api.depends('product_uom_id', 'purchase_lines.product_qty',
                 'purchase_lines.product_uom_id', 'purchase_lines.state',
                 'purchase_lines.purchase_request_allocation_ids.requested_product_uom_qty')
    def _compute_purchased_qty(self):
        """Comprado de la línea: su parte de cada línea de OC, no la línea
        entera (OCA suma la línea de OC completa en cada solicitud que atiende,
        y la compra masiva consolidada mostraba 140 comprados en cada una)."""
        for line in self:
            line.purchased_qty = line._al_ordered_qty()

    def _calc_new_qty(self, request_line, po_line=None, new_pr_line=False):
        """Cantidad de la línea de OC: lo que dice el asistente (paquete 14,
        CR-114). OCA suma lo pedido completo de las solicitudes enlazadas: al
        comprar el saldo de una solicitud volvía a comprar el total, y al
        agregar una a una línea existente dejaba fuera la última (M16-01). La
        línea nueva ya nace con su cantidad (y el mínimo del proveedor); a la
        existente se le suma lo que se agrega."""
        if not po_line or not request_line:
            return super()._calc_new_qty(request_line, po_line=po_line, new_pr_line=new_pr_line)
        if new_pr_line:
            return po_line.product_qty
        added = po_line.purchase_request_allocation_ids.filtered(
            lambda allocation: allocation.purchase_request_line_id == request_line
        ).sorted('id')[-1:]
        return po_line.product_qty + added.product_uom_id._compute_quantity(
            added.requested_product_uom_qty, po_line.product_uom_id)
