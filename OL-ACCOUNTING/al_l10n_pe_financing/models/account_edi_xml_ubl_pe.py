from odoo import models


class AccountEdiXmlUblPe(models.AbstractModel):
    _inherit = 'account.edi.xml.ubl_pe'

    def _add_invoice_payment_terms_nodes(self, document_node, vals):
        """La cuota inicial se cobra al emitir: sale de las cuotas y del monto neto
        pendiente de pago (R.S. 193-2020/SUNAT). SUNAT rechaza una cuota que vence en la
        fecha de emisión."""
        super()._add_invoice_payment_terms_nodes(document_node, vals)
        invoice = vals['invoice']
        if not invoice.l10n_pe_fin_active or not invoice.l10n_pe_fin_down_payment:
            return
        terms = document_node.get('cac:PaymentTerms') or []

        def means(term):
            return str(term.get('cbc:PaymentMeansID', {}).get('_text') or '')

        credit = next((term for term in terms if means(term) == 'Credito' and 'cbc:Amount' in term), None)
        upfront = [term for term in terms if means(term).startswith('Cuota')
                   and str(term['cbc:PaymentDueDate']['_text']) == str(invoice.invoice_date)]
        if not credit or not upfront:
            return
        digits = invoice.currency_id.decimal_places
        credit['cbc:Amount']['_text'] = self.format_float(
            float(credit['cbc:Amount']['_text']) - sum(float(term['cbc:Amount']['_text']) for term in upfront), digits)
        terms = [term for term in terms if not any(term is item for item in upfront)]
        for number, term in enumerate((t for t in terms if means(t).startswith('Cuota')), start=1):
            term['cbc:PaymentMeansID']['_text'] = f'Cuota{number:03d}'
        document_node['cac:PaymentTerms'] = terms
