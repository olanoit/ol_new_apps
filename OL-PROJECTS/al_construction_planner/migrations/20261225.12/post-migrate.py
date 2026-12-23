# -*- coding: utf-8 -*-
"""Paquete 26 de CREVAL, CR-201: «Quien registra un avance no lo valida» nace
encendida en los perfiles de construcción por partidas que ya existen. Se repite
para la base que instaló 20261225.2 antes de reconocer las plantillas antiguas.

Se reconocen por su plantilla de niveles, no por su código: tiene partida y no
se reparte en unidades (departamentos). Las plantillas creadas a mano antes del
«Subnivel de obra» usan los roles de mueble y módulo para las subpartidas."""
from odoo import SUPERUSER_ID, api


def migrate(cr, version):
    if not version:
        return
    env = api.Environment(cr, SUPERUSER_ID, {'active_test': False})

    def by_items(profile):
        roles = profile.level_template_id.line_ids.mapped('role')
        return 'space' in roles and 'unit' not in roles

    # En SQL: escribirlo con el ORM crearía ya las actividades, sin el portal
    # cargado; las crea la migración del portal o el siguiente avance.
    profiles = env['construction.vertical.profile'].search([]).filtered(by_items)
    if profiles:
        cr.execute("""UPDATE construction_vertical_profile
                         SET feature_progress_other_validator = TRUE WHERE id = ANY(%s)""",
                   (profiles.ids,))
        profiles.invalidate_recordset(['feature_progress_other_validator'])
