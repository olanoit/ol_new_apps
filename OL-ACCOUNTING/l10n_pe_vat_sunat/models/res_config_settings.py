# -*- coding: utf-8 -*-
"""Ajustes globales de la consulta RUC/DNI.

La configuración de las APIs (URLs, tokens, mapeo) vive ahora en el
One2many ``l10n_pe_api_connection_ids`` de la compañía; aquí solo se
exponen los interruptores de activación y un acceso directo a la lista
de conexiones.
"""
from odoo import api, fields, models

from ..services import padron_reducido


class ResConfigSettings(models.TransientModel):
    _inherit = 'res.config.settings'

    l10n_pe_ruc_validation = fields.Boolean(
        string='Validación de RUC',
        related='company_id.l10n_pe_ruc_validation', readonly=False)
    l10n_pe_dni_validation = fields.Boolean(
        string='Validación de DNI',
        related='company_id.l10n_pe_dni_validation', readonly=False)
    l10n_pe_api_use_fallback = fields.Boolean(
        string='Usar fallback en cascada',
        related='company_id.l10n_pe_api_use_fallback', readonly=False)

    l10n_pe_padron_reducido_scope = fields.Selection(
        padron_reducido.SCOPES, string='Padrón reducido: alcance',
        config_parameter=padron_reducido.PARAM + 'scope', default=padron_reducido.DEFAULT_SCOPE,
        help="Qué se guarda del padrón reducido de SUNAT. Solo empresas: ~3 millones de RUC, "
             "~0,5 GB. Con personas: ~18 millones, ~2,3 GB, y el DNI de quien tiene RUC 10 "
             "también se consulta en la base.")
    l10n_pe_padron_reducido_status = fields.Char(
        string='Padrón reducido', compute='_compute_l10n_pe_padron_reducido_status')
    l10n_pe_padron_reducido_error = fields.Char(
        string='Error del padrón reducido', compute='_compute_l10n_pe_padron_reducido_status')

    l10n_pe_ruc_lookup_ready = fields.Boolean(
        string='Consulta de RUC lista', compute='_compute_l10n_pe_lookup_status')
    l10n_pe_dni_lookup_ready = fields.Boolean(
        string='Consulta de DNI lista', compute='_compute_l10n_pe_lookup_status')
    l10n_pe_lookup_missing_token = fields.Char(
        string='Conexiones sin token', compute='_compute_l10n_pe_lookup_status')

    @api.depends('company_id')
    def _compute_l10n_pe_lookup_status(self):
        for settings in self:
            company = settings.company_id
            settings.l10n_pe_ruc_lookup_ready = company._l10n_pe_lookup_ready('ruc')
            settings.l10n_pe_dni_lookup_ready = company._l10n_pe_lookup_ready('dni')
            missing = (company._l10n_pe_enabled_connections('ruc')
                       | company._l10n_pe_enabled_connections('dni')).filtered('missing_token')
            settings.l10n_pe_lookup_missing_token = ', '.join(missing.mapped('name'))

    @api.depends('company_id')
    def _compute_l10n_pe_padron_reducido_status(self):
        env = self.env
        rows = int(padron_reducido.get_param(env, 'rows', '0') or 0)
        stage = padron_reducido.get_param(env, 'stage')
        if rows:
            status = env._('%(rows)s RUC, publicado por SUNAT el %(version)s (%(scope)s).',
                           rows='{:,}'.format(rows).replace(',', ' '),
                           version=padron_reducido.get_param(env, 'version') or '—',
                           scope=dict(padron_reducido.SCOPES).get(
                               padron_reducido.get_param(env, 'loaded_scope'), '—'))
        else:
            status = env._('Aún no se ha descargado.')
        if stage:
            status += ' ' + env._('Sincronización en curso (etapa: %s).', stage)
        for settings in self:
            settings.l10n_pe_padron_reducido_status = status
            settings.l10n_pe_padron_reducido_error = padron_reducido.get_param(env, 'error')

    def set_values(self):
        previous = padron_reducido.get_scope(self.env)
        super().set_values()
        scope = padron_reducido.get_scope(self.env)
        if scope != previous:
            # Con personas, la conexión local también responde el DNI.
            self.env['l10n_pe.api.connection'].sudo().with_context(active_test=False).search(
                [('engine', '=', 'padron_local')]).write(
                {'document_type': 'both' if scope == 'all' else 'ruc'})
            self.env.ref('l10n_pe_vat_sunat.ir_cron_sync_padron_reducido')._trigger()

    def action_sync_padron_reducido(self):
        """Pide la sincronización ahora (la hace la acción planificada)."""
        self.env.ref('l10n_pe_vat_sunat.ir_cron_sync_padron_reducido')._trigger()
        return {
            'type': 'ir.actions.client',
            'tag': 'display_notification',
            'params': {
                'type': 'info',
                'message': self.env._('La descarga del padrón reducido empezó en segundo plano: '
                                      'tarda unos minutos.'),
            },
        }

    def action_open_pe_api_connections(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': self.env._('Conexiones de consulta RUC/DNI'),
            'res_model': 'l10n_pe.api.connection',
            'view_mode': 'list,form',
            'domain': [('company_id', '=', self.company_id.id)],
            'context': {'default_company_id': self.company_id.id},
        }
