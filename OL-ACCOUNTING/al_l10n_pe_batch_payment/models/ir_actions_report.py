# -*- coding: utf-8 -*-
from odoo import models

BATCH_REPORT = 'account_batch_payment.print_batch_payment'


class IrActionsReport(models.Model):
    _inherit = 'ir.actions.report'

    def get_paperformat(self):
        # El lote nativo trae la hoja carta de los depósitos de EE. UU.; con el
        # formato común de la suite va en A4 con sus márgenes.
        if self.report_name == BATCH_REPORT:
            return self.env.ref('al_report_base.paperformat_pe_a4')
        return super().get_paperformat()
