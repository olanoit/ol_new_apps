# -*- coding: utf-8 -*-
"""Respuestas reales de los proveedores (03/12/2026): mapeos, orden del nombre,
ficha completa y activación de la consulta en compañías peruanas."""
import importlib.util
from unittest.mock import MagicMock, patch

from odoo.tests import TransactionCase, tagged
from odoo.tools import file_path

from odoo.addons.al_account_base.tests.common import use_pe_company
from odoo.addons.l10n_pe_vat_sunat.services import http as http_service

RUC = '20131312955'


def _response(payload, status=200):
    response = MagicMock(status_code=status, text=str(payload))
    response.json.return_value = payload
    return response


@tagged('post_install', '-at_install')
class TestProviderFixes(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        use_pe_company(cls)
        cls.pe = cls.env.ref('base.pe')
        cls.company = cls.env['res.company'].create({
            'name': 'PROVEEDORES TEST S.A.C.', 'country_id': cls.pe.id})
        cls.company._l10n_pe_seed_default_connections()
        cls.connections = {c.name: c for c in cls.company.l10n_pe_api_connection_ids}

    def _run(self, name, document, doc_type, data):
        connection = self.connections[name]
        connection.token = 'token-de-prueba'
        with patch.object(http_service, 'request', return_value=_response(data)):
            return connection.run(document, doc_type)[0]

    # ------------------------------------------------------------------
    # Validación activada en compañías peruanas
    # ------------------------------------------------------------------
    def _flags(self, company):
        return company.l10n_pe_ruc_validation, company.l10n_pe_dni_validation

    def test_peruvian_company_starts_enabled(self):
        self.assertEqual(self._flags(self.company), (True, True))

    def test_explicit_value_wins(self):
        company = self.env['res.company'].create({
            'name': 'SIN RUC S.A.C.', 'country_id': self.pe.id, 'l10n_pe_ruc_validation': False})
        self.assertEqual(self._flags(company), (False, True))

    def test_enabled_when_country_becomes_peru(self):
        company = self.env['res.company'].create({
            'name': 'CAMBIA SPA', 'country_id': self.env.ref('base.cl').id})
        self.assertEqual(self._flags(company), (False, False))
        company.country_id = self.pe
        self.assertEqual(self._flags(company), (True, True))

    def test_disabled_by_user_is_kept(self):
        self.company.l10n_pe_ruc_validation = False
        self.company.write({'name': 'OTRO NOMBRE', 'country_id': self.pe.id})
        self.assertEqual(self._flags(self.company), (False, True))

    # ------------------------------------------------------------------
    # Mapeos
    # ------------------------------------------------------------------
    def test_apiinti_condition_and_ubigeo(self):
        vals = self._run('ApiInti', RUC, 'ruc', {'success': True, 'data': {
            'ruc': RUC, 'razonSocial': 'SUNAT', 'estado': 'ACTIVO', 'condicionDomicilio': 'HABIDO',
            'ubigeo': '150101', 'direccion': 'AV. GARCILASO', 'departamento': None,
            'provincia': None, 'distrito': None}})
        self.assertEqual(vals['sunat_condition'], 'HABIDO')
        self.assertEqual(vals['zip'], '150101')

    def test_registers_from_apiperu_and_factiliza(self):
        for name in ('apiperu.dev', 'Factiliza'):
            vals = self._run(name, RUC, 'ruc', {'success': True, 'data': {
                'nombre_o_razon_social': 'SUNAT', 'estado': 'ACTIVO', 'condicion': 'HABIDO',
                'es_agente_de_retencion': 'SI', 'es_buen_contribuyente': 'NO'}})
            self.assertIs(vals['is_retention_agent'], True, name)
            self.assertIs(vals['is_good_taxpayer'], False, name)

    def test_dni_name_order_is_the_same(self):
        snake = {'nombres': 'ANA MARIA', 'apellido_paterno': 'ROJAS', 'apellido_materno': 'DIAZ'}
        camel = {'nombres': 'ANA MARIA', 'apellidoPaterno': 'ROJAS', 'apellidoMaterno': 'DIAZ'}
        for name, data in [
                ('apiperu.dev', {'success': True, 'data': snake}), ('apis.net.pe', camel),
                ('ApiInti', {'success': True, 'data': camel}),
                ('Factiliza', {'success': True, 'data': snake}),
                ('Decolecta', {'first_name': 'ANA MARIA', 'first_last_name': 'ROJAS',
                               'second_last_name': 'DIAZ'})]:
            self.assertEqual(self._run(name, '12345678', 'dni', data)['name'],
                             'Rojas Diaz Ana Maria', name)

    # ------------------------------------------------------------------
    # Ficha completa
    # ------------------------------------------------------------------
    def _lookup(self, full_status=200, names=('apiperu.dev', 'Decolecta')):
        for name, connection in self.connections.items():
            connection.enabled = name in names
            connection.token = 'token-de-prueba'
        urls = []

        def request(method, url, **kwargs):
            urls.append(url)
            if 'apiperu' in url:
                return _response({'success': True, 'data': {
                    'nombre_o_razon_social': 'SUNAT', 'estado': 'ACTIVO', 'condicion': 'HABIDO'}})
            data = {'razon_social': 'OTRO NOMBRE', 'estado': 'ACTIVO', 'condicion': 'HABIDO'}
            if '/full' in url:
                if full_status != 200:
                    return _response({'message': 'plan'}, full_status)
                data.update(tipo='GOBIERNO CENTRAL', actividad_economica='OTRAS ACTIVIDADES')
            return _response(data)

        partner = self.env['res.partner'].with_company(self.company).create({
            'name': 'TMP', 'is_company': True, 'country_id': self.pe.id, 'vat': RUC,
            'l10n_latam_identification_type_id': self.env.ref('l10n_pe.it_RUC').id})
        with patch.object(http_service, 'request', request):
            action = partner.action_update_document()
        return partner, urls, action

    def test_decolecta_full_completes_the_ficha(self):
        partner, urls, action = self._lookup()
        self.assertEqual(partner.name, 'SUNAT', 'manda la primera conexión')
        self.assertEqual(partner.l10n_pe_taxpayer_type, 'GOBIERNO CENTRAL')
        self.assertIs(action, True)
        self.assertEqual(len([u for u in urls if '/full' in u]), 1)

    def test_full_is_asked_even_if_it_gave_the_basics(self):
        partner, urls, _action = self._lookup(names=('Decolecta',))
        self.assertEqual([('/full' in u) for u in urls], [False, True])
        self.assertEqual(partner.l10n_pe_taxpayer_type, 'GOBIERNO CENTRAL')

    def test_plan_without_full_keeps_the_basics(self):
        partner, _urls, action = self._lookup(full_status=403)
        self.assertEqual(partner.state, 'ACTIVO')
        self.assertEqual(action['tag'], 'display_notification')
        self.assertFalse(self.connections['Decolecta'].failure_count)

    def test_onchange_never_uses_full(self):
        self.connections['Decolecta'].token = 'token-de-prueba'
        with patch.object(http_service, 'request', return_value=_response({'razon_social': 'X'})) as request:
            self.connections['Decolecta'].run(RUC, 'ruc', quick=True)
        self.assertNotIn('/full', request.call_args.args[1])

    # ------------------------------------------------------------------
    # Migración
    # ------------------------------------------------------------------
    def _migrate(self):
        path = file_path('l10n_pe_vat_sunat/migrations/19.0.20261203.28/post-migrate.py')
        spec = importlib.util.spec_from_file_location('post_migrate_28', path)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        self.env.flush_all()
        module.migrate(self.env.cr, '19.0.20261129.27')
        self.env.flush_all()
        self.env.invalidate_all()

    def test_migration_respects_user_changes(self):
        apiperu, apisnet = self.connections['apiperu.dev'], self.connections['apis.net.pe']
        row = apiperu.mapping_ids.filtered(lambda m: m.for_document == 'dni')
        custom = apisnet.mapping_ids.filtered(lambda m: m.for_document == 'dni')
        row.source_path = '{nombres} {apellido_paterno} {apellido_materno}'
        custom.source_path = 'nombreCompleto'
        apiperu.mapping_ids.filtered(lambda m: m.field_name == 'is_retention_agent').unlink()
        self.connections['Decolecta'].endpoint_ruc_full = False
        self.connections['ApiInti'].ubigeo_path = False
        self.company.l10n_pe_ruc_validation = False
        self._migrate()
        self._migrate()
        self.assertEqual(row.source_path, '{apellido_paterno} {apellido_materno} {nombres}')
        self.assertEqual(custom.source_path, 'nombreCompleto')
        self.assertEqual(len(apiperu.mapping_ids.filtered(
            lambda m: m.field_name == 'is_retention_agent')), 1)
        self.assertEqual(self.connections['Decolecta'].endpoint_ruc_full,
                         '/v1/sunat/ruc/full?numero={doc}')
        self.assertEqual(self.connections['ApiInti'].ubigeo_path, 'ubigeo')
        self.assertFalse(self.company.l10n_pe_ruc_validation)
