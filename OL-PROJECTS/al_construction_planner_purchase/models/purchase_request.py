# -*- coding: utf-8 -*-
from odoo import api, fields, models

from odoo.addons.al_construction_planner.models.common import PURCHASE_DESTINATIONS


class PurchaseRequest(models.Model):
    _inherit = 'purchase.request'

    construction_plan_id = fields.Many2one(
        'construction.resource.plan', string='Plan de recursos', readonly=True, copy=False,
        index='btree_not_null', check_company=True)

    def _al_site_name(self):
        """La compra masiva del plan no tiene requerimiento de obra: la obra
        es la del plan."""
        return super()._al_site_name() or self.sudo().construction_project_id.name or ''

    @api.depends('construction_plan_id.project_id')
    def _compute_construction_project_id(self):
        super()._compute_construction_project_id()
        for request in self:
            if not request.construction_project_id:
                request.construction_project_id = request.construction_plan_id.project_id

    def write(self, vals):
        res = super().write(vals)
        if 'state' in vals:
            self.env['construction.resource.plan.allocation']._refresh_for_documents(
                'purchase_request_line_id', self.line_ids)
        return res


class PurchaseRequestLine(models.Model):
    _inherit = 'purchase.request.line'

    construction_allocation_ids = fields.One2many(
        'construction.resource.plan.allocation', 'purchase_request_line_id',
        string='Asignaciones del plan')
    construction_plan_mode = fields.Selection(
        PURCHASE_DESTINATIONS,
        string='Modo de compra masiva', readonly=True, copy=False)
    # Paquete 14, CR-116: las mismas «Partidas» que lleva la orden.
    construction_task_ids = fields.Many2many(
        'project.task', string='Partidas', compute='_compute_construction_task_ids')

    def _construction_supply_tasks(self):
        """Partidas que atienden las líneas: la del requerimiento de obra o las
        de sus líneas del plan."""
        # sudo: Compras no lee el plan; solo se muestran las partidas que el
        # usuario puede leer.
        lines_sudo = self.sudo()
        tasks_sudo = lines_sudo.construction_request_line_id.task_id \
            | lines_sudo.construction_allocation_ids.plan_line_id._construction_supply_tasks()
        return tasks_sudo.sudo(False)._filtered_access('read')

    @api.depends('construction_allocation_ids.plan_line_id.task_id',
                 'construction_request_line_id.task_id')
    @api.depends_context('uid')
    def _compute_construction_task_ids(self):
        for line in self:
            line.construction_task_ids = line._construction_supply_tasks()

    def write(self, vals):
        res = super().write(vals)
        if {'cancelled', 'product_qty', 'product_uom_id'} & set(vals):
            self.env['construction.resource.plan.allocation']._refresh_for_documents(
                'purchase_request_line_id', self)
        return res


class PurchaseRequestLineMakePurchaseOrder(models.TransientModel):
    _inherit = 'purchase.request.line.make.purchase.order'

    def _al_is_general_stock(self, item):
        """La compra masiva del plan directo a la obra (v1.7, M17-14) conserva
        la analítica de la obra."""
        if item.line_id.construction_plan_mode == 'project':
            return False
        return super()._al_is_general_stock(item)

    def _al_final_location(self, item):
        """Directo a la obra: la OC entrega en la ubicación de la obra."""
        line = item.line_id
        if line.construction_plan_mode == 'project':
            # sudo: Compras no lee el plan ni, quizá, la obra.
            return line.request_id.sudo().construction_project_id.construction_location_id.sudo(
                False)
        return super()._al_final_location(item)


class ConstructionResourcePlanLine(models.Model):
    _inherit = 'construction.resource.plan.line'

    def _construction_supply_tasks(self):
        """Partida de cada línea: el nivel con etapas o, si no, su tarea."""
        tasks = self.env['project.task']
        for line in self:
            tasks |= line.space_task_id or line.task_id
        return tasks


class PurchaseOrderLine(models.Model):
    _inherit = 'purchase.order.line'

    @api.depends('purchase_request_lines.construction_allocation_ids.plan_line_id.task_id')
    def _compute_construction_request_task_ids(self):
        super()._compute_construction_request_task_ids()
        for line in self:
            line.construction_request_task_ids |= \
                line.purchase_request_lines._construction_supply_tasks()

    def _al_plan_direct_lines(self):
        """Líneas de compra masiva «Directo a la obra» que atiende la línea."""
        # sudo: quien confirma la orden puede no leer el requerimiento.
        return self.sudo().purchase_request_lines.filtered(
            lambda line: line.construction_plan_mode == 'project')

    def _al_direct_site_locations(self):
        """Paquete 14, CR-115: la compra masiva «Directo a la obra» entra en la
        ubicación de la obra, salvo que la compañía reciba en el almacén."""
        locations = super()._al_direct_site_locations()
        if not self.company_id.construction_direct_purchase_in_warehouse:
            locations |= self._al_plan_direct_lines().request_id.construction_project_id \
                .construction_location_id.sudo(False)
        return locations

    def _create_stock_moves(self, picking):
        """«Recibir la compra directa en el almacén»: la recepción entra al
        central y nace el traslado a la obra, que espera esa recepción."""
        moves = super()._create_stock_moves(picking)
        if any(line._al_plan_direct_lines() for line in self):
            moves._construction_chain_direct_purchase()
            moves._construction_direct_header()
        return moves


class PurchaseOrder(models.Model):
    _inherit = 'purchase.order'

    def write(self, vals):
        res = super().write(vals)
        # Confirmar o cancelar cambia el comprado de las compras masivas.
        if 'state' in vals:
            self.env['construction.resource.plan.allocation']._refresh_for_documents(
                'purchase_request_line_id', self.order_line.purchase_request_lines)
        return res
