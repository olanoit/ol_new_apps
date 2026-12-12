# -*- coding: utf-8 -*-
"""Tabla de rutas de aprobación (paquete 1.32, M132-01; viene del planificador
de obra, M19-07, y conserva sus nombres técnicos para no mover datos).

Cada fila es un tramo: documento, tipo de cambio y desde qué porcentaje o
monto aplica, con el tipo de aprobación, los aprobadores (usuarios o grupos,
«basta uno» o «todos») y los seguidores. Los tramos van en escalera: un valor
que llega al tercer tramo pasa por los tres, en orden, salvo que el más alto
reemplace a los anteriores.

Un puente declara su documento con ``selection_add`` en ``document_type`` y,
si admite algo más que «Todo el documento», en ``_approval_change_types``."""
from odoo import api, fields, models
from odoo.exceptions import ValidationError

BASES = [
    ('percent', 'Porcentaje'),
    ('amount', 'Monto'),
]
APPROVAL_RULES = [
    ('any', 'Basta uno'),
    ('all', 'Todos'),
]


class ConstructionApprovalRoute(models.Model):
    _name = 'construction.approval.route'
    _description = 'Ruta de aprobación'
    _order = 'company_id, document_type, change_type, threshold, sequence, id'
    _check_company_auto = True

    name = fields.Char(string='Tramo', required=True)
    sequence = fields.Integer(string='Secuencia', default=10)
    active = fields.Boolean(default=True)
    company_id = fields.Many2one(
        'res.company', string='Compañía', required=True, index=True,
        default=lambda self: self.env.company)
    document_type = fields.Selection(
        selection=[], string='Documento', required=True, index=True)
    change_type = fields.Selection(
        selection=[('all', 'Todo el documento')], string='Tipo de cambio', required=True,
        default='all', help='Todo el documento: aplica a cualquier envío.')
    basis = fields.Selection(
        BASES, string='Base', required=True, default='percent',
        help='Sobre qué se mide «Desde»: el porcentaje que calcula el documento o su monto en '
             'la moneda de la compañía.')
    threshold = fields.Float(
        string='Desde', digits=(16, 2),
        help='El tramo aplica cuando el valor supera este número; con 0 aplica siempre. Un '
             'valor que supera varios tramos pasa por todos, del menor al mayor.')
    replaces_previous = fields.Boolean(
        string='Reemplaza los tramos anteriores',
        help='Si este es el tramo más alto que aplica, la solicitud pide solo este tramo, sin '
             'los menores.')
    category_id = fields.Many2one(
        'approval.category', string='Tipo de aprobación', required=True, check_company=True,
        domain="[('route_managed', '=', True)]",
        compute='_compute_category_id', store=True, readonly=False, precompute=True)
    approver_ids = fields.One2many(
        'construction.approval.route.approver', 'route_id', string='Aprobadores', copy=True)
    approval_rule = fields.Selection(
        APPROVAL_RULES, string='Regla', required=True, default='any',
        help='Basta uno: el tramo queda aprobado con la primera aprobación. Todos: aprueba '
             'cada usuario de la lista y una persona de cada grupo.')
    follower_user_ids = fields.Many2many(
        'res.users', 'construction_approval_route_follower_user_rel', 'route_id', 'user_id',
        string='Seguidores', domain=[('share', '=', False)])
    follower_group_ids = fields.Many2many(
        'res.groups', 'construction_approval_route_follower_group_rel', 'route_id', 'group_id',
        string='Grupos seguidores')
    note = fields.Text(string='Notas')

    @api.depends('document_type', 'company_id')
    def _compute_category_id(self):
        """El tipo de aprobación propio del documento; se puede cambiar."""
        Category = self.env['approval.category']
        for route in self:
            if route.document_type and route.company_id:
                route.category_id = Category._approval_route_category(
                    route.document_type, route.company_id)
            else:
                route.category_id = route.category_id

    @api.model
    def _approval_change_types(self):
        """{documento: tipos de cambio que admite}. Lo que no está admite
        solo «Todo el documento»."""
        return {}

    @api.constrains('approver_ids')
    def _check_approvers(self):
        for route in self:
            if not route.approver_ids:
                raise ValidationError(self.env._(
                    'El tramo «%s» necesita al menos un aprobador.', route.name))

    @api.constrains('change_type', 'document_type')
    def _check_change_type(self):
        allowed = self._approval_change_types()
        documents = dict(self._fields['document_type']._description_selection(self.env))
        changes = dict(self._fields['change_type']._description_selection(self.env))
        for route in self:
            if route.change_type not in allowed.get(route.document_type, ('all',)):
                raise ValidationError(self.env._(
                    'El documento «%(document)s» no admite el tipo de cambio «%(change)s».',
                    document=documents[route.document_type],
                    change=changes[route.change_type]))

    @api.onchange('document_type')
    def _onchange_document_type(self):
        if self.change_type not in self._approval_change_types().get(
                self.document_type, ('all',)):
            self.change_type = 'all'

    @api.model
    def _construction_ladder(self, company, document_type, values):
        """Tramos que recorre un envío, en orden: ``values`` es {tipo de
        cambio: {'percent': %, 'amount': monto}} con los cambios del
        documento («all» para el documento completo)."""
        routes = self.search([
            ('company_id', '=', company.id), ('document_type', '=', document_type),
            ('change_type', 'in', list(values))])
        ladder = self.browse()
        for route in routes:
            value = values[route.change_type][route.basis]
            if route.threshold <= 0 or value > route.threshold:
                ladder |= route
        ladder = ladder.sorted(lambda r: (r.threshold, r.sequence, r.id))
        # «Reemplaza los tramos anteriores» manda dentro de su tipo de cambio:
        # no quita la aprobación de otro cambio del mismo envío.
        for change in set(ladder.mapped('change_type')):
            steps = ladder.filtered(lambda r: r.change_type == change)
            if steps[-1:].replaces_previous:
                ladder -= steps[:-1]
        return ladder

    def _construction_users(self, exclude=None):
        """{clave del aprobador: usuarios} del tramo. Un grupo vale por sus
        usuarios internos activos de la compañía, sin quien solicita."""
        self.ensure_one()
        exclude = exclude or self.env['res.users']
        result = {}
        for approver in self.approver_ids:
            users = approver.user_id or approver.group_id.all_user_ids
            users = users.filtered(
                lambda u: u.active and not u.share and self.company_id in u.company_ids) - exclude
            if users:
                result['%s-%s' % (self.id, approver.id)] = users
        return result

    def _construction_follower_partners(self, record):
        """Contactos que siguen la solicitud de ``record`` y el documento."""
        partners = self.env['res.partner']
        for route in self:
            partners |= route.follower_user_ids.partner_id
            partners |= route.follower_group_ids.all_user_ids.filtered(
                lambda u: u.active and not u.share).partner_id
        return partners


class ConstructionApprovalRouteApprover(models.Model):
    _name = 'construction.approval.route.approver'
    _description = 'Aprobador del tramo'
    _order = 'route_id, sequence, id'

    route_id = fields.Many2one(
        'construction.approval.route', string='Tramo', required=True, ondelete='cascade',
        index=True)
    company_id = fields.Many2one(related='route_id.company_id', store=True)
    sequence = fields.Integer(string='Secuencia', default=10)
    user_id = fields.Many2one(
        'res.users', string='Usuario', domain=[('share', '=', False)])
    group_id = fields.Many2one(
        'res.groups', string='Grupo', help='Cualquiera de sus usuarios puede aprobar por el grupo.')

    _user_or_group = models.Constraint(
        'CHECK((user_id IS NULL) != (group_id IS NULL))',
        'Cada aprobador es un usuario o un grupo, no los dos.')

    @api.depends('user_id', 'group_id')
    def _compute_display_name(self):
        for approver in self:
            approver.display_name = approver.user_id.name or approver.group_id.display_name
