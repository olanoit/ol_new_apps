# -*- coding: utf-8 -*-
from . import models


def post_init_hook(env):
    """Tipos de pieza y etapas de las compañías que ya existen."""
    companies = env['res.company'].search([])
    env['construction.piece.type']._create_initial(companies)
    env['construction.request.stage']._sync(companies)
