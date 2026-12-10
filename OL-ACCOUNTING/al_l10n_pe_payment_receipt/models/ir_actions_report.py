# -*- coding: utf-8 -*-
from odoo import models

NATIVE_RECEIPT = 'account.report_payment_receipt'
PE_RECEIPT = 'al_l10n_pe_payment_receipt.report_payment_receipt_pe'


class IrActionsReport(models.Model):
    _inherit = 'ir.actions.report'

    def _render_qweb_pdf(self, report_ref, res_ids=None, data=None):
        # El «Recibo de pago» nativo sale con el comprobante de la suite
        # (formato común). Se cambia el reporte y no la plantilla nativa
        # porque l10n_latam_check y otros la heredan.
        report = self._get_report(report_ref)
        if report.report_name == NATIVE_RECEIPT and res_ids:
            ids = [res_ids] if isinstance(res_ids, int) else res_ids
            payments = self.env['account.payment'].browse(ids)
            if payments and all(p.company_id.account_fiscal_country_id.code == 'PE' for p in payments):
                report_ref = PE_RECEIPT
        return super()._render_qweb_pdf(report_ref, res_ids=res_ids, data=data)
