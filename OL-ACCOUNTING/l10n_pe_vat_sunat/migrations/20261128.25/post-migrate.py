# -*- coding: utf-8 -*-
"""Consulta más robusta:

- La consulta en cascada pasa a estar activa por defecto (si la conexión
  principal no está disponible se consulta la siguiente); se activa también
  en las compañías ya creadas, donde venía apagada.
- Nueva conexión «Padrón SUNAT (local)» al final de la cascada: la copia
  diaria del padrón reducido del RUC en la base. La primera descarga la hace
  la acción planificada.
- Dos API más, deshabilitadas hasta poner su token: ApiInti y Factiliza
  (100 consultas al mes gratis cada una).
"""
from odoo import SUPERUSER_ID, api


def migrate(cr, version):
    env = api.Environment(cr, SUPERUSER_ID, {})
    companies = env['res.company'].with_context(active_test=False).search([])
    companies.filtered(lambda c: not c.l10n_pe_api_use_fallback).write({'l10n_pe_api_use_fallback': True})
    # Solo donde ya hay conexiones: las demás reciben todas al sembrarse.
    with_connections = companies.filtered('l10n_pe_api_connection_ids')
    for name in ('ApiInti', 'Factiliza', 'Padrón SUNAT (local)'):
        with_connections._l10n_pe_ensure_connection(name)
    env.ref('l10n_pe_vat_sunat.ir_cron_sync_padron_reducido')._trigger()
