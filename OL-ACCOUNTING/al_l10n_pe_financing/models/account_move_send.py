from odoo import api, models


class AccountMoveSend(models.AbstractModel):
    _inherit = 'account.move.send'

    @api.model
    def _get_placeholder_mail_template_dynamic_attachments_data(self, move, mail_template, pdf_report=None):
        """Agrega el cronograma al correo de la factura de una venta financiada."""
        attachments = super()._get_placeholder_mail_template_dynamic_attachments_data(
            move, mail_template, pdf_report=pdf_report)
        report = self.env.ref('al_l10n_pe_financing.action_report_financing_schedule', raise_if_not_found=False)
        if (report and move.l10n_pe_fin_active and move.company_id.l10n_pe_fin_attach_schedule
                and report.report_name not in [data.get('dynamic_report') for data in attachments]):
            filename = move._get_invoice_mail_template_dynamic_report_filename(report=report)
            attachments.append({
                'id': f'placeholder_{report.name.lower()}_{filename}', 'name': filename,
                'mimetype': 'application/pdf', 'placeholder': True, 'dynamic_report': report.report_name,
            })
        return attachments
