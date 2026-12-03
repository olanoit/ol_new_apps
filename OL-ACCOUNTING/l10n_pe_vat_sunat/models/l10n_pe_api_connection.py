# -*- coding: utf-8 -*-
"""Conexión a una API de consulta RUC/DNI (config-driven).

Una conexión describe **todo** lo necesario para consultar un servicio y
volcar el resultado en el partner, sin código específico por API:

  * cómo llamar (URL, endpoint, método, autenticación);
  * cómo interpretar la respuesta (raíz de datos, flag de éxito);
  * cómo mapear cada atributo de la respuesta a un campo de Odoo
    (``mapping_ids``).

El motor normaliza **toda** respuesta a un ``dict`` — sea JSON de una API
REST o el resultado de un scraper de SUNAT — y aplica el mismo mapeo. Así
se agregan APIs nuevas creando registros, no escribiendo Python.
"""
import dataclasses
import json
import logging
import time
from datetime import timedelta

from odoo import _, api, fields, models
from odoo.exceptions import UserError
from odoo.modules import module

from ..services import engine, http, padron_reducido, sunat_oficial, ubigeo

_logger = logging.getLogger(__name__)

# Una conexión que no responde N veces seguidas queda en pausa unos minutos:
# la consulta pasa directo a la siguiente en vez de esperar su tiempo de
# espera en cada contacto. La primera respuesta la reanuda.
PAUSE_AFTER_FAILURES = 3
PAUSE_MINUTES = 10
# Una respuesta correcta solo se anota si la última anotada es más vieja.
SUCCESS_LOG_INTERVAL = timedelta(hours=1)

ENGINES = [
    ('rest_json', 'API REST / JSON'),
    ('sunat_oficial', 'SUNAT oficial (scraping)'),
    ('sunat_multi', 'SUNAT multi-consulta (scraping)'),
    ('padron_local', 'Padrón reducido SUNAT (en la base)'),
]

DOCUMENT_TYPES = [
    ('ruc', 'RUC'),
    ('dni', 'DNI'),
    ('both', 'RUC y DNI'),
]

# Marca de «valor descartado» en el mapeo.
_SKIP = object()

AUTH_TYPES = [
    ('none', 'Sin autenticación'),
    ('bearer', 'Token Bearer'),
    ('header', 'Cabecera personalizada'),
    ('query', 'Parámetro de URL'),
]


class L10nPeApiConnection(models.Model):
    _name = 'l10n_pe.api.connection'
    _inherit = ['mail.thread', 'mail.activity.mixin']
    _description = 'Conexión de consulta RUC/DNI'
    _order = 'sequence, id'
    _check_company_auto = True

    company_id = fields.Many2one(
        'res.company', string='Compañía', required=True, ondelete='cascade', index=True,
        default=lambda self: self.env.company)
    name = fields.Char(string='Nombre', required=True, tracking=True)
    sequence = fields.Integer(
        string='Prioridad', default=10, help="Orden de prioridad: la consulta usa la primera "
                         "conexión activa que responda; si falla, pasa a la "
                         "siguiente.",
        tracking=True)
    enabled = fields.Boolean(
        string='Habilitada', default=True,
        help="Desactívala para dejar de consultar esta conexión sin borrarla "
             "ni archivarla — sigue visible en la lista para reactivarla.",
        tracking=True)
    engine = fields.Selection(ENGINES, required=True, default='rest_json', tracking=True)
    document_type = fields.Selection(
        DOCUMENT_TYPES, required=True, default='ruc', string='Tipo de documento',
        tracking=True)

    # --- Conexión REST (engine = rest_json) ---
    base_url = fields.Char(string='URL base', tracking=True)
    endpoint_ruc = fields.Char(
        string='Endpoint RUC',
        help="Ruta relativa; usa {doc} como marcador del número. "
             "Ej.: '/ruc/{doc}' o '/v1/ruc?numero={doc}'.")
    endpoint_ruc_full = fields.Char(
        string='Endpoint ficha RUC',
        help="Consulta completa del proveedor, si la tiene. «Actualizar desde API» la "
             "usa solo para completar la ficha RUC; si el plan no la incluye, quedan los "
             "datos básicos. Usa {doc}.")
    endpoint_dni = fields.Char(string='Endpoint DNI', help="Usa {doc}.")
    http_method = fields.Selection(
        [('get', 'GET'), ('post', 'POST')], string='Método HTTP', default='get', required=True)
    body_ruc = fields.Char(
        string='Body RUC (POST)',
        help="Plantilla JSON del cuerpo para POST, con {doc}. "
             "Ej.: '{\"ruc\": \"{doc}\"}'. Solo si el número va en el body.")
    body_dni = fields.Char(
        string='Body DNI (POST)',
        help="Plantilla JSON del cuerpo para POST, con {doc}. "
             "Ej.: '{\"dni\": \"{doc}\"}'.")
    timeout = fields.Integer(default=10, string='Tiempo de espera (s)')
    auth_type = fields.Selection(AUTH_TYPES, string='Autenticación', default='bearer', required=True)
    auth_key = fields.Char(
        string='Nombre de clave',
        help="Nombre de la cabecera o parámetro cuando la autenticación es "
             "'Cabecera' o 'Parámetro de URL' (p. ej. 'X-Api-Key').")
    # Solo administradores: el token es una credencial de pago. El resto de
    # usuarios consulta igual, porque el motor lo lee con sudo().
    token = fields.Char(string='Token / clave', groups='base.group_system')
    signup_url = fields.Char(
        string='Registro del token',
        help="Página del proveedor donde se crea la cuenta y se obtiene el token. Sin token, "
             "la conexión no se consulta.")
    documentation_url = fields.Char(
        string='Documentación',
        help="Página oficial del proveedor que explica el servicio: endpoints, parámetros y "
             "respuesta. Sirve para revisar o ajustar la conexión y su mapeo.",
        tracking=True)
    # Disponibilidad: la anota la consulta, no el usuario.
    failure_count = fields.Integer(
        string='Fallos seguidos', readonly=True, copy=False,
        help="Consultas seguidas en las que la conexión no respondió (caída, tiempo de "
             "espera, plan vencido…). Un «no existe» no cuenta: el servicio respondió.")
    paused_until = fields.Datetime(
        string='En pausa hasta', readonly=True, copy=False,
        help="Tras %d fallos seguidos la conexión se salta %d minutos y la consulta va "
             "directo a la siguiente. Si todas están en pausa, se prueban igual."
             % (PAUSE_AFTER_FAILURES, PAUSE_MINUTES))
    last_error = fields.Char(string='Último error', readonly=True, copy=False)
    last_error_date = fields.Datetime(string='Fecha del último error', readonly=True, copy=False)
    last_success_date = fields.Datetime(string='Última respuesta', readonly=True, copy=False)
    is_paused = fields.Boolean(string='En pausa', compute='_compute_is_paused')
    needs_token = fields.Boolean(
        string='Necesita token', compute='_compute_token_state', compute_sudo=True,
        help="API REST con autenticación: no responde sin token.")
    missing_token = fields.Boolean(
        string='Falta el token', compute='_compute_token_state', compute_sudo=True,
        help="Necesita token y aún no lo tiene: no se consulta hasta configurarlo.")

    # --- Interpretación de la respuesta (rest_json) ---
    success_path = fields.Char(
        string='Ruta de éxito',
        help="Ruta a un flag de éxito en la respuesta (p. ej. 'success'). "
             "Si viene falso, la consulta se considera fallida. Opcional.")
    data_root = fields.Char(
        string='Raíz de datos',
        help="Ruta a la sección con los datos (p. ej. 'data'). Los atributos "
             "del mapeo son relativos a ella. Vacío = raíz de la respuesta.")

    # --- Ubigeo (resolución geográfica desde la respuesta) ---
    ubigeo_path = fields.Char(string='Atributo ubigeo')
    district_path = fields.Char(string='Atributo distrito')
    province_path = fields.Char(string='Atributo provincia')
    department_path = fields.Char(string='Atributo departamento')

    # --- Scrapers SUNAT ---
    import_legal_reps = fields.Boolean(
        string='Importar representantes',
        help="Solo scraper SUNAT oficial.")
    import_annexed_locals = fields.Boolean(
        string='Importar locales anexos', help="Solo scraper SUNAT oficial.")

    mapping_ids = fields.One2many(
        'l10n_pe.api.field.mapping', 'connection_id', string='Mapeo de campos',
        copy=True)

    # ==================================================================== #
    # Entry point: consulta + mapeo a valores de partner                   #
    # ==================================================================== #

    # compute_sudo: ``token`` es solo de administradores, pero cualquiera que
    # consulta debe saber si falta.
    @api.depends('engine', 'auth_type', 'token')
    def _compute_token_state(self):
        for connection in self:
            connection.needs_token = (connection.engine == 'rest_json'
                                      and connection.auth_type != 'none')
            connection.missing_token = connection.needs_token and not connection._is_usable()

    @api.depends('paused_until')
    def _compute_is_paused(self):
        for connection in self:
            connection.is_paused = connection._is_paused()

    def _is_paused(self):
        self.ensure_one()
        return bool(self.paused_until and self.paused_until > fields.Datetime.now())

    def _record_health(self, ok, error=None):
        """Anota si la conexión respondió (``ok``) o no (``error``) y la pone en
        pausa tras :data:`PAUSE_AFTER_FAILURES` fallos seguidos.

        Se guarda en un cursor propio: el botón revierte su transacción
        cuando todas las conexiones fallan, y es justo cuando hay que
        recordar la caída. Anotar nunca interrumpe la consulta."""
        self.ensure_one()
        now = fields.Datetime.now()
        if ok:
            if not (self.failure_count or self.paused_until or not self.last_success_date
                    or now - self.last_success_date > SUCCESS_LOG_INTERVAL):
                return
            vals = {'failure_count': 0, 'paused_until': False, 'last_success_date': now}
        else:
            count = self.failure_count + 1
            vals = {'failure_count': count, 'last_error': str(error or '')[:250],
                    'last_error_date': now}
            if count >= PAUSE_AFTER_FAILURES:
                vals['paused_until'] = now + timedelta(minutes=PAUSE_MINUTES)
                _logger.warning('[%s] %d fallos seguidos: en pausa %d minutos.',
                                self.name, count, PAUSE_MINUTES)
        ctx = {'tracking_disable': True, 'mail_notrack': True}
        if module.current_test:
            # En pruebas no hay un segundo cursor que vea los datos del test.
            # sudo: lo anota la consulta de cualquier usuario, no su autor.
            self.sudo().with_context(**ctx).write(vals)
            return
        try:
            with self.env.registry.cursor() as cr:
                # sudo: la disponibilidad la anota la consulta, no quien la lanza.
                self.env(cr=cr, su=True, context=ctx)[self._name].browse(self.id).write(vals)
        except Exception:  # noqa: BLE001 — anotar nunca rompe la consulta
            _logger.info('[%s] No se pudo anotar la disponibilidad.', self.name, exc_info=True)
            return
        # Este cursor no ve lo escrito en el otro: se refleja en la caché.
        self._update_cache(vals)

    def action_resume(self):
        """Quita la pausa: la siguiente consulta vuelve a usar la conexión."""
        self.write({'failure_count': 0, 'paused_until': False})
        return True

    def _is_usable(self):
        """Una conexión REST que exige token pero no lo tiene nunca funcionará
        (siempre daría 401); se considera no utilizable hasta configurarla."""
        self.ensure_one()
        # sudo(): ``token`` es solo de administradores, pero cualquier usuario
        # que consulta un RUC necesita saber si la conexión tiene token.
        connection_sudo = self.sudo()
        if (self.engine == 'rest_json' and self.auth_type != 'none'
                and not connection_sudo.token):
            return False
        if self.engine == 'padron_local':
            # Hasta la primera descarga del padrón no hay nada que consultar.
            return padron_reducido.is_loaded(self.env)
        return True

    def run(self, document, doc_type, quick=False):
        """Consulta la API y devuelve ``(vals, extra)``.

        ``quick`` (consulta automática al escribir): sin reintentos y con
        timeout corto, para no bloquear el formulario.

        - ``vals``: dict {campo_odoo: valor} listo para ``partner.write``.
        - ``extra``: dict con estructuras especiales (representantes
          legales, locales anexos) para post-procesar.

        Lanza ``http.HttpError`` / ``UserError`` / ``ValueError`` si la
        consulta falla; el llamador decide si prueba la siguiente conexión.
        """
        self.ensure_one()
        data = self._fetch_data(document, doc_type, quick=quick)
        if not data:
            raise http.HttpError(
                _('La conexión "%s" no devolvió datos.', self.name),
                service=self.name)
        vals = self._apply_mappings(data, doc_type)
        vals.update(self._resolve_ubigeo(data))
        extra = {
            'legal_representatives': data.get('legal_representatives') or [],
            'annexed_locals': data.get('annexed_locals') or [],
            'economic_activities': self._activity_texts(data),
        }
        return vals, extra

    @staticmethod
    def _activity_texts(data):
        """Textos de las actividades económicas de la respuesta: lista del
        scraper SUNAT (``economic_activities``) o, en APIs REST como Decolecta,
        ``actividad_economica`` (texto o lista)."""
        for key in ('economic_activities', 'actividad_economica', 'actividades_economicas'):
            value = data.get(key)
            if isinstance(value, str) and value.strip() not in ('', '-'):
                return [value]
            if isinstance(value, (list, tuple)) and value:
                return [v if isinstance(v, str) else ' - '.join(
                    str(x) for x in (v.get('codigo') or v.get('code'), v.get('descripcion') or v.get('name'))
                    if x) for v in value if v]
        return []

    # ------------------------------------------------------------------ #
    # 1. Obtener la respuesta como dict (según engine)                   #
    # ------------------------------------------------------------------ #

    def _fetch_data(self, document, doc_type, quick=False):
        self.ensure_one()
        if self.engine == 'rest_json':
            return self._fetch_rest(document, doc_type, quick=quick)
        if self.engine == 'sunat_oficial':
            result = sunat_oficial.fetch_ruc(
                document, with_legal_reps=self.import_legal_reps and not quick,
                with_annex=self.import_annexed_locals and not quick, quick=quick)
            return dataclasses.asdict(result)
        if self.engine == 'sunat_multi':
            return dataclasses.asdict(sunat_oficial.fetch_ruc_multi(document, quick=quick))
        if self.engine == 'padron_local':
            return self._fetch_padron_local(document, doc_type)
        raise UserError(_('Engine de conexión no soportado: %s', self.engine))

    def _fetch_padron_local(self, document, doc_type):
        """Busca el RUC en el padrón reducido guardado en la base. Un DNI se
        busca por su RUC 10: responde si la persona tiene RUC y el padrón se
        cargó con personas."""
        service = self.name
        if not padron_reducido.is_loaded(self.env):
            raise http.HttpError(_('El padrón reducido de SUNAT aún no se ha descargado.'), service=service)
        scope = padron_reducido.loaded_scope(self.env)
        ruc = padron_reducido.ruc_from_dni(document) if doc_type == 'dni' else document
        if ruc.startswith('10') and scope != 'all':
            # Fuera del alcance cargado: no se sabe si existe.
            raise http.HttpError(
                _('El padrón cargado solo tiene empresas; las personas (RUC 10) no se consultan aquí.'),
                service=service)
        try:
            with self.env.cr.savepoint(flush=False):
                data = padron_reducido.lookup(self.env, ruc)
                empty = not data and not padron_reducido.table_has_rows(self.env)
        except Exception as exc:  # noqa: BLE001 — tabla ausente o bloqueada: no disponible
            raise http.HttpError(_('No se pudo leer el padrón reducido: %s', exc), service=service) from exc
        if empty:
            # Base restaurada de un respaldo (sin los datos del padrón) o caída
            # del servidor: no es que el RUC no exista. Se vuelve a descargar.
            padron_reducido.mark_empty(self.env)
            raise http.HttpError(
                _('El padrón reducido está vacío (base restaurada); se está volviendo a descargar.'),
                service=service)
        if not data:
            if doc_type == 'dni':
                # Que la persona no tenga RUC no dice nada de su DNI.
                raise http.HttpError(
                    _('El DNI %s no tiene RUC en el padrón reducido de SUNAT.', document), service=service)
            raise http.HttpError(
                _('El RUC %(ruc)s no figura en el padrón reducido de SUNAT (%(date)s).',
                  ruc=ruc, date=padron_reducido.get_param(self.env, 'version') or '—'),
                status_code=404, service=service)
        return data

    def _fetch_rest(self, document, doc_type, quick=False):
        # sudo(): el token es solo de administradores; se lee aquí para
        # autenticar la consulta sin exponerlo al usuario que la lanza.
        token = self.sudo().token
        endpoint = self.endpoint_dni if doc_type == 'dni' else self.endpoint_ruc
        if doc_type == 'ruc' and self.env.context.get('l10n_pe_ruc_full'):
            endpoint = self.endpoint_ruc_full or endpoint
        if not self.base_url or not endpoint:
            raise ValueError(
                _('La conexión "%s" no tiene URL base o endpoint configurado.',
                  self.name))
        url = self.base_url.rstrip('/') + '/' + endpoint.lstrip('/')
        url = url.replace('{doc}', document)
        headers = {'Accept': 'application/json'}
        params = {}
        if self.auth_type == 'bearer' and token:
            headers['Authorization'] = 'Bearer %s' % token
        elif self.auth_type == 'header' and self.auth_key:
            headers[self.auth_key] = token or ''
        elif self.auth_type == 'query' and self.auth_key:
            params[self.auth_key] = token or ''
        # Cuerpo JSON para POST (APIs que reciben el número en el body).
        json_body = None
        if self.http_method == 'post':
            body_tmpl = self.body_dni if doc_type == 'dni' else self.body_ruc
            if body_tmpl:
                try:
                    json_body = json.loads(body_tmpl.replace('{doc}', document))
                except json.JSONDecodeError as exc:
                    raise ValueError(_(
                        'Body JSON inválido en la conexión "%(name)s": %(err)s',
                        name=self.name, err=exc))
        timeout = self.timeout or 10
        if quick:
            timeout = min(timeout, 5)
        retries = 0 if quick else 2
        deadline = self.env.context.get('l10n_pe_lookup_deadline')
        if deadline:
            # La consulta en cascada tiene un tiempo total: esta conexión
            # usa a lo más lo que queda, con los reintentos que quepan.
            left = deadline - time.monotonic()
            timeout = max(1, min(timeout, left))
            retries = max(0, min(retries, int(left // timeout) - 1))
        response = http.request(
            self.http_method.upper(), url, service=self.name,
            headers=headers, params=params or None, json=json_body,
            timeout=timeout, retries=retries)
        if response.status_code != 200:
            # Extraer el mensaje de la API (p. ej. "Su plan ha vencido...")
            # para que el error sea accionable, no un genérico "HTTP 401".
            detail = ''
            try:
                body = response.json()
                detail = body.get('message') or '' if isinstance(body, dict) else ''
            except ValueError:
                detail = ''
            raise http.HttpError(
                _('%(name)s: %(msg)s (HTTP %(code)s)', name=self.name,
                  msg=detail or _('rechazó la consulta'),
                  code=response.status_code),
                status_code=response.status_code, body=response.text,
                service=self.name)
        try:
            payload = response.json() or {}
        except ValueError as exc:
            raise http.HttpError(
                _('%(name)s: la respuesta no es JSON válido.', name=self.name),
                status_code=200, body=response.text,
                service=self.name) from exc
        if self.success_path and not engine.truthy(
                engine.get_path(payload, self.success_path)):
            message = engine.get_path(payload, 'message') or _('sin datos')
            raise http.HttpError(
                _('%(name)s: %(msg)s', name=self.name, msg=message),
                status_code=200, body=response.text, service=self.name)
        data = engine.get_path(payload, self.data_root) if self.data_root else payload
        if not isinstance(data, dict):
            # Una lista o un texto donde se esperaba el objeto del
            # contribuyente rompía el mapeo con un traceback.
            raise http.HttpError(
                _('%(name)s: la respuesta no tiene el formato esperado.', name=self.name),
                status_code=200, body=response.text, service=self.name)
        return data

    # ------------------------------------------------------------------ #
    # 2. Aplicar el mapeo genérico                                        #
    # ------------------------------------------------------------------ #

    def _apply_mappings(self, data, doc_type):
        self.ensure_one()
        vals = {}
        Partner = self.env['res.partner']
        for mapping in self.mapping_ids:
            if mapping.for_document not in ('both', doc_type):
                continue
            field_name = mapping.field_name
            if not field_name or field_name not in Partner._fields:
                continue
            raw = engine.render_source(data, mapping.source_path)
            value = engine.apply_transform(raw, mapping.transform)
            if value in (None, '') and mapping.default_value:
                value = mapping.default_value
            if value in (None, '') and mapping.skip_if_empty:
                continue
            value = self._coerce(Partner._fields[field_name], value)
            if value is _SKIP:
                continue
            vals[field_name] = value
        return vals

    def _coerce(self, field, value):
        """Convierte el valor extraído al tipo del campo destino.

        En selecciones, un valor que no está entre las opciones se descarta
        (con aviso en el log): escribirlo haría fallar toda la consulta.
        SUNAT recorta sus estados a 20 caracteres, así que se prueba también
        el valor recortado.
        """
        if field.type == 'boolean':
            return engine.truthy(value)
        if field.type == 'selection':
            text = '' if value is None else str(value).strip()
            valid = field.get_values(self.env)
            for candidate in (text, text.upper(), text.upper()[:20].strip()):
                if candidate in valid:
                    return candidate
            # SUNAT corta el estado a 20 caracteres («BAJA PROV. POR OFICI»).
            prefix = text.upper()[:20].strip()
            matches = [key for key in valid if key and len(prefix) == 20 and key.startswith(prefix)]
            if len(matches) == 1:
                return matches[0]
            _logger.warning(
                '[%s] Valor «%s» no válido para %s; se ignora.',
                self.name, text, field.name)
            return _SKIP
        if field.type in ('char', 'text'):
            return '' if value is None else str(value)
        if field.type == 'date':
            return engine.parse_date(value) or _SKIP
        return value

    # ------------------------------------------------------------------ #
    # 3. Ubigeo (resolución geográfica → M2o)                             #
    # ------------------------------------------------------------------ #

    def _resolve_ubigeo(self, data):
        self.ensure_one()
        if not any([self.ubigeo_path, self.district_path,
                    self.province_path, self.department_path]):
            return {}
        code = engine.render_source(data, self.ubigeo_path) if self.ubigeo_path else ''
        return ubigeo.resolve(
            self.env,
            ubigeo_code=str(code or ''),
            district=str(engine.render_source(data, self.district_path) or '')
            if self.district_path else '',
            city=str(engine.render_source(data, self.province_path) or '')
            if self.province_path else '',
            state=str(engine.render_source(data, self.department_path) or '')
            if self.department_path else '',
        )
