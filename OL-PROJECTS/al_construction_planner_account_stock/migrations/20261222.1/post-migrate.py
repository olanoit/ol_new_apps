# -*- coding: utf-8 -*-
"""Paquete 23 de CREVAL (CR-182): el responsable se llama «Coordinador de
obra» en todas las pantallas. La regla es editable (noupdate): su nombre solo
se cambia si sigue como lo creó el módulo."""


def migrate(cr, version):
    cr.execute("""
        UPDATE tier_definition definition
           SET name = REPLACE(definition.name::text, 'coordinador de la obra',
                              'coordinador de obra')::jsonb
          FROM ir_model_data data
         WHERE data.module = 'al_construction_planner_account_stock'
           AND data.name = 'tier_consumption_coordinator'
           AND data.res_id = definition.id
           AND definition.name::text LIKE '%%coordinador de la obra%%'
    """)
