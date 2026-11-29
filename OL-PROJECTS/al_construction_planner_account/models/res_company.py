# -*- coding: utf-8 -*-
"""Parámetros del cierre del devengado en la compañía (paquete 9, CR-85)."""
from dateutil.relativedelta import relativedelta

from odoo import api, fields, models
from odoo.exceptions import ValidationError

FEATURE_GROUP = 'al_construction_planner_account.group_planner_feature_accrual'


class ResCompany(models.Model):
    _inherit = 'res.company'

    construction_accrual_cutoff_day = fields.Integer(
        string='Día de corte del devengado', default=31,
        help='Día del mes en que se corta el devengado de las obras (1 a 31; 31 es fin de mes). '
             'En un mes más corto, el corte es su último día. El contador puede cambiar la fecha '
             'en un periodo puntual.')

    @api.constrains('construction_accrual_cutoff_day')
    def _check_construction_accrual_cutoff_day(self):
        for company in self:
            if not 1 <= company.construction_accrual_cutoff_day <= 31:
                raise ValidationError(self.env._('El día de corte del devengado va de 1 a 31.'))

    def _construction_accrual_cutoff(self, month):
        """Fecha de corte del mes de ``month`` con el día de la compañía."""
        self.ensure_one()
        first = month.replace(day=1)
        last = first + relativedelta(day=31)
        return first.replace(day=min(self.construction_accrual_cutoff_day or 31, last.day))


class ResConfigSettings(models.TransientModel):
    _inherit = 'res.config.settings'

    group_construction_accrual = fields.Boolean(
        string='Cierre del devengado', implied_group=FEATURE_GROUP,
        help='Aplicación «Costos de obra» y carpeta «Costos» de Planificación de obra.')
    construction_accrual_cutoff_day = fields.Integer(
        related='company_id.construction_accrual_cutoff_day', readonly=False)
