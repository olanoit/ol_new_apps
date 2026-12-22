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
from odoo.tools.safe_eval import safe_eval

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
    # Paquete 23 de CREVAL, CR-183: a qué documentos aplica el tramo.
    apply_domain = fields.Char(
        string='Aplica a', help='Filtro sobre el documento: el tramo corre solo en los que '
                                'cumplen. Vacío: en todos.')
    document_model = fields.Char(compute='_compute_document_model')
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
    # Paquete 23 de CREVAL, versión 2, CR-183, punto 15.
    exclusive = fields.Boolean(
        string='Si cumple, los demás no corren',
        help='Para un equipo con su propia ruta, por ejemplo administración: si el documento '
             'cumple «Aplica a», corren solo los tramos con esta marca que también cumplan.')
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

    @api.depends('document_type')
    def _compute_document_model(self):
        models_by_type = self._approval_document_models()
        for route in self:
            route.document_model = models_by_type.get(route.document_type, False)

    @api.model
    def _approval_document_models(self):
        """{documento: modelo}, de lo que declara cada modelo con rutas."""
        result = {}
        for name, model in self.env.registry.items():
            if not model._abstract:
                for document in getattr(model, '_approval_route_document_types', lambda: ())():
                    result.setdefault(document, name)
        return result

    def _approval_applies_to(self, record):
        self.ensure_one()
        domain = (self.apply_domain or '').strip()
        if not domain or domain == '[]' or not record:
            return True
        # sudo: el filtro lo escribe quien administra las rutas; quien envía
        # puede no leer los campos por los que se filtra.
        return bool(record.sudo().filtered_domain(
            safe_eval(domain, {'uid': self.env.uid, 'user': self.env.user})))

    @api.constrains('apply_domain', 'document_type')
    def _check_apply_domain(self):
        for route in self.filtered(lambda r: (r.apply_domain or '[]').strip() != '[]'):
            model = self._approval_document_models().get(route.document_type)
            try:
                domain = safe_eval(route.apply_domain, {'uid': self.env.uid, 'user': self.env.user})
                # Se evalúa como en el envío, sobre un registro: así valen
                # también los campos calculados que no se pueden buscar.
                self.env[model].sudo().new({}).filtered_domain(domain)
            except Exception as error:
                raise ValidationError(self.env._(
                    '«Aplica a» del tramo «%(route)s» no es un filtro válido: %(error)s',
                    route=route.name, error=error)) from error

    @api.model
    def _approval_change_types(self):
        """{documento: tipos de cambio que admite}. Lo que no está admite
        solo «Todo el documento»."""
        return {}

    @api.constrains('exclusive', 'apply_domain')
    def _check_exclusive(self):
        for route in self:
            if route.exclusive and (route.apply_domain or '[]').strip() == '[]':
                raise ValidationError(self.env._(
                    'El tramo «%s» no deja correr a los demás: diga en «Aplica a» en qué '
                    'documentos.', route.name))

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
    def _construction_ladder(self, company, document_type, values, record=None):
        """Tramos que recorre un envío, en orden: ``values`` es {tipo de
        cambio: {'percent': %, 'amount': monto}} con los cambios del
        documento («all» para el documento completo). Con ``record``, solo los
        tramos que le aplican."""
        routes = self.search([
            ('company_id', '=', company.id), ('document_type', '=', document_type),
            ('change_type', 'in', list(values))])
        ladder = self.browse()
        routes = routes.filtered(lambda r: r._approval_applies_to(record))
        # Los de un equipo con ruta propia se miran antes que los generales.
        routes = routes.filtered('exclusive') or routes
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

    def _construction_users(self, exclude=None, record=None, backup=False):
        """{clave del aprobador: usuarios} del tramo, o de su respaldo con
        ``backup``. Un grupo vale por sus usuarios internos activos de la
        compañía, sin quien solicita; el responsable del documento, por la
        persona que ocupa esa función."""
        self.ensure_one()
        exclude = exclude or self.env['res.users']
        result = {}
        for approver in self.approver_ids:
            # sudo: quien envía puede ser del portal y no leer usuarios.
            users_sudo = approver._approval_users(record, backup=backup).sudo()
            users = users_sudo.filtered(
                lambda u: u.active and self.company_id in u.company_ids).sudo(False) - exclude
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
    approver_type = fields.Selection([
        ('user', 'Usuario'),
        ('group', 'Grupo'),
        ('document', 'Responsable del documento'),
    ], string='Tipo', required=True, default='user',
        help='Responsable del documento: quien ocupa esa función en el documento que se envía, '
             'por ejemplo el coordinador de su obra.')
    user_id = fields.Many2one(
        'res.users', string='Usuario', domain=[('share', '=', False)])
    group_id = fields.Many2one(
        'res.groups', string='Grupo', help='Cualquiera de sus usuarios puede aprobar por el grupo.')
    # Las funciones las agrega cada puente.
    document_role = fields.Selection(selection=[], string='Responsable')
    # Respaldo (CR-183, punto 6): puede aprobar si el titular falta.
    backup_role = fields.Selection(
        selection='_selection_document_role', string='Responsable de respaldo')
    backup_user_id = fields.Many2one(
        'res.users', string='Usuario de respaldo', domain=[('share', '=', False)])
    backup_group_id = fields.Many2one(
        'res.groups', string='Grupo de respaldo',
        help='Puede aprobar si el titular falta. No recibe actividad y el historial dice '
             '«Aprobado por respaldo».')

    _one_approver = models.Constraint(
        'CHECK(num_nonnulls(user_id, group_id, document_role) = 1)',
        'Cada aprobador es un usuario, un grupo o un responsable del documento, solo uno.')
    _one_backup = models.Constraint(
        'CHECK(num_nonnulls(backup_user_id, backup_group_id, backup_role) <= 1)',
        'El respaldo es un usuario, un grupo o un responsable del documento, solo uno.')

    @api.model
    def _selection_document_role(self):
        return self._fields['document_role']._description_selection(self.env)

    @api.model
    def _approval_infer_type(self, vals):
        if not vals.get('approver_type'):
            for name, value in (('group_id', 'group'), ('document_role', 'document'),
                                ('user_id', 'user')):
                if vals.get(name):
                    return dict(vals, approver_type=value)
        return vals

    @api.model_create_multi
    def create(self, vals_list):
        return super().create([self._approval_infer_type(vals) for vals in vals_list])

    def write(self, vals):
        return super().write(self._approval_infer_type(vals))

    @api.onchange('approver_type')
    def _onchange_approver_type(self):
        for name, value in (('user_id', 'user'), ('group_id', 'group'),
                            ('document_role', 'document')):
            if self.approver_type != value:
                self[name] = False

    def _approval_users(self, record=None, backup=False):
        """Las personas que aprueban por esta línea en ``record``."""
        self.ensure_one()
        prefix = 'backup_' if backup else ''
        user = self['backup_user_id' if backup else 'user_id']
        group = self[prefix + 'group_id']
        role = self['backup_role' if backup else 'document_role']
        if role:
            # Puede ser del portal: el residente de la obra.
            return record._construction_role_user(role) if record else self.env['res.users']
        # sudo: quien envía no lee los grupos ni, en el portal, los usuarios.
        users_sudo = user.sudo() or group.sudo().all_user_ids
        return users_sudo.filtered(lambda u: not u.share).sudo(False)

    @api.depends('user_id', 'group_id', 'document_role')
    def _compute_display_name(self):
        roles = dict(self._selection_document_role())
        for approver in self:
            approver.display_name = approver.user_id.name or approver.group_id.display_name \
                or roles.get(approver.document_role) or False
