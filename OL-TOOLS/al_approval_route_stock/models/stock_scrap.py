# -*- coding: utf-8 -*-
"""La baja o merma en la tabla de rutas (paquete 23 de CREVAL, CR-183).

Toda baja pasa por ``do_scrap``: desde su formulario, desde una transferencia
o una orden de fabricación y desde el aviso de cantidad insuficiente. Ahí se
decide si espera su aprobación."""
from odoo import api, fields, models
from odoo.exceptions import UserError

# Lo que se aprueba: no cambia mientras espera.
LOCKED_FIELDS = {
    'product_id', 'product_uom_id', 'scrap_qty', 'lot_id', 'package_id', 'owner_id',
    'location_id', 'scrap_location_id', 'company_id', 'picking_id', 'should_replenish'}


class StockScrap(models.Model):
    _name = 'stock.scrap'
    _inherit = ['stock.scrap', 'approval.route.mixin']

    _construction_approval_document_type = 'stock_scrap'

    state = fields.Selection(
        selection_add=[('to_approve', 'Por aprobar'), ('done',)],
        ondelete={'to_approve': 'set default'})
    # Quien la envió confirmó el aviso de cantidad insuficiente.
    approval_insufficient = fields.Boolean(readonly=True, copy=False)

    @api.depends('state', 'product_id', 'scrap_qty', 'product_uom_id')
    def _compute_display_name(self):
        # El número se toma al validar; mientras espera se nombra por lo que da de baja.
        waiting = self.filtered(lambda s: s.state == 'to_approve')
        super(StockScrap, self - waiting)._compute_display_name()
        for scrap in waiting:
            scrap.display_name = self.env._(
                'Baja de %(product)s × %(qty)s %(uom)s', product=scrap.product_id.display_name,
                qty='%g' % scrap.scrap_qty, uom=scrap.product_uom_id.name)

    # ------------------------------------------------------------------
    # Ruta
    # ------------------------------------------------------------------
    def _approval_amount(self):
        self.ensure_one()
        quantity = self.product_uom_id._compute_quantity(self.scrap_qty, self.product_id.uom_id)
        # sudo: el costo no lo lee todo usuario de inventario.
        cost = self.product_id.sudo().with_company(self.company_id).standard_price
        return self.company_id.currency_id.round(quantity * cost)

    def _approval_route_required(self):
        """Las bajas que esperan aprobación antes de mover existencias. Lo que
        da de baja el sistema dentro de otro proceso (sudo) no se detiene."""
        if self.env.su or self._construction_is_approval_granted():
            return self.browse()
        Route = self.env['construction.approval.route']
        # sudo: quien da de baja no administra la tabla de rutas.
        return self.filtered(
            lambda s: s.company_id.construction_approval_engine == 'approvals'
            and Route.sudo()._construction_ladder(
                s.company_id, 'stock_scrap', s._construction_approval_info()['values'], s))

    def _construction_approval_info(self):
        self.ensure_one()
        amount = self._approval_amount()
        detail = [self.location_id.display_name]
        if self.lot_id:
            detail.append(self.env._('lote %s', self.lot_id.name))
        return {
            'values': {'all': {'percent': 0.0, 'amount': amount}},
            'amount': amount,
            'reason': ', '.join(self.scrap_reason_tag_ids.mapped('name')),
            'lines': [{
                'product_id': self.product_id.id,
                'description': '%s · %s' % (self.product_id.display_name, ' · '.join(detail)),
                'quantity': self.scrap_qty,
                'product_uom_id': self.product_uom_id.id,
                'route_subtotal': amount,
            }],
        }

    def do_scrap(self):
        if not self._construction_is_approval_granted():
            for scrap in self.filtered(lambda s: s.state == 'to_approve'):
                raise UserError(self.env._(
                    '%(name)s espera su aprobación: %(todo)s', name=scrap.display_name,
                    todo=scrap.construction_approval_todo or ''))
        waiting = self._approval_route_required()
        rest = self - waiting
        res = super(StockScrap, rest).do_scrap() if rest else True
        if not waiting:
            return res
        waiting._check_company()
        for scrap in waiting:
            scrap.write({'state': 'to_approve',
                         'approval_insufficient': not scrap.check_available_qty()})
        waiting._construction_set_approval_engine()
        waiting._construction_submit_approval()
        return {
            'type': 'ir.actions.client',
            'tag': 'display_notification',
            'params': {
                'title': self.env._('Enviada a aprobación'),
                'message': self.env._('Las existencias se mueven cuando se apruebe.'),
                'type': 'info',
                'next': {'type': 'ir.actions.act_window_close'},
            },
        }

    def _construction_approval_release(self):
        self.ensure_one()
        if not self.approval_insufficient and not self.check_available_qty():
            raise UserError(self.env._(
                'Ya no hay existencias suficientes de %(product)s en %(location)s. Rechace la '
                'baja para que se corrija.', product=self.product_id.display_name,
                location=self.location_id.display_name))
        self.do_scrap()
        # La solicitud toma el número con que quedó la baja.
        requests = self.construction_approval_ids[:1]
        requests.write({'reference': self.name, 'construction_origin_name': self.name})

    def action_withdraw_approval(self):
        """Quien la envió la retira para corregirla."""
        for scrap in self.filtered(lambda s: s.state == 'to_approve'):
            scrap.check_access('write')
            scrap._construction_cancel_open_approvals()
            # sudo: vuelve a borrador por la regla, no por escribir el estado.
            scrap.sudo()._construction_approval_back()
            scrap.message_post(body=self.env._('Se retiró de aprobación.'))
        return True

    # ------------------------------------------------------------------
    # Mientras espera
    # ------------------------------------------------------------------
    def write(self, vals):
        if not self.env.su:
            if vals.get('state') == 'done' and self._approval_route_required():
                raise UserError(self.env._('La baja necesita la aprobación de su ruta.'))
            waiting = self.filtered(lambda s: s.state == 'to_approve')
            if waiting and ('state' in vals or LOCKED_FIELDS & set(vals)):
                raise UserError(self.env._(
                    '%s espera su aprobación: retírela para cambiarla.', waiting[0].display_name))
        return super().write(vals)

    def unlink(self):
        self.filtered(lambda s: s.state == 'to_approve')._construction_cancel_open_approvals()
        return super().unlink()
