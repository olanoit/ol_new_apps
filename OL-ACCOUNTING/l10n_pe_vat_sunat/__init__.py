# -*- coding: utf-8 -*-

from . import models


def post_init_hook(env):
    """Siembra las conexiones por defecto en las compañías peruanas."""
    companies = env['res.company'].search([])
    companies._l10n_pe_seed_default_connections()
    for company in companies:
        company._l10n_pe_enable_validation()


def uninstall_hook(env):
    """El padrón reducido vive en tablas propias, fuera del ORM."""
    from .services import padron_reducido
    padron_reducido.drop_all(env)
