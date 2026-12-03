# -*- coding: utf-8 -*-
from odoo import models


class HrPayslip(models.Model):
    _inherit = 'hr.payslip'

    def _action_create_account_move(self):
        """Con «Contabilizar solo por lote» no se genera el asiento estándar:
        el diario de la estructura ya no duplica el gasto al validar."""
        # sudo: valida boletas también quien no lee los parámetros.
        batch_companies = self.env['hr.main.parameter'].sudo().search([
            ('company_id', 'in', self.company_id.ids),
            ('move_batch_only', '=', True),
        ]).company_id
        slips = self.filtered(
            lambda slip: slip.company_id not in batch_companies
            or slip.struct_id.country_id.code != 'PE')
        return super(HrPayslip, slips)._action_create_account_move() \
            if slips else None
