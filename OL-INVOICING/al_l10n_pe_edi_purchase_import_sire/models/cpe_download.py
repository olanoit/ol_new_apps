# -*- coding: utf-8 -*-
"""Descarga del XML de un comprobante recibido desde la API de SUNAT
(``consultacpe`` en api-cpe.sunat.gob.pe).

SUNAT no publica la documentación de este servicio. Lo comprobado: el token
es el OAuth2 del SIRE (credenciales SOL + client_id/secret) con el scope
``https://api-cpe.sunat.gob.pe``, y la aplicación debe tener habilitado el
recurso ``consultacpe``. La ruta es un parámetro del sistema
(``URL_PARAM``) para ajustarla sin cambiar el código cuando se confirme con
credenciales reales; ``docs/sunat_suite/sondeo_consultacpe.py`` la prueba.
"""
import base64
import binascii
import time
from urllib.parse import urlparse

import requests

from odoo import models
from odoo.exceptions import UserError
from odoo.tools.mimetypes import guess_mimetype

from odoo.addons.al_l10n_pe_sire.models.sire_api import (
    SIRE_ALLOWED_HOST_SUFFIX, SIRE_AUTH_URL, SIRE_TIMEOUT)

CPE_SCOPE = 'https://api-cpe.sunat.gob.pe'
URL_PARAM = 'al_l10n_pe_edi_purchase_import_sire.consultacpe_url'
ORIGIN_PARAM = 'al_l10n_pe_edi_purchase_import_sire.consultacpe_origin'
#: Ruta sin confirmar: {emisor} RUC del emisor, {tipo} catálogo 01, {serie},
#: {numero} correlativo sin ceros, {origen} rol de quien consulta; /02 = XML.
DEFAULT_URL = ('https://api-cpe.sunat.gob.pe/v1/contribuyente/consultacpe/comprobantes/'
               '{emisor}-{tipo}-{serie}-{numero}-{origen}/02')
DEFAULT_ORIGIN = '2'
#: SUNAT responde 500 de forma intermitente: se reintenta.
MAX_TRIES = 3
RETRY_DELAY = 2
#: Tamaño máximo aceptado de la respuesta (un XML con su CDR).
MAX_SIZE = 10 * 1024 * 1024


class L10nPeCpeDownload(models.AbstractModel):
    _name = 'l10n_pe.cpe.download'
    _inherit = 'l10n_pe.sire.api'
    _description = 'Descarga del XML de comprobantes recibidos desde SUNAT'

    def _l10n_pe_cpe_token(self, company):
        """Token con el scope de api-cpe. Usa las credenciales del SIRE de
        la compañía raíz (son del RUC) y no se guarda: se pide uno por
        descarga o por lote."""
        # sudo: las credenciales son de base.group_system; quien descarga
        # las usa sin poder leerlas, igual que en el SIRE.
        company_sudo = company.sudo().root_id
        cred = self._sire_credentials(company_sudo)
        started = time.monotonic()
        try:
            response = requests.post(SIRE_AUTH_URL % cred['client_id'], data={
                'grant_type': 'password',
                'scope': CPE_SCOPE,
                'client_id': cred['client_id'],
                'client_secret': cred['client_secret'],
                'username': '%s%s' % (cred['ruc'], cred['user']),
                'password': cred['password'],
            }, headers={'Content-Type': 'application/x-www-form-urlencoded'},
                timeout=SIRE_TIMEOUT)
        except requests.RequestException as error:
            self._sire_log_call('POST', SIRE_AUTH_URL % '…', started, error=error,
                                company=company_sudo)
            raise UserError(self.env._('No se pudo conectar con SUNAT: %s', error)) from error
        self._sire_log_call('POST', SIRE_AUTH_URL % '…', started, response=response,
                            company=company_sudo,
                            body=None if response.status_code == 200 else response.text)
        if response.status_code != 200:
            raise UserError(self.env._(
                'SUNAT rechazó la autenticación (HTTP %(code)s): %(text)s',
                code=response.status_code, text=self._sire_error_message(response)))
        token = self._sire_json(response).get('access_token')
        if not token:
            raise UserError(self.env._('SUNAT no devolvió un token de acceso.'))
        return token

    def _l10n_pe_cpe_url(self, issuer_vat, doc_type, series, number):
        params = self.env['ir.config_parameter'].sudo()
        template = params.get_param(URL_PARAM) or DEFAULT_URL
        number = str(number or '').strip()
        try:
            url = template.format(
                emisor=issuer_vat, tipo=doc_type, serie=(series or '').strip().upper(),
                numero=str(int(number)) if number.isdigit() else number,
                origen=params.get_param(ORIGIN_PARAM) or DEFAULT_ORIGIN)
        except (KeyError, IndexError, ValueError) as error:
            raise UserError(self.env._(
                'La ruta de la descarga de SUNAT (%(param)s) no es válida: %(error)s',
                param=URL_PARAM, error=error)) from error
        host = urlparse(url).hostname or ''
        # El token Bearer solo viaja a SUNAT.
        if urlparse(url).scheme != 'https' or not host.endswith(SIRE_ALLOWED_HOST_SUFFIX):
            raise UserError(self.env._(
                'La ruta de la descarga de SUNAT debe ser https://…%s.', SIRE_ALLOWED_HOST_SUFFIX))
        return url

    def _l10n_pe_cpe_download(self, company, token, issuer_vat, doc_type, series, number):
        """Lista de ``(nombre, contenido)``: el XML o el ZIP del emisor."""
        url = self._l10n_pe_cpe_url(issuer_vat, doc_type, series, number)
        label = '%s-%s-%s-%s' % (issuer_vat, doc_type, series, number)
        response = None
        for attempt in range(1, MAX_TRIES + 1):
            started = time.monotonic()
            try:
                response = requests.get(url, headers={'Authorization': 'Bearer %s' % token},
                                        timeout=SIRE_TIMEOUT)
            except requests.RequestException as error:
                self._sire_log_call('GET', url, started, error=error, company=company)
                if attempt == MAX_TRIES:
                    raise UserError(self.env._(
                        'No se pudo conectar con SUNAT: %s', error)) from error
                time.sleep(RETRY_DELAY)
                continue
            # El archivo no va a la bitácora, solo los errores.
            self._sire_log_call('GET', url, started, response=response, company=company,
                                body=None if response.status_code == 200 else False)
            if response.status_code == 500 and attempt < MAX_TRIES:
                time.sleep(RETRY_DELAY)
                continue
            break
        if response.status_code == 401:
            raise UserError(self.env._(
                'SUNAT rechazó la consulta de %s (HTTP 401): la aplicación de la API debe '
                'tener habilitado el recurso «consultacpe».', label))
        if response.status_code == 404:
            raise UserError(self.env._('SUNAT no encontró el comprobante %s.', label))
        if response.status_code != 200:
            raise UserError(self.env._(
                'SUNAT no entregó el comprobante %(label)s (HTTP %(code)s): %(text)s',
                label=label, code=response.status_code,
                text=self._sire_error_message(response)))
        return self._l10n_pe_cpe_files(response, label)

    def _l10n_pe_cpe_files(self, response, label):
        """Archivo de la respuesta: binario directo o en base64 dentro de un
        JSON. Se acepta un ZIP (XML con CDR) o un XML."""
        content = response.content or b''
        content_type = str(response.headers.get('Content-Type') or '')
        if 'json' in content_type or content[:1] in (b'{', b'['):
            try:
                data = response.json()
            except ValueError:
                data = None
            content = self._l10n_pe_cpe_base64_payload(data) or b''
        if len(content) > MAX_SIZE:
            raise UserError(self.env._('El archivo de %s es demasiado grande.', label))
        if content[:2] == b'PK':
            return [('%s.zip' % label, content)]
        if content.lstrip()[:1] == b'<':
            return [('%s.xml' % label, content)]
        raise UserError(self.env._(
            'SUNAT respondió a %s sin un XML ni un ZIP reconocible.', label))

    @classmethod
    def _l10n_pe_cpe_base64_payload(cls, data):
        """El mayor texto base64 del JSON que decodifica a un ZIP o a un XML."""
        best = b''
        stack = [data]
        while stack:
            value = stack.pop()
            if isinstance(value, dict):
                stack.extend(value.values())
            elif isinstance(value, list):
                stack.extend(value)
            elif isinstance(value, str) and len(value) > 40:
                try:
                    decoded = base64.b64decode(value, validate=True)
                except (binascii.Error, ValueError):
                    continue
                if (decoded[:2] == b'PK' or decoded.lstrip()[:1] == b'<') \
                        and len(decoded) > len(best):
                    best = decoded
        return best

    def _l10n_pe_cpe_attachments(self, files, res_model=False, res_id=False):
        return self.env['ir.attachment'].create([{
            'name': name, 'raw': raw, 'mimetype': guess_mimetype(raw),
            'res_model': res_model, 'res_id': res_id,
        } for name, raw in files])
