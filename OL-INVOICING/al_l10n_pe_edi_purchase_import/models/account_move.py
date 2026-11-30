# -*- coding: utf-8 -*-
import io
import logging
import zipfile
import zlib

from lxml import etree

from odoo import api, models
from odoo.exceptions import UserError
from odoo.tools.mimetypes import guess_mimetype

_logger = logging.getLogger(__name__)

PE_DECODER = 'account.edi.xml.ubl_pe_import'
PE_CDR = 'l10n_pe_cdr'
PE_ZIP = 'l10n_pe_zip'
PE_ROOTS = ('Invoice', 'CreditNote', 'DebitNote')
# Límites del ZIP del emisor: un comprobante con su CDR y, a lo más, su PDF.
ZIP_MAX_MEMBERS = 20
ZIP_MAX_MEMBER_SIZE = 10 * 1024 * 1024
ZIP_MAX_TOTAL_SIZE = 30 * 1024 * 1024
ZIP_READ_ERRORS = (zipfile.BadZipFile, zlib.error, EOFError, RuntimeError,
                   NotImplementedError, OSError)


def is_pe_ubl(tree):
    """XML UBL de un comprobante electrónico peruano: raíz Invoice,
    CreditNote o DebitNote, ``CustomizationID`` de SUNAT (2.0 o 1.0) y un
    emisor identificado con RUC (``schemeID`` 6)."""
    if tree is None or etree.QName(tree).localname not in PE_ROOTS:
        return False
    if (tree.findtext('{*}CustomizationID') or '').strip() not in ('2.0', '1.0', '1.1'):
        return False
    scheme = tree.xpath(
        "./*[local-name()='AccountingSupplierParty']/*[local-name()='Party']"
        "/*[local-name()='PartyIdentification']/*[local-name()='ID']/@schemeID")
    return bool(scheme) and scheme[0].strip() == '6'


def _is_zip(file_data):
    name = (file_data.get('name') or '').lower()
    return name.endswith('.zip') or 'zip' in (file_data.get('mimetype') or '')


def _zip_has_pe_xml(raw):
    """¿El ZIP trae algún XML? (solo mira los nombres, no descomprime)."""
    try:
        archive = zipfile.ZipFile(io.BytesIO(raw or b''))
        return any(name.lower().endswith('.xml') for name in archive.namelist())
    except ZIP_READ_ERRORS:
        return False


def is_pe_cdr(tree):
    """Constancia de recepción (CDR) de SUNAT o del OSE."""
    return tree is not None and etree.QName(tree).localname == 'ApplicationResponse'


class AccountMove(models.Model):
    _inherit = 'account.move'

    @api.model
    def _get_import_file_type(self, file_data):
        """El XML peruano va al lector propio antes que al UBL 2.1 genérico;
        el CDR se marca para que no lo lea el importador UBL 2.0 (dejaría un
        comprobante vacío) y el ZIP del emisor se abre en
        ``_unwrap_attachment``."""
        tree = file_data.get('xml_tree')
        if is_pe_ubl(tree):
            return PE_DECODER
        if is_pe_cdr(tree):
            return PE_CDR
        file_type = super()._get_import_file_type(file_data)
        if file_type is None and tree is None and _is_zip(file_data):
            return PE_ZIP
        return file_type

    def _should_attach_to_record(self, attachment):
        # El ZIP del emisor (XML + CDR) se adjunta al comprobante: así, en el
        # alias de correo, cae en el mismo grupo que el PDF y no crea una
        # segunda factura con su XML.
        if attachment and not attachment.res_field and _is_zip(
                {'name': attachment.name, 'mimetype': attachment.mimetype}) \
                and _zip_has_pe_xml(attachment.raw):
            return True
        return super()._should_attach_to_record(attachment)

    def _extend_with_attachments(self, files_data, new=False):
        result = super()._extend_with_attachments(files_data, new=new)
        if result and any(f.get('import_file_type') == PE_DECODER for f in files_data):
            self._l10n_pe_validate_imported_in_sunat()
        return result

    def _post(self, soft=True):
        posted = super()._post(soft=soft)
        posted.filtered(lambda m: m.is_purchase_document())._l10n_pe_learn_supplier_codes()
        return posted

    def _l10n_pe_learn_supplier_codes(self):
        """Guarda en los precios de proveedor el código que el proveedor da a
        cada producto (``l10n_pe_supplier_product_code``), para que el próximo
        XML suyo elija el mismo producto. Solo agrega: si el código ya apunta
        a otro producto, no lo cambia y lo avisa en el comprobante."""
        lines = self.invoice_line_ids.filtered(
            lambda l: l.l10n_pe_supplier_product_code and l.product_id)
        if not lines:
            return
        # Quien publica la compra no siempre puede crear precios de
        # proveedor (solo el administrador de productos o de compras): el
        # registro se limita al proveedor, el producto y el código de una
        # línea del comprobante que ya publicó.
        supplierinfo_sudo = self.env['product.supplierinfo'].sudo()
        for move in lines.move_id:
            vendor = move.commercial_partner_id
            done = set()
            for line in lines.filtered(lambda l: l.move_id == move):
                code = line.l10n_pe_supplier_product_code
                template = line.product_id.product_tmpl_id
                if (code, template.id) in done:
                    continue
                done.add((code, template.id))
                existing = supplierinfo_sudo.search([
                    *supplierinfo_sudo._check_company_domain(move.company_id),
                    ('partner_id', '=', vendor.id), ('product_code', '=', code)])
                if existing.filtered(lambda s: s.product_tmpl_id == template):
                    continue
                if existing:
                    move.message_post(body=self.env._(
                        'El código %(code)s de %(vendor)s ya está asociado a %(product)s en los '
                        'precios de proveedor; esta compra usa %(used)s. Corríjalo en el producto '
                        'si corresponde.', code=code, vendor=vendor.display_name,
                        product=existing[0].product_tmpl_id.display_name,
                        used=template.display_name))
                    continue
                vals = {
                    'partner_id': vendor.id,
                    'product_tmpl_id': template.id,
                    'product_id': line.product_id.id if template.product_variant_count > 1 else False,
                    'product_code': code,
                    'company_id': move.company_id.id,
                }
                # El precio solo se toma si está en la unidad del producto.
                if line.price_unit and (not line.product_uom_id
                                        or line.product_uom_id == line.product_id.uom_id):
                    vals.update(price=line.price_unit, currency_id=move.currency_id.id)
                supplierinfo_sudo.create(vals)

    def _l10n_pe_validate_imported_in_sunat(self):
        """Consulta integrada de SUNAT del comprobante recién importado, si
        la compañía tiene credenciales de API (sin ellas no se consulta ni se
        avisa). Va fuera del decodificador: es una llamada de red y renueva el
        token de la compañía, y un fallo no debe deshacer la importación."""
        for move in self.filtered(lambda m: m.is_purchase_document() and m.l10n_pe_cpe_applicable
                                  and not m.l10n_pe_cpe_result):
            try:
                move.company_id._l10n_pe_cpe_credentials()
            except UserError:
                continue
            try:
                with self.env.cr.savepoint():
                    outcome = move._l10n_pe_cpe_validate(raise_on_error=False)
            except Exception as error:  # noqa: BLE001 - la importación ya está hecha
                _logger.warning('Consulta en SUNAT de %s al importar: %s', move.display_name, error)
                continue
            for _move, error in outcome['errors']:
                move.message_post(body=self.env._(
                    'No se pudo consultar el comprobante en SUNAT: %s', error))
            if move in outcome['done'] and move.l10n_pe_cpe_result != 'valid':
                move.message_post(body=self.env._(
                    'Consulta en SUNAT al importar: %s.',
                    dict(move._fields['l10n_pe_cpe_result'].selection).get(
                        move.l10n_pe_cpe_result)))

    @api.model
    def _unwrap_attachment(self, file_data, recurse=True):
        if file_data['import_file_type'] != PE_ZIP:
            return super()._unwrap_attachment(file_data, recurse)
        embedded = []
        try:
            archive = zipfile.ZipFile(io.BytesIO(file_data['raw'] or b''))
        except ZIP_READ_ERRORS:
            _logger.info('Adjunto %s: no es un ZIP válido.', file_data['name'])
            return embedded
        members = [info for info in archive.infolist()
                   if not info.is_dir() and info.filename.lower().endswith('.xml')]
        total = 0
        for info in members[:ZIP_MAX_MEMBERS]:
            total += info.file_size
            if info.file_size > ZIP_MAX_MEMBER_SIZE or total > ZIP_MAX_TOTAL_SIZE:
                _logger.info('ZIP %s: se omite %s por su tamaño.', file_data['name'], info.filename)
                continue
            try:
                content = archive.read(info)
            except ZIP_READ_ERRORS as error:
                # Dañado, cifrado o con compresión no soportada: se ignora
                # este archivo sin tumbar la subida ni el correo entero.
                _logger.info('ZIP %s: no se pudo leer %s (%s).',
                             file_data['name'], info.filename, error)
                continue
            embedded_file_data = {
                'name': info.filename.rsplit('/', 1)[-1],
                'raw': content,
                'mimetype': guess_mimetype(content),
                'attachment': None,
                'origin_attachment': file_data['origin_attachment'],
                'origin_import_file_type': file_data['origin_import_file_type'],
            }
            embedded_file_data['xml_tree'] = self._get_xml_tree(embedded_file_data)
            embedded_file_data['import_file_type'] = self._get_import_file_type(embedded_file_data)
            embedded.append(embedded_file_data)
        return embedded
