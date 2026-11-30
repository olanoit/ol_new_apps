# -*- coding: utf-8 -*-
"""Alcance por puesto (paquete 9, CR-83, punto 9).

Una fila por puesto de trabajo y compañía dice qué obras ve el puesto, qué ve
de ellas (cantidades, costos, venta e ingreso, asientos) y qué aprueba. Es el
único mecanismo de alcance del módulo y se aplica en el servidor: menús,
columnas e importes de sus pantallas. Una persona sin fila para su puesto no
ve el módulo; los administradores ven todo."""
from odoo import api, fields, models

from .res_company import FEATURE_GROUP

ADMIN_GROUPS = ('base.group_system', 'al_construction_planner.group_planner_manager')
SITE_SCOPES = [('own', 'Sus obras'), ('all', 'Todas')]
#: Casillas del alcance, en su orden en pantalla.
FLAGS = ('see_qty', 'see_cost', 'see_sale', 'see_entries', 'approve_tareo',
         'approve_consumption', 'approve_change', 'approve_closing', 'review_income')


class ConstructionAccrualScope(models.Model):
    _name = 'construction.accrual.scope'
    _description = 'Alcance por puesto en Costos de obra'
    _order = 'company_id, job_id'
    _check_company_auto = True

    company_id = fields.Many2one(
        'res.company', string='Compañía', required=True, index=True,
        default=lambda self: self.env.company)
    job_id = fields.Many2one(
        'hr.job', string='Puesto de trabajo', required=True, check_company=True,
        ondelete='cascade')
    sites = fields.Selection(
        SITE_SCOPES, string='Obras que ve', required=True, default='own',
        help='Sus obras: las que tiene como responsable o supervisor de obra. Todas: las de la '
             'compañía.')
    see_qty = fields.Boolean(string='Cantidades', default=True)
    see_cost = fields.Boolean(string='Costos en soles')
    see_sale = fields.Boolean(string='Venta, ingreso y margen')
    see_entries = fields.Boolean(string='Asientos contables')
    approve_tareo = fields.Boolean(string='Aprueba el tareo')
    approve_consumption = fields.Boolean(string='Aprueba el consumo')
    approve_change = fields.Boolean(string='Aprueba cambios de material')
    approve_closing = fields.Boolean(
        string='Hace el cierre', help='Calcula, inicia, cierra y reabre el cierre del devengado.')
    review_income = fields.Boolean(
        string='Revisa el cierre de ingresos',
        help='Marca como revisado el cierre de ingresos de cada obra (paquete 10, CR-91). El '
             'cálculo de la revisión corre con permisos del sistema: no hace falta «Hace el '
             'cierre».')
    active = fields.Boolean(default=True)

    _job_company_unique = models.Constraint(
        'unique(company_id, job_id)', 'Cada puesto tiene una sola fila de alcance por compañía.')

    @api.model_create_multi
    def create(self, vals_list):
        records = super().create(vals_list)
        # El menú de cada persona depende de su fila (load_menus va en caché).
        self.env.registry.clear_cache()
        return records

    def write(self, vals):
        result = super().write(vals)
        self.env.registry.clear_cache()
        return result

    def unlink(self):
        result = super().unlink()
        self.env.registry.clear_cache()
        return result

    # ------------------------------------------------------------------
    # Alcance de una persona
    # ------------------------------------------------------------------
    @api.model
    def _accrual_is_admin(self, user=None):
        user = user or self.env.user
        return any(user.has_group(xmlid) for xmlid in ADMIN_GROUPS)

    @api.model
    def _accrual_flags(self, user=None, company=None):
        """Alcance de la persona en la compañía, como diccionario, o ``None``
        si no ve el módulo (función apagada o puesto sin fila)."""
        user = user or self.env.user
        company = company or self.env.company
        if not user.has_group(FEATURE_GROUP):
            return None
        if self._accrual_is_admin(user):
            return dict({flag: True for flag in FLAGS}, sites='all', admin=True, scope_id=False)
        # sudo: el puesto de la ficha del empleado no lo lee cualquier
        # usuario interno; solo se toma el puesto para buscar su fila.
        employees_sudo = user.sudo().employee_ids.filtered(lambda e: e.company_id == company)
        jobs = employees_sudo.job_id
        if not jobs:
            return None
        scope_sudo = self.sudo().search(
            [('company_id', '=', company.id), ('job_id', 'in', jobs.ids)], limit=1)
        if not scope_sudo:
            return None
        flags = {flag: scope_sudo[flag] for flag in FLAGS}
        flags.update(sites=scope_sudo.sites, admin=False, scope_id=scope_sudo.id)
        return flags

    @api.model
    def _accrual_users(self, flag, company=None):
        """Usuarios de los empleados cuyo puesto tiene ``flag`` en la
        compañía (para las actividades de paso entre roles, CR-91)."""
        company = company or self.env.company
        # sudo: el alcance y el puesto de los empleados no los lee cualquier
        # usuario interno; solo se buscan los usuarios a quienes avisar.
        scopes_sudo = self.sudo().search([('company_id', '=', company.id), (flag, '=', True)])
        if not scopes_sudo:
            return self.env['res.users']
        employees_sudo = self.env['hr.employee'].sudo().search([
            ('company_id', '=', company.id), ('job_id', 'in', scopes_sudo.job_id.ids),
            ('user_id', '!=', False)])
        return employees_sudo.user_id.filtered('active').sudo(False)

    @api.model
    def _accrual_site_domain(self, flags, user=None):
        """Dominio de las obras que ve la persona."""
        if not flags:
            return [('id', '=', False)]
        if flags['sites'] == 'all':
            return []
        return self.env['project.project']._construction_supervised_domain(user)
