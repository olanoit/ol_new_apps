# -*- coding: utf-8 -*-
"""Paquete 10 de CREVAL, CR-84, criterio 8: la columna «Administra el
catálogo de partidas» de «Alcance por puesto» da y quita el permiso."""
from odoo.tests import tagged

from .common import AccrualCommon

CATALOG_FEATURE = 'al_construction_planner.group_planner_feature_partida_catalog'
CATALOG_ADMIN = 'al_construction_planner.group_planner_catalog_admin'


@tagged('post_install', '-at_install')
class TestPackage10Catalog(AccrualCommon):

    def test_scope_syncs_catalog_admin(self):
        admin_group = self.env.ref(CATALOG_ADMIN)
        # Sin la función, la columna no cambia permisos.
        self.scope_accountant.manage_catalog = True
        self.assertNotIn(self.accountant, admin_group.user_ids)
        self.env.ref('base.group_user').sudo()._apply_group(self.env.ref(CATALOG_FEATURE))
        self.scope_accountant.manage_catalog = False
        self.scope_accountant.manage_catalog = True
        self.assertIn(self.accountant, admin_group.user_ids)
        self.assertTrue(self.env['construction.partida'].with_user(self.accountant)
                        ._construction_is_admin())
        self.scope_accountant.manage_catalog = False
        self.assertNotIn(self.accountant, admin_group.user_ids)
        # Cambiar el puesto del empleado también sincroniza.
        self.scope_coordinator.manage_catalog = True
        self.assertIn(self.coordinator, admin_group.user_ids)
        employee = self.accountant.employee_ids[:1]
        employee.job_id = self.job_coordinator
        self.assertIn(self.accountant, admin_group.user_ids)
        employee.job_id = self.job_accountant
        self.assertNotIn(self.accountant, admin_group.user_ids)
