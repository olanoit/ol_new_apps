# -*- coding: utf-8 -*-
"""Padrón reducido del RUC de SUNAT guardado en la base.

SUNAT publica cada día un ZIP (~400 MB, ~1,6 GB descomprimido, ~18 millones
de RUC) con el nombre, el estado, la condición de domicilio, el ubigeo y la
dirección fiscal de cada contribuyente. Guardado en la base, la consulta de
un RUC responde aunque todas las API y el portal de SUNAT estén caídos: es la
última conexión de la cascada.

La carga no pasa por el ORM: PostgreSQL lee el archivo con ``COPY`` y la tabla
final se reemplaza de una vez, así que las consultas nunca ven una tabla a
medio cargar. Va por etapas (descarga, carga, armado, cambio) para que cada
una quepa en el tiempo de una pasada de la acción planificada.

Formato del archivo: texto Latin-1, una línea por RUC, campos separados por
``|`` (con ``\\|`` dentro de un campo) y una ``|`` final; primera línea de
títulos. Columnas: RUC, nombre o razón social, estado, condición de
domicilio, ubigeo, tipo de vía, nombre de vía, código de zona, tipo de zona,
número, interior, lote, departamento, manzana y kilómetro; ``-`` es vacío.
"""
import logging
import os
import re
import zipfile

import requests

from odoo import fields
from odoo.tools import SQL, config

from . import http

_logger = logging.getLogger(__name__)

URL = 'https://www2.sunat.gob.pe/padron_reducido_ruc.zip'
MEMBER = 'padron_reducido_ruc.txt'

TABLE = 'l10n_pe_ruc_register'
LOAD_TABLE = 'l10n_pe_ruc_register_load'
NEW_TABLE = 'l10n_pe_ruc_register_new'
INDEX = 'l10n_pe_ruc_register_vat_idx'

PARAM = 'l10n_pe_vat_sunat.padron_reducido_'
# Alcance: solo empresas (RUC 15, 17 y 20; ~3 millones, ~0,6 GB) o también
# personas con negocio (RUC 10; ~18 millones, ~3 GB). Con personas, un DNI se
# consulta por su RUC 10 (nombre de quien tiene RUC).
SCOPES = [
    ('companies', 'Solo empresas (RUC 15, 17 y 20)'),
    ('all', 'Empresas y personas con negocio (RUC 10)'),
]
DEFAULT_SCOPE = 'companies'

# Etapas de la sincronización, en orden; '' es «nada en curso».
STAGES = ('download', 'load', 'build', 'index', 'swap')

_COPY_SQL = {
    # Constantes: COPY no admite parámetros. El WHERE descarta la línea de
    # títulos y lo que no es un RUC (el archivo trae unos «00…»).
    'companies': (
        "COPY l10n_pe_ruc_register_load FROM STDIN WITH (FORMAT text, DELIMITER '|', "
        "ENCODING 'LATIN1') WHERE c1 ~ '^(15|16|17|20)[0-9]{9}$'"),
    'all': (
        "COPY l10n_pe_ruc_register_load FROM STDIN WITH (FORMAT text, DELIMITER '|', "
        "ENCODING 'LATIN1') WHERE c1 ~ '^(10|15|16|17|20)[0-9]{9}$'"),
}


# --------------------------------------------------------------------- #
# Estado (parámetros del sistema)                                        #
# --------------------------------------------------------------------- #

def get_param(env, key, default=''):
    return env['ir.config_parameter'].sudo().get_param(PARAM + key, default)


def set_param(env, key, value):
    env['ir.config_parameter'].sudo().set_param(PARAM + key, value or '')


def get_scope(env):
    scope = get_param(env, 'scope', DEFAULT_SCOPE)
    return scope if scope in _COPY_SQL else DEFAULT_SCOPE


def loaded_scope(env):
    """Alcance con el que se cargó la tabla actual ('' si no hay tabla)."""
    return get_param(env, 'loaded_scope') if is_loaded(env) else ''


def is_loaded(env):
    """Hay un padrón cargado: la conexión local puede responder."""
    try:
        return int(get_param(env, 'rows', '0') or 0) > 0
    except ValueError:
        return False


def table_has_rows(env):
    """La tabla existe y tiene filas. Es sin registro (UNLOGGED) y los
    respaldos no llevan sus datos: tras restaurar una base o una caída del
    servidor queda vacía aunque los parámetros digan que está cargada."""
    env.cr.execute(SQL("SELECT to_regclass(%s) IS NOT NULL", TABLE))
    if not env.cr.fetchone()[0]:
        return False
    env.cr.execute(SQL("SELECT EXISTS (SELECT 1 FROM %s)", SQL.identifier(TABLE)))
    return env.cr.fetchone()[0]


def mark_empty(env):
    """Olvida la carga (la conexión deja de consultarse) y pide otra."""
    set_param(env, 'rows', '0')
    set_param(env, 'version', '')
    cron = env.ref('l10n_pe_vat_sunat.ir_cron_sync_padron_reducido', raise_if_not_found=False)
    if cron:
        cron.sudo()._trigger()


# --------------------------------------------------------------------- #
# Consulta                                                               #
# --------------------------------------------------------------------- #

def ruc_from_dni(dni):
    """RUC 10 de una persona: 10 + DNI + dígito verificador (módulo 11)."""
    base = '10' + dni
    weights = (5, 4, 3, 2, 7, 6, 5, 4, 3, 2)
    digit = 11 - sum(int(d) * w for d, w in zip(base, weights)) % 11
    return base + str({10: 0, 11: 1}.get(digit, digit))


def lookup(env, ruc):
    """Fila del padrón como dict, o ``None`` si el RUC no figura."""
    if not re.fullmatch(r'\d{11}', ruc or ''):
        return None
    env.cr.execute(SQL(
        "SELECT vat, name, state, condition, ubigeo, street FROM %s WHERE vat = %s",
        SQL.identifier(TABLE), ruc))
    row = env.cr.fetchone()
    if not row:
        return None
    return dict(zip(('ruc', 'name', 'state', 'condition', 'ubigeo', 'address'), row))


# --------------------------------------------------------------------- #
# Sincronización por etapas                                              #
# --------------------------------------------------------------------- #

def _folder():
    """Carpeta compartida por las bases del servidor: el ZIP del día se
    descarga una vez aunque varias bases lo carguen."""
    path = os.path.join(config['data_dir'], 'l10n_pe_vat_sunat')
    os.makedirs(path, exist_ok=True)
    return path


def _zip_path(version):
    return os.path.join(_folder(), 'padron_reducido_%s.zip' % re.sub(r'\W+', '_', version).strip('_'))


def remote_version():
    """Fecha de publicación del ZIP en SUNAT (cabecera Last-Modified)."""
    response = http.request('HEAD', URL, service='SUNAT padrón reducido', timeout=(10, 30), retries=2)
    if response.status_code != 200:
        raise http.HttpError('SUNAT no publicó el padrón reducido (HTTP %s).' % response.status_code,
                             status_code=response.status_code, service='SUNAT padrón reducido')
    return response.headers.get('Last-Modified') or ''


def _download(version):
    path = _zip_path(version)
    if os.path.exists(path) and zipfile.is_zipfile(path):
        return path  # ya lo descargó otra base del servidor
    part = '%s.%s.part' % (path, os.getpid())
    try:
        with requests.get(URL, stream=True, timeout=(10, 60),
                          headers={'User-Agent': http.DEFAULT_USER_AGENT}) as response:
            if response.status_code != 200:
                raise http.HttpError('SUNAT no entregó el padrón reducido (HTTP %s).' % response.status_code,
                                     status_code=response.status_code, service='SUNAT padrón reducido')
            with open(part, 'wb') as fh:
                for chunk in response.iter_content(chunk_size=1 << 20):
                    fh.write(chunk)
        if not zipfile.is_zipfile(part):
            raise http.HttpError('El padrón reducido descargado no es un ZIP válido.',
                                 service='SUNAT padrón reducido')
        os.replace(part, path)
    finally:
        if os.path.exists(part):
            os.remove(part)
    # Solo se conserva el ZIP del día.
    for name in os.listdir(_folder()):
        other = os.path.join(_folder(), name)
        if name.startswith('padron_reducido_') and name.endswith('.zip') and other != path:
            os.remove(other)
    return path


def _drop(env, *tables):
    for table in tables:
        env.cr.execute(SQL("DROP TABLE IF EXISTS %s", SQL.identifier(table)))


def _load(env, version, scope):
    """Copia el archivo, tal cual, a una tabla de trabajo sin registro WAL."""
    _drop(env, LOAD_TABLE)
    env.cr.execute(SQL(
        "CREATE UNLOGGED TABLE %s (%s)", SQL.identifier(LOAD_TABLE),
        SQL(', ').join(SQL('%s text', SQL.identifier('c%d' % i)) for i in range(1, 17))))
    with zipfile.ZipFile(_zip_path(version)) as archive, archive.open(MEMBER) as source:
        env.cr.copy_expert(_COPY_SQL[scope], source, size=1 << 20)


def _build(env):
    """Tabla final con las columnas que se usan y la dirección armada como
    la muestra SUNAT («AV. GARCILASO DE LA VEGA NRO. 1472 …»)."""
    _drop(env, NEW_TABLE)

    def part(prefix, column):
        return SQL("CASE WHEN %s IN ('-', '') THEN NULL ELSE %s || %s END",
                   SQL.identifier(column), prefix, SQL.identifier(column))

    def value(column):
        return SQL("NULLIF(NULLIF(%s, '-'), '')", SQL.identifier(column))

    street = SQL("NULLIF(concat_ws(' ', %s), '')", SQL(', ').join([
        value('c6'), value('c7'),
        part('NRO. ', 'c10'), part('INT. ', 'c11'), part('DPTO. ', 'c13'),
        part('MZA. ', 'c14'), part('LOTE. ', 'c12'), part('KM. ', 'c15'),
        value('c8'), value('c9'),
    ]))
    # Sin registro (UNLOGGED): se regenera desde SUNAT, no hace falta en el
    # WAL ni en los respaldos (ops.sh vuelca sin datos de tablas UNLOGGED).
    env.cr.execute(SQL(
        """CREATE UNLOGGED TABLE %(new)s AS
           SELECT c1::varchar(11) AS vat, c2 AS name, %(state)s AS state, %(condition)s AS condition,
                  %(ubigeo)s::varchar(6) AS ubigeo, %(street)s AS street
             FROM %(load)s""",
        new=SQL.identifier(NEW_TABLE), load=SQL.identifier(LOAD_TABLE),
        state=value('c3'), condition=value('c4'), ubigeo=value('c5'), street=street))
    _drop(env, LOAD_TABLE)


def _index(env):
    env.cr.execute(SQL("CREATE UNIQUE INDEX %s ON %s (vat)",
                       SQL.identifier(INDEX + '_new'), SQL.identifier(NEW_TABLE)))
    env.cr.execute(SQL("ANALYZE %s", SQL.identifier(NEW_TABLE)))
    env.cr.execute(SQL("SELECT count(*) FROM %s", SQL.identifier(NEW_TABLE)))
    set_param(env, 'pending_rows', str(env.cr.fetchone()[0]))


def _swap(env, version, scope):
    """Reemplaza la tabla en uso por la nueva en un solo paso."""
    _drop(env, TABLE)
    env.cr.execute(SQL("ALTER TABLE %s RENAME TO %s", SQL.identifier(NEW_TABLE), SQL.identifier(TABLE)))
    env.cr.execute(SQL("ALTER INDEX %s RENAME TO %s", SQL.identifier(INDEX + '_new'), SQL.identifier(INDEX)))
    rows = int(get_param(env, 'pending_rows', '0') or 0)
    set_param(env, 'rows', str(rows))
    set_param(env, 'version', version)
    set_param(env, 'loaded_scope', scope)
    set_param(env, 'date', fields.Datetime.to_string(fields.Datetime.now()))
    return rows


def sync_step(env, force=False):
    """Hace la etapa pendiente y devuelve cuántas quedan (0: terminado).

    Sin etapa en curso, compara la fecha del ZIP de SUNAT con la del padrón
    cargado: si es la misma y el alcance no cambió, no hace nada."""
    stage = get_param(env, 'stage')
    scope = get_scope(env)
    if stage not in STAGES:
        version = remote_version()
        if not force and is_loaded(env) and version == get_param(env, 'version') \
                and scope == get_param(env, 'loaded_scope') and table_has_rows(env):
            return 0
        set_param(env, 'pending_version', version)
        stage = 'download'
    version = get_param(env, 'pending_version')
    _logger.info('Padrón reducido %s: etapa %s (alcance %s).', version, stage, scope)
    if stage == 'download':
        _download(version)
    elif stage == 'load':
        _load(env, version, scope)
    elif stage == 'build':
        _build(env)
    elif stage == 'index':
        _index(env)
    else:
        rows = _swap(env, version, scope)
        set_param(env, 'stage', '')
        set_param(env, 'error', '')
        _logger.info('Padrón reducido %s cargado: %d RUC.', version, rows)
        return 0
    following = STAGES[STAGES.index(stage) + 1]
    set_param(env, 'stage', following)
    return len(STAGES) - STAGES.index(following)


def reset(env, error=''):
    """Abandona la sincronización en curso (la tabla en uso no se toca)."""
    _drop(env, LOAD_TABLE, NEW_TABLE)
    set_param(env, 'stage', '')
    set_param(env, 'error', error)


def drop_all(env):
    """Al desinstalar el módulo."""
    _drop(env, LOAD_TABLE, NEW_TABLE, TABLE)
