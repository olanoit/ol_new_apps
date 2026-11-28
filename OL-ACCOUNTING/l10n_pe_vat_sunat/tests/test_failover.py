# -*- coding: utf-8 -*-
"""Consulta en cascada: si una conexión no está disponible se pasa a la
siguiente; un «no existe» corta la cascada; las conexiones que fallan
seguido quedan en pausa; la consulta tiene un tiempo total."""
import time
from unittest.mock import MagicMock, patch

from odoo import fields
from odoo.exceptions import UserError
from odoo.tests import TransactionCase, tagged

from odoo.addons.al_account_base.tests.common import use_pe_company
from odoo.addons.l10n_pe_vat_sunat.models import l10n_pe_api_connection as connection_module
from odoo.addons.l10n_pe_vat_sunat.models import res_partner as partner_module
from odoo.addons.l10n_pe_vat_sunat.services import http as http_service

RUC = '20131312955'


@tagged('post_install', '-at_install')
class TestFailover(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        use_pe_company(cls)
        pe = cls.env.ref('base.pe')
        cls.company = cls.env['res.company'].create({'name': 'CASCADA TEST S.A.C.', 'country_id': pe.id})
        cls.company.write({'l10n_pe_ruc_validation': True, 'l10n_pe_dni_validation': True})
        Connection = cls.env['l10n_pe.api.connection']
        common = {'engine': 'rest_json', 'auth_type': 'none', 'document_type': 'both',
                  'base_url': 'https://api.example.test', 'endpoint_ruc': '/ruc/{doc}',
                  'endpoint_dni': '/dni/{doc}', 'company_id': cls.company.id}
        cls.first = Connection.create(dict(common, name='Principal', sequence=1))
        cls.second = Connection.create(dict(common, name='Respaldo', sequence=2))
        cls.partner = cls.env['res.partner'].with_company(cls.company).create({
            'name': 'TMP', 'is_company': True, 'country_id': pe.id,
            'l10n_latam_identification_type_id': cls.env.ref('l10n_pe.it_RUC').id, 'vat': RUC})

    def _run(self, answers, button=True):
        """``answers``: {nombre de conexión: dict de valores o excepción}."""
        calls = []

        def fake_run(connection, document, doc_type, quick=False):
            calls.append(connection.name)
            answer = answers[connection.name]
            if isinstance(answer, Exception):
                raise answer
            return answer, {}

        Connection = type(self.first)
        partner = self.partner.with_company(self.company)
        with patch.object(Connection, 'run', fake_run):
            if button:
                result = partner.action_update_document()
            else:
                result = partner._run_document_lookup(raise_on_fail=False)
        return calls, result

    @staticmethod
    def _down(name='Principal'):
        return http_service.HttpError('Error de red contactando a %s: timeout' % name, service=name)

    def test_new_companies_use_the_cascade(self):
        self.assertTrue(self.env['res.company'].create({'name': 'Otra'}).l10n_pe_api_use_fallback)

    def test_unavailable_connection_goes_to_the_next(self):
        calls, action = self._run({'Principal': self._down(), 'Respaldo': {'name': 'SUNAT', 'state': 'ACTIVO'}})
        self.assertEqual(calls, ['Principal', 'Respaldo'])
        self.assertEqual(self.partner.name, 'SUNAT')
        self.assertEqual(self.partner.l10n_pe_lookup_source, 'Respaldo')
        self.assertTrue(self.partner.l10n_pe_lookup_date)
        self.assertFalse(self.partner.alert_warning_vat)
        self.assertEqual(self.first.failure_count, 1)
        self.assertIn('timeout', self.first.last_error)
        self.assertTrue(self.second.last_success_date)
        # El usuario se entera de que la principal no respondió (aquí junto
        # con el aviso de ficha RUC incompleta: las conexiones son básicas).
        self.assertIn('respondió Respaldo', action['params']['message'])
        self.assertIn('timeout', action['params']['message'])

    def test_expired_plan_is_an_outage(self):
        expired = http_service.HttpError('Principal: Su plan ha vencido (HTTP 402)', status_code=402)
        calls, _action = self._run({'Principal': expired, 'Respaldo': {'name': 'SUNAT'}})
        self.assertEqual(calls, ['Principal', 'Respaldo'])

    def test_not_found_stops_the_cascade(self):
        missing = http_service.HttpError('Principal: No se encontraron registros', status_code=200,
                                         service='Principal')
        with self.assertRaisesRegex(UserError, 'no figura en Principal'):
            self._run({'Principal': missing, 'Respaldo': {'name': 'NO DEBE'}})
        calls, _result = self._run({'Principal': missing, 'Respaldo': {'name': 'NO DEBE'}}, button=False)
        self.assertEqual(calls, ['Principal'])
        self.assertTrue(self.partner.alert_warning_vat)
        self.assertEqual(self.first.failure_count, 0, 'un «no existe» no es una caída')

    def test_all_down_lists_every_error(self):
        with self.assertRaises(UserError) as caught:
            self._run({'Principal': self._down(), 'Respaldo': self._down('Respaldo')})
        self.assertIn('ninguna conexión respondió', str(caught.exception))
        self.assertIn('Principal', str(caught.exception))
        self.assertIn('Respaldo', str(caught.exception))

    def test_repeated_failures_pause_the_connection(self):
        for _i in range(connection_module.PAUSE_AFTER_FAILURES):
            self._run({'Principal': self._down(), 'Respaldo': {'name': 'SUNAT'}}, button=False)
        self.assertTrue(self.first.is_paused)
        self.assertGreater(self.first.paused_until, fields.Datetime.now())
        # En pausa va al final: la consulta empieza por el respaldo.
        self.assertEqual(self.company._get_pe_api_connections('ruc')[:2], self.second + self.first)
        calls, _result = self._run({'Principal': self._down(), 'Respaldo': {'name': 'SUNAT'}}, button=False)
        self.assertEqual(calls, ['Respaldo'])
        self.first.action_resume()
        self.assertFalse(self.first.is_paused)
        self.assertEqual(self.first.failure_count, 0)
        self.assertEqual(self.company._get_pe_api_connections('ruc')[:1], self.first)

    def test_a_response_resumes_the_connection(self):
        self.first.write({'failure_count': 5, 'paused_until': fields.Datetime.now()})
        self._run({'Principal': {'name': 'SUNAT'}, 'Respaldo': {'name': 'NO DEBE'}}, button=False)
        self.assertEqual(self.first.failure_count, 0)
        self.assertFalse(self.first.paused_until)

    def test_without_cascade_only_the_first_is_queried(self):
        self.company.l10n_pe_api_use_fallback = False
        calls, _result = self._run({'Principal': self._down(), 'Respaldo': {'name': 'SUNAT'}}, button=False)
        self.assertEqual(calls, ['Principal'])
        self.assertTrue(self.partner.alert_warning_vat)

    def test_exhausted_budget_stops_the_cascade(self):
        with patch.object(partner_module, 'LOOKUP_BUDGET_QUICK', 0):
            calls, _result = self._run({'Principal': {'name': 'X'}, 'Respaldo': {'name': 'X'}}, button=False)
        self.assertEqual(calls, [])
        self.assertTrue(self.partner.alert_warning_vat)

    def test_rest_call_fits_in_the_remaining_time(self):
        response = MagicMock(status_code=200)
        response.json.return_value = {'razon_social': 'X'}
        self.first.timeout = 10
        with patch.object(http_service, 'request', return_value=response) as request:
            self.first.with_context(l10n_pe_lookup_deadline=time.monotonic() + 3)._fetch_rest(RUC, 'ruc')
        kwargs = request.call_args.kwargs
        self.assertLessEqual(kwargs['timeout'], 3)
        self.assertEqual(kwargs['retries'], 0)

    def test_not_found_classification(self):
        is_nf = http_service.is_not_found
        self.assertTrue(is_nf(http_service.HttpError('x', status_code=404)))
        self.assertTrue(is_nf(http_service.HttpError('SUNAT: El número de RUC no existe', status_code=200)))
        self.assertFalse(is_nf(http_service.HttpError('Su plan ha vencido', status_code=200)))
        self.assertFalse(is_nf(http_service.HttpError('caída', status_code=503)))
        self.assertFalse(is_nf(http_service.HttpError('Error de red')))
        self.assertFalse(is_nf(ValueError('sin endpoint')))
