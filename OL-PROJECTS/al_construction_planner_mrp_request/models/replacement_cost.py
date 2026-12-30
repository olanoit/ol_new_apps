# -*- coding: utf-8 -*-
"""Costo y cobro de una reposición (paquete 1.36, M136-04).

Lo común de la reposición a planta y del requerimiento de tipo «Reposición»:
la causa, el costo real de sus órdenes y quién decide a quién se le cobra. Los
puentes con Ventas (cambio de obra) y con Contratas (deductivo) agregan sus
casillas y sus documentos a este mixin; sin ellos, la pestaña solo muestra la
causa y el costo."""
from odoo import api, fields, models
from odoo.exceptions import AccessError, UserError

from odoo.addons.al_construction_planner.models.common import PROJECT_HEAD_GROUPS


class ConstructionReplacementCostMixin(models.AbstractModel):
    _name = 'construction.replacement.cost.mixin'
    _description = 'Costo y cobro de una reposición'

    #: Casillas que decide el jefe de proyecto y enlaces que pone el sistema.
    #: Los amplían los puentes.
    @api.model
    def _replacement_decision_fields(self):
        return set()

    @api.model
    def _replacement_document_fields(self):
        return set()

    # ------------------------------------------------------------------
    # Lo que define cada documento
    # ------------------------------------------------------------------
    def _replacement_cost_orders(self):
        """Órdenes de fabricación de la reposición."""
        return self.env['mrp.production']

    def _replacement_cost_reason(self):
        return self.reason_id

    def _replacement_cost_task(self):
        """Nivel al que va el costo; sin nivel, el único de la obra que no
        cuelga de otro."""
        self.ensure_one()
        task_sudo = self._replacement_cost_level()
        if not task_sudo:
            roots_sudo = self.env['project.task'].sudo().search([
                ('project_id', '=', self.project_id.id), ('construction_level', '!=', False),
                ('parent_id.construction_level', '=', False)], limit=2)
            task_sudo = roots_sudo if len(roots_sudo) == 1 else task_sudo
        return task_sudo

    def _replacement_cost_level(self):
        """El nivel que se repone; vacío si el documento no lo dice."""
        self.ensure_one()
        # sudo: quien pide no siempre lee las tareas de la obra.
        return self.sudo().task_id

    def _replacement_cost_photos(self):
        return self.env['ir.attachment']

    def _replacement_cost_moves(self, order_sudo):
        """Los consumos de la orden que son costo."""
        return order_sudo.move_raw_ids.filtered(lambda m: m.state == 'done')

    # ------------------------------------------------------------------
    def _replacement_done_orders(self):
        # sudo: quien pide y el jefe de proyecto no siempre leen Fabricación.
        return self._replacement_cost_orders().sudo().filtered(lambda o: o.state == 'done')

    def _replacement_cost_ready(self):
        """Todas sus órdenes terminaron."""
        orders_sudo = self._replacement_cost_orders().sudo().filtered(
            lambda o: o.state != 'cancel')
        return bool(orders_sudo) and all(order.state == 'done' for order in orders_sudo)

    def _replacement_cost_amount(self):
        """Costo real: el material consumido, los centros de trabajo y el
        costo adicional de sus órdenes."""
        self.ensure_one()
        total = 0.0
        for order_sudo in self._replacement_done_orders():
            total += sum(self._replacement_cost_moves(order_sudo).mapped('value'))
            total += sum(work._cal_cost() for work in order_sudo.workorder_ids)
            total += order_sudo.extra_cost * order_sudo.qty_produced
        return self.company_id.currency_id.round(total)

    def _replacement_can_decide(self):
        """El jefe de proyecto de la obra o la jefatura de proyectos."""
        self.ensure_one()
        user = self.env.user
        return user == self.project_id.sudo().user_id or user.has_groups(PROJECT_HEAD_GROUPS)

    def _replacement_check_decision(self):
        for record in self:
            if not record._replacement_can_decide():
                raise AccessError(self.env._(
                    'Quién paga la reposición lo decide el jefe de proyecto de la obra o la '
                    'jefatura de proyectos.'))

    @api.model_create_multi
    def create(self, vals_list):
        if not self.env.su and any(
                self._replacement_document_fields() & set(vals) for vals in vals_list):
            raise UserError(self.env._('Los documentos de la reposición los pone el sistema.'))
        records = super().create(vals_list)
        if not self.env.su:
            decision = self._replacement_decision_fields()
            for record, vals in zip(records, vals_list):
                if decision & set(vals):
                    record._replacement_check_decision()
        return records

    def write(self, vals):
        if not self.env.su:
            if self._replacement_document_fields() & set(vals):
                raise UserError(self.env._('Los documentos de la reposición los pone el sistema.'))
            if self._replacement_decision_fields() & set(vals):
                self._replacement_check_decision()
        return super().write(vals)

    # ------------------------------------------------------------------
    # La pestaña
    # ------------------------------------------------------------------
    def get_replacement_cost_data(self):
        """Lo que muestra la pestaña «Costo y cobro»."""
        self.ensure_one()
        self.check_access('read')
        orders_sudo = self._replacement_cost_orders().sudo()
        currency = self.company_id.currency_id
        return {
            'reason': self._replacement_cost_reason().sudo().name or '',
            'cost': currency.format(self._replacement_cost_amount()),
            'orders': ', '.join(orders_sudo.mapped('name')),
            'ready': self._replacement_cost_ready(),
            'can_edit': self._replacement_can_decide(),
            # Los puentes agregan 'client' y 'contractor' con su casilla, y
            # sus documentos en 'documents'.
            'documents': [],
        }

    def action_set_replacement_charges(self, values):
        """Guarda las casillas y, con las órdenes terminadas, deja los
        documentos como corresponde."""
        self.ensure_one()
        self._replacement_check_decision()
        values = {name: value for name, value in values.items()
                  if name in self._replacement_decision_fields()}
        # sudo: el jefe de proyecto decide el cobro aunque no edite lo pedido;
        # ya pasó su control.
        self.sudo().write(values)
        self.sudo()._replacement_sync_documents()
        return self.get_replacement_cost_data()

    def _replacement_sync_documents(self):
        """Gancho: los documentos de la reposición terminada. Lo llama el
        sistema al terminar la orden y al cambiar una casilla."""
        return True


class ConstructionReplacementRequest(models.Model):
    _name = 'construction.replacement.request'
    _inherit = ['construction.replacement.request', 'construction.replacement.cost.mixin']

    def _replacement_cost_orders(self):
        return self.production_id

    def _replacement_cost_photos(self):
        return self.photo_ids


class ConstructionManufacturingRequest(models.Model):
    """El requerimiento de tipo «Reposición» (paquete 1.36, M136-02)."""
    _name = 'construction.manufacturing.request'
    _inherit = ['construction.manufacturing.request', 'construction.replacement.cost.mixin']

    def _replacement_cost_orders(self):
        # sudo: el jefe de proyecto no siempre lee Fabricación. Primero las de
        # los muebles: su producto va en el cambio de obra.
        return self.env['mrp.production'].sudo().search([
            ('construction_mrp_request_id', 'in', self.ids)], order='id').sudo(self.env.su)

    def _replacement_cost_level(self):
        """El ambiente pedido o el nivel que comparten: departamento o piso."""
        self.ensure_one()
        spaces_sudo = self.sudo().space_task_ids
        if len(spaces_sudo) == 1:
            return spaces_sudo
        for name in ('construction_apartment_task_id', 'construction_floor_task_id'):
            level_sudo = spaces_sudo.mapped(name)
            if len(level_sudo) == 1 and all(space[name] for space in spaces_sudo):
                return level_sudo
        return spaces_sudo.browse()


class MrpProduction(models.Model):
    _inherit = 'mrp.production'

    def _construction_replacement_documents(self):
        """[registros] de reposición a los que pertenecen estas órdenes."""
        # sudo: la planta termina la orden y puede no leer la reposición.
        self_sudo = self.sudo()
        return [self_sudo.construction_replacement_ids,
                self_sudo.construction_mrp_request_id.filtered(
                    lambda r: r.request_type == 'replacement')]

    def button_mark_done(self):
        res = super().button_mark_done()
        done = self.filtered(lambda p: p.state == 'done')
        if done:
            for records_sudo in done._construction_replacement_documents():
                records_sudo._replacement_sync_documents()
        return res
