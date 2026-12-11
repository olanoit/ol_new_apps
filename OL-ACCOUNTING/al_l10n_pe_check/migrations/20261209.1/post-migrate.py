# -*- coding: utf-8 -*-
"""El documento del emisor se llamaba «CUIT del Emisor» (traducción argentina
del nativo): se fija «RUC/DNI del emisor» en español de Perú."""
from odoo import SUPERUSER_ID, api

from odoo.addons.al_l10n_pe_check.hooks import _set_peruvian_labels


def migrate(cr, version):
    _set_peruvian_labels(api.Environment(cr, SUPERUSER_ID, {}))
