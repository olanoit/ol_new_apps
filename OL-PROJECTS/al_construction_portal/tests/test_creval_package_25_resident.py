# -*- coding: utf-8 -*-
"""Paquete 25 de CREVAL, CR-193: el residente del resumen de valorizaciones es
el del portal de la obra cuando existe. Datos ficticios."""
from odoo.tests import new_test_user, tagged
from odoo.tests.common import TransactionCase


@tagged('post_install', '-at_install')
class TestCrevalPackage25Resident(TransactionCase):

    def test_cr193_resident_from_portal(self):
        coordinator = new_test_user(self.env, 'coordinador_p25_portal', groups='base.group_user',
                                    name='ZZ Coordinador (test 25)')
        resident = new_test_user(self.env, 'residente_p25_portal', groups='base.group_user',
                                 name='ZZ Residente (test 25)')
        site = self.env['project.project'].create({
            'name': 'ZZ-RES Obra (test 25)', 'is_construction_site': True,
            'user_id': coordinator.id})
        without_portal = site.construction_executor_id or coordinator
        self.assertEqual(site._construction_site_resident(), without_portal)
        self.env['construction.portal.member'].create({
            'project_id': site.id, 'user_id': resident.id, 'role': 'resident',
            'is_default_approver': True})
        self.assertEqual(site._construction_site_resident(), resident)
