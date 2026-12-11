# -*- coding: utf-8 -*-
"""La firma vacía del UBL se renderiza sola (facturas, CRE) y la llaman las
comunicaciones de baja. QWeb guardaba compilada la versión llamada desde una
raíz con xmlns:ext, sin la declaración: el XML de la siguiente factura no se
podía leer hasta reiniciar el servidor."""
from lxml import etree

from odoo.tests import TransactionCase, tagged

SIGNATURE = 'l10n_pe_edi.ubl_pe_21_ubl_extensions_empty_signature'


@tagged('post_install', '-at_install')
class TestUblSignatureCache(TransactionCase):

    def test_voided_documents_does_not_call_the_signature(self):
        arch = self.env.ref('l10n_pe_edi.ubl_pe_21_voided_documents')._get_combined_arch()
        self.assertFalse(arch.xpath("//*[@t-call='%s']" % SIGNATURE))

    def test_signature_alone_after_voided_documents(self):
        self.env.transaction.invalidate_ormcache('templates')
        company = self.env.company
        self.env['ir.qweb']._render('l10n_pe_edi.ubl_pe_21_voided_documents', {
            'company': company, 'records': [], 'reference_date': '2026-01-01',
            'issue_date': '2026-01-01', 'void_number': 'RA-1', 'vat': company.vat or '1',
        })
        etree.fromstring(str(self.env['ir.qweb']._render(SIGNATURE)).encode())
