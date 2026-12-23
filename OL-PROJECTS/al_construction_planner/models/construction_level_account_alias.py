# -*- coding: utf-8 -*-
"""Cuenta del catálogo de cada título (paquete 22 de CREVAL, CR-169): la que se
eligió para «OBRAS PROVISIONALES Y SSOMA» se propone en el siguiente presupuesto
con el mismo título. Solo propone: rige cuando la persona la guarda en la hoja."""
from odoo import api, fields, models
from odoo.exceptions import ValidationError

from .construction_partida import normalize_name, similarity

#: Parecido mínimo entre el título y la cuenta para proponerla.
SUGGEST_FROM = 0.6


class ConstructionLevelAccountAlias(models.Model):
    _name = 'construction.level.account.alias'
    _description = 'Cuenta de catálogo de un título del presupuesto'
    _order = 'level_id, name'
    _check_company_auto = True

    name = fields.Char(string='Título del presupuesto', required=True)
    name_key = fields.Char(compute='_compute_name_key', store=True, index=True)
    level_id = fields.Many2one(
        'construction.level.template.line', string='Nivel', required=True, ondelete='cascade',
        domain=[('analytic_mode', '=', 'catalog')])
    analytic_plan_id = fields.Many2one(related='level_id.analytic_plan_id')
    account_id = fields.Many2one(
        'account.analytic.account', string='Cuenta del catálogo', required=True,
        ondelete='cascade', check_company=True,
        domain="[('plan_id', 'child_of', analytic_plan_id)]")
    company_id = fields.Many2one('res.company', string='Compañía', required=True,
                                 default=lambda self: self.env.company)

    _title_unique = models.Constraint(
        'UNIQUE(company_id, level_id, name_key)',
        'Ese título ya tiene su cuenta en ese nivel.')

    @api.depends('name')
    def _compute_name_key(self):
        for alias in self:
            alias.name_key = normalize_name(alias.name)

    @api.constrains('level_id', 'account_id')
    def _check_account_plan(self):
        for alias in self:
            if alias.account_id not in alias.level_id._construction_catalog_accounts(
                    alias.company_id, active_test=False):
                raise ValidationError(self.env._(
                    'La cuenta %(account)s no es del plan «%(plan)s» del nivel %(level)s.',
                    account=alias.account_id.name, plan=alias.level_id.sudo().analytic_plan_id.name or '',
                    level=alias.level_id.name))

    @api.model
    def _construction_remember(self, level, name, account, company):
        """Guarda o cambia la cuenta de un título."""
        alias = self.search([('company_id', '=', company.id), ('level_id', '=', level.id),
                             ('name_key', '=', normalize_name(name))], limit=1)
        if not alias:
            return self.create({'name': name, 'level_id': level.id, 'account_id': account.id,
                                'company_id': company.id})
        if alias.account_id != account:
            alias.account_id = account
        return alias

    @api.model
    def _construction_suggest(self, level, name, accounts, company):
        """La cuenta que se eligió antes para el título; si no hay, la de nombre
        más parecido; vacía si ninguna se le parece."""
        key = normalize_name(name)
        found = self.search([('company_id', '=', company.id), ('level_id', '=', level.id),
                             ('name_key', '=', key)], limit=1).account_id.sudo() & accounts
        if found:
            return found
        words = set(key.split())

        def score(account):
            other = normalize_name(account.name)
            inside = bool(other) and set(other.split()) <= words
            return max(similarity(key, other), 0.9 if inside else 0.0)
        best = max(accounts, key=score, default=accounts)
        return best if best and score(best) >= SUGGEST_FROM else accounts.browse()


class ConstructionLevelTemplateLine(models.Model):
    _inherit = 'construction.level.template.line'

    def _construction_catalog_accounts(self, company, active_test=True):
        """Cuentas del catálogo del nivel que puede usar la compañía (con
        ``sudo``: la persona las elige aunque no tenga Contabilidad)."""
        self.ensure_one()
        Account_sudo = self.env['account.analytic.account'].sudo().with_context(
            active_test=active_test)
        if self.analytic_mode != 'catalog' or not self.analytic_plan_id:
            return Account_sudo
        return Account_sudo.search([
            ('plan_id', 'child_of', self.analytic_plan_id.id),
            ('company_id', 'in', (company.id, False))])
