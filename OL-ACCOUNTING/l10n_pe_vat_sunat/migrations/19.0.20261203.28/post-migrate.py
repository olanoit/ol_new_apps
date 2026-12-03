# -*- coding: utf-8 -*-
"""Conexiones por defecto ya creadas: nombre de DNI con los apellidos delante,
ficha RUC de Decolecta, ubigeo de ApiInti y mapeos nuevos. Solo se cambia lo
que sigue como venía de fábrica."""
from odoo import SUPERUSER_ID, api

NAMES = [
    ('apiperu.dev', '{nombres} {apellido_paterno} {apellido_materno}',
     '{apellido_paterno} {apellido_materno} {nombres}'),
    ('apis.net.pe', '{nombres} {apellidoPaterno} {apellidoMaterno}',
     '{apellidoPaterno} {apellidoMaterno} {nombres}'),
]


def migrate(cr, version):
    env = api.Environment(cr, SUPERUSER_ID, {'active_test': False})
    Connection = env['l10n_pe.api.connection']
    for name, old, new in NAMES:
        env['l10n_pe.api.field.mapping'].search([
            ('connection_id.name', '=', name), ('source_path', '=', old),
            ('field_name', '=', 'name'),
        ]).write({'source_path': new})
    Connection.search([
        ('name', '=', 'Decolecta'), ('base_url', '=', 'https://api.decolecta.com'),
        ('endpoint_ruc_full', '=', False),
    ]).write({'endpoint_ruc_full': '/v1/sunat/ruc/full?numero={doc}'})
    Connection.search([
        ('name', '=', 'ApiInti'), ('ubigeo_path', 'in', (False, '')),
    ]).write({'ubigeo_path': 'ubigeo'})
    companies = env['res.company'].search([])
    for name in ('apiperu.dev', 'ApiInti', 'Factiliza'):
        companies._l10n_pe_sync_default_mappings(name)
