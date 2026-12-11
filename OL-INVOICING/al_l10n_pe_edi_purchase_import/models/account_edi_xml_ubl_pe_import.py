# -*- coding: utf-8 -*-
"""Lector del XML UBL 2.1 de los comprobantes electrónicos peruanos.

Extiende el importador UBL 2.1 nativo (``account_edi_ubl_cii``) con lo que
SUNAT añade al estándar y el genérico no entiende: tipo de documento y
serie-número, códigos de tributo (catálogo 05), nota de débito, gratuitas,
cargos y descuentos del catálogo 53, detracción y percepción.
"""
import copy
import logging

from lxml import etree
from markupsafe import Markup

from odoo import Command, models
from odoo.exceptions import UserError
from odoo.tools import float_compare, float_is_zero

_logger = logging.getLogger(__name__)

# Catálogo 05: tributos que son IGV o equivalentes y se buscan como impuesto.
IGV_CODES = ('1000', '1016')
ZERO_CODES = ('9995', '9996', '9997', '9998')
# Tributos que, sin impuesto de compra con su código, van como línea de gasto.
EXPENSE_CODES = {'2000': 'ISC', '7152': 'ICBPER', '9999': 'Otros tributos'}
# Catálogo 53: percepciones y retenciones no son líneas del comprobante.
SKIP_CHARGE_CODES = ('51', '52', '53', '61', '62', '63')
# Catálogo 53: código → tributo del impuesto de la línea de descuento o cargo.
CHARGE_TAX_CODES = {
    '02': '1000', '04': '1000', '05': '9997', '06': '9998',
    '47': '1000', '49': '1000',
}
# Tipo de documento (catálogo 01) según la raíz del XML.
ROOT_DOC_CODES = {'CreditNote': '07', 'DebitNote': '08'}


def _local(tree):
    return etree.QName(tree).localname


def _float(value):
    try:
        return float(value)
    except (TypeError, ValueError):
        return 0.0


def _split_number(number):
    """``('F001', 123)`` a partir de «F001-00000123»; ``None`` si no se puede."""
    if not number or '-' not in number:
        return None
    series, correlative = (part.strip() for part in number.split('-', 1))
    if not correlative.isdigit():
        return None
    return series.upper(), int(correlative)


class AccountEdiXmlUblPeImport(models.AbstractModel):
    _name = 'account.edi.xml.ubl_pe_import'
    _inherit = ['account.edi.xml.ubl_21']
    _description = 'Importación de comprobantes electrónicos peruanos (UBL 2.1)'

    # -------------------------------------------------------------------------
    # Entrada
    # -------------------------------------------------------------------------

    def _import_invoice_ubl_cii(self, invoice, file_data, new=False):
        invoice.ensure_one()
        tree = file_data['xml_tree']
        reason = self._l10n_pe_check_receiver(invoice, tree) \
            or self._l10n_pe_check_duplicate(invoice, tree)
        if reason:
            return reason
        result = super()._import_invoice_ubl_cii(invoice, file_data, new=new)
        if result or not invoice.invoice_line_ids:
            return result
        self._l10n_pe_import_detraction(invoice, tree)
        self._l10n_pe_check_total(invoice, tree)
        return result

    def _get_import_document_amount_sign(self, tree):
        if _local(tree) == 'DebitNote':
            return 'invoice', 1
        return super()._get_import_document_amount_sign(tree)

    # -------------------------------------------------------------------------
    # Controles previos
    # -------------------------------------------------------------------------

    def _l10n_pe_party_id(self, tree, role):
        return (tree.findtext(
            f'./{{*}}{role}Party/{{*}}Party/{{*}}PartyIdentification/{{*}}ID') or '').strip()

    def _l10n_pe_own_role(self, invoice):
        """Rol de la compañía en el comprobante: adquirente en compras."""
        return 'AccountingSupplier' if invoice.journal_id.type == 'sale' else 'AccountingCustomer'

    def _l10n_pe_partner_role(self, invoice):
        return 'AccountingCustomer' if invoice.journal_id.type == 'sale' else 'AccountingSupplier'

    def _l10n_pe_check_receiver(self, invoice, tree):
        """El comprobante debe estar emitido al RUC de la compañía."""
        company_vat = (invoice.company_id.vat or invoice.company_id.root_id.vat or '').strip()
        own_id = self._l10n_pe_party_id(tree, self._l10n_pe_own_role(invoice))
        if company_vat and own_id and own_id != company_vat:
            return self.env._(
                'el comprobante está emitido al documento %(xml)s y no al RUC de %(company)s '
                '(%(vat)s).', xml=own_id, company=invoice.company_id.name, vat=company_vat)
        return None

    def _l10n_pe_document_number(self, tree):
        return (tree.findtext('./{*}ID') or '').strip()

    def _l10n_pe_find_existing(self, company, partner_vat, number, move_types, doc_code=None,
                               exclude=None):
        """Comprobantes no anulados del RUC (la compañía y sus sucursales)
        con el mismo RUC del proveedor, el mismo tipo de documento y la misma
        serie-número, sin importar los ceros: la serie es propia de cada tipo,
        así que una nota puede repetir la serie-número de una factura."""
        parts = _split_number(number)
        if not partner_vat or not parts:
            return self.env['account.move']
        domain = [
            ('company_id', 'child_of', company.root_id.id),
            ('move_type', 'in', move_types),
            ('state', '!=', 'cancel'),
            ('commercial_partner_id.vat', '=', partner_vat),
            # l10n_latam_document_number no se guarda: sale del nombre.
            '|', ('name', 'ilike', parts[0] + '-'),
            ('ref', '=ilike', parts[0] + '-%'),
        ]
        if exclude:
            domain.append(('id', 'not in', exclude.ids))
        candidates = self.env['account.move'].search(domain)
        return candidates.filtered(
            lambda m: parts in (_split_number(m.l10n_latam_document_number),
                                _split_number(m.ref))
            and (not doc_code or not m.l10n_latam_document_type_id
                 or m.l10n_latam_document_type_id.code == doc_code))

    def _l10n_pe_check_duplicate(self, invoice, tree):
        partner_vat = self._l10n_pe_party_id(tree, self._l10n_pe_partner_role(invoice))
        move_types = ('out_invoice', 'out_refund') if invoice.journal_id.type == 'sale' \
            else ('in_invoice', 'in_refund')
        number = self._l10n_pe_document_number(tree)
        existing = self._l10n_pe_find_existing(
            invoice.company_id, partner_vat, number, move_types,
            doc_code=self._l10n_pe_document_type(tree, number).code, exclude=invoice)
        if existing:
            return self.env._('el comprobante %(number)s del RUC %(vat)s ya está registrado (%(moves)s).',
                              number=self._l10n_pe_document_number(tree), vat=partner_vat,
                              moves=', '.join(existing.mapped('display_name')))
        return None

    # -------------------------------------------------------------------------
    # Cabecera
    # -------------------------------------------------------------------------

    def _import_retrieve_partner_vals(self, tree, role):
        vals = super()._import_retrieve_partner_vals(tree, role)
        node = tree.find(f'./{{*}}{role}Party/{{*}}Party/{{*}}PartyIdentification/{{*}}ID')
        if node is not None and (node.text or '').strip():
            vals['vat'] = node.text.strip()
            vals['l10n_pe_scheme'] = (node.get('schemeID') or '').strip()
        vals['name'] = vals.get('name') or tree.findtext(
            f'./{{*}}{role}Party/{{*}}Party/{{*}}PartyLegalEntity/{{*}}RegistrationName')
        return vals

    def _import_partner(self, company_id, name, phone, email, vat, *, peppol_eas=False,
                        peppol_endpoint=False, postal_address={}, **kwargs):
        """Proveedor por su RUC (o DNI); si no existe, se crea con el tipo de
        identificación peruano y se completa con la consulta RUC/DNI."""
        scheme = kwargs.pop('l10n_pe_scheme', None)
        # Odoo 20: el RUC es ``vat``; el DNI, el identificador adicional PE_DNI.
        if not vat or scheme not in ('6', '1'):
            return super()._import_partner(
                company_id, name, phone, email, vat, peppol_eas=peppol_eas,
                peppol_endpoint=peppol_endpoint, postal_address=postal_address, **kwargs)
        Partner = self.env['res.partner']
        partner = Partner.with_context(active_test=False).search([
            *Partner._check_company_domain(company_id),
            ('vat' if scheme == '6' else 'l10n_pe_sunat_id_value', '=', vat),
            ('parent_id', '=', False),
        ], order='active desc, company_id, id', limit=1)
        logs = []
        if not partner:
            partner = Partner.with_company(company_id).create({
                'name': name or vat,
                **({'vat': vat} if scheme == '6' else {'additional_identifiers': {'PE_DNI': vat}}),
                'country_id': self.env.ref('base.pe').id,
                'is_company': scheme == '6',
                'street': postal_address.get('street'),
                'email': email,
                'phone': phone,
            })
            try:
                partner._run_document_lookup(raise_on_fail=False)
            except UserError as error:
                logs.append(self.env._('No se pudo consultar el documento %(vat)s: %(error)s',
                                       vat=vat, error=error))
            logs.append(self.env._('Se creó el proveedor %(name)s con el documento %(vat)s.',
                                   name=partner.name, vat=vat))
        return partner, logs

    def _import_partner_bank(self, invoice, bank_details):
        # La cuenta de detracciones es del Banco de la Nación: no es una cuenta
        # bancaria del proveedor para pagarle.
        skip = set(self.env.context.get('l10n_pe_skip_bank_accounts') or ())
        bank_details = [detail for detail in bank_details if detail not in skip]
        if bank_details:
            return super()._import_partner_bank(invoice, bank_details)
        return None

    def _l10n_pe_detraction_nodes(self, tree):
        means = [node for node in tree.findall('./{*}PaymentMeans')
                 if (node.findtext('{*}ID') or '').strip().lower() == 'detraccion']
        terms = [node for node in tree.findall('./{*}PaymentTerms')
                 if (node.findtext('{*}ID') or '').strip().lower() == 'detraccion']
        return means, terms

    def _import_fill_invoice(self, invoice, tree, qty_factor):
        means, _terms = self._l10n_pe_detraction_nodes(tree)
        bn_accounts = [node.findtext('{*}PayeeFinancialAccount/{*}ID') for node in means]
        self_ctx = self.with_context(l10n_pe_skip_bank_accounts=[a for a in bn_accounts if a])
        logs = super(AccountEdiXmlUblPeImport, self_ctx)._import_fill_invoice(
            invoice, tree, qty_factor)
        logs += self._l10n_pe_fill_document(invoice, tree)
        logs += self._l10n_pe_add_expense_tax_lines(invoice, tree, qty_factor)
        logs += self._l10n_pe_perception_logs(invoice, tree)
        return logs

    def _l10n_pe_document_type(self, tree, number):
        code = ROOT_DOC_CODES.get(_local(tree)) or (tree.findtext('./{*}InvoiceTypeCode') or '').strip()
        if not code:
            return self.env['l10n_latam.document.type']
        doc_types = self.env['l10n_latam.document.type'].search([
            ('country_id.code', '=', 'PE'), ('code', '=', code)])
        prefix = (number or '')[:1].upper()
        # Las notas de una boleta tienen su propio tipo (prefijo B).
        return doc_types.filtered(lambda t: t.doc_code_prefix == prefix)[:1] or doc_types[:1]

    def _l10n_pe_fill_document(self, invoice, tree):
        logs = []
        number = self._l10n_pe_document_number(tree)
        vals = {}
        if invoice.l10n_latam_use_documents:
            doc_type = self._l10n_pe_document_type(tree, number)
            if doc_type:
                vals['l10n_latam_document_type_id'] = doc_type.id
                vals['l10n_latam_document_number'] = number
            else:
                logs.append(self.env._('No se reconoció el tipo de documento del XML.'))
        origin_node = tree.find('./{*}BillingReference/{*}InvoiceDocumentReference')
        if origin_node is not None:
            origin_number = (origin_node.findtext('{*}ID') or '').strip()
            origin = self._l10n_pe_find_existing(
                invoice.company_id, invoice.commercial_partner_id.vat, origin_number,
                ('in_invoice',) if invoice.is_purchase_document() else ('out_invoice',),
                doc_code=(origin_node.findtext('{*}DocumentTypeCode') or '').strip() or None,
                exclude=invoice).filtered(lambda m: m.company_id == invoice.company_id)[:1]
            field = 'debit_origin_id' if _local(tree) == 'DebitNote' else 'reversed_entry_id'
            if origin and field in invoice._fields:
                vals[field] = origin.id
            elif origin_number:
                logs.append(self.env._('El comprobante que modifica (%s) no está registrado.',
                                       origin_number))
        # Al contado (o sin fecha de pago en el XML) vence el día de emisión,
        # no el día en que se importó.
        has_due = tree.find('./{*}DueDate') is not None or tree.find('.//{*}PaymentDueDate') is not None
        if (not has_due and invoice.invoice_date and not invoice.invoice_payment_term_id
                and invoice.invoice_date_due != invoice.invoice_date):
            vals['invoice_date_due'] = invoice.invoice_date
        if vals:
            invoice.write(vals)
        return logs

    # -------------------------------------------------------------------------
    # Líneas
    # -------------------------------------------------------------------------

    def _import_lines(self, record, tree, xpath, document_type=False, tax_type=False, qty_factor=1):
        # El proveedor ya está fijado: con él se busca el producto por el
        # código que le da el proveedor (``_import_product``).
        self_ctx = self.with_context(
            l10n_pe_vendor_partner_id=record.commercial_partner_id.id
            if record.is_purchase_document() else False)
        if _local(tree) == 'DebitNote' and xpath.endswith('InvoiceLine'):
            return super(AccountEdiXmlUblPeImport, self_ctx.with_context(l10n_pe_debit_note=True)) \
                ._import_lines(record, tree, './{*}DebitNoteLine', document_type=document_type,
                               tax_type=tax_type, qty_factor=qty_factor)
        return super(AccountEdiXmlUblPeImport, self_ctx)._import_lines(
            record, tree, xpath, document_type=document_type, tax_type=tax_type,
            qty_factor=qty_factor)

    def _get_product_xpaths(self):
        """El código de ``SellersItemIdentification`` es el del proveedor, no
        nuestra referencia interna: el nativo lo compara con ``default_code`` y
        puede elegir otro producto que tenga esa misma referencia. Aquí se
        busca en los precios de proveedor (código del proveedor), por código
        de barras y por el nombre, que SUNAT pone en ``Description``."""
        return {
            'sellers_item_id': './cac:Item/cac:SellersItemIdentification/cbc:ID',
            'barcode': './cac:Item/cac:StandardItemIdentification/cbc:ID',
            'name': './cac:Item/cbc:Description',
        }

    def _import_product(self, **product_vals):
        vendor_id = self.env.context.get('l10n_pe_vendor_partner_id')
        if vendor_id:
            product_vals['vendor_partner_id'] = vendor_id
        return super()._import_product(**product_vals)

    def _get_line_xpaths(self, document_type=False, qty_factor=1):
        results = super()._get_line_xpaths(document_type=document_type, qty_factor=qty_factor)
        if self.env.context.get('l10n_pe_debit_note'):
            results['delivered_qty'] = './{*}DebitedQuantity'
        return results

    def _l10n_pe_is_free_line(self, tree):
        return bool(tree.xpath(
            "./*[local-name()='PricingReference']/*[local-name()='AlternativeConditionPrice']"
            "/*[local-name()='PriceTypeCode'][normalize-space(text())='02']"))

    def _retrieve_line_vals(self, tree, document_type=False, qty_factor=1):
        vals = super()._retrieve_line_vals(tree, document_type=document_type, qty_factor=qty_factor)
        supplier_code = (tree.findtext('./{*}Item/{*}SellersItemIdentification/{*}ID') or '').strip()
        if supplier_code:
            vals['l10n_pe_supplier_product_code'] = supplier_code[:64]
        if self._l10n_pe_is_free_line(tree):
            # Gratuita: LineExtensionAmount trae el valor referencial, que no
            # forma parte del total del comprobante.
            vals.update(price_unit=0.0, discount=0.0, price_subtotal=0.0)
        return vals

    def _retrieve_invoice_line_vals(self, tree, document_type=False, qty_factor=1):
        # El nativo descarta las líneas en cero; la gratuita se conserva para
        # que el bien recibido conste en el comprobante.
        if self._l10n_pe_is_free_line(tree):
            return self._retrieve_line_vals(tree, document_type, qty_factor)
        return super()._retrieve_invoice_line_vals(tree, document_type, qty_factor)

    def _l10n_pe_tax_code(self, tax_node):
        category = tax_node.getparent()
        if category is None:
            return None
        code = category.findtext('{*}TaxScheme/{*}ID')
        if code is None and _local(category) == 'TaxSubtotal':
            code = category.findtext('{*}TaxCategory/{*}TaxScheme/{*}ID')
        return (code or '').strip() or None

    def _l10n_pe_find_tax(self, record, code, amount, tax_type, product=None):
        Tax = self.env['account.tax']
        domain = [
            *Tax._check_company_domain(record.company_id),
            ('type_tax_use', '=', tax_type),
            ('l10n_pe_edi_tax_code', '=', code),
            ('amount_type', '=', 'percent'),
        ]
        if code not in ZERO_CODES:
            domain.append(('amount', '=', amount))
        if product:
            product_taxes = product.supplier_taxes_id if tax_type == 'purchase' else product.taxes_id
            tax = product_taxes.filtered_domain(domain)[:1]
            if tax:
                return tax
        return Tax.search(domain + [('price_include', '=', False)], limit=1) \
            or Tax.search(domain, limit=1)

    def _retrieve_taxes(self, record, line_values, tax_type, tax_exigibility=None):
        nodes = line_values.get('tax_nodes') or []
        coded = [(node, self._l10n_pe_tax_code(node)) for node in nodes]
        if not coded or not all(code for _node, code in coded):
            return super()._retrieve_taxes(record, line_values, tax_type, tax_exigibility)
        line_values.pop('tax_nodes')
        product = self.env['product.product'].browse(line_values.get('product_id') or [])
        taxes, logs = [], []
        for node, code in coded:
            amount = _float(node.text)
            if code in EXPENSE_CODES:
                # ISC y otros: si no hay impuesto de compra con el código, el
                # tributo va como línea de gasto del documento.
                tax = self._l10n_pe_find_tax(record, code, amount, tax_type, product)
                if tax:
                    taxes.append(tax.id)
                continue
            tax = self._l10n_pe_find_tax(record, code, amount, tax_type, product)
            if not tax:
                logs.append(self.env._(
                    'No hay un impuesto de %(use)s con el código SUNAT %(code)s al %(amount)s %% '
                    'para la línea «%(line)s».', use=tax_type, code=code, amount=amount,
                    line=line_values.get('name')))
                continue
            taxes.append(tax.id)
            if tax.price_include:
                line_values['price_unit'] *= (1 + tax.amount / 100)
        return taxes, logs

    def _l10n_pe_add_expense_tax_lines(self, invoice, tree, qty_factor):
        """ISC, ICBPER y otros tributos del documento como líneas de gasto
        cuando la compañía no tiene un impuesto de compra con ese código."""
        logs = []
        tax_type = invoice.journal_id.type
        lines = []
        for subtotal in tree.findall('./{*}TaxTotal/{*}TaxSubtotal'):
            code = (subtotal.findtext('{*}TaxCategory/{*}TaxScheme/{*}ID') or '').strip()
            if code not in EXPENSE_CODES:
                continue
            amount = _float(subtotal.findtext('{*}TaxAmount'))
            if float_is_zero(amount, precision_digits=2):
                continue
            percent = _float(subtotal.findtext('{*}TaxCategory/{*}Percent'))
            if code != '7152' and self._l10n_pe_find_tax(invoice, code, percent, tax_type):
                continue
            lines.append(Command.create({
                'name': EXPENSE_CODES[code],
                'quantity': 1,
                'price_unit': amount * qty_factor,
                'tax_ids': [Command.clear()],
            }))
            logs.append(self.env._('%(tax)s del comprobante registrado como gasto: %(amount)s.',
                                   tax=EXPENSE_CODES[code], amount=amount))
        if lines:
            invoice.write({'invoice_line_ids': lines})
        return logs

    def _import_document_allowance_charges(self, tree, record, tax_type, qty_factor=1):
        """Sin percepción ni retención (no son líneas) y con el impuesto que
        corresponde al código del catálogo 53 cuando el XML no lo trae."""
        tree_copy = copy.deepcopy(tree)
        kept = []
        for node in tree_copy.findall('./{*}AllowanceCharge'):
            code = (node.findtext('{*}AllowanceChargeReasonCode') or '').strip()
            if code in SKIP_CHARGE_CODES:
                tree_copy.remove(node)
                continue
            charge = (node.findtext('{*}ChargeIndicator') or '').strip().lower() == 'true'
            kept.append((code, node.find('{*}TaxCategory/{*}Percent') is not None,
                         _float(node.findtext('{*}Amount')) * (1 if charge else -1)))
        line_vals, logs = super()._import_document_allowance_charges(
            tree_copy, record, tax_type, qty_factor)
        for vals, (code, has_tax, amount) in zip(line_vals, kept):
            # SUNAT informa MultiplierFactorNumeric como fracción (0.05) y no
            # como porcentaje: el importe del nodo es el que vale.
            vals.update(quantity=1, price_unit=amount * qty_factor)
            if not vals.get('name'):
                vals['name'] = self.env._('Descuento o cargo global (%s)', code or '—')
            tax_code = CHARGE_TAX_CODES.get(code)
            if has_tax or not tax_code:
                continue
            tax = self._l10n_pe_find_tax(record, tax_code, 18.0 if tax_code == '1000' else 0.0,
                                         tax_type)
            if tax_code == '1000':
                # El IGV del descuento es el de las líneas gravadas del documento.
                percent = tree.xpath(
                    "./*[local-name()='TaxTotal']/*[local-name()='TaxSubtotal']"
                    "[*[local-name()='TaxCategory']/*[local-name()='TaxScheme']"
                    "/*[local-name()='ID'][normalize-space(text())='1000']]"
                    "/*[local-name()='TaxCategory']/*[local-name()='Percent']/text()")
                if percent:
                    tax = self._l10n_pe_find_tax(record, '1000', _float(percent[0]), tax_type) or tax
            if tax:
                vals['tax_ids'] = [Command.set(tax.ids)]
        return line_vals, logs

    def _correct_invoice_tax_amount(self, tree, invoice):
        """El nativo ajusta la línea de impuesto a lo que diga el XML, sin
        tope y buscando el impuesto solo por porcentaje. Aquí se limita a los
        subtotales de IGV/IVAP y a diferencias de redondeo (un céntimo por
        línea, mínimo cinco): una diferencia mayor es un impuesto mal elegido
        y debe verse en el aviso de total, no esconderse en el IGV."""
        tree_copy = copy.deepcopy(tree)
        currency = invoice.currency_id
        tolerance = max(0.05, 0.01 * len(invoice.invoice_line_ids))
        sign = -1 if invoice.is_inbound(include_receipts=True) else 1
        doc_sign = self._get_import_document_amount_sign(tree)[1] or 1
        for total in tree_copy.findall('./{*}TaxTotal'):
            for subtotal in total.findall('{*}TaxSubtotal'):
                code = (subtotal.findtext('{*}TaxCategory/{*}TaxScheme/{*}ID') or '').strip()
                if code and code not in IGV_CODES:
                    total.remove(subtotal)
                    continue
                percent = subtotal.findtext('{*}TaxCategory/{*}Percent')
                amount = subtotal.findtext('{*}TaxAmount')
                if percent is None or amount is None:
                    continue
                tax_lines = invoice.line_ids.filtered(
                    lambda line: line.tax_line_id and line.tax_line_id.amount == _float(percent))
                odoo_amount = currency.round(sign * sum(tax_lines.mapped('amount_currency')))
                if abs(doc_sign * _float(amount) - odoo_amount) > tolerance:
                    total.remove(subtotal)
        return super()._correct_invoice_tax_amount(tree_copy, invoice)

    def _l10n_pe_perception_logs(self, invoice, tree):
        logs = []
        for node in tree.findall('./{*}PaymentTerms'):
            if (node.findtext('{*}ID') or '').strip().lower() == 'percepcion':
                logs.append(self.env._('El comprobante informa una percepción de %s.',
                                       node.findtext('{*}Amount')))
        return logs

    # -------------------------------------------------------------------------
    # Después de importar
    # -------------------------------------------------------------------------

    def _l10n_pe_import_detraction(self, invoice, tree):
        """Tipo y porcentaje de la detracción del XML, si está instalado el
        módulo de detracciones."""
        _means, terms = self._l10n_pe_detraction_nodes(tree)
        if not terms or 'l10n_pe_detraction_type_id' not in invoice._fields:
            return
        term = terms[0]
        code = (term.findtext('{*}PaymentMeansID') or '').strip()
        percent = _float(term.findtext('{*}PaymentPercent'))
        detraction_type = self.env['l10n_pe.detraction.type'].search([('code', '=', code)], limit=1)
        vals = {}
        if detraction_type:
            vals['l10n_pe_detraction_type_id'] = detraction_type.id
        if percent:
            vals['l10n_pe_detraction_percent'] = percent
        if vals:
            invoice.write(vals)
        if not detraction_type:
            invoice.message_post(body=self.env._(
                'El XML informa una detracción con el código %s, que no está en el catálogo.',
                code or '—'))

    def _l10n_pe_check_total(self, invoice, tree):
        total_node = None
        for xpath in ('./{*}LegalMonetaryTotal/{*}TaxInclusiveAmount',
                      './{*}RequestedMonetaryTotal/{*}TaxInclusiveAmount',
                      './{*}LegalMonetaryTotal/{*}PayableAmount',
                      './{*}RequestedMonetaryTotal/{*}PayableAmount'):
            total_node = tree.find(xpath)
            if total_node is not None:
                break
        if total_node is None:
            return
        xml_total = _float(total_node.text)
        if float_compare(abs(invoice.amount_total), abs(xml_total), precision_digits=2):
            invoice.message_post(body=Markup('<strong>%s</strong>') % self.env._(
                'El total importado (%(odoo)s) no coincide con el del XML (%(xml)s): '
                'revise los impuestos de las líneas.',
                odoo=invoice.amount_total, xml=xml_total))
            return
        # IGV/IVAP: la corrección de redondeo tiene tope, así que una
        # diferencia mayor se ve aquí aunque el total del XML cuadre.
        xml_igv = sum(
            _float(subtotal.findtext('{*}TaxAmount'))
            for subtotal in tree.findall('./{*}TaxTotal/{*}TaxSubtotal')
            if (subtotal.findtext('{*}TaxCategory/{*}TaxScheme/{*}ID') or '').strip() in IGV_CODES)
        odoo_igv = abs(sum(invoice.line_ids.filtered(
            lambda line: line.tax_line_id.l10n_pe_edi_tax_code in IGV_CODES).mapped('amount_currency')))
        if float_compare(odoo_igv, abs(xml_igv), precision_digits=2):
            invoice.message_post(body=Markup('<strong>%s</strong>') % self.env._(
                'El IGV importado (%(odoo)s) no coincide con el del XML (%(xml)s): '
                'revise los impuestos de las líneas.', odoo=odoo_igv, xml=xml_igv))
