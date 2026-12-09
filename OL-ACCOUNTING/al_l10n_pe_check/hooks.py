# -*- coding: utf-8 -*-
"""Diarios y cuentas de cheques en las compañías que ya tienen el plan
peruano (las nuevas los reciben con la plantilla)."""


# El nativo traduce «Issuer Vat» como «CUIT del Emisor» (Argentina). Se fija
# la etiqueta peruana en español de Perú; i18n/es_PE.po hace lo mismo al
# recargar las traducciones con sobrescritura.
ISSUER_VAT_LABEL = 'RUC/DNI del emisor'
ISSUER_VAT_FIELDS = (('l10n_latam.check', 'issuer_vat'),
                     ('l10n_latam.payment.register.check', 'issuer_vat'))


def _set_peruvian_labels(env):
    if not env['res.lang']._lang_get('es_PE'):
        return
    for model, name in ISSUER_VAT_FIELDS:
        field = env['ir.model.fields']._get(model, name)
        if field:
            field.with_context(lang='es_PE').field_description = ISSUER_VAT_LABEL


def post_init_hook(env):
    env['res.company'].search([('chart_template', '=', 'pe')])._l10n_pe_check_setup()
    _set_peruvian_labels(env)
