# -*- coding: utf-8 -*-
from odoo import api, fields, models
from odoo.exceptions import ValidationError
from odoo.fields import Domain

from .common import ML_GROUPS, stage_selection


class ConstructionLaborActivity(models.Model):
    """Actividad de contrata o de personal propio: su unidad es el driver de
    pago (módulo armado, metro lineal instalado, tapa colocada…)."""
    _name = 'construction.labor.activity'
    _description = 'Actividad de obra (driver de pago)'
    _order = 'stage, sequence, name'
    _check_company_auto = True

    code = fields.Char(string='Código', required=True)
    name = fields.Char(string='Nombre', required=True, translate=True)
    sequence = fields.Integer(string='Secuencia', default=10)
    active = fields.Boolean(string='Activo', default=True)
    company_id = fields.Many2one(
        'res.company', string='Compañía', index=True, default=lambda self: self.env.company,
        help='La activa al crearla. Vacía (solo por importación): se comparte entre compañías.')
    stage = fields.Selection(stage_selection, string='Etapa', required=True)
    uom_id = fields.Many2one(
        'uom.uom', string='Unidad del driver', required=True,
        help='Unidad en la que la contrata reporta su avance y cobra (UND, ML…).')
    product_id = fields.Many2one(
        'product.product', string='Producto de servicio', check_company=True,
        domain=[('type', '=', 'service')],
        help='Servicio de recepción manual que va en la OC de servicio de la contrata.')
    # Driver (v1.8, M18-12): la actividad se mide en el driver de la partida
    # (muro drywall en m²) o en el suyo propio (emplacado en m² de placa,
    # esquineros en ml).
    driver_source = fields.Selection(
        [('own', 'Propio'), ('level', 'El de la partida')], string='Driver',
        default='own', required=True,
        help='El de la partida: su avance es el avance físico de la partida (cantidad '
             'ejecutada entre la cantidad presupuestada). Propio: avanza y se liquida en su '
             'unidad, sin mover el avance de la partida.')
    module_level = fields.Boolean(
        string='Se mide por módulo',
        help='Una unidad por módulo (armado): la línea del plan cuelga del módulo.')
    ml_based = fields.Boolean(
        string='Se mide por ML',
        help='Se mide en metros lineales de mueble: cuelga del módulo si se conoce su '
             'ancho; si no, del ambiente.')
    ml_group = fields.Selection(
        ML_GROUPS, string='Grupo ML', default='none',
        help='Qué metros lineales mide: los de mueble bajo, los de mueble alto o los de mueble completo (closets, baños, lavanderías, ductos).')
    default_price = fields.Monetary(
        string='Tarifa base', currency_field='currency_id',
        help='Tarifa si no hay una tarifa vigente de la obra o de la contrata.')
    currency_id = fields.Many2one(
        'res.currency', string='Moneda', compute='_compute_currency_id')
    # M119-01: por persona-día (un día completo del horario de obra); cada obra
    # lo copia a su tabla de rendimientos.
    productivity = fields.Float(
        string='Rendimiento inicial', digits=(16, 4),
        help='Unidades del driver que hace una persona en un día completo del horario de obra '
             '(persona-día). Cada obra lo copia a su tabla de rendimientos y lo puede ajustar.')
    productivity_source = fields.Selection(
        [('estimated', 'Estimado'), ('measured', 'Medido')], string='Origen del rendimiento',
        default='estimated')
    rate_ids = fields.One2many('construction.labor.rate', 'activity_id', string='Tarifas')
    # Pases y tramos (v1.5, M15-08).
    hang_role = fields.Selection(
        [('module', 'Módulo'), ('furniture', 'Mueble'), ('space', 'Ambiente'),
         ('unit', 'Unidad'), ('group', 'Agrupador (piso, torre)')], string='Cuelga de',
        help='Nivel del árbol donde se planifica y se paga: los cajones armados en taller por '
             'lote de piso cuelgan del piso.')
    pass_number = fields.Integer(
        string='Pase', help='Instalación: 1 estructura, 2 regulación y puertas, 3 accesorios.')
    tranche_ids = fields.One2many(
        'construction.activity.tranche', 'activity_id', string='Tramos de pago', copy=True,
        help='Partes del pago de la actividad (entregas: limpieza 45, acabado 50, R1 10, R2 5). '
             'El avance se reporta por tramo y cada unidad vale su %.')
    tranche_total_pct = fields.Float(string='Suma de tramos %', compute='_compute_tranche_total_pct')

    _code_company_unique = models.Constraint(
        'UNIQUE(code, company_id)', 'El código de la actividad debe ser único por compañía.')

    @api.model
    def _construction_get_by_code(self, code, company, project=None):
        """Actividad de ``code`` en ``company`` (o compartida), también entre
        las archivadas: el código es único por compañía y crear otra falla
        (paquete 3 de CREVAL, CR-22 a). Una archivada se reactiva; si su etapa
        no es del perfil de ``project``, toma la etapa por defecto del perfil
        (M116-01)."""
        activity = self.with_context(active_test=False).search([
            ('code', '=', code), ('company_id', 'in', (company.id, False))],
            order='active desc, company_id', limit=1)
        if activity and not activity.active:
            Stage = self.env['construction.stage']
            vals = {'active': True}
            if project and not Stage._in_profile(activity.stage, project):
                vals['stage'] = Stage._default_code(project) or activity.stage
            # sudo: quien la usa puede crear actividades, no editarlas; esta es la
            # que habría creado, con el mismo código.
            activity_sudo = activity.sudo()
            activity_sudo.write(vals)
        return activity

    def _construction_stage_for(self, project, fallback=False):
        """Etapa de una línea de esta actividad en la obra: la suya si es del
        perfil; si no, ``fallback`` o la de defecto. Fuera del perfil, la
        línea no se podría asignar a una contrata."""
        self.ensure_one()
        Stage = self.env['construction.stage']
        for code in (self.stage, fallback):
            if code and Stage._in_profile(code, project):
                return code
        return Stage._default_code(project) or self.stage

    @api.depends('company_id')
    def _compute_currency_id(self):
        for activity in self:
            activity.currency_id = (activity.company_id or self.env.company).currency_id

    @api.constrains('stage')
    def _check_stage_code(self):
        self.env['construction.stage']._check_codes(self)

    @api.constrains('module_level', 'ml_based')
    def _check_measure(self):
        for activity in self:
            if activity.module_level and activity.ml_based:
                raise ValidationError(self.env._(
                    'La actividad %s se mide por módulo o por ML, no por ambos.', activity.name))

    @api.depends('code', 'name')
    def _compute_display_name(self):
        for activity in self:
            activity.display_name = activity.name or activity.code

    @api.depends('tranche_ids.pct')
    def _compute_tranche_total_pct(self):
        for activity in self:
            activity.tranche_total_pct = sum(activity.tranche_ids.mapped('pct'))

    def action_create_service_products(self):
        """Producto de servicio de cada actividad que no lo tiene (v1.5,
        M15-14), en la categoría de su etapa: producción y armado en la de
        armado (601) e instalación y acabado en la de instalación (602), para
        que la factura de la contrata tome el modelo de distribución analítica
        de la categoría."""
        Product = self.env['product.product']
        created = Product
        production_stages = self.env['construction.stage']._production_codes()
        for activity in self.filtered(lambda a: not a.product_id):
            company = activity.company_id or self.env.company
            categ = company.construction_categ_assembly_id \
                if activity.stage in production_stages \
                else company.construction_categ_installation_id
            vals = {
                'name': activity.name, 'default_code': activity.code, 'type': 'service',
                'purchase_ok': True, 'sale_ok': False, 'uom_id': activity.uom_id.id,
                'company_id': activity.company_id.id or False,
            }
            if categ:
                vals['categ_id'] = categ.id
            product = Product.create(vals)
            activity.product_id = product
            created |= product
        return created

    def _get_rate(self, project=None, partner=None, date=None):
        """Tarifa vigente de la actividad. Prioridad: obra y contrata, solo
        obra, solo contrata, tarifa base de la actividad (especificación,
        construction.labor.rate). Devuelve ``(precio, % de retención, tarifa)``."""
        self.ensure_one()
        date = date or fields.Date.context_today(self)
        rates = self.env['construction.labor.rate'].search(Domain.AND([
            [('activity_id', '=', self.id)],
            ['|', ('date_from', '=', False), ('date_from', '<=', date)],
            ['|', ('date_to', '=', False), ('date_to', '>=', date)],
            [('company_id', 'in', ((project and project.company_id) or self.env.company).ids)],
        ]))
        candidates = [
            (bool(project and partner),
             lambda r: r.project_id == project and r.partner_id == partner),
            (bool(project), lambda r: r.project_id == project and not r.partner_id),
            (bool(partner), lambda r: not r.project_id and r.partner_id == partner),
            (True, lambda r: not r.project_id and not r.partner_id),
        ]
        for applies, match in candidates:
            if not applies:
                continue
            rate = rates.filtered(match)[:1]
            if rate:
                return rate.price, rate.retention_pct, rate
        return self.default_price, 0.0, self.env['construction.labor.rate']


class ConstructionLaborRate(models.Model):
    """Tarifa de una actividad, general o de una obra o contrata, con vigencia."""
    _name = 'construction.labor.rate'
    _description = 'Tarifa de contrata'
    _order = 'activity_id, project_id, partner_id, date_from desc'
    _check_company_auto = True

    activity_id = fields.Many2one(
        'construction.labor.activity', string='Actividad', required=True,
        ondelete='cascade', index=True, check_company=True)
    uom_id = fields.Many2one(related='activity_id.uom_id', string='Unidad del driver')
    company_id = fields.Many2one(
        'res.company', string='Compañía', required=True, index=True, readonly=True,
        default=lambda self: self.env.company)
    currency_id = fields.Many2one(related='company_id.currency_id', string='Moneda')
    project_id = fields.Many2one(
        'project.project', string='Obra', index=True, check_company=True,
        help='Vacía: la tarifa vale para cualquier obra.')
    partner_id = fields.Many2one(
        'res.partner', string='Contrata', index=True, check_company=True,
        help='Vacía: la tarifa vale para cualquier contrata.')
    price = fields.Monetary(string='Tarifa', required=True, currency_field='currency_id')
    retention_pct = fields.Float(
        string='Retención (%)', digits=(5, 2),
        help='Porcentaje del monto que se retiene a la contrata en cada liquidación.')
    date_from = fields.Date(string='Vigente desde')
    date_to = fields.Date(string='Vigente hasta')

    @api.constrains('date_from', 'date_to')
    def _check_dates(self):
        for rate in self:
            if rate.date_from and rate.date_to and rate.date_from > rate.date_to:
                raise ValidationError(self.env._('La vigencia de la tarifa termina antes de empezar.'))

    @api.constrains('activity_id', 'project_id', 'partner_id', 'date_from', 'date_to', 'company_id')
    def _check_overlap(self):
        """Sin superposición de vigencias para la misma actividad, obra y contrata."""
        for rate in self:
            others = self.search([
                ('id', '!=', rate.id),
                ('activity_id', '=', rate.activity_id.id),
                ('project_id', '=', rate.project_id.id),
                ('partner_id', '=', rate.partner_id.id),
                ('company_id', '=', rate.company_id.id),
            ])
            start = rate.date_from or fields.Date.to_date('1900-01-01')
            end = rate.date_to or fields.Date.to_date('9999-12-31')
            for other in others:
                o_start = other.date_from or fields.Date.to_date('1900-01-01')
                o_end = other.date_to or fields.Date.to_date('9999-12-31')
                if start <= o_end and o_start <= end:
                    raise ValidationError(self.env._(
                        'La tarifa de %(activity)s se superpone con otra vigente para la '
                        'misma obra y contrata.', activity=rate.activity_id.display_name))


class ConstructionActivityTranche(models.Model):
    """Tramo del pago de una actividad (v1.5, M15-08)."""
    _name = 'construction.activity.tranche'
    _description = 'Tramo de pago de la actividad'
    _order = 'activity_id, sequence, id'

    activity_id = fields.Many2one(
        'construction.labor.activity', string='Actividad', required=True, ondelete='cascade',
        index=True)
    company_id = fields.Many2one(related='activity_id.company_id', store=True, index=True)
    sequence = fields.Integer(string='Orden', default=10)
    name = fields.Char(string='Tramo', required=True, help='Limpieza, acabado, R1, R2…')
    pct = fields.Float(string='% del pago', required=True, digits=(16, 2))

    @api.constrains('pct')
    def _check_pct(self):
        if any(tranche.pct <= 0 or tranche.pct > 100 for tranche in self):
            raise ValidationError(self.env._('El % de un tramo va de 0 a 100.'))



class ConstructionLaborActivityStageOffer(models.Model):
    """Etapas que se ofrecen: las del perfil de la obra (paquete 1.16, M116-01)."""
    _name = 'construction.labor.activity'
    _inherit = ['construction.labor.activity', 'construction.stage.offer.mixin']
    _construction_stage_project_path = None
