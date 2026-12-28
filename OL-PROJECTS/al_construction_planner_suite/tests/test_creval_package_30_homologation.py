# -*- coding: utf-8 -*-
"""Paquete 30 de CREVAL, CR-226: la partida nueva se aprueba en dos tramos, en la
aplicación Aprobaciones. Presupuestador, jefe de presupuestos y gerente de
operaciones sin derechos de administrador."""
from odoo.exceptions import UserError
from odoo.tests import new_test_user, tagged

from .test_package10_catalog_sale import TestPackage10CatalogSale

NEW = 'Sardinel de concreto para base de tabique'


@tagged('post_install', '-at_install')
class TestCrevalPackage30Homologation(TestPackage10CatalogSale):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        env = cls.env
        groups = 'base.group_user,al_construction_planner.group_planner_plan_viewer'
        cls.chief = new_test_user(env, 'zz30_jefe', name='Jefe ZZ (test)', groups=groups)
        cls.manager = new_test_user(env, 'zz30_gerente', name='Gerente ZZ (test)', groups=groups)
        cls.company = env.company
        cls.company.write({
            'construction_approval_engine': 'approvals',
            'construction_budget_chief_id': cls.chief.id,
            'construction_default_operations_manager_id': cls.manager.id})
        Route = env['construction.approval.route']
        Route._construction_create_partida_routes(cls.company)
        cls.routes = Route.search([('company_id', '=', cls.company.id),
                                   ('document_type', '=', 'catalog_partida')], order='sequence')
        cls.order.user_id = cls.estimator
        # El nivel «Partida» de la plantilla de la compañía lleva la cuenta del
        # catálogo.
        template = cls.project.construction_level_template_id
        cls.company.construction_level_template_id = template
        template.line_ids.filtered(lambda line: line.role == 'space').write({
            'analytic_mode': 'catalog', 'construction_catalog_role': 'partida',
            'analytic_plan_id': env['account.analytic.plan'].create({
                'name': 'Partida ZZ30 (test)'}).id})
        cls.similar = env['construction.partida'].create({
            'name': 'Concreto simple menor (poyos, dados y sardineles)', 'uom_id': cls.und.id,
            'specialty_account_id': cls.arq.id})

    ROW = ['02.01', 'Arquitectura', 'Tabiquería', NEW, 'm2', 12, 36, None, None, None]

    def _as(self, user):
        self.env = self.env(user=user)

    def _propose(self, user=None):
        """El libro con el sardinel, propuesto por quien cotiza."""
        admin = self.env.user
        self._as(user or self.estimator)
        wizard = self._review([self.ROW])
        self._answer(wizard, {NEW: None})
        self._as(admin)
        return wizard, self.env['construction.partida'].search([('name', '=', NEW)])

    def _todo(self, partida):
        """Quién tiene una actividad por hacer en la solicitud."""
        return partida.construction_approval_id.activity_ids.user_id

    # Solo las pruebas de este archivo.
    test_book_with_catalog = None
    test_task_gets_catalog_and_item = None

    def test_cr226_two_steps(self):
        """Criterios 3, 4, 5, 8 y 9."""
        self.assertEqual(self.routes.approver_ids.mapped('document_role'),
                         ['budget_chief', 'operations_manager'])
        wizard, partida = self._propose()
        self.assertEqual(partida.state, 'proposed')
        self.assertEqual((partida.proposed_item, partida.proposed_qty,
                          partida.proposed_unit_cost), ('02.01', 12, 36))
        self.assertFalse(wizard.can_send)
        with self.assertRaises(UserError):
            wizard.action_import()
        self.assertEqual(self._todo(partida), self.chief)
        self.assertFalse(partida.with_user(self.manager).can_resolve)
        with self.assertRaises(UserError):
            partida.with_user(self.manager).action_approve()
        with self.assertRaises(UserError):
            partida.with_user(self.estimator).action_approve()
        # Quien aprueba lee todo en la ficha y ve las parecidas.
        seen = partida.with_user(self.chief)
        self.assertTrue(seen.can_resolve)
        self.assertIn('12.00', seen.proposed_amounts)
        self.assertIn('36.00', seen.proposed_amounts)
        self.assertIn(self.similar, seen.similar_ids)
        # Criterio 9: dos recordatorios, una actividad.
        for _time in range(2):
            wizard.with_user(self.estimator).action_homologation_remind()
        self.assertEqual(len(partida.construction_approval_id.activity_ids), 1)
        seen.action_approve()
        self.assertEqual(partida.state, 'proposed')
        self.assertTrue(partida.code.startswith('PROP-'))
        self.assertEqual(self._todo(partida), self.manager)
        self.assertEqual(partida._construction_pending_text(), 'Segunda aprobación')
        partida.with_user(self.manager).action_approve()
        self.assertEqual(partida.state, 'approved')
        self.assertTrue(partida.code.startswith('ARQ-'))
        self.assertTrue(partida.analytic_account_id)
        # El mismo libro pasa sin tocar la fila.
        self._as(self.estimator)
        self._send([self.ROW])
        self.assertEqual(self._line('02.01').construction_catalog_partida_id.id, partida.id)

    def test_cr226_merge(self):
        """Criterio 6: la fila conserva metrado y precio."""
        _wizard, partida = self._propose()
        request = partida.construction_approval_id
        self.similar.with_user(self.chief).with_context(
            construction_merge_from=partida.id).action_merge_here()
        # «Concreto simple menor» se mide en und: la fila sigue en m2 con su
        # variante.
        target = partida.merged_into_id
        self.assertEqual((partida.state, target.base_id, target.uom_id),
                         ('archived', self.similar, self.m2))
        self.assertIn(NEW, (target | self.similar).alias_ids.mapped('name'))
        self.assertNotEqual(request.request_status, 'pending')
        self._as(self.estimator)
        self._send([self.ROW])
        line = self._line('02.01')
        self.assertEqual((line.product_uom_qty, line.product_uom_id), (12, self.m2))

    def test_cr226_refuse_and_correct(self):
        _wizard, partida = self._propose()
        with self.assertRaises(UserError):
            partida.with_user(self.manager)._construction_correct({'name': 'Otro'})
        partida.with_user(self.chief)._construction_correct({'name': 'Sardinel de tabique'})
        self.assertIn(NEW, partida.alias_ids.mapped('name'))
        partida.with_user(self.chief).action_reject('Ya se cotiza dentro del tabique')
        self.assertEqual(partida.state, 'archived')
        self._as(self.estimator)
        wizard = self._review([self.ROW])
        self.assertEqual(wizard.homologation_count, 1)
        self.assertIn('Ya se cotiza dentro del tabique',
                      wizard.homologation_data()['rows'][0]['reason'])

    def test_cr226_unit_changed(self):
        """Punto 8: con otra unidad se retira y se homologa otra vez."""
        _wizard, partida = self._propose()
        self._as(self.estimator)
        wizard = self._review([[*self.ROW[:4], 'und', *self.ROW[5:]]])
        self.assertEqual(partida.state, 'archived')
        self.assertEqual(wizard.homologation_count, 1)

    def test_cr226_by_chief(self):
        """Criterio 7: propuesta por el jefe, le toca al gerente."""
        self.chief.group_ids += self.env.ref('sales_team.group_sale_salesman') \
            + self.env.ref('al_construction_planner.group_planner_plan_planner')
        self.order.user_id = self.chief
        _wizard, partida = self._propose(self.chief)
        self.assertEqual(self._todo(partida), self.manager)
        partida.with_user(self.manager).action_approve()
        self.assertEqual(partida.state, 'approved')

    def test_cr226_one_step(self):
        """Criterio 12: sin el tramo del gerente."""
        self.routes[-1].active = False
        _wizard, partida = self._propose()
        partida.with_user(self.chief).action_approve()
        self.assertEqual(partida.state, 'approved')

    def test_cr226_no_steps(self):
        """Encendido y sin tramos: entra aprobada."""
        self.routes.active = False
        wizard, partida = self._propose()
        self.assertEqual(partida.state, 'approved')
        self.assertTrue(wizard.can_send)

    def test_cr226_approval_off(self):
        """Criterio 11."""
        self.company.construction_catalog_approve_new = False
        wizard, partida = self._propose()
        self.assertEqual(partida.state, 'approved')
        self.assertTrue(wizard.can_send)

    def test_cr226_company_without_catalog(self):
        """Mobiliario: sin partidas en el catálogo nada se pregunta."""
        self.env['construction.partida'].search(
            [('company_id', '=', self.company.id)]).action_archive_partida()
        wizard = self._review([self.ROW])
        self.assertTrue(wizard.can_send, wizard.preview_html)
        self.assertFalse(wizard.homologation_count)
