# -*- coding: utf-8 -*-
"""OC de servicio de las contratas (fases 5 y 6): una abierta por contrata y
obra, que concentra sus asignaciones y recibe cada liquidación semanal."""
from odoo import api, fields, models
from odoo.addons.al_construction_planner.models.common import PLAN_FORCE


class PurchaseOrder(models.Model):
    _inherit = 'purchase.order'

    construction_plan_id = fields.Many2one(
        'construction.resource.plan', string='Plan de recursos', copy=False,
        index='btree_not_null', check_company=True)
    # Una OC de servicio abierta por contrata y obra (P-05): concentra todas
    # las asignaciones de la contrata y recibe cada liquidación semanal.
    construction_is_service_order = fields.Boolean(
        string='OC de servicio de obra', copy=False, readonly=True,
        help='Creada por «Asignar contrata»: una por contrata y obra; recibe las liquidaciones '
             'semanales.')
    construction_project_id = fields.Many2one(
        'project.project', string='Obra de la contrata', copy=False, readonly=True,
        index='btree_not_null', check_company=True)
    construction_settlement_ids = fields.One2many(
        'construction.contract.settlement', 'purchase_order_id', string='Liquidaciones')
    construction_settlement_count = fields.Integer(
        string='Nº de liquidaciones', compute='_compute_construction_settlement_count')

    @api.depends('construction_settlement_ids')
    def _compute_construction_settlement_count(self):
        for order in self:
            order.construction_settlement_count = len(order.construction_settlement_ids)

    def _construction_open_service_order(self, partner, project):
        """OC de servicio abierta de la contrata en la obra (no anulada ni
        bloqueada)."""
        return self.search([
            ('construction_is_service_order', '=', True),
            ('partner_id', '=', partner.id),
            ('construction_project_id', '=', project.id),
            ('state', '!=', 'cancel'),
            ('locked', '=', False),
        ], order='id desc', limit=1)

    @api.model_create_multi
    def create(self, vals_list):
        """Paquete 21 de CREVAL, CR-166: la orden de contrata se numera con el
        código de su obra al crearse, sin gastar la secuencia de Compras; la de
        materiales sigue con ella."""
        blank = self.env._('New')
        contracts = [vals for vals in vals_list if vals.get('construction_is_service_order')
                     and vals.get('name', 'New') in (False, 'New', blank)]
        for vals in contracts:
            vals.pop('name', None)
        self.env['project.project']._construction_number_vals(
            contracts, self._name, 'OC', digits=2, project_field='construction_project_id')
        return super().create(vals_list)

    def write(self, vals):
        res = super().write(vals)
        # Confirmar o cancelar cambia el estado de las OC de servicio en las
        # líneas del plan.
        if 'state' in vals:
            self.env['construction.resource.plan.allocation']._refresh_for_documents(
                'purchase_line_id', self.order_line)
        return res

    def button_cancel(self):
        res = super().button_cancel()
        self._construction_release_cancelled_lines()
        return res

    def _construction_release_cancelled_lines(self):
        """CR-33 (paquete 4 de CREVAL): al anular la orden de contrata, cada
        línea del plan que queda sin asignación vigente vuelve a no tener
        contrata; si tiene otra orden vigente, se queda con la contrata de esa
        orden."""
        orders = self.filtered(lambda o: o.construction_is_service_order and o.state == 'cancel')
        if not orders:
            return
        # sudo: anular la orden la hace compras; la línea del plan es del
        # planificador y solo se le quita la contrata que ya no tiene orden.
        plan_lines_sudo = orders.sudo().order_line.construction_allocation_ids.plan_line_id
        for line in plan_lines_sudo:
            partner = line._construction_active_contract_partner()
            if line.partner_id != partner:
                line.with_context(construction_plan_force=PLAN_FORCE).write(
                    {'partner_id': partner.id})
        plan_lines_sudo._refresh_control()

    def action_view_construction_settlements(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': self.env._('Liquidaciones de %s', self.name),
            'res_model': 'construction.contract.settlement',
            'view_mode': 'list,form',
            'domain': [('purchase_order_id', '=', self.id)],
            'context': {'create': False},
        }


class PurchaseOrderLine(models.Model):
    _inherit = 'purchase.order.line'

    construction_allocation_ids = fields.One2many(
        'construction.resource.plan.allocation', 'purchase_line_id',
        string='Asignaciones del plan')
    construction_activity_id = fields.Many2one(
        'construction.labor.activity', string='Actividad de obra', copy=False,
        index='btree_not_null', check_company=True)
    construction_retention_pct = fields.Float(
        string='Retención de la contrata (%)', digits=(5, 2), copy=False,
        help='De la tarifa vigente al asignar la contrata; se aplica en cada liquidación.')

    def write(self, vals):
        res = super().write(vals)
        if {'qty_received', 'qty_received_manual', 'product_qty'} & set(vals):
            self.env['construction.resource.plan.allocation']._refresh_for_documents(
                'purchase_line_id', self)
        return res


class ConstructionResourcePlanLine(models.Model):
    _inherit = 'construction.resource.plan.line'

    def _construction_service_order_line(self, partner=None):
        """Línea de la orden de servicio que paga los avances de la línea del
        plan: la primera asignación no cancelada a esa contrata. La usan la
        validación y la liquidación para fijar la orden del avance y, antes de
        validar, el rótulo del portal (paquete 26 de CREVAL, CR-196)."""
        self.ensure_one()
        partner = (partner or self.partner_id).commercial_partner_id
        return self.allocation_ids.filtered(
            lambda a: a.kind == 'service_order' and a.state != 'cancel'
            and a.purchase_line_id.partner_id.commercial_partner_id == partner
        )[:1].purchase_line_id

    def _construction_executor_parts(self, partner=None):
        """CR-196: la contrata lleva su orden o «sin orden»."""
        parts = super()._construction_executor_parts(partner)
        contractor = partner or self.partner_id
        if contractor:
            # sudo: quien registra el avance no lee las compras; solo el número.
            order_sudo = self.sudo()._construction_service_order_line(contractor.sudo()).order_id
            parts['details'].append(
                self.env._('orden %s', order_sudo.name)
                if order_sudo and order_sudo.state != 'cancel' else self.env._('sin orden'))
        return parts

    def _construction_active_contract_allocations(self):
        """Asignaciones de la línea a una orden de contrata vigente."""
        return self.sudo().allocation_ids.filtered(
            lambda a: a.kind == 'service_order' and a.state != 'cancel'
            and a.purchase_line_id.order_id.state != 'cancel')

    def _construction_held_partner(self):
        # También la orden de la línea que esta reemplaza en otra versión.
        return super()._construction_held_partner() \
            or self._construction_active_contract_partner() \
            or (self.previous_line_id and
                self.previous_line_id._construction_active_contract_partner()) \
            or self.env['res.partner']

    def _construction_active_contract_partner(self):
        """Contrata de la última orden vigente de la línea (o ninguna)."""
        self.ensure_one()
        allocations = self._construction_active_contract_allocations()
        orders = allocations.purchase_line_id.order_id.sorted('id', reverse=True)
        return orders[:1].partner_id.sudo(False)

    def _get_driver_amounts(self):
        """Además del personal propio, lo asignado a la OC de servicio de la
        contrata: comprometido lo no recibido y real lo recibido, a la tarifa
        de la OC."""
        committed, actual = super()._get_driver_amounts()
        for allocation in self.allocation_ids.filtered(
                lambda a: a.kind == 'service_order' and a.state != 'cancel'):
            # La tarifa de la OC se lee aunque el usuario del plan no tenga
            # acceso a compras: solo para valorizar.
            po_line_sudo = allocation.sudo().purchase_line_id
            price = po_line_sudo.price_unit
            committed += max(allocation.qty_allocated - allocation.qty_done, 0.0) * price
            actual += allocation.qty_done * price
        return committed, actual
