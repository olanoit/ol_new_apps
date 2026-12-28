# -*- coding: utf-8 -*-
"""Lo que es de obra en la solicitud de aprobación: el tipo «Aprobación de
obra», la obra, el exceso sobre el plan y las cifras de cada material. Los
tramos y el documento de origen son de ``al_approval_route``."""
from odoo import api, fields, models

from odoo.addons.al_construction_planner.models.common import can_see_amounts

from .construction_approval_route import CHANGE_TYPES

# Resumen de la solicitud en la lista (paquete 1.10, M110-07).
CHANGE_SUMMARY = [
    ('quantity', 'Cantidad'),
    ('material', 'Fuera del plan'),
    ('both', 'Ambos'),
    ('no_plan', 'Material fuera del plan (obra sin plan)'),
]

# Entre «Aprobación de contrata» y «Aprobación de orden de venta».
CONSTRUCTION_SEQUENCE = 1030


def _qty_text(qty):
    """Cantidad sin ceros de más: 20, 2.5."""
    return ('%.4f' % qty).rstrip('0').rstrip('.')


class ApprovalCategory(models.Model):
    _inherit = 'approval.category'

    approval_type = fields.Selection(
        selection_add=[('construction', 'Planificación de obra')])

    @api.model
    def _construction_category(self, company):
        """Tipo de aprobación de obra de la compañía (se crea la primera vez)."""
        # Quien envía un plan o un requerimiento no administra Aprobaciones:
        # el tipo de obra lo crea el sistema.
        Category_sudo = self.sudo()
        # M117-13: la del requerimiento interno es aparte.
        category = Category_sudo.search([
            ('approval_type', '=', 'construction'), ('route_document_type', '=', False),
            ('company_id', '=', company.id),
            ('id', '!=', company.sudo().construction_internal_approval_category_id.id)],
            order='id', limit=1)
        if not category:
            category = Category_sudo.create({
                'name': self.env._('Aprobación de obra'),
                'approval_type': 'construction',
                'company_id': company.id,
                'sequence': CONSTRUCTION_SEQUENCE,
                'description': self.env._(
                    'Plan de recursos y requerimiento de obra (planificación de obra).'),
                'has_product': 'optional',
                'has_reference': 'optional',
                'approval_minimum': 1,
            })
        return category.sudo(False)

    @api.model
    def _approval_route_sync_sequences(self):
        super()._approval_route_sync_sequences()
        self.search([('approval_type', '=', 'construction'), ('route_document_type', '=', False),
                     ('sequence', 'in', (False, 0))]).sequence = CONSTRUCTION_SEQUENCE

    @api.model
    def _route_approval_types(self):
        return super()._route_approval_types() + ['construction']

    @api.model
    def _approval_route_category(self, document_type, company):
        Route = self.env['construction.approval.route']
        if document_type in Route._construction_document_changes():
            return self._construction_category(company)
        return super()._approval_route_category(document_type, company)


class ApprovalRequest(models.Model):
    _inherit = 'approval.request'

    construction_project_id = fields.Many2one(
        'project.project', string='Obra', readonly=True, index='btree_not_null')
    # Datos para decidir desde la lista (paquete 1.10, M110-07).
    construction_excess_pct = fields.Float(
        string='Exceso %', digits=(16, 2), compute='_compute_construction_summary', store=True,
        help='El del documento de origen, con su regla (la orden de fabricación según la base '
             'del margen de la compañía); en solicitudes anteriores, el mayor de sus '
             'materiales.')
    # Paquete 1.11, M111-05: el % lo da el documento al crear la solicitud.
    construction_origin_pct = fields.Float(digits=(16, 2), readonly=True, copy=False)
    construction_origin_pct_set = fields.Boolean(readonly=True, copy=False)
    # Paquete 1.16, M114-02: la obra no tenía plan al pedir el material.
    construction_no_plan = fields.Boolean(string='Obra sin plan', readonly=True, copy=False)
    construction_change_summary = fields.Selection(
        CHANGE_SUMMARY, string='En el plan', compute='_compute_construction_summary', store=True,
        help='Cantidad: todos los materiales están en el plan y piden más. Fuera del plan: '
             'ninguno está en el plan. Ambos: hay de los dos.')
    construction_excess_lines = fields.Integer(
        string='Materiales con exceso', compute='_compute_construction_summary', store=True)
    construction_excess_qty_label = fields.Char(
        string='Exceso (cantidad)', compute='_compute_construction_summary', store=True,
        help='Con un material, la cantidad con su unidad; con varios, cuántos son (no se suman '
             'unidades distintas).')

    def action_approve(self, approver=None):
        # En cualquier tramo y también desde la lista: una partida sin
        # sub-especialidad no se aprueba (paquete 30, correcciones, punto 2).
        partidas = self.filtered(lambda r: r.construction_res_model == 'construction.partida')
        for request in partidas:
            # sudo: quien aprueba ya tiene el turno; solo se mira si está completa.
            origin_sudo = request.sudo()._construction_origin()
            if origin_sudo:
                origin_sudo._construction_check_group()
        return super().action_approve(approver=approver)

    @api.model
    def _construction_inbox_action(self):
        """«Por aprobar» según el motor de la compañía; lo que se envió con la
        validación por niveles se atiende primero en su lista."""
        get_action = self.env['ir.actions.actions']._for_xml_id
        if self.env.company.construction_approval_engine == 'approvals' \
                and not self.env['tier.review'].search_count([
                    ('construction_todo', '=', True),
                    ('reviewer_ids', 'in', self.env.user.ids)], limit=1):
            return get_action('al_approval_route.action_approval_my_review')
        return get_action('al_construction_planner.action_construction_to_approve')

    def _construction_amount_visible(self):
        # Los montos de obra los ve quien tiene el grupo «ve montos».
        return super()._construction_amount_visible() and (
            self.category_id.approval_type != 'construction' or can_see_amounts(self.env))

    @api.depends('construction_no_plan', 'product_line_ids.construction_change_type',
                 'product_line_ids.construction_diff_pct', 'product_line_ids.construction_qty_diff',
                 'construction_origin_pct', 'construction_origin_pct_set')
    def _compute_construction_summary(self):
        for request in self:
            lines = request.product_line_ids.filtered('construction_change_type')
            changes = set(lines.mapped('construction_change_type'))
            request.construction_excess_pct = request.construction_origin_pct \
                if request.construction_origin_pct_set \
                else max(lines.mapped('construction_diff_pct'), default=0.0)
            request.construction_change_summary = 'no_plan' if request.construction_no_plan \
                else 'both' if len(changes) > 1 else (changes.pop() if changes else False)
            request.construction_excess_lines = len(lines)
            if len(lines) == 1:
                request.construction_excess_qty_label = '%s %s' % (
                    _qty_text(lines.construction_qty_diff), lines.product_uom_id.name or '')
            elif lines:
                request.construction_excess_qty_label = self.env._(
                    '%s materiales', len(lines))
            else:
                request.construction_excess_qty_label = False


class ApprovalProductLine(models.Model):
    _inherit = 'approval.product.line'

    construction_change_type = fields.Selection(
        [item for item in CHANGE_TYPES if item[0] != 'all'], string='Cambio', readonly=True)
    construction_level = fields.Char(string='Nivel', readonly=True)
    # Cifras de la solicitud (paquete 1.10, M110-08).
    construction_qty_planned = fields.Float(
        string='Presupuestado', digits='Product Unit', readonly=True,
        help='Lo presupuestado de las líneas del plan que cubre la línea.')
    construction_qty_requested_before = fields.Float(
        string='Ya pedido', digits='Product Unit', readonly=True,
        help='Lo pedido por otros documentos sobre esas líneas del plan.')
    construction_qty_budget = fields.Float(
        string='Saldo', digits='Product Unit', readonly=True,
        help='Presupuestado menos ya pedido, sin contar este documento. Puede ser negativo.')
    construction_qty_diff = fields.Float(
        string='Exceso', digits='Product Unit', readonly=True,
        help='Lo pedido sobre el saldo positivo; nunca más que lo pedido.')
    construction_diff_pct = fields.Float(
        string='Exceso %', digits=(16, 2), readonly=True,
        help='Exceso sobre lo presupuestado; 100 % si está fuera del plan.')
    construction_amount_diff = fields.Monetary(
        string='Diferencia (monto)', currency_field='construction_currency_id', readonly=True)
    construction_currency_id = fields.Many2one(related='company_id.currency_id')
