# -*- coding: utf-8 -*-
"""Padrón reducido del RUC guardado en la base: carga por etapas desde el
ZIP de SUNAT y conexión «Padrón SUNAT (local)» al final de la cascada."""
import os
import tempfile
import zipfile
from unittest.mock import patch

from odoo.tests import TransactionCase, tagged
from odoo.tools import SQL

from odoo.addons.al_account_base.tests.common import use_pe_company
from odoo.addons.l10n_pe_vat_sunat.models.res_company import DEFAULT_CONNECTIONS
from odoo.addons.l10n_pe_vat_sunat.services import http as http_service
from odoo.addons.l10n_pe_vat_sunat.services import padron_reducido as pr

HEADER = ('RUC|NOMBRE O RAZÓN SOCIAL|ESTADO DEL CONTRIBUYENTE|CONDICIÓN DE DOMICILIO|UBIGEO|TIPO DE VÍA|'
          'NOMBRE DE VÍA|CÓDIGO DE ZONA|TIPO DE ZONA|NÚMERO|INTERIOR|LOTE|DEPARTAMENTO|MANZANA|KILÓMETRO|')
LINES = [
    HEADER,
    '20131312955|SUPERINTENDENCIA NACIONAL DE ADUANAS Y DE ADMINISTRACION TRIBUTARIA - SUNAT|ACTIVO|HABIDO'
    '|150101|AV.|GARCILASO DE LA VEGA|-|-|1472|-|-|-|-|-|',
    # «|» dentro de un campo, escapado por SUNAT; estado cortado a 20 caracteres.
    '20614244730|EBEN EZER \\| INGENIERÍA S.A.C.|BAJA PROV. POR OFICI|NO HABIDO|150114|CAL.|LA PAZ|URB.'
    '|SANTA PATRICIA|200|-|-|-|-|-|',
    '10452159428|GARCIA CHANCO CARLOS AUGUSTO|ACTIVO|HABIDO|-|-|-|-|-|-|-|-|-|-|-|',
    '00000000000|BASURA|-|-|-|-|-|-|-|-|-|-|-|-|-|',
]
DNI = '45215942'  # su RUC 10 es 10452159428


@tagged('post_install', '-at_install')
class TestPadronReducido(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        use_pe_company(cls)
        cls.folder = tempfile.mkdtemp()
        cls.zip_path = os.path.join(cls.folder, 'padron.zip')
        with zipfile.ZipFile(cls.zip_path, 'w', zipfile.ZIP_DEFLATED) as archive:
            archive.writestr(pr.MEMBER, '\n'.join(LINES).encode('latin-1') + b'\n')
        cls.company = cls.env['res.company'].create({
            'name': 'PADRON LOCAL TEST S.A.C.', 'country_id': cls.env.ref('base.pe').id})
        spec = next(s for s in DEFAULT_CONNECTIONS if s['engine'] == 'padron_local')
        cls.connection = cls.company._l10n_pe_create_connection(spec)

    def _sync(self, scope, version='v1'):
        pr.set_param(self.env, 'scope', scope)
        with patch.object(pr, 'remote_version', return_value=version), \
                patch.object(pr, '_zip_path', return_value=self.zip_path), \
                patch.object(pr, '_download', return_value=self.zip_path):
            steps = 0
            while pr.sync_step(self.env, force=True):
                steps += 1
        return steps

    def test_dni_check_digit(self):
        self.assertEqual(pr.ruc_from_dni(DNI), '10452159428')

    def test_companies_scope(self):
        self.assertEqual(self._sync('companies'), len(pr.STAGES) - 1)
        self.assertEqual(pr.get_param(self.env, 'rows'), '2')
        self.assertEqual(pr.get_param(self.env, 'stage'), '')
        sunat = pr.lookup(self.env, '20131312955')
        self.assertEqual(sunat['address'], 'AV. GARCILASO DE LA VEGA NRO. 1472')
        self.assertEqual(sunat['ubigeo'], '150101')
        self.assertEqual(pr.lookup(self.env, '20614244730')['name'], 'EBEN EZER | INGENIERÍA S.A.C.')
        self.assertIsNone(pr.lookup(self.env, '10452159428'), 'las personas no se guardan')
        self.assertIsNone(pr.lookup(self.env, '00000000000'), 'solo RUC válidos')

    def test_connection_answers_from_the_table(self):
        self._sync('companies')
        self.assertTrue(self.connection._is_usable())
        vals, _extra = self.connection.run('20614244730', 'ruc')
        self.assertEqual(vals['name'], 'EBEN EZER | INGENIERÍA S.A.C.')
        self.assertEqual(vals['state'], 'BAJA PROV. POR OFICIO', 'estado cortado reconocido')
        self.assertEqual(vals['sunat_condition'], 'NO HABIDO')
        self.assertEqual(vals['street'], 'CAL. LA PAZ NRO. 200 URB. SANTA PATRICIA')

    def test_missing_ruc_is_not_found_but_person_is_out_of_scope(self):
        self._sync('companies')
        with self.assertRaises(http_service.HttpError) as missing:
            self.connection.run('20100070970', 'ruc')
        self.assertTrue(http_service.is_not_found(missing.exception))
        with self.assertRaises(http_service.HttpError) as person:
            self.connection.run('10452159428', 'ruc')
        self.assertFalse(http_service.is_not_found(person.exception), 'fuera del alcance no es «no existe»')

    def test_all_scope_answers_the_dni(self):
        self._sync('all')
        self.assertEqual(pr.get_param(self.env, 'rows'), '3')
        vals, _extra = self.connection.run(DNI, 'dni')
        self.assertEqual(vals['name'], 'Garcia Chanco Carlos Augusto')
        with self.assertRaises(http_service.HttpError) as no_ruc:
            self.connection.run('45678901', 'dni')
        self.assertFalse(http_service.is_not_found(no_ruc.exception), 'sin RUC no dice que el DNI no exista')

    def test_same_version_is_not_reloaded(self):
        self._sync('companies', version='v7')
        with patch.object(pr, 'remote_version', return_value='v7'), \
                patch.object(pr, '_download') as download:
            self.assertEqual(pr.sync_step(self.env), 0)
        download.assert_not_called()

    def test_not_usable_before_the_first_load(self):
        pr.set_param(self.env, 'rows', '0')
        self.assertFalse(self.connection._is_usable())
        self.assertNotIn(self.connection, self.company._get_pe_api_connections('ruc'))

    def _cron(self, **step):
        # Fuera de una acción planificada _commit_progress confirma la
        # transacción, y en una prueba no se puede.
        Cron = type(self.env['ir.cron'])
        with patch.object(pr, 'sync_step', **step) as sync_step, \
                patch.object(Cron, '_commit_progress', return_value=60) as progress, \
                patch.object(self.env.cr, 'rollback'):
            self.env['l10n_pe.sunat.padron']._cron_sync_padron_reducido()
        return sync_step, progress

    def test_cron_only_runs_with_an_enabled_connection(self):
        step, progress = self._cron(return_value=2)
        step.assert_called_once()
        progress.assert_called_once_with(1, remaining=2)
        self.env['l10n_pe.api.connection'].search([('engine', '=', 'padron_local')]).enabled = False
        step, _progress = self._cron(return_value=0)
        step.assert_not_called()

    def test_failed_sync_keeps_the_error(self):
        with self.assertLogs('odoo.addons.l10n_pe_vat_sunat.models.l10n_pe_sunat_padron', 'ERROR'):
            _step, progress = self._cron(side_effect=http_service.HttpError('SUNAT caído'))
        progress.assert_called_once_with(remaining=0)
        self.assertEqual(pr.get_param(self.env, 'error'), 'SUNAT caído')
        self.assertEqual(pr.get_param(self.env, 'stage'), '')

    def test_table_is_unlogged(self):
        self._sync('companies')
        self.env.cr.execute("SELECT relpersistence FROM pg_class WHERE relname = %s", [pr.TABLE])
        self.assertEqual(self.env.cr.fetchone()[0], 'u', 'regenerable: fuera del WAL y de los respaldos')

    def test_restored_database_reloads_the_padron(self):
        """Un respaldo no lleva los datos del padrón: la tabla queda vacía
        aunque los parámetros digan que está cargada."""
        self._sync('companies', version='v9')
        self.env.cr.execute(SQL("TRUNCATE %s", SQL.identifier(pr.TABLE)))
        # Sin assertRaises: su savepoint desharía la marca de «vacío».
        try:
            self.connection.run('20131312955', 'ruc')
        except http_service.HttpError as exc:
            self.assertFalse(http_service.is_not_found(exc), 'vacía no es «no existe»')
        else:
            self.fail('una tabla vacía no responde')
        self.assertFalse(pr.is_loaded(self.env))
        self.assertFalse(self.connection._is_usable())
        # La acción planificada lo vuelve a cargar aunque SUNAT no publicó otro.
        with patch.object(pr, 'remote_version', return_value='v9'), \
                patch.object(pr, '_zip_path', return_value=self.zip_path), \
                patch.object(pr, '_download', return_value=self.zip_path):
            self.assertTrue(pr.sync_step(self.env))
