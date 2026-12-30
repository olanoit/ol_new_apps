# -*- coding: utf-8 -*-
"""Quita la restricción «usuario o grupo», reemplazada por `one_approver`.

Odoo elimina las restricciones que ya no existen al terminar toda la
actualización. Una base que pasa de golpe a los paquetes 23 y 30 de CREVAL
crea antes rutas por responsable del documento, que la antigua no admite."""


def migrate(cr, version):
    cr.execute("""
        ALTER TABLE construction_approval_route_approver
        DROP CONSTRAINT IF EXISTS construction_approval_route_approver_user_or_group""")
