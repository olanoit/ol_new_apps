# -*- coding: utf-8 -*-
"""Descarga del XML desde SUNAT (consultacpe), con SUNAT simulado."""
import base64
import io
import json
import zipfile
from unittest.mock import patch

from odoo.exceptions import UserError
from odoo.tests import tagged
from odoo.tests.common import TransactionCase
from odoo.tools import file_open

from odoo.addons.al_l10n_pe_sire.models.sire_validation import RUC_WEIGHTS, ruc_is_valid

from ..models import cpe_download

SUPPLIER_RUC = '20600000021'
YEAR, MONTH = 2001, '02'
REQUESTS = 'odoo.addons.al_l10n_pe_edi_purchase_import_sire.models.cpe_download.requests'
SLEEP = 'odoo.addons.al_l10n_pe_edi_purchase_import_sire.models.cpe_download.time.sleep'


def _valid_ruc(base='2060000001'):
    total = sum(int(d) * w for d, w in zip(base, RUC_WEIGHTS))
    check = {10: 0, 11: 1}.get(11 - total % 11, 11 - total % 11)
    return base + str(check)


class FakeResponse:
    def __init__(self, status=200, content=b'', content_type='application/xml'):
        self.status_code = status
        self.content = content
        self.headers = {'Content-Type': content_type}
        self.text = content.decode('utf-8', 'replace') if isinstance(content, bytes) else content

    def json(self):
        return json.loads(self.content)


@tagged('post_install', '-at_install')
class TestDownloadXml(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        company = cls.env.company
        if company.account_fiscal_country_id.code != 'PE':
            company = cls.env['res.company'].search([
                ('account_fiscal_country_id.code', '=', 'PE'), ('chart_template', '=', 'pe')],
                limit=1)
        if not company:
            cls.skipTest(cls, 'No hay una compañía peruana')
        cls.env.user.company_ids |= company
        cls.env = cls.env(context=dict(cls.env.context, allowed_company_ids=[company.id]))
        cls.company = cls.env.company
        if not ruc_is_valid(cls.company.vat):
            cls.company.vat = _valid_ruc()
        cls.company.root_id.sudo().write({
            'l10n_pe_sire_sol_user': 'USUARIO1', 'l10n_pe_sire_sol_password': 'clave-prueba',
            'l10n_pe_sire_client_id': 'id-prueba', 'l10n_pe_sire_client_secret': 'secreto',
            'l10n_pe_cpe_client_id': False, 'l10n_pe_cpe_client_secret': False})
        cls.rce = cls.env['l10n_pe.sire.rce'].create({
            'year': YEAR, 'month': MONTH, 'company_id': cls.company.id,
            'download_manual': True})
        cls.journal = cls.env['account.journal'].search([
            ('type', '=', 'purchase'), ('company_id', '=', cls.company.id)], limit=1)

    # ------------------------------------------------------------------
    def _xml(self, name='factura_gravada.xml'):
        with file_open(f'al_l10n_pe_edi_purchase_import/tests/data/{name}', 'rb') as f:
            return f.read().replace(b'RECEIVER_RUC', self.company.vat.encode())

    def _zip(self):
        buffer = io.BytesIO()
        with zipfile.ZipFile(buffer, 'w') as archive:
            archive.writestr('%s-01-F001-123.xml' % SUPPLIER_RUC, self._xml())
            archive.writestr('R-%s-01-F001-123.xml' % SUPPLIER_RUC, self._xml('cdr.xml'))
        return buffer.getvalue()

    def _line(self, number='123'):
        return self.env['l10n_pe.sire.rce.line'].create({
            'sire_id': self.rce.id, 'type_line': 'sire', 'compare_state': '2',
            'tipo_cp': '01', 'serie_cp': 'F001', 'nro_cp': number,
            'nro_doc_identidad': SUPPLIER_RUC, 'razon_social': 'DISTRIBUIDORA ANDINA S.A.C.',
            'fecha_emision': '2001-02-15', 'moneda': 'PEN', 'total_cp': 288.18})

    def _run(self, *responses, action=None):
        token = FakeResponse(200, b'{"access_token": "tkn", "expires_in": 3600}',
                             'application/json')
        with patch(REQUESTS) as requests_mock, patch(SLEEP):
            requests_mock.RequestException = Exception
            requests_mock.post.return_value = token
            requests_mock.get.side_effect = list(responses)
            result = (action or self.rce.action_l10n_pe_download_missing_xml)()
        return result, requests_mock

    # ------------------------------------------------------------------
    def test_download_creates_purchase(self):
        """Un ZIP en base64 dentro de un JSON: XML + CDR → una compra."""
        line = self._line()
        payload = json.dumps({'data': {'nomArchivo': 'x.zip',
                                       'valArchivo': base64.b64encode(self._zip()).decode()}})
        _result, requests_mock = self._run(FakeResponse(200, payload.encode(), 'application/json'))
        self.assertEqual(line.l10n_pe_xml_state, 'done')
        move = line.l10n_pe_xml_move_id
        self.assertEqual(move.move_type, 'in_invoice')
        self.assertAlmostEqual(move.amount_total, 288.18, places=2)
        # Token con el scope de api-cpe y la ruta con el correlativo sin ceros.
        self.assertEqual(requests_mock.post.call_args.kwargs['data']['scope'],
                         cpe_download.CPE_SCOPE)
        url = requests_mock.get.call_args.args[0]
        self.assertIn('%s-01-F001-123-2/02' % SUPPLIER_RUC, url)
        self.assertEqual(requests_mock.get.call_args.kwargs['headers']['Authorization'],
                         'Bearer tkn')

    def test_retry_after_500(self):
        line = self._line()
        self._run(FakeResponse(500, b'{"msg": "error"}', 'application/json'),
                  FakeResponse(200, self._xml()))
        self.assertEqual(line.l10n_pe_xml_state, 'done')

    def test_401_explains_permission(self):
        line = self._line()
        self._run(FakeResponse(401, b'', 'text/plain'))
        self.assertEqual(line.l10n_pe_xml_state, 'error')
        self.assertIn('consultacpe', line.l10n_pe_xml_message)
        self.assertFalse(line.l10n_pe_xml_move_id)

    def test_already_registered_is_an_error(self):
        """Si la compra ya existe, no se crea un borrador vacío."""
        attachment = self.env['ir.attachment'].create({
            'name': 'f.xml', 'raw': self._xml(), 'mimetype': 'application/xml'})
        self.journal.with_context(default_move_type='in_invoice') \
            ._create_document_from_attachment(attachment.ids)
        line = self._line()
        before = self.env['account.move'].search_count([('move_type', '=', 'in_invoice')])
        self._run(FakeResponse(200, self._xml()))
        self.assertEqual(line.l10n_pe_xml_state, 'error')
        self.assertIn('ya está registrado', line.l10n_pe_xml_message)
        self.assertEqual(
            self.env['account.move'].search_count([('move_type', '=', 'in_invoice')]), before)

    def test_done_lines_are_not_downloaded_again(self):
        self._line()
        self._run(FakeResponse(200, self._xml()))
        with self.assertRaises(UserError):
            self._run()

    def test_bill_button_fills_empty_draft(self):
        partner = self.env['res.partner'].search([('vat', '=', SUPPLIER_RUC)], limit=1) \
            or self.env['res.partner'].create({
                'name': 'DISTRIBUIDORA ANDINA S.A.C.', 'vat': SUPPLIER_RUC,
                'country_id': self.env.ref('base.pe').id,
                'l10n_latam_identification_type_id': self.env.ref('l10n_pe.it_RUC').id})
        bill = self.env['account.move'].create({
            'move_type': 'in_invoice', 'partner_id': partner.id, 'journal_id': self.journal.id,
            'l10n_latam_document_type_id': self.env.ref('l10n_pe.document_type01').id,
            'l10n_latam_document_number': 'F001-00000123'})
        self._run(FakeResponse(200, self._zip(), 'application/zip'),
                  action=bill.action_l10n_pe_download_xml_from_sunat)
        self.assertTrue(bill.invoice_line_ids)
        self.assertAlmostEqual(bill.amount_total, 288.18, places=2)
        self.assertTrue(bill.attachment_ids.filtered(lambda a: a.name.endswith('.zip')))

    def test_route_only_to_sunat(self):
        self.env['ir.config_parameter'].sudo().set_param(
            cpe_download.URL_PARAM, 'https://example.com/{emisor}/{tipo}/{serie}/{numero}')
        line = self._line()
        self._run()
        self.assertEqual(line.l10n_pe_xml_state, 'error')
        self.assertIn('sunat.gob.pe', line.l10n_pe_xml_message)
