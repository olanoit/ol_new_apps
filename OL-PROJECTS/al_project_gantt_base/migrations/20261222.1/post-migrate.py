# -*- coding: utf-8 -*-
"""Paquete 20, CR-159: cada predecesora existente pasa a ser una dependencia
fin a comienzo sin desfase."""
from odoo import SUPERUSER_ID, api

from odoo.addons.al_project_gantt_base.hooks import create_missing_links


def migrate(cr, version):
    if version:
        create_missing_links(api.Environment(cr, SUPERUSER_ID, {}))
