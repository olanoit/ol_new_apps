#!/usr/bin/env python3
"""Sondeo de la API ``consultacpe`` de SUNAT (api-cpe.sunat.gob.pe).

SUNAT no publica la ruta del servicio que entrega el XML, el CDR y el PDF de un
comprobante recibido. Este guion la busca con consultas GET de solo lectura,
usando las credenciales del SIRE de una compañía de una base ``test_``.

Lee las credenciales de la base sin mostrarlas y no imprime el token.

Uso:
    .venv/bin/python myodoo/ol_new_apps/docs/sunat_suite/sondeo_consultacpe.py \\
        -c cfg/my/pe.cfg -d test_pe_demo --company 4 \\
        --emisor 20XXXXXXXXX --tipo 01 --serie F001 --numero 123
"""
import argparse
import base64
import configparser
import json
import time

import psycopg2
import requests

TOKEN_URL = 'https://api-seguridad.sunat.gob.pe/v1/clientessol/%s/oauth2/token/'
SCOPE = 'https://api-cpe.sunat.gob.pe'
BASE = 'https://api-cpe.sunat.gob.pe/v1/contribuyente/consultacpe'
# Formatos de ruta candidatos: {e} emisor, {t} tipo, {s} serie, {n} número,
# {o} origen de la consulta (rol de quien consulta).
PATTERNS = [
    '/comprobantes/{e}-{t}-{s}-{n}-{o}',
    '/comprobantes/{e}/{t}/{s}/{n}/{o}',
    '/comprobantes/{e}-{t}-{s}-{n}/{o}',
]
ORIGINS = ['2', '1']   # receptor primero
SUFFIXES = ['', '/02', '/03', '/01']


def credentials(cfg, db, company_id):
    parser = configparser.ConfigParser()
    parser.read(cfg)
    opts = parser['options']
    conn = psycopg2.connect(
        host=opts.get('db_host', 'localhost'), port=opts.get('db_port', '5432'),
        user=opts.get('db_user'), password=opts.get('db_password'), dbname=db)
    with conn, conn.cursor() as cr:
        cr.execute("""
            SELECT p.vat, c.l10n_pe_sire_sol_user, c.l10n_pe_sire_sol_password,
                   c.l10n_pe_sire_client_id, c.l10n_pe_sire_client_secret
              FROM res_company c JOIN res_partner p ON p.id = c.partner_id
             WHERE c.id = %s""", (company_id,))
        row = cr.fetchone()
    conn.close()
    if not row or not all(row):
        raise SystemExit('La compañía no tiene RUC y credenciales del SIRE completos.')
    return row


def token(vat, user, password, client_id, secret):
    response = requests.post(TOKEN_URL % client_id, data={
        'grant_type': 'password', 'scope': SCOPE, 'client_id': client_id,
        'client_secret': secret, 'username': f'{vat}{user}', 'password': password,
    }, timeout=30)
    print('token:', response.status_code)
    if response.status_code != 200:
        print('  ', response.text[:300])
        raise SystemExit(1)
    access = response.json()['access_token']
    # Los recursos habilitados van en «aud» del JWT (sin la firma).
    payload = access.split('.')[1]
    claims = json.loads(base64.urlsafe_b64decode(payload + '=' * (-len(payload) % 4)))
    print('  aud:', str(claims.get('aud'))[:400])
    return access


def describe(response):
    ctype = response.headers.get('content-type', '')
    body = response.content
    if 'json' in ctype or body[:1] in (b'{', b'['):
        return f'{ctype} {len(body)} B {body[:300]!r}'
    return f'{ctype} {len(body)} B inicio={body[:8]!r}'


def main():
    args = argparse.ArgumentParser()
    args.add_argument('-c', '--config', required=True)
    args.add_argument('-d', '--database', required=True)
    args.add_argument('--company', type=int, required=True)
    args.add_argument('--emisor', required=True)
    args.add_argument('--tipo', default='01')
    args.add_argument('--serie', required=True)
    args.add_argument('--numero', required=True)
    opts = args.parse_args()
    if not opts.database.startswith('test_'):
        raise SystemExit('Solo bases test_.')
    access = token(*credentials(opts.config, opts.database, opts.company))
    headers = {'Authorization': f'Bearer {access}'}
    for pattern in PATTERNS:
        for origin in ORIGINS:
            path = pattern.format(e=opts.emisor, t=opts.tipo, s=opts.serie,
                                  n=opts.numero, o=origin)
            for suffix in SUFFIXES:
                url = BASE + path + suffix
                for attempt in range(3):   # SUNAT responde 500 de forma intermitente
                    response = requests.get(url, headers=headers, timeout=60)
                    if response.status_code != 500:
                        break
                    time.sleep(2)
                print(response.status_code, path + suffix, describe(response))
                if response.status_code == 404:
                    break   # esta forma de ruta u origen no existe: siguiente
                time.sleep(1)


if __name__ == '__main__':
    main()
