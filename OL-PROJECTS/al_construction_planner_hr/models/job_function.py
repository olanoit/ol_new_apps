# -*- coding: utf-8 -*-
"""Función en obra según el puesto del empleado (CR-182, punto 20)."""
from odoo import Command, api, fields, models


class ConstructionJobFunction(models.Model):
    _name = 'construction.job.function'
    _description = 'Función en obra según el puesto'
    _order = 'company_id, job_id'
    _check_company_auto = True

    company_id = fields.Many2one(
        'res.company', string='Compañía', required=True, index=True, ondelete='cascade',
        default=lambda self: self.env.company)
    job_id = fields.Many2one(
        'hr.job', string='Puesto', required=True, ondelete='cascade', index=True,
        check_company=True)
    function_ids = fields.Many2many(
        'construction.site.function', string='Función en obra', required=True)

    _job_unique = models.Constraint(
        'unique(company_id, job_id)', 'El puesto ya tiene su función en esta compañía.')


class ResCompany(models.Model):
    _inherit = 'res.company'

    construction_job_function_ids = fields.One2many(
        'construction.job.function', 'company_id', string='Función según el puesto')


class ResConfigSettings(models.TransientModel):
    _inherit = 'res.config.settings'

    construction_job_function_ids = fields.One2many(
        related='company_id.construction_job_function_ids', readonly=False)


class ResUsers(models.Model):
    _inherit = 'res.users'

    def _construction_proposed_position(self):
        functions, boss = super()._construction_proposed_position()
        # sudo: solo el puesto y el gerente de la ficha, para proponer.
        employees_sudo = self.env['hr.employee'].sudo().search([('user_id', '=', self.id)])
        for employee_sudo in employees_sudo:
            by_job = self.env['construction.job.function'].sudo().search([
                ('company_id', '=', employee_sudo.company_id.id),
                ('job_id', '=', employee_sudo.job_id.id)]).function_ids if employee_sudo.job_id \
                else self.env['construction.site.function']
            if by_job:
                functions = by_job.sudo(False)
            chief_sudo = employee_sudo.parent_id.user_id
            if chief_sudo and not chief_sudo.share and chief_sudo != self:
                boss = chief_sudo.sudo(False)
        return functions, boss


class HrEmployee(models.Model):
    _inherit = 'hr.employee'

    @api.model_create_multi
    def create(self, vals_list):
        employees = super().create(vals_list)
        employees._construction_propose_position()
        return employees

    def write(self, vals):
        res = super().write(vals)
        if {'job_id', 'parent_id', 'user_id'} & set(vals):
            self._construction_propose_position()
        return res

    def _construction_propose_position(self):
        """El puesto con función en obra la propone al usuario que no la tiene."""
        # sudo: quien edita la ficha no administra usuarios. Solo se llenan
        # los dos datos de obra, y nunca sobre lo escrito.
        for employee_sudo in self.sudo().filtered(lambda e: e.user_id and e.job_id):
            user_sudo = employee_sudo.user_id
            if not self.env['construction.job.function'].sudo().search_count([
                    ('company_id', '=', employee_sudo.company_id.id),
                    ('job_id', '=', employee_sudo.job_id.id)], limit=1):
                continue
            functions, boss = user_sudo._construction_proposed_position()
            # Un puesto no da un grupo por sí solo: la gerencia la confirma
            # quien administra usuarios, en «Proponer función y dependencia».
            functions = functions.filtered(lambda f: not f.group_id)
            if functions and not user_sudo.construction_function_ids:
                user_sudo.construction_function_ids = [Command.set(functions.ids)]
            if boss and user_sudo.construction_function_ids and not user_sudo.construction_boss_id:
                user_sudo.construction_boss_id = boss
