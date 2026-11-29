# -*- coding: utf-8 -*-
"""Parámetros del tareo de obra y del costo de personal devengado (paquete 9,
CR-86 y CR-75), en la compañía."""
from odoo import fields, models

DISTRIBUTION_BASES = [
    ('direct_cost', 'Costo directo del periodo'),
    ('hours', 'Horas de personal propio'),
    ('budget', 'Presupuesto vigente'),
    ('earned_value', 'Valor ganado del periodo'),
    ('fixed', 'Porcentaje fijo por obra'),
]


class ResCompany(models.Model):
    _inherit = 'res.company'

    construction_timesheet_period = fields.Selection(
        [('week', 'Semanal (semana de la obra)'), ('month', 'Mensual')],
        string='Periodo del tareo de obra', default='week', required=True,
        help='El periodo de planilla de los trabajadores de obra.')
    construction_timesheet_overtime_cap = fields.Float(
        string='Tope de horas extras por periodo',
        help='Horas extras por persona sobre las que el tareo de obra muestra una alerta. 0: sin '
             'tope.')
    construction_labor_distribution_base = fields.Selection(
        DISTRIBUTION_BASES, string='Base de reparto del personal por distribución',
        default='direct_cost', required=True)
    construction_labor_payable_account_id = fields.Many2one(
        'account.account', string='Remuneraciones por pagar (devengo)',
        domain="[('account_type', 'in', ('liability_current', 'liability_payable'))]",
        help='Contrapartida de las horas calculadas por el sistema y del costo aprobado sin '
             'planilla contabilizada. Se revierte el primer día del mes siguiente.')
    construction_labor_expense_account_id = fields.Many2one(
        'account.account', string='Gasto de personal de obra (devengo)',
        domain="[('account_type', 'in', ('expense', 'expense_direct_cost'))]",
        help='Cuenta de gasto del costo de personal devengado sin planilla contabilizada.')


class ResConfigSettings(models.TransientModel):
    _inherit = 'res.config.settings'

    construction_timesheet_period = fields.Selection(
        related='company_id.construction_timesheet_period', readonly=False)
    construction_timesheet_overtime_cap = fields.Float(
        related='company_id.construction_timesheet_overtime_cap', readonly=False)
    construction_labor_distribution_base = fields.Selection(
        related='company_id.construction_labor_distribution_base', readonly=False)
    construction_labor_payable_account_id = fields.Many2one(
        related='company_id.construction_labor_payable_account_id', readonly=False)
    construction_labor_expense_account_id = fields.Many2one(
        related='company_id.construction_labor_expense_account_id', readonly=False)


class ConstructionAccrualJobTreatment(models.Model):
    """Tratamiento del costo por puesto (CR-75, punto 4). Tabla del puente:
    no agrega campos al puesto."""
    _name = 'construction.accrual.job.treatment'
    _description = 'Tratamiento del costo por puesto'
    _order = 'company_id, job_id'
    _check_company_auto = True

    company_id = fields.Many2one('res.company', string='Compañía', required=True,
                                 default=lambda self: self.env.company)
    job_id = fields.Many2one('hr.job', string='Puesto de trabajo', required=True,
                             check_company=True, ondelete='cascade')
    treatment = fields.Selection(
        [('attendance', 'Por asistencia'), ('distribution', 'Por distribución'),
         ('none', 'Fuera de obra')], string='Tratamiento', required=True, default='attendance',
        help='Por asistencia: va a la obra por sus horas. Por distribución: se reparte entre las '
             'obras con costo en el periodo. Fuera de obra: no se devenga en las obras.')

    _job_company_unique = models.Constraint(
        'unique(company_id, job_id)', 'Cada puesto tiene un solo tratamiento por compañía.')


class ConstructionAccrualFixedShare(models.Model):
    """Porcentaje fijo por obra para la base de reparto «Porcentaje fijo»."""
    _name = 'construction.accrual.fixed.share'
    _description = 'Porcentaje fijo de la obra en el reparto de coordinación'
    _order = 'company_id, project_id'

    company_id = fields.Many2one('res.company', string='Compañía', required=True,
                                 default=lambda self: self.env.company)
    project_id = fields.Many2one('project.project', string='Obra', required=True,
                                 ondelete='cascade')
    percent = fields.Float(string='Porcentaje', digits=(16, 4))
