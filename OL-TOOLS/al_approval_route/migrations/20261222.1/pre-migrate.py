# -*- coding: utf-8 -*-
"""Paquete 23 de CREVAL, CR-183: el tipo de cada aprobador que ya existe."""


def migrate(cr, version):
    cr.execute("""
        ALTER TABLE construction_approval_route_approver
        ADD COLUMN IF NOT EXISTS approver_type varchar""")
    cr.execute("""
        UPDATE construction_approval_route_approver
           SET approver_type = CASE WHEN group_id IS NULL THEN 'user' ELSE 'group' END
         WHERE approver_type IS NULL""")
