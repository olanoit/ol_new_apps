# -*- coding: utf-8 -*-
"""Caché en BD del padrón SUNAT (buenos contribuyentes / agentes de retención).

Antes de este modelo, cada apertura de un form de ``res.partner``
desencadenaba la descarga completa del ZIP (~5-50 MB) desde SUNAT
para verificar si el RUC estaba listado. A escala (cientos de
partners + varios usuarios) esto provocaba:

  * Saturación del ancho de banda de SUNAT (con bloqueos por abuso).
  * Latencia de varios segundos en cada form.open.
  * Re-trabajo masivo (el padrón cambia con frecuencia mensual).

Solución: descargar el padrón una vez al día mediante un
``ir.cron``, persistir los RUCs en este modelo y dejar las consultas
del partner como un simple ``search_count`` indexado (~ms).
"""
import logging

from odoo import api, fields, models

_logger = logging.getLogger(__name__)


class L10nPeSunatPadron(models.Model):
    _name = 'l10n_pe.sunat.padron'
    _description = 'Padrón SUNAT (buenos contribuyentes y agentes de retención)'
    _order = 'kind, vat'
    _rec_name = 'vat'

    kind = fields.Selection(
        [
            ('good_taxpayer', 'Buen contribuyente'),
            ('retention_agent', 'Agente de retención'),
        ],
        string='Tipo de padrón',
        required=True,
        index=True,
    )
    vat = fields.Char(
        string='RUC',
        required=True,
        index=True,
        size=11,
    )
    last_sync = fields.Datetime(
        string='Última sincronización',
        default=fields.Datetime.now,
        readonly=True,
    )

    # v19: _sql_constraints ya no se soporta (no-op silencioso).
    _uniq_kind_vat = models.Constraint(
        'UNIQUE(kind, vat)',
        'Ya existe una entrada para este RUC en este padrón.')

    # ------------------------------------------------------------------ #
    # Cron (botón «Ejecutar manualmente» del ir.cron)                      #
    # ------------------------------------------------------------------ #

    @api.model
    def _cron_sync_padron(self):
        """Llamado por el ``ir.cron`` diario. Sincroniza ambos padrones.

        Privado (``_``) para que no se pueda lanzar por RPC: descarga
        decenas de MB y recarga la caché con sudo().
        """
        # Import diferido — evita ciclo con services/__init__.py.
        from ..services import sunat_padron
        return sunat_padron.sync(self.env)

    # ------------------------------------------------------------------ #
    # Padrón reducido del RUC (tabla propia, fuera del ORM)                #
    # ------------------------------------------------------------------ #

    @api.model
    def _cron_sync_padron_reducido(self, force=False):
        """Una etapa por pasada: la acción planificada vuelve a correr
        enseguida mientras queden etapas (``_commit_progress``). Solo trabaja
        si alguna compañía tiene habilitada la conexión al padrón local."""
        from ..services import padron_reducido
        if not self.env['l10n_pe.api.connection'].sudo().with_context(active_test=False).search_count(
                [('engine', '=', 'padron_local'), ('enabled', '=', True)], limit=1):
            return
        Cron = self.env['ir.cron']
        try:
            remaining = padron_reducido.sync_step(self.env, force=force)
        except Exception as exc:  # noqa: BLE001 — se anota y se reintenta mañana
            self.env.cr.rollback()
            _logger.exception('Padrón reducido: la sincronización falló.')
            padron_reducido.reset(self.env, error=str(exc)[:500])
            Cron._commit_progress(remaining=0)
            return
        Cron._commit_progress(1, remaining=remaining)

