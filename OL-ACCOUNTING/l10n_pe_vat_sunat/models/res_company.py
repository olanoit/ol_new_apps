# -*- coding: utf-8 -*-
"""Configuración de consulta RUC/DNI por compañía.

La configuración completa de las APIs vive en el One2many
``l10n_pe_api_connection_ids`` (modelo ``l10n_pe.api.connection``): cada
compañía define sus conexiones, su prioridad y el mapeo atributo→campo,
sin depender del código.
"""
from odoo import api, fields, models


class ResCompany(models.Model):
    _inherit = "res.company"

    # Activación de validaciones automáticas.
    l10n_pe_ruc_validation = fields.Boolean(
        string='Validación de RUC',
    )
    l10n_pe_dni_validation = fields.Boolean(
        string='Validación de DNI',
    )

    # Configuración completa de APIs (One2many).
    l10n_pe_api_connection_ids = fields.One2many(
        'l10n_pe.api.connection', 'company_id',
        string='Conexiones de consulta RUC/DNI')
    l10n_pe_api_use_fallback = fields.Boolean(
        string='Usar fallback en cascada',
        default=True,
        help="Activado (por defecto): si una conexión no está disponible (caída, tiempo "
             "de espera, plan vencido), se consulta la siguiente por prioridad, y así "
             "sucesivamente. Si una responde que el documento no existe, no se pregunta "
             "a las demás. Desactivado: solo se usa la conexión activa de mayor prioridad.")

    @api.model_create_multi
    def create(self, vals_list):
        """Una compañía peruana nace con la consulta activada. El valor por
        defecto del campo no sirve: se calcula antes de conocer el país."""
        companies = super().create(vals_list)
        for company, vals in zip(companies, vals_list):
            company._l10n_pe_enable_validation(vals)
        return companies

    def write(self, vals):
        # ``country_id`` es un relacionado del contacto: se compara antes y
        # después para activar la consulta solo al pasar a Perú.
        others = self.filtered(lambda c: c.country_id.code != 'PE') \
            if 'country_id' in vals else self.browse()
        res = super().write(vals)
        for company in others:
            company._l10n_pe_enable_validation(vals)
        return res

    def _l10n_pe_enable_validation(self, vals=()):
        """Activa la consulta de RUC y DNI si la compañía es peruana, salvo lo
        que venga indicado en ``vals``."""
        self.ensure_one()
        if self.country_id.code != 'PE':
            return
        values = {name: True for name in ('l10n_pe_ruc_validation', 'l10n_pe_dni_validation')
                  if name not in vals}
        if values:
            self.write(values)

    @api.onchange('country_id')
    def _onchange_country_id_pe_validation(self):
        is_pe = bool(self.country_id and self.country_id.code == 'PE')
        self.l10n_pe_ruc_validation = is_pe
        self.l10n_pe_dni_validation = is_pe

    def _get_pe_api_connections(self, doc_type, all_connections=False):
        """Conexiones activas para el tipo de documento, por prioridad.

        Con fallback desactivado devuelve **solo la primera** (la principal);
        con fallback activado devuelve todas para consulta en cascada, con las
        que están en pausa al final.
        ``all_connections`` las devuelve todas igualmente (para completar la
        ficha RUC con otra fuente).
        """
        self.ensure_one()
        connections = self._l10n_pe_enabled_connections(doc_type).filtered(
            lambda c: c._is_usable())
        if not self.l10n_pe_api_use_fallback and not all_connections:
            return connections[:1]
        # Las que están en pausa van al final: se prueban solo si las demás
        # tampoco responden.
        return connections.filtered(lambda c: not c._is_paused()) + \
            connections.filtered(lambda c: c._is_paused())

    def _l10n_pe_enabled_connections(self, doc_type):
        """Conexiones habilitadas para el tipo de documento, por prioridad,
        tengan o no su token."""
        self.ensure_one()
        # Una sucursal sin conexiones propias usa las de su compañía
        # superior más cercana: el token se contrata una vez por RUC.
        owner = next((company for company in reversed(self.sudo().parent_ids)
                      if company.l10n_pe_api_connection_ids), self)
        return self.env['res.company'].browse(owner.id).l10n_pe_api_connection_ids.filtered(
            lambda c: c.enabled and c.document_type in (doc_type, 'both')
        ).sorted(lambda c: (c.sequence, c.id))

    def _l10n_pe_lookup_ready(self, doc_type):
        """La consulta del tipo de documento puede funcionar: alguna conexión
        habilitada no necesita token o ya lo tiene."""
        self.ensure_one()
        return bool(self._get_pe_api_connections(doc_type, all_connections=True))

    def _l10n_pe_lookup_not_ready_message(self, doc_type):
        """Aviso para quien consulta un documento que no se puede consultar:
        qué falta y dónde se configura."""
        self.ensure_one()
        missing = self._l10n_pe_enabled_connections(doc_type).filtered('missing_token')
        if missing:
            return self.env._(
                'La consulta de %(doc)s no está configurada: a %(names)s le falta el token. Un '
                'administrador debe registrarse en la web del proveedor, copiar el token y '
                'pegarlo en Contactos ▸ Configuración ▸ Conexiones RUC/DNI. Mientras tanto, '
                'complete los datos a mano.',
                doc=doc_type.upper(), names=', '.join(missing.mapped('name')))
        return self.env._(
            'La consulta de %(doc)s no está configurada: no hay ninguna conexión habilitada '
            'para ese documento. Un administrador debe habilitarla en Contactos ▸ '
            'Configuración ▸ Conexiones RUC/DNI. Mientras tanto, complete los datos a mano.',
            doc=doc_type.upper())

    # ------------------------------------------------------------------ #
    # Semilla de conexiones por defecto (replican los proveedores previos)
    # ------------------------------------------------------------------ #

    def _l10n_pe_create_connection(self, spec):
        """Crea una conexión (con sus mapeos) desde un spec declarativo."""
        self.ensure_one()
        Field = self.env['ir.model.fields']
        spec = dict(spec)
        commands = []
        for m in spec.pop('mapping_ids', []):
            m = dict(m)
            m['field_id'] = Field._get('res.partner', m.pop('field')).id
            commands.append((0, 0, m))
        return self.env['l10n_pe.api.connection'].create(dict(
            spec, company_id=self.id, mapping_ids=commands))

    def _l10n_pe_seed_default_connections(self):
        """Crea las conexiones por defecto en compañías PE que no tengan."""
        for company in self:
            # Las sucursales usan las conexiones de su RUC (la raíz).
            if company.parent_id or company.l10n_pe_api_connection_ids or (
                    company.country_id and company.country_id.code != 'PE'):
                continue
            for spec in DEFAULT_CONNECTIONS:
                company._l10n_pe_create_connection(spec)

    def _l10n_pe_ensure_connection(self, name):
        """Agrega una conexión por defecto (por nombre) si la compañía no la
        tiene. Útil en migraciones al incorporar una API nueva."""
        spec = next((s for s in DEFAULT_CONNECTIONS if s['name'] == name), None)
        if not spec:
            return
        for company in self:
            if company.parent_id or (
                    company.country_id and company.country_id.code != 'PE'):
                continue
            existing = company.l10n_pe_api_connection_ids.filtered(
                lambda c: c.name == name)
            if not existing:
                company._l10n_pe_create_connection(spec)

    def _l10n_pe_sync_default_mappings(self, name):
        """Agrega a la conexión por defecto ``name`` de cada compañía los
        mapeos del spec que aún no tenga (mismo atributo y campo). No toca ni
        borra los mapeos que el usuario haya cambiado. Para migraciones."""
        spec = next((s for s in DEFAULT_CONNECTIONS if s['name'] == name), None)
        if not spec:
            return
        Field = self.env['ir.model.fields']
        for connection in self.l10n_pe_api_connection_ids.filtered(lambda c: c.name == name):
            current = {(m.source_path, m.field_name) for m in connection.mapping_ids}
            commands = []
            for mapping in spec.get('mapping_ids', []):
                if (mapping['source_path'], mapping['field']) in current:
                    continue
                values = {k: v for k, v in mapping.items() if k != 'field'}
                values['field_id'] = Field._get('res.partner', mapping['field']).id
                commands.append((0, 0, values))
            if commands:
                connection.mapping_ids = commands


# Definición declarativa de las conexiones por defecto. Cada mapping usa
# 'field' = nombre técnico del campo de res.partner (se resuelve a field_id).
DEFAULT_CONNECTIONS = [
    {
        'name': 'apiperu.dev',
        'documentation_url': 'https://docs.apiperu.dev',
        'signup_url': 'https://app.apiperu.dev/auth/register',
        'engine': 'rest_json',
        'document_type': 'both',
        'sequence': 10,
        'enabled': True,
        'base_url': 'https://apiperu.dev/api',
        'endpoint_ruc': '/ruc/{doc}',
        'endpoint_dni': '/dni/{doc}',
        'auth_type': 'bearer',
        'success_path': 'success',
        'data_root': 'data',
        'ubigeo_path': 'ubigeo_sunat',
        'district_path': 'distrito',
        'province_path': 'provincia',
        'department_path': 'departamento',
        'mapping_ids': [
            {'for_document': 'ruc', 'sequence': 10, 'source_path': 'nombre_o_razon_social', 'field': 'name'},
            {'for_document': 'ruc', 'sequence': 20, 'source_path': 'estado', 'field': 'state'},
            {'for_document': 'ruc', 'sequence': 30, 'source_path': 'condicion', 'field': 'sunat_condition'},
            {'for_document': 'ruc', 'sequence': 40, 'source_path': 'direccion', 'field': 'street'},
            {'for_document': 'ruc', 'sequence': 50, 'source_path': 'direccion_completa', 'field': 'street'},
            {'for_document': 'ruc', 'sequence': 52, 'source_path': 'es_buen_contribuyente',
             'field': 'is_good_taxpayer'},
            {'for_document': 'ruc', 'sequence': 54, 'source_path': 'es_agente_de_retencion',
             'field': 'is_retention_agent'},
            {'for_document': 'dni', 'sequence': 60,
             'source_path': '{apellido_paterno} {apellido_materno} {nombres}',
             'field': 'name', 'transform': 'title'},
        ],
    },
    {
        'name': 'json.pe',
        'documentation_url': 'https://docs.json.pe',
        'signup_url': 'https://app.json.pe/signup',
        'engine': 'rest_json',
        'document_type': 'both',
        'sequence': 15,
        'enabled': False,
        'base_url': 'https://api.json.pe/api',
        'endpoint_ruc': '/ruc',
        'endpoint_dni': '/dni',
        'http_method': 'post',
        'body_ruc': '{"ruc": "{doc}"}',
        'body_dni': '{"dni": "{doc}"}',
        'auth_type': 'bearer',
        'success_path': 'success',
        'data_root': 'data',
        'ubigeo_path': 'ubigeo_sunat',
        'district_path': 'distrito',
        'province_path': 'provincia',
        'department_path': 'departamento',
        'mapping_ids': [
            {'for_document': 'ruc', 'sequence': 10, 'source_path': 'nombre_o_razon_social', 'field': 'name'},
            {'for_document': 'ruc', 'sequence': 20, 'source_path': 'estado', 'field': 'state'},
            {'for_document': 'ruc', 'sequence': 30, 'source_path': 'condicion', 'field': 'sunat_condition'},
            {'for_document': 'ruc', 'sequence': 40, 'source_path': 'direccion', 'field': 'street'},
            {'for_document': 'ruc', 'sequence': 50, 'source_path': 'direccion_completa', 'field': 'street'},
            {'for_document': 'dni', 'sequence': 60, 'source_path': 'nombre_completo',
             'field': 'name', 'transform': 'title'},
        ],
    },
    {
        'name': 'apis.net.pe',
        # Sus guías publican la documentación de Decolecta, que la reemplaza.
        'documentation_url': 'https://decolecta.gitbook.io/docs',
        'signup_url': 'https://decolecta.com/profile/',  # apis.net.pe migró a Decolecta
        'engine': 'rest_json',
        'document_type': 'both',
        'sequence': 20,
        'enabled': True,
        'base_url': 'https://api.apis.net.pe',
        'endpoint_ruc': '/v1/ruc?numero={doc}',
        'endpoint_dni': '/v2/reniec/dni?numero={doc}',
        'auth_type': 'bearer',
        'data_root': '',
        'ubigeo_path': 'ubigeo',
        'district_path': 'distrito',
        'province_path': 'provincia',
        'department_path': 'departamento',
        'mapping_ids': [
            {'for_document': 'ruc', 'sequence': 10, 'source_path': 'nombre', 'field': 'name'},
            {'for_document': 'ruc', 'sequence': 20, 'source_path': 'estado', 'field': 'state'},
            {'for_document': 'ruc', 'sequence': 30, 'source_path': 'condicion', 'field': 'sunat_condition'},
            {'for_document': 'ruc', 'sequence': 40, 'source_path': 'direccion', 'field': 'street'},
            {'for_document': 'dni', 'sequence': 50,
             'source_path': '{apellidoPaterno} {apellidoMaterno} {nombres}',
             'field': 'name', 'transform': 'title'},
        ],
    },
    {
        # Decolecta consulta el RUC contra SUNAT y el DNI contra RENIEC, y
        # publica además el tipo de cambio: el mismo token que se pone aquí lo
        # reutiliza ``al_l10n_pe_currency`` para traer compra y venta.
        # Respuesta plana: sin envoltorio de datos ni indicador de éxito.
        'name': 'Decolecta',
        'documentation_url': 'https://decolecta.gitbook.io/docs',
        'signup_url': 'https://decolecta.com/profile/',
        'engine': 'rest_json',
        'document_type': 'both',
        'sequence': 25,
        'enabled': True,
        'base_url': 'https://api.decolecta.com',
        'endpoint_ruc': '/v1/sunat/ruc?numero={doc}',
        'endpoint_ruc_full': '/v1/sunat/ruc/full?numero={doc}',
        'endpoint_dni': '/v1/reniec/dni?numero={doc}',
        'auth_type': 'bearer',
        'data_root': '',
        'ubigeo_path': 'ubigeo',
        'district_path': 'distrito',
        'province_path': 'provincia',
        'department_path': 'departamento',
        'mapping_ids': [
            {'for_document': 'ruc', 'sequence': 10, 'source_path': 'razon_social', 'field': 'name'},
            {'for_document': 'ruc', 'sequence': 20, 'source_path': 'estado', 'field': 'state'},
            {'for_document': 'ruc', 'sequence': 30, 'source_path': 'condicion', 'field': 'sunat_condition'},
            {'for_document': 'ruc', 'sequence': 40, 'source_path': 'direccion', 'field': 'street'},
            {'for_document': 'ruc', 'sequence': 50, 'source_path': 'es_buen_contribuyente',
             'field': 'is_good_taxpayer'},
            {'for_document': 'ruc', 'sequence': 60, 'source_path': 'es_agente_retencion',
             'field': 'is_retention_agent'},
            # Ficha completa: solo la trae el endpoint «ruc/full» (con el
            # básico estos atributos no vienen y no se escribe nada).
            {'for_document': 'ruc', 'sequence': 62, 'source_path': 'tipo',
             'field': 'l10n_pe_taxpayer_type'},
            {'for_document': 'ruc', 'sequence': 63, 'source_path': 'tipo_facturacion',
             'field': 'l10n_pe_invoice_system'},
            {'for_document': 'ruc', 'sequence': 64, 'source_path': 'tipo_contabilidad',
             'field': 'l10n_pe_accounting_system'},
            {'for_document': 'ruc', 'sequence': 65, 'source_path': 'comercio_exterior',
             'field': 'l10n_pe_foreign_trade'},
            # RENIEC devuelve el nombre partido; se recompone con los
            # apellidos delante, que es el orden que usa SUNAT.
            {'for_document': 'dni', 'sequence': 70,
             'source_path': '{first_last_name} {second_last_name} {first_name}',
             'field': 'name', 'transform': 'title'},
        ],
    },
    {
        # Plan gratuito: 100 consultas al mes, sin tarjeta. RUC desde el
        # padrón reducido de SUNAT y DNI desde RENIEC. No encontrado: HTTP 404.
        'name': 'ApiInti',
        'documentation_url': 'https://apiinti.dev/docs',
        'signup_url': 'https://app.apiinti.dev/register',
        'engine': 'rest_json',
        'document_type': 'both',
        'sequence': 40,
        'enabled': False,
        'base_url': 'https://app.apiinti.dev/api/v1',
        'endpoint_ruc': '/ruc/{doc}',
        'endpoint_dni': '/dni/{doc}',
        'http_method': 'get',
        'auth_type': 'bearer',
        'success_path': 'success',
        'data_root': 'data',
        'ubigeo_path': 'ubigeo',
        'district_path': 'distrito',
        'province_path': 'provincia',
        'department_path': 'departamento',
        'mapping_ids': [
            {'for_document': 'ruc', 'sequence': 10, 'source_path': 'razonSocial', 'field': 'name'},
            {'for_document': 'ruc', 'sequence': 20, 'source_path': 'estado', 'field': 'state'},
            {'for_document': 'ruc', 'sequence': 30, 'source_path': 'condicion', 'field': 'sunat_condition'},
            # La documentación dice «condicion»; la API envía «condicionDomicilio».
            {'for_document': 'ruc', 'sequence': 35, 'source_path': 'condicionDomicilio', 'field': 'sunat_condition'},
            {'for_document': 'ruc', 'sequence': 40, 'source_path': 'direccion', 'field': 'street'},
            {'for_document': 'dni', 'sequence': 60,
             'source_path': '{apellidoPaterno} {apellidoMaterno} {nombres}',
             'field': 'name', 'transform': 'title'},
        ],
    },
    {
        # Plan gratuito: 100 consultas al mes. Trae también representantes y
        # locales anexos (otros endpoints, sin mapear aquí).
        'name': 'Factiliza',
        'documentation_url': 'https://docs.factiliza.com',
        'signup_url': 'https://factiliza.com/',
        'engine': 'rest_json',
        'document_type': 'both',
        'sequence': 45,
        'enabled': False,
        'base_url': 'https://api.factiliza.com/v1',
        'endpoint_ruc': '/ruc/info/{doc}',
        'endpoint_dni': '/dni/info/{doc}',
        'http_method': 'get',
        'auth_type': 'bearer',
        'success_path': 'success',
        'data_root': 'data',
        'ubigeo_path': 'ubigeo_sunat',
        'district_path': 'distrito',
        'province_path': 'provincia',
        'department_path': 'departamento',
        'mapping_ids': [
            {'for_document': 'ruc', 'sequence': 10, 'source_path': 'nombre_o_razon_social', 'field': 'name'},
            {'for_document': 'ruc', 'sequence': 20, 'source_path': 'estado', 'field': 'state'},
            {'for_document': 'ruc', 'sequence': 30, 'source_path': 'condicion', 'field': 'sunat_condition'},
            {'for_document': 'ruc', 'sequence': 40, 'source_path': 'direccion', 'field': 'street'},
            {'for_document': 'ruc', 'sequence': 52, 'source_path': 'es_buen_contribuyente',
             'field': 'is_good_taxpayer'},
            {'for_document': 'ruc', 'sequence': 54, 'source_path': 'es_agente_de_retencion',
             'field': 'is_retention_agent'},
            {'for_document': 'dni', 'sequence': 60,
             'source_path': '{apellido_paterno} {apellido_materno} {nombres}',
             'field': 'name', 'transform': 'title'},
        ],
    },
    {
        # Copia diaria del padrón reducido del RUC en la base: responde aunque
        # todas las API y el portal de SUNAT estén caídos. Va al final de la
        # cascada; con personas cargadas también responde el DNI de quien
        # tiene RUC 10 (ver res.config.settings).
        'name': 'Padrón SUNAT (local)',
        'documentation_url': 'https://orientacion.sunat.gob.pe/padron-reducido-del-ruc-para-descarga',
        'engine': 'padron_local',
        'document_type': 'ruc',
        'sequence': 90,
        'enabled': True,
        'ubigeo_path': 'ubigeo',
        'mapping_ids': [
            {'for_document': 'ruc', 'sequence': 10, 'source_path': 'name', 'field': 'name'},
            {'for_document': 'ruc', 'sequence': 30, 'source_path': 'state', 'field': 'state'},
            {'for_document': 'ruc', 'sequence': 40, 'source_path': 'condition', 'field': 'sunat_condition'},
            {'for_document': 'ruc', 'sequence': 50, 'source_path': 'address', 'field': 'street'},
            # El padrón trae «APELLIDOS NOMBRES», el orden que usa SUNAT.
            {'for_document': 'dni', 'sequence': 60, 'source_path': 'name', 'field': 'name',
             'transform': 'title'},
        ],
    },
    {
        'name': 'SUNAT (oficial)',
        # Sin API pública: el portal de consulta RUC que lee el scraper.
        'documentation_url': 'https://e-consultaruc.sunat.gob.pe/cl-ti-itmrconsruc/FrameCriterioBusquedaWeb.jsp',
        'engine': 'sunat_oficial',
        'document_type': 'ruc',
        'sequence': 30,
        'enabled': True,
        'ubigeo_path': 'ubigeo',
        'district_path': 'district',
        'province_path': 'province',
        'department_path': 'department',
        'mapping_ids': [
            {'for_document': 'ruc', 'sequence': 10, 'source_path': 'name', 'field': 'name'},
            {'for_document': 'ruc', 'sequence': 20, 'source_path': 'commercial_name', 'field': 'commercial_name'},
            {'for_document': 'ruc', 'sequence': 30, 'source_path': 'state', 'field': 'state'},
            {'for_document': 'ruc', 'sequence': 40, 'source_path': 'condition', 'field': 'sunat_condition'},
            {'for_document': 'ruc', 'sequence': 50, 'source_path': 'address', 'field': 'street'},
            # Ficha RUC completa (las actividades económicas, los
            # representantes y los locales anexos se procesan aparte).
            {'for_document': 'ruc', 'sequence': 60, 'source_path': 'taxpayer_type',
             'field': 'l10n_pe_taxpayer_type'},
            {'for_document': 'ruc', 'sequence': 61, 'source_path': 'registration_date',
             'field': 'l10n_pe_registration_date'},
            {'for_document': 'ruc', 'sequence': 62, 'source_path': 'activity_start_date',
             'field': 'l10n_pe_activity_start_date'},
            {'for_document': 'ruc', 'sequence': 63, 'source_path': 'deregistration_date',
             'field': 'l10n_pe_deregistration_date'},
            {'for_document': 'ruc', 'sequence': 64, 'source_path': 'invoice_system',
             'field': 'l10n_pe_invoice_system'},
            {'for_document': 'ruc', 'sequence': 65, 'source_path': 'foreign_trade',
             'field': 'l10n_pe_foreign_trade'},
            {'for_document': 'ruc', 'sequence': 66, 'source_path': 'accounting_system',
             'field': 'l10n_pe_accounting_system'},
            {'for_document': 'ruc', 'sequence': 67, 'source_path': 'printed_documents',
             'field': 'l10n_pe_printed_documents'},
            {'for_document': 'ruc', 'sequence': 68, 'source_path': 'einvoice_systems',
             'field': 'l10n_pe_einvoice_systems'},
            {'for_document': 'ruc', 'sequence': 69, 'source_path': 'einvoice_since',
             'field': 'l10n_pe_einvoice_since'},
            {'for_document': 'ruc', 'sequence': 70, 'source_path': 'electronic_documents',
             'field': 'l10n_pe_electronic_documents'},
            {'for_document': 'ruc', 'sequence': 71, 'source_path': 'ple_since',
             'field': 'l10n_pe_ple_since'},
            {'for_document': 'ruc', 'sequence': 72, 'source_path': 'padrones',
             'field': 'l10n_pe_padrones'},
        ],
    },
]
