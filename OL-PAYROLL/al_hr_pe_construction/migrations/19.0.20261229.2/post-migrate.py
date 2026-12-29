# -*- coding: utf-8 -*-
"""Código SUNAT de la bonificación nocturna de construcción civil.

BNOC es una regla propia de la base (paquete 2 de nómina, P4), creada sin
código: la boleta la mostraba en blanco y el .rem de la PLAME la omitía. La
tabla 22 le asigna el 0309, «Bonificación por turno nocturno». Solo se
completa si está vacío.
"""
from odoo import SUPERUSER_ID, api


def migrate(cr, version):
    env = api.Environment(cr, SUPERUSER_ID, {})
    env['hr.salary.rule'].with_context(active_test=False).search([
        ('struct_id', '=', env.ref('al_hr_pe_construction.construction_structure').id),
        ('code', '=', 'BNOC'),
        ('sunat_code', 'in', (False, '')),
    ])._l10n_pe_write_keep_audit({'sunat_code': '0309'})
