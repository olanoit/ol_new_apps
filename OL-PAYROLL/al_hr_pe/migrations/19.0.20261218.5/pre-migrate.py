# -*- coding: utf-8 -*-
"""Paquete 2 de nómina (AC-03): crea la columna del estado de la regla antes
de cargar el módulo.

Si la crea Odoo, calcula el campo en todas las reglas y les pone «Modificada
por» OdooBot con la fecha de la actualización, y se pierde quién editó cada
fórmula. Con la columna ya creada, el estado se calcula solo en las reglas a
las que se registra la fórmula del módulo, y esa escritura conserva quién y
cuándo.
"""
from odoo.tools import SQL


def migrate(cr, version):
    cr.execute(SQL(
        "ALTER TABLE hr_salary_rule ADD COLUMN IF NOT EXISTS l10n_pe_module_state VARCHAR"))
