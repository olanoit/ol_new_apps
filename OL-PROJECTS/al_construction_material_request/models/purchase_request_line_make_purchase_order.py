# -*- coding: utf-8 -*-
from markupsafe import Markup

from odoo import api, fields, models
from odoo.exceptions import UserError
from odoo.tools.i18n import format_list


class PurchaseRequestLineMakePurchaseOrder(models.TransientModel):
    _inherit = 'purchase.request.line.make.purchase.order'

    # Paquete 15, CR-128: el proveedor va en cada línea. Este queda como el de
    # la solicitud que se está creando; escrito al crear el asistente (cargas,
    # pruebas) vale para todas las líneas.
    supplier_id = fields.Many2one(required=False)
    al_apply_supplier_id = fields.Many2one(
        'res.partner', string='Proveedor para las líneas marcadas',
        context={'res_partner_search_mode': 'supplier'})
    al_supplier_ids = fields.Many2many(
        'res.partner', string='Proveedores de las líneas', compute='_compute_al_summary')
    al_summary = fields.Html(
        string='Lo que se va a crear', compute='_compute_al_summary', sanitize=False)

    @api.model
    def default_get(self, fields_list):
        values = super().default_get(fields_list)
        # OCA propone un proveedor para todo: aquí cada línea trae el suyo.
        values.pop('supplier_id', None)
        return values

    @api.model_create_multi
    def create(self, vals_list):
        wizards = super().create(vals_list)
        for wizard, vals in zip(wizards, vals_list):
            if vals.get('supplier_id'):
                wizard.item_ids.al_supplier_id = vals['supplier_id']
        return wizards

    def _al_items_by_supplier(self):
        """[(proveedor, líneas con cantidad, solicitud existente que las
        recibe)], en el orden en que aparecen."""
        self.ensure_one()
        groups = []
        items = self.item_ids.filtered(lambda i: i.product_qty > 0 and i.al_supplier_id)
        for supplier, own in items.grouped('al_supplier_id').items():
            order = self.purchase_order_id
            same = order and order.partner_id.commercial_partner_id == \
                supplier.commercial_partner_id
            groups.append((supplier, own, order if same else order.browse()))
        return groups

    @api.depends('item_ids.al_supplier_id', 'item_ids.product_qty', 'purchase_order_id')
    def _compute_al_summary(self):
        """Una línea con las solicitudes que saldrán y lo que falta."""
        for wizard in self:
            groups = wizard._al_items_by_supplier()
            wizard.al_supplier_ids = wizard.item_ids.al_supplier_id
            new = [(supplier, items) for supplier, items, order in groups if not order]
            parts = []
            if new:
                names = format_list(self.env, [
                    wizard._al_group_label(supplier.display_name, len(items))
                    for supplier, items in new])
                title = self.env._('1 solicitud de presupuesto') if len(new) == 1 \
                    else self.env._('%s solicitudes de presupuesto', len(new))
                parts.append((Markup('%s <b>%s</b>: %s.')) % (
                    self.env._('Se creará') if len(new) == 1 else self.env._('Se crearán'),
                    title, names))
            for supplier, items, order in groups:
                if order:
                    parts.append(Markup('<b>%s</b> %s.') % (order.name, self.env._(
                        'recibirá: %s', wizard._al_group_label(
                            supplier.display_name, len(items)))))
            missing = wizard.item_ids.filtered(
                lambda i: i.product_qty > 0 and not i.al_supplier_id)
            if missing:
                parts.append(self.env._('Falta el proveedor en 1 línea.') if len(missing) == 1
                             else self.env._('Falta el proveedor en %s líneas.', len(missing)))
            if not parts:
                parts.append(self.env._('Escriba la cantidad a comprar en alguna línea.'))
            wizard.al_summary = Markup(' ').join(parts)

    def _al_group_label(self, name, count):
        return self.env._('%s con 1 línea', name) if count == 1 else self.env._(
            '%(name)s con %(count)s líneas', name=name, count=count)

    def action_al_apply_supplier(self):
        """Copia el proveedor elegido a las líneas marcadas y sigue abierto."""
        self.ensure_one()
        if not self.al_apply_supplier_id:
            raise UserError(self.env._('Elija el proveedor para las líneas marcadas.'))
        marked = self.item_ids.filtered('al_selected')
        if not marked:
            raise UserError(self.env._('Marque las líneas que llevan ese proveedor.'))
        marked.al_supplier_id = self.al_apply_supplier_id
        self.al_apply_supplier_id = False
        return {
            'type': 'ir.actions.act_window',
            'name': self.env._('Crear solicitud de presupuesto'),
            'res_model': self._name,
            'res_id': self.id,
            'view_mode': 'form',
            'views': [(False, 'form')],
            'target': 'new',
            'context': {'dialog_size': 'extra-large'},
        }

    def _al_check_items(self):
        """Con cantidad y sin proveedor no se crea nada; la cantidad 0 deja la
        línea fuera."""
        self.ensure_one()
        items = self.item_ids.filtered(lambda i: i.product_qty > 0)
        if any(item.product_qty < 0 for item in self.item_ids) or not items:
            raise UserError(self.env._('Escriba la cantidad a comprar en alguna línea.'))
        missing = items.filtered(lambda i: not i.al_supplier_id)
        if missing:
            names = ', '.join(item.product_id.display_name or item.name for item in missing)
            raise UserError(
                self.env._(
                    'Falta el proveedor en 1 línea con cantidad a comprar: %s. Elija el '
                    'proveedor o deje la cantidad en 0.', names)
                if len(missing) == 1 else self.env._(
                    'Falta el proveedor en %(count)s líneas con cantidad a comprar: %(names)s. '
                    'Elija el proveedor o deje la cantidad en 0.',
                    count=len(missing), names=names))

    def _al_make_by_supplier(self):
        """Una solicitud de presupuesto por proveedor: las líneas de cada uno
        pasan a un asistente propio, que sigue todo el proceso de siempre."""
        self.ensure_one()
        self._al_check_items()
        action, order_ids = {}, []
        for supplier, items, order in self._al_items_by_supplier():
            # Sin active_ids: el asistente nuevo no trae otra vez las líneas.
            single = self.with_context(active_model=False, active_ids=[]).create({
                'supplier_id': supplier.id, 'purchase_order_id': order.id,
                'sync_data_planned': self.sync_data_planned})
            items.wiz_id = single
            action = single.with_context(
                self.env.context, al_single_supplier=True).make_purchase_order()
            order_ids += next(
                (leaf[2] for leaf in action.get('domain') or [] if leaf[0] == 'id'), [])
        order_ids = list(dict.fromkeys(order_ids))
        action['domain'] = [('id', 'in', order_ids)]
        return action

    @api.model
    def _prepare_item(self, line):
        """Cantidad sugerida: lo que falta poner en una orden, no lo que falta
        recibir (OCA proponía otra vez lo que ya estaba en una cotización)."""
        vals = super()._prepare_item(line)
        vals['product_qty'] = line.al_qty_to_order
        vals['al_supplier_id'] = line.supplier_id.id
        return vals

    @api.model
    def get_items(self, request_line_ids):
        """Solo lo que falta ordenar (paquete 14, CR-114). Si todo está ya en
        solicitudes de presupuesto sin confirmar, se ofrecen esas líneas en 0:
        compras puede cotizar lo mismo a otro proveedor escribiendo la
        cantidad, y nada se duplica por descuido."""
        lines = self.env['purchase.request.line'].browse(request_line_ids)
        self._check_valid_request_line(lines.ids)
        to_order = lines.filtered(lambda line: line._al_is_to_order()) \
            or lines.filtered(lambda line: line._al_is_quoted())
        if lines and not to_order:
            raise UserError(self.env._(
                'No queda nada por ordenar en %s.', ', '.join(lines.request_id.mapped('name'))))
        return super().get_items(to_order.ids)

    def _al_is_general_stock(self, item):
        """La compra masiva entra como stock general (v1.6, M16-02): sin
        analítica de la obra. La entrega directa en obra conserva su destino y
        su analítica, y también la compra para el almacén si la compañía lo
        pide (CR-16)."""
        line = item.line_id
        if (line.company_id or self.env.company).construction_stock_purchase_analytic \
                and line.construction_request_line_id:
            return False
        return line.construction_request_line_id.supply_mode != 'direct'

    def _al_final_location(self, item):
        """Ubicación final de la entrega directa en obra (vacía: el almacén)."""
        line = item.line_id.construction_request_line_id
        return line._get_site_location() if line.supply_mode == 'direct' \
            else self.env['stock.location']

    @api.model
    def _prepare_purchase_order_line(self, po, item):
        vals = super()._prepare_purchase_order_line(po, item)
        # M117-12: OCA escribe 0 y Odoo no reemplaza un precio escrito: sin el
        # valor, el cálculo nativo toma la tarifa del proveedor de la solicitud.
        vals.pop('price_unit', None)
        site = self._al_final_location(item)
        if site:
            vals['location_final_id'] = site.id
        if self._al_is_general_stock(item):
            vals['analytic_distribution'] = False
        else:
            # La partida del requerimiento (CR-16, criterio 8).
            vals['construction_task_id'] = item.line_id.construction_request_line_id.task_id.id
        return vals

    @api.model
    def _get_order_line_search_domain(self, order, item):
        """No sumar en una misma línea de OC compras con destinos distintos
        (almacén central frente a cada obra con entrega directa). Las de stock
        general se suman aunque vengan de obras distintas: la línea no lleva
        analítica."""
        domain = super()._get_order_line_search_domain(order, item)
        if self._al_is_general_stock(item):
            domain = [leaf for leaf in domain
                      if not (isinstance(leaf, (list, tuple)) and leaf[0] == 'analytic_distribution')]
            domain.append(('analytic_distribution', '=', False))
        else:
            # Una línea de compra por partida.
            domain.append(('construction_task_id', '=',
                           item.line_id.construction_request_line_id.task_id.id))
        site = self._al_final_location(item)
        domain.append(('location_final_id', '=', site.id if site else False))
        return domain

    def create_allocation(self, po_line, pr_line, new_qty, alloc_uom):
        """La asignación registra lo que el asistente compra para la
        solicitud; OCA la recorta a lo que la línea existente tenía antes de
        sumarla, y el reparto salía mal (paquete 14, CR-114)."""
        item = self.item_ids.filtered(lambda item: item.line_id == pr_line)
        if len(item) == 1:
            new_qty = item.product_uom_id._compute_quantity(item.product_qty, alloc_uom)
        return super().create_allocation(po_line, pr_line, new_qty, alloc_uom)

    def make_purchase_order(self):
        """El origen de la orden nombra todas las solicitudes que atiende y sus
        obras (OCA deja solo el de la primera)."""
        if not self.env.context.get('al_single_supplier'):
            return self._al_make_by_supplier()
        action = super().make_purchase_order()
        order_ids = next((leaf[2] for leaf in action.get('domain') or []
                          if leaf[0] == 'id'), [])
        for order in self.env['purchase.order'].browse(set(order_ids)):
            order.origin = order._al_requests_origin() or order.origin
            order._al_set_request_project()
        # Quien hace la primera solicitud de presupuesto es el comprador, si el
        # requerimiento no lo traía (paquete 14, CR-123).
        self.item_ids.request_id.filtered(
            lambda request: not request.construction_buyer_id
        ).construction_buyer_id = self.env.user
        action['name'] = self.env._('Solicitudes de presupuesto')
        return action


class PurchaseRequestLineMakePurchaseOrderItem(models.TransientModel):
    _inherit = 'purchase.request.line.make.purchase.order.item'

    # El asistente mueve las líneas de cada proveedor al suyo.
    wiz_id = fields.Many2one(readonly=False)
    al_selected = fields.Boolean(string='Marcada', default=True)
    al_qty_requested = fields.Float(
        string='Pedido', related='line_id.product_qty', digits='Product Unit of Measure')
    al_qty_ordered = fields.Float(
        string='Ya en órdenes', related='line_id.purchased_qty',
        digits='Product Unit of Measure')
    al_qty_pending = fields.Float(
        string='Por ordenar', related='line_id.al_qty_to_order',
        digits='Product Unit of Measure')
    al_supplier_id = fields.Many2one(
        'res.partner', string='Proveedor', context={'res_partner_search_mode': 'supplier'},
        help='Cada proveedor recibe su solicitud de presupuesto.')
