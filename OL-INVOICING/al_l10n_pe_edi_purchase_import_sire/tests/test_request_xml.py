# -*- coding: utf-8 -*-
from odoo.exceptions import UserError
from odoo.tests import tagged
from odoo.tests.common import TransactionCase

KNOWN_RUC = '20600000021'
UNKNOWN_RUC = '20600000048'
# Periodo que ninguna base de pruebas usa para el SIRE real.
YEAR, MONTH = 2001, '01'


@tagged('post_install', '-at_install')
class TestRequestXml(TransactionCase):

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
        cls.partner = cls.env['res.partner'].search([('vat', '=', KNOWN_RUC)], limit=1) \
            or cls.env['res.partner'].create({
                'name': 'DISTRIBUIDORA ANDINA S.A.C.', 'vat': KNOWN_RUC,
                'country_id': cls.env.ref('base.pe').id,
                'l10n_latam_identification_type_id': cls.env.ref('l10n_pe.it_RUC').id})
        cls.rce = cls.env['l10n_pe.sire.rce'].create({
            'year': YEAR, 'month': MONTH, 'company_id': cls.company.id,
            'download_manual': True})

    def _line(self, ruc, number, state='2', doc_type='01'):
        return self.env['l10n_pe.sire.rce.line'].create({
            'sire_id': self.rce.id, 'type_line': 'sire', 'compare_state': state,
            'tipo_cp': doc_type, 'serie_cp': 'F001', 'nro_cp': number,
            'nro_doc_identidad': ruc, 'razon_social': 'PROVEEDOR %s' % ruc,
            'fecha_emision': '2001-01-15', 'moneda': 'PEN', 'total_cp': 118.0})

    def _activities(self):
        return self.partner.activity_ids.filtered(lambda a: self.rce.display_name in (a.summary or ''))

    def test_activity_per_supplier(self):
        self._line(KNOWN_RUC, '101')
        self._line(KNOWN_RUC, '102')
        self._line(KNOWN_RUC, '103', state='0')        # ya registrado: no se pide
        self._line(KNOWN_RUC, '104', doc_type='02')    # recibo por honorarios: sin XML
        self._line(UNKNOWN_RUC, '201')
        result = self.rce.action_l10n_pe_request_missing_xml()
        activity = self._activities()
        self.assertEqual(len(activity), 1)
        self.assertIn('F001-101', activity.note)
        self.assertIn('F001-102', activity.note)
        self.assertNotIn('F001-103', activity.note)
        self.assertNotIn('F001-104', activity.note)
        self.assertIn(UNKNOWN_RUC, result['params']['message'])
        # Una segunda vez no duplica la actividad.
        self.rce.action_l10n_pe_request_missing_xml()
        self.assertEqual(len(self._activities()), 1)

    def test_nothing_to_request(self):
        self._line(KNOWN_RUC, '301', state='0')
        with self.assertRaises(UserError):
            self.rce.action_l10n_pe_request_missing_xml()
