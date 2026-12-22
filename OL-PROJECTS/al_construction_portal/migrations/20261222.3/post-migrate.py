# -*- coding: utf-8 -*-
"""Paquete 23, CR-182: el residente aprobador del portal pasa a la obra. La que
repite a la persona como residente y coordinador sigue operando."""
from odoo import SUPERUSER_ID, api


def migrate(cr, version):
    env = api.Environment(cr, SUPERUSER_ID, {
        'construction_responsibles_migration': True, 'construction_keep_repeated': True,
        'construction_resident_from_portal': True, 'tracking_disable': True,
        'active_test': False})
    for site in env['project.project'].search([
            ('is_construction_site', '=', True), ('construction_resident_id', '=', False),
            ('construction_portal_resident_id', '!=', False)]):
        site.construction_resident_id = site.construction_portal_resident_id
