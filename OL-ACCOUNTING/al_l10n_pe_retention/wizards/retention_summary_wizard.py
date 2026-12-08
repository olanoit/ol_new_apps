# -*- coding: utf-8 -*-
import calendar
from datetime import date

from odoo import _, fields, models
from odoo.exceptions import UserError
from odoo.tools import BinaryBytes


def _previous_month(today):
    """El 626 se presenta por el mes anterior: es el periodo por defecto."""
    if today.month == 1:
        return today.year - 1, 12
    return today.year, today.month - 1


class L10nPeRetentionSummaryWizard(models.TransientModel):
    """Resumen mensual de retenciones efectuadas (soporte del F.V. 626):
    una línea por retención con proveedor, comprobante, pago y monto."""
    _name = 'l10n_pe.retention.summary.wizard'
    _description = 'Resumen de retenciones IGV (F. 626)'
    _check_company_auto = True

    company_id = fields.Many2one(
        'res.company', string='Compañía', required=True, default=lambda self: self.env.company)
    year = fields.Integer(
        required=True, string='Ejercicio',
        default=lambda self: _previous_month(
            fields.Date.context_today(self))[0])
    month = fields.Selection(
        [('%02d' % m, '%02d' % m) for m in range(1, 13)],
        required=True, string='Mes',
        default=lambda self: '%02d' % _previous_month(
            fields.Date.context_today(self))[1])
    file_name = fields.Char(string='Nombre del archivo', readonly=True)
    file_data = fields.Binary(readonly=True, string='Archivo')
    retention_count = fields.Integer(string='Retenciones', readonly=True)
    retention_total = fields.Float(
        string='Total retenido', digits=(16, 2), readonly=True)

    @staticmethod
    def _l10n_pe_document_number(invoice):
        """Serie y número del comprobante del proveedor (F002-00004521), sin
        el prefijo del tipo que Odoo pone en el nombre («F F002-…»)."""
        if 'l10n_latam_use_documents' in invoice._fields and invoice.l10n_latam_use_documents \
                and invoice.l10n_latam_document_number:
            return invoice.l10n_latam_document_number
        return invoice.ref or invoice.name or ''

    def action_export(self):
        self.ensure_one()
        month = int(self.month)
        date_from = date(self.year, month, 1)
        date_to = date(self.year, month,
                       calendar.monthrange(self.year, month)[1])
        tax = self.company_id.l10n_pe_retention_tax_id
        if not tax:
            raise UserError(_(
                '%(company)s no tiene configurado el impuesto de retención '
                'del IGV (Ajustes ▸ Perú ▸ Retenciones IGV).',
                company=self.company_id.display_name))
        lines = self.env['account.payment.withholding.line'].search([
            ('payment_id.state', 'in', ('in_process', 'paid')),
            ('payment_id.date', '>=', date_from),
            ('payment_id.date', '<=', date_to),
            ('payment_id.company_id', '=', self.company_id.id),
            ('tax_id', '=', tax.id),
        ])
        # CRE sin pago de Odoo (letras, compensaciones…) del periodo
        documents_without_payment = self.env['l10n_pe.retention.document'].search([
            ('state', '=', 'posted'),
            ('date', '>=', date_from),
            ('date', '<=', date_to),
            ('company_id', '=', self.company_id.id),
        ])
        if not lines and not documents_without_payment:
            raise UserError(_(
                'No hay retenciones efectuadas en %(month)s/%(year)s para '
                '%(company)s: no hay nada que declarar en ese periodo. '
                'Revise el mes o los pagos en Perú ▸ Proveedores ▸ Detracciones, retenciones y percepciones ▸ '
                'Retenciones efectuadas.',
                month=self.month, year=self.year,
                company=self.company_id.display_name))
        # Una fila por comprobante pagado, en soles: un pago puede cubrir
        # varias facturas y estar en moneda extranjera.
        rows = []
        total = 0.0
        numbers = {}
        for line in lines:
            numbers.setdefault(line.payment_id, []).append(line.name or '')
        company = self.company_id
        for payment, names in numbers.items():
            documents = payment._l10n_pe_edi_get_retention_breakdown()
            if not documents:
                # pago sin factura vinculada: una fila con el pago entero
                def to_pen(amount):
                    return company.currency_id.round(payment.currency_id._convert(
                        amount, company.currency_id, company, payment.date))
                retained = sum(to_pen(abs(line.amount)) for line in lines
                               if line.payment_id == payment)
                documents = [{
                    'bill': self.env['account.move'],
                    'bill_paid_pen': to_pen(payment.amount),
                    'bill_retention_pen': retained,
                }]
            for doc in documents:
                invoice = doc['bill']
                rows.append('|'.join([
                    payment.partner_id.vat or '',
                    (payment.partner_id.name or '')[:100],
                    self._l10n_pe_document_number(invoice),
                    str(payment.date),
                    '%.2f' % doc['bill_paid_pen'],
                    ', '.join(name for name in names if name),
                    '%.2f' % doc['bill_retention_pen'],
                ]))
                total += doc['bill_retention_pen']
        for cre in documents_without_payment:
            for doc in cre._l10n_pe_edi_get_retention_breakdown():
                invoice = doc['bill']
                rows.append('|'.join([
                    cre.partner_id.vat or '',
                    (cre.partner_id.name or '')[:100],
                    self._l10n_pe_document_number(invoice),
                    str(cre.date),
                    '%.2f' % doc['bill_paid_pen'],
                    cre.l10n_pe_edi_retention_number or '',
                    '%.2f' % doc['bill_retention_pen'],
                ]))
                total += doc['bill_retention_pen']
        content = '\r\n'.join(rows) + '\r\n'
        self.write({
            'file_name': 'retenciones_626_%04d%s.txt' % (
                self.year, self.month),
            'file_data': BinaryBytes(content.encode()),
            'retention_count': len(rows),
            'retention_total': total,
        })
        return {
            'type': 'ir.actions.act_window', 'name': _('Resumen de retenciones (626)'),
            'res_model': self._name,
            'res_id': self.id, 'view_mode': 'form', 'target': 'new',
        }
