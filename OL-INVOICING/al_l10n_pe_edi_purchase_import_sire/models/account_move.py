# -*- coding: utf-8 -*-
from odoo import models
from odoo.exceptions import UserError


class AccountMove(models.Model):
    _inherit = 'account.move'

    def action_l10n_pe_download_xml_from_sunat(self):
        """Descarga de SUNAT el XML (y el CDR, si viene en el ZIP) de esta
        compra y lo adjunta. Si la compra es un borrador sin líneas, la
        llena con la importación de XML."""
        self.ensure_one()
        if not self.is_purchase_document():
            raise UserError(self.env._('Solo se descarga el XML de comprobantes de proveedor.'))
        vat = (self.commercial_partner_id.vat or '').strip()
        doc_type = self.l10n_latam_document_type_id.code
        number = (self.l10n_latam_document_number or self.ref or '').strip()
        if len(vat) != 11 or not vat.isdigit() or not doc_type or '-' not in number:
            raise UserError(self.env._(
                'Para descargar el XML, la compra necesita el RUC del proveedor, el tipo de '
                'documento y el número con su serie (F001-123).'))
        series, correlative = number.split('-', 1)
        api = self.env['l10n_pe.cpe.download']
        token = api._l10n_pe_cpe_token(self.company_id)
        files = api._l10n_pe_cpe_download(self.company_id, token, vat, doc_type, series,
                                          correlative)
        attachments = api._l10n_pe_cpe_attachments(files, self._name, self.id)
        body = self.env._('XML descargado de SUNAT.')
        if self.state == 'draft' and not self.invoice_line_ids:
            # Borrador vacío: se llena como lo hace un adjunto subido por un
            # usuario (_message_post_after_hook), pero sin depender de quién
            # publica el mensaje.
            files_data = self._to_files_data(attachments)
            files_data.extend(self._unwrap_attachments(files_data))
            self._extend_with_attachments(files_data)
        self.with_context(disable_attachment_import=True).message_post(
            body=body, attachment_ids=attachments.ids)
        return True
