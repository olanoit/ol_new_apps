# -*- coding: utf-8 -*-
from odoo import api, models


class HrPayrollStructure(models.Model):
    _inherit = 'hr.payroll.structure'

    @api.model_create_multi
    def create(self, vals_list):
        """Una estructura peruana nueva (o de un módulo instalado después)
        también recibe el diario del asiento del lote."""
        structures = super().create(vals_list)
        if any(struct.country_id.code == 'PE' for struct in structures):
            # sudo: alcanza a los parámetros de todas las compañías.
            self.env['hr.main.parameter'].sudo().search([
                ('move_batch_only', '=', True),
            ])._l10n_pe_sync_structure_journal()
        return structures
