# -*- coding: utf-8 -*-
"""Paquete 10 de CREVAL, CR-84: catálogo de partidas con alias.

Datos de ejemplo del requerimiento [E]: Arquitectura (ARQ) › Tabiquería ›
«Tabique tipo 1» y «Tabique tipo 3» en m2, la variante en «und» y el alias
«Tabique acústico» del cliente ZZ. Un presupuestador y un administrador del
catálogo, ninguno con derechos de administrador."""
import io

from odoo.exceptions import AccessError, UserError
from odoo.tests import TransactionCase, new_test_user, tagged
from odoo.tools import BinaryBytes

FEATURE = 'al_construction_planner.group_planner_feature_partida_catalog'


class PartidaCatalogFixture:
    """Datos del catálogo para las pruebas de servidor y de pantalla."""

    @classmethod
    def _catalog_setup(cls):
        env = cls.env
        env.ref('base.group_user').sudo()._apply_group(env.ref(FEATURE))
        cls.company = env.company
        cls.company.construction_catalog_approve_new = True
        Plan = env['account.analytic.plan']
        cls.plan_specialty = Plan.create({'name': 'Especialidad ZZ (test)'})
        cls.plan_group = Plan.create({'name': 'Sub-especialidad ZZ (test)'})
        cls.plan_partida = Plan.create({'name': 'Partida ZZ (test)'})
        cls.template = env['construction.level.template'].create({
            'name': 'Catálogo ZZ (test)', 'line_ids': [
                (0, 0, {'sequence': 1, 'name': 'Especialidad', 'role': 'group',
                        'analytic_plan_id': cls.plan_specialty.id, 'analytic_mode': 'catalog',
                        'construction_catalog_role': 'specialty'}),
                (0, 0, {'sequence': 2, 'name': 'Sub-especialidad', 'role': 'group',
                        'analytic_plan_id': cls.plan_group.id, 'analytic_mode': 'mixed',
                        'construction_catalog_role': 'group'}),
                (0, 0, {'sequence': 3, 'name': 'Partida', 'role': 'space',
                        'analytic_plan_id': cls.plan_partida.id, 'analytic_mode': 'mixed',
                        'construction_catalog_role': 'partida'})]})
        cls.levels = cls.template.line_ids.sorted('sequence')
        cls.company.construction_level_template_id = cls.template
        Account = env['account.analytic.account']
        cls.arq = Account.create({'name': 'Arquitectura (test)', 'plan_id': cls.plan_specialty.id,
                                  'construction_prefix': 'ARQ'})
        cls.opp = Account.create({'name': 'Obras provisionales (test)',
                                  'plan_id': cls.plan_specialty.id, 'construction_prefix': 'OPP'})
        cls.m2 = env['uom.uom'].create({'name': 'm2 ZZ', 'relative_factor': 1.0})
        cls.und = env['uom.uom'].create({'name': 'und', 'relative_factor': 1.0})
        cls.pto = env['uom.uom'].create({'name': 'pto ZZ', 'relative_factor': 1.0,
                                         'relative_uom_id': cls.und.id})
        cls.mes = env['uom.uom'].create({'name': 'mes ZZ', 'relative_factor': 1.0})
        cls.customer = env['res.partner'].create({'name': 'Cliente ZZ (test)', 'is_company': True})
        Partida = env['construction.partida']
        cls.tabiqueria = env['construction.partida.group'].create(
            {'name': 'Tabiquería', 'specialty_account_id': cls.arq.id})
        cls.tipo1 = Partida.create({'name': 'Tabique tipo 1', 'uom_id': cls.m2.id,
                                    'specialty_account_id': cls.arq.id,
                                    'group_id': cls.tabiqueria.id})
        cls.tipo3 = Partida.create({'name': 'Tabique tipo 3', 'uom_id': cls.m2.id,
                                    'specialty_account_id': cls.arq.id,
                                    'group_id': cls.tabiqueria.id})
        env['construction.partida.alias'].create({
            'partida_id': cls.tipo3.id, 'name': 'Tabique acústico',
            'partner_id': cls.customer.id})
        grp = 'al_construction_planner.group_planner_'
        cls.estimator = new_test_user(env, 'zz_presupuestador', name='Presupuestador (test)',
                                      groups='base.group_user,%splan_viewer' % grp)
        cls.catalog_admin = new_test_user(env, 'zz_admin_catalogo', name='Catálogo (test)',
                                          groups='base.group_user,%scatalog_admin' % grp)


class PartidaCatalogCommon(PartidaCatalogFixture, TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls._catalog_setup()


@tagged('post_install', '-at_install')
class TestPartidaCatalog(PartidaCatalogCommon):

    def _partida_task(self, project, name, **values):
        """Tarea de partida con su especialidad y sub-especialidad."""
        Task = self.env['project.task']
        specialty = Task.create({'name': 'Arquitectura', 'project_id': project.id,
                                 'construction_level_line_id': self.levels[0].id})
        group = Task.create({'name': '1.01 Tabiquería', 'project_id': project.id,
                             'parent_id': specialty.id,
                             'construction_level_line_id': self.levels[1].id})
        return Task.create(dict(values, name=name, project_id=project.id, parent_id=group.id,
                                construction_level_line_id=self.levels[2].id))

    def test_codes_and_accounts(self):
        """Código del catálogo y cuenta analítica de cada partida aprobada."""
        self.assertEqual(self.tabiqueria.code, 'ARQ-S01')
        self.assertEqual((self.tipo1.code, self.tipo3.code), ('ARQ-0001', 'ARQ-0002'))
        self.assertEqual(self.tipo1.analytic_account_id.plan_id, self.plan_partida)
        self.assertEqual(self.tipo1.analytic_account_id.code, 'ARQ-0001')
        self.assertEqual(self.tabiqueria.analytic_account_id.plan_id, self.plan_group)
        # El código no cambia si la partida cambia de especialidad principal.
        self.tipo1.specialty_account_id = self.opp
        self.assertEqual(self.tipo1.code, 'ARQ-0001')
        # Renombrar la partida renombra su cuenta.
        self.tipo1.name = 'Tabique tipo 1 (drywall)'
        self.assertEqual(self.tipo1.analytic_account_id.name, 'Tabique tipo 1 (drywall)')

    def test_units_and_variants(self):
        """Criterio 12: «und» y «pto» van a la misma variante; m2 es la base."""
        variant = self.tipo1._construction_variant(self.und)
        self.assertEqual(variant.code, 'ARQ-0001-UND')
        self.assertEqual(variant.base_id, self.tipo1)
        self.assertEqual(self.tipo1._construction_variant(self.pto), variant)
        self.assertEqual(self.tipo1._construction_variant(self.m2), self.tipo1)
        Partida = self.env['construction.partida']
        self.assertEqual(Partida._construction_match('Tabique tipo 1', self.pto)[0], variant)
        self.assertEqual(len(self.tipo1.variant_ids), 1)

    def test_match_exact_alias_similar(self):
        """Criterios 6 y 13: por alias del cliente, parecida, y la partida es
        transversal (la sección del cliente no cambia la partida)."""
        Partida = self.env['construction.partida']
        self.assertEqual(Partida._construction_match('02.01 TABIQUE TIPO 1', self.m2),
                         (self.tipo1, 'exact'))
        self.assertEqual(Partida._construction_match('Tabique acústico', self.m2,
                                                     self.customer), (self.tipo3, 'alias'))
        self.assertEqual(Partida._construction_match('Tabique tipo uno', self.m2),
                         (self.tipo1, 'similar'))
        self.assertEqual(Partida._construction_match('Excavación masiva', self.m2)[1], 'none')
        self.assertEqual(Partida._construction_match(
            'Tabique tipo 1', self.m2, section='Obras provisionales')[0], self.tipo1)

    def test_proposal_approve(self):
        """Criterios 3, 5 y 8: la propuesta lleva código provisional, la
        resuelve quien administra el catálogo y al aprobarse toma el
        correlativo de Arquitectura y su cuenta."""
        Partida = self.env['construction.partida'].with_user(self.estimator)
        origin = self.env['project.project'].create({'name': 'ZZ-05 origen (test)',
                                                     'partner_id': self.customer.id})
        proposal = Partida._construction_propose({
            'name': 'Tabique acústico doble placa', 'uom_id': self.m2.id,
            'specialty_account_id': self.arq.id, 'group_id': self.tabiqueria.id},
            origin=origin)
        self.assertEqual(proposal.state, 'proposed')
        self.assertTrue(proposal.code.startswith('PROP-'))
        self.assertFalse(proposal.analytic_account_id)
        # Un segundo envío del mismo origen no crea otra.
        again = Partida._construction_propose({
            'name': 'Tabique acústico doble placa', 'uom_id': self.m2.id,
            'specialty_account_id': self.arq.id}, origin=origin)
        self.assertEqual(again, proposal)
        # Actividad para quien administra el catálogo y pendiente del Inicio.
        self.assertIn(self.catalog_admin, proposal.sudo().activity_ids.user_id)
        with self.assertRaises(AccessError):
            proposal.with_user(self.estimator).action_approve()
        proposal.with_user(self.catalog_admin).action_approve()
        self.assertEqual(proposal.state, 'approved')
        self.assertEqual(proposal.code, 'ARQ-0003')
        self.assertEqual(proposal.analytic_account_id.plan_id, self.plan_partida)
        self.assertFalse(proposal.sudo().activity_ids)

    def test_proposal_merge_and_reject(self):
        """Criterio 4: unir deja la propuesta como alias y mueve las tareas;
        rechazar archiva con motivo."""
        project = self.env['project.project'].create({
            'name': 'ZZ-05 (test)', 'is_construction_site': True,
            'construction_level_template_id': self.template.id})
        Partida = self.env['construction.partida'].with_user(self.estimator)
        proposal = Partida._construction_propose({
            'name': 'Tabique acústico doble placa', 'uom_id': self.m2.id,
            'specialty_account_id': self.arq.id})
        task = self._partida_task(project, '02.01 Tabique acústico doble placa',
                                  construction_partida_id=proposal.id)
        wizard = self.env['construction.partida.resolve.wizard'].with_user(
            self.catalog_admin).create({'kind': 'merge', 'partida_ids': [(6, 0, proposal.ids)],
                                        'target_id': self.tipo3.id})
        wizard.action_confirm()
        self.assertEqual(proposal.state, 'archived')
        self.assertEqual(proposal.merged_into_id, self.tipo3)
        self.assertEqual(task.construction_partida_id, self.tipo3)
        self.assertEqual(task.construction_analytic_account_id, self.tipo3.analytic_account_id)
        self.assertIn('Tabique acústico doble placa', self.tipo3.alias_ids.mapped('name'))
        other = Partida._construction_propose({'name': 'Muro cortina', 'uom_id': self.m2.id,
                                               'specialty_account_id': self.arq.id})
        with self.assertRaises(UserError):
            other.with_user(self.catalog_admin).action_reject('')
        other.with_user(self.catalog_admin).action_reject('Es una contrata, no una partida')
        self.assertEqual(other.state, 'archived')
        self.assertIn('Es una contrata', other.rejection_reason)

    def test_without_approval(self):
        """Criterio 11: con «Aprobar partidas nuevas» apagado entra aprobada
        con el correlativo y quien administra el catálogo recibe el aviso."""
        self.company.construction_catalog_approve_new = False
        partida = self.env['construction.partida'].with_user(self.estimator) \
            ._construction_propose({'name': 'Tabique acústico doble placa',
                                    'uom_id': self.m2.id, 'specialty_account_id': self.arq.id})
        self.assertEqual(partida.state, 'approved')
        self.assertEqual(partida.code, 'ARQ-0003')
        self.assertTrue(partida.analytic_account_id)
        self.assertIn(self.catalog_admin, partida.sudo().activity_ids.user_id)

    def test_task_uses_catalog_account(self):
        """CR-73, punto 7: con el nivel en «Mixto», la tarea con partida del
        catálogo usa su cuenta y no crea una por obra; sin partida, la crea."""
        project = self.env['project.project'].create({
            'name': 'ZZ-A (test)', 'is_construction_site': True,
            'construction_level_template_id': self.template.id})
        project._create_analytic_account()
        with_catalog = self._partida_task(project, '1.01.01 Tabique tipo 1',
                                          construction_partida_id=self.tipo1.id,
                                          construction_item='1.01.01')
        self.assertEqual(with_catalog.construction_analytic_account_id,
                         self.tipo1.analytic_account_id)
        self.assertFalse(with_catalog.construction_analytic_own)
        own = self._partida_task(project, '1.01.02 Partida de la obra')
        self.assertTrue(own.construction_analytic_own)
        self.assertNotEqual(own.construction_analytic_account_id, self.tipo1.analytic_account_id)

    def test_pending_and_menu(self):
        """La propuesta aparece en los pendientes de quien administra el
        catálogo; sin la función, el menú no aparece."""
        self.env['construction.partida'].with_user(self.estimator)._construction_propose(
            {'name': 'Muro cortina', 'uom_id': self.m2.id, 'specialty_account_id': self.arq.id})
        keys = [d[0] for d in self.env['construction.planner.home']
                ._pending_definitions(self.env.cr.now().date())]
        self.assertIn('catalog_proposals', keys)
        internal = self.env.ref('base.group_user').sudo()
        internal._remove_group(self.env.ref(FEATURE))
        self.env.ref(FEATURE).sudo().user_ids = [(5, 0, 0)]
        self.env.transaction.invalidate_ormcache()
        keys = [d[0] for d in self.env['construction.planner.home']
                ._pending_definitions(self.env.cr.now().date())]
        self.assertNotIn('catalog_proposals', keys)

    def test_import_catalog(self):
        """«Importar catálogo»: partidas, variante y alias por cliente."""
        from openpyxl import Workbook
        workbook = Workbook()
        sheet = workbook.active
        sheet.title = 'Partidas'
        sheet.append(['Código', 'Partida', 'Und', 'Especialidad', 'Sub-especialidad',
                      'Partida base', 'Alias · Cliente ZZ (test)'])
        sheet.append(['OPP-0001', 'Andamios y escaleras', 'und', 'OPP', 'Andamiaje',
                      None, 'Andamio metálico; Escaleras de obra'])
        sheet.append([None, 'Andamios y escaleras (mes)', 'mes ZZ', None, None, 'OPP-0001',
                      None])
        sheet.append([None, 'Partida sin unidad', 'litros ZZ', 'OPP', None, None, None])
        alias = workbook.create_sheet('Alias')
        alias.append(['Partida', 'Alias', 'Cliente', 'Código del cliente'])
        alias.append(['ARQ-0001', 'Tabique liviano', 'Todos', None])
        stream = io.BytesIO()
        workbook.save(stream)
        wizard = self.env['construction.partida.import.wizard'].with_user(
            self.catalog_admin).create({'file': BinaryBytes(stream.getvalue()),
                                        'filename': 'catalogo.xlsx'})
        wizard.action_import()
        Partida = self.env['construction.partida']
        andamios = Partida.search([('code', '=', 'OPP-0001')])
        self.assertEqual(andamios.group_id.code, 'OPP-S01')
        self.assertEqual(sorted(andamios.alias_ids.mapped('name')),
                         ['Andamio metálico', 'Escaleras de obra'])
        self.assertEqual(andamios.alias_ids.partner_id, self.customer)
        self.assertEqual(andamios.variant_ids.code, 'OPP-0001-MESZZ')
        self.assertIn('Tabique liviano', self.tipo1.alias_ids.mapped('name'))
        self.assertIn('litros ZZ', wizard.result_html)
        with self.assertRaises(UserError):
            self.env['construction.partida.import.wizard'].with_user(self.estimator).create(
                {'file': BinaryBytes(stream.getvalue())}).action_import()

    def test_variant_suffix_from_unit_alias(self):
        """El sufijo de la variante es la equivalencia más corta de la unidad
        («Unidades» escrita «und» → UND)."""
        units = self.env['uom.uom'].create({'name': 'Unidades ZZ', 'relative_factor': 1.0})
        for name in ('UNID', 'und'):
            self.env['construction.uom.alias'].create({'name': name, 'uom_id': units.id})
        self.assertEqual(self.tipo3._construction_variant(units).code, 'ARQ-0002-UND')

    def test_audit_item_prefix_reject_and_import(self):
        """Revisión del 30-nov: un número suelto es parte del nombre; tras un
        rechazo, el reenvío propone de nuevo; la importación no revive una
        partida archivada ni cambia el estado de una propuesta."""
        from odoo.addons.al_construction_planner.models.construction_partida import (
            normalize_name)
        self.assertNotEqual(normalize_name('2 capas de impermeabilizante'),
                            normalize_name('3 capas de impermeabilizante'))
        self.assertEqual(normalize_name('02.01 Tabique tipo 1'), 'tabique tipo 1')
        self.assertEqual(normalize_name('3) Tabique tipo 1'), 'tabique tipo 1')
        Partida = self.env['construction.partida'].with_user(self.estimator)
        origin = self.env['project.project'].create({'name': 'ZZ-06 origen (test)'})
        values = {'name': 'Muro cortina', 'uom_id': self.m2.id,
                  'specialty_account_id': self.arq.id}
        first = Partida._construction_propose(dict(values), origin=origin)
        first.with_user(self.catalog_admin).action_reject('No es una partida')
        second = Partida._construction_propose(dict(values), origin=origin)
        self.assertNotEqual(second, first)
        self.assertEqual(second.state, 'proposed')
        from openpyxl import Workbook
        workbook = Workbook()
        sheet = workbook.active
        sheet.title = 'Partidas'
        sheet.append(['Partida', 'Und', 'Especialidad'])
        sheet.append(['Muro cortina', self.m2.name, 'ARQ'])
        stream = io.BytesIO()
        workbook.save(stream)
        self.env['construction.partida.import.wizard'].with_user(self.catalog_admin).create(
            {'file': BinaryBytes(stream.getvalue())}).action_import()
        self.assertEqual(first.state, 'archived')
        self.assertEqual(second.state, 'proposed')
        self.assertTrue(second.code.startswith('PROP-'))

    def test_audit_project_mode_keeps_own_account(self):
        """Revisión del 30-nov: con el nivel en «Por obra», una tarea con
        partida del catálogo sigue teniendo su cuenta por obra."""
        self.levels[2].analytic_mode = 'project'
        project = self.env['project.project'].create({
            'name': 'ZZ-C (test)', 'is_construction_site': True,
            'construction_level_template_id': self.template.id})
        project._create_analytic_account()
        task = self._partida_task(project, '1.01.01 Tabique tipo 1',
                                  construction_partida_id=self.tipo1.id)
        self.assertTrue(task.construction_analytic_account_id)
        self.assertTrue(task.construction_analytic_own)
