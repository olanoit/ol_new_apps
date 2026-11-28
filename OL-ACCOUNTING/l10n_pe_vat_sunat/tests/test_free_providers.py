# -*- coding: utf-8 -*-
"""ApiInti y Factiliza: conexiones por defecto con plan gratuito. Las
respuestas de ejemplo son las de su documentación."""
from unittest.mock import MagicMock, patch

from odoo.tests import TransactionCase, tagged

from odoo.addons.al_account_base.tests.common import use_pe_company
from odoo.addons.l10n_pe_vat_sunat.models.res_company import DEFAULT_CONNECTIONS
from odoo.addons.l10n_pe_vat_sunat.services import http as http_service


def _response(status, payload):
    response = MagicMock(status_code=status, text=str(payload))
    response.json.return_value = payload
    return response


@tagged('post_install', '-at_install')
class TestFreeProviders(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        use_pe_company(cls)
        company = cls.env['res.company'].create({
            'name': 'GRATIS TEST S.A.C.', 'country_id': cls.env.ref('base.pe').id})
        cls.connections = {}
        for name in ('ApiInti', 'Factiliza'):
            spec = next(s for s in DEFAULT_CONNECTIONS if s['name'] == name)
            cls.connections[name] = company._l10n_pe_create_connection(dict(spec, token='x'))

    def _run(self, name, document, doc_type, response):
        with patch.object(http_service, 'request', return_value=response) as request:
            result = self.connections[name].run(document, doc_type)
        return result[0], request.call_args

    def test_disabled_until_configured(self):
        for spec in DEFAULT_CONNECTIONS:
            if spec['name'] in ('ApiInti', 'Factiliza'):
                self.assertFalse(spec['enabled'])
                self.assertTrue(spec['signup_url'])

    def test_apiinti_ruc_and_dni(self):
        vals, call = self._run('ApiInti', '20131312955', 'ruc', _response(200, {'success': True, 'data': {
            'ruc': '20131312955', 'razonSocial': 'SUNAT', 'estado': 'ACTIVO', 'condicion': 'HABIDO',
            'direccion': 'Av. Garcilaso de la Vega 1472', 'departamento': 'LIMA', 'provincia': 'LIMA',
            'distrito': 'CERCADO DE LIMA', 'tipo': 'GOBIERNO CENTRAL'}}))
        self.assertEqual(call.args[1], 'https://app.apiinti.dev/api/v1/ruc/20131312955')
        self.assertEqual(call.kwargs['headers']['Authorization'], 'Bearer x')
        self.assertEqual((vals['name'], vals['state'], vals['sunat_condition']), ('SUNAT', 'ACTIVO', 'HABIDO'))
        vals, _call = self._run('ApiInti', '12345678', 'dni', _response(200, {'success': True, 'data': {
            'dni': '12345678', 'nombres': 'JUAN CARLOS', 'apellidoPaterno': 'PEREZ',
            'apellidoMaterno': 'GARCIA', 'nombreCompleto': 'PEREZ GARCIA JUAN CARLOS'}}))
        self.assertEqual(vals['name'], 'Perez Garcia Juan Carlos')

    def test_apiinti_not_found_stops_the_cascade(self):
        with self.assertRaises(http_service.HttpError) as caught:
            self._run('ApiInti', '20100070971', 'ruc', _response(404, {'success': False, 'error': {
                'code': 'NOT_FOUND', 'message': 'No taxpayer found with that RUC'}}))
        self.assertTrue(http_service.is_not_found(caught.exception))

    def test_factiliza_ruc_and_dni(self):
        vals, call = self._run('Factiliza', '20552103816', 'ruc', _response(200, {
            'status': 200, 'success': True, 'message': 'Exito', 'data': {
                'numero': '20552103816', 'nombre_o_razon_social': 'AGROLIGHT PERU S.A.C.',
                'estado': 'SUSPENSION TEMPORAL', 'condicion': 'HABIDO', 'direccion': 'AV. LIMA 100',
                'ubigeo_sunat': '150101', 'departamento': 'LIMA', 'provincia': 'LIMA', 'distrito': 'LIMA'}}))
        self.assertEqual(call.args[1], 'https://api.factiliza.com/v1/ruc/info/20552103816')
        self.assertEqual(vals['state'], 'SUSPENSION TEMPORAL')
        self.assertEqual(vals['street'], 'AV. LIMA 100')
        vals, call = self._run('Factiliza', '27427864', 'dni', _response(200, {
            'status': 200, 'success': True, 'message': 'Exito', 'data': {
                'numero': '27427864', 'nombres': 'ANA MARIA', 'apellido_paterno': 'ROJAS',
                'apellido_materno': 'DIAZ', 'nombre_completo': 'ROJAS DIAZ, ANA MARIA'}}))
        self.assertEqual(call.args[1], 'https://api.factiliza.com/v1/dni/info/27427864')
        self.assertEqual(vals['name'], 'Rojas Diaz Ana Maria')
