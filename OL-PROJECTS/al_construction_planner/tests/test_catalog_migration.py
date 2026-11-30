# -*- coding: utf-8 -*-
"""Paquete 10 de CREVAL, CR-73: paso de la analítica de los niveles al
catálogo, con dos obras ZZ cuyos presupuestos numeran distinto las mismas
partidas (los [V] del requerimiento con nombres de ejemplo) y un usuario del
grupo de configuración sin derechos de administrador."""
from odoo import Command
from odoo.exceptions import UserError
from odoo.tests import HttpCase, TransactionCase, new_test_user, tagged

from .test_partida_catalog import PartidaCatalogFixture


class MigrationFixture(PartidaCatalogFixture):
    """Dos obras ZZ con cuentas por obra en los niveles 2 y 3."""

    @classmethod
    def _migration_setup(cls):
        cls._catalog_setup()
        env = cls.env
        # Los niveles 2 y 3 están en «Por obra», como en la base de CREVAL.
        cls.levels[1].analytic_mode = 'project'
        cls.levels[2].analytic_mode = 'project'
        cls.config_user = new_test_user(
            env, 'zz_config_catalogo', name='Configuración (test)',
            groups='base.group_user,al_construction_planner.group_planner_manager')
        Recipe = env['construction.execution.template']
        cls.recipe_und = Recipe.create({'code': 'ZZ-R1', 'name': 'Andamio und (test)',
                                        'uom_id': cls.und.id})
        cls.recipe_mes = Recipe.create({'code': 'ZZ-R2', 'name': 'Andamio mes (test)',
                                        'uom_id': cls.mes.id})
        cls.recipe_m2 = Recipe.create({'code': 'ZZ-R3', 'name': 'Muro m2 (test)',
                                       'uom_id': cls.m2.id})
        cls.partner_a = env['res.partner'].create({'name': 'Cliente A (test)',
                                                   'is_company': True})
        cls.site_a, cls.tasks_a = cls._site('ZZ-A (test)', cls.partner_a, cls.arq,
                                            '1.01 Arquitectura (detalles)', [
                                                ('1.01.01 Andamios y escaleras', cls.recipe_und),
                                                ('1.01.02 Muro de ladrillo KK 18 huecos soga',
                                                 cls.recipe_m2)])
        cls.site_b, cls.tasks_b = cls._site('ZZ-B (test)', cls.customer, cls.opp,
                                            '1.01 Obras provisionales y SSOMA', [
                                                ('2.0105 Andamios y escaleras', cls.recipe_mes),
                                                ('2.0106 Muro de ladrillo KK 18 huecos cabeza',
                                                 cls.recipe_m2)])

    @classmethod
    def _site(cls, name, partner, specialty_account, group_name, partidas):
        project = cls.env['project.project'].create({
            'name': name, 'is_construction_site': True, 'partner_id': partner.id,
            'construction_level_template_id': cls.template.id})
        project._create_analytic_account()
        Task = cls.env['project.task']
        specialty = Task.create({'name': specialty_account.name, 'project_id': project.id,
                                 'construction_level_line_id': cls.levels[0].id,
                                 'construction_analytic_account_id': specialty_account.id})
        group = Task.create({'name': group_name, 'project_id': project.id,
                             'parent_id': specialty.id,
                             'construction_level_line_id': cls.levels[1].id})
        tasks = Task
        for task_name, recipe in partidas:
            tasks |= Task.create({'name': task_name, 'project_id': project.id,
                                  'parent_id': group.id,
                                  'construction_level_line_id': cls.levels[2].id,
                                  'construction_execution_template_id': recipe.id})
        return project, tasks



@tagged('post_install', '-at_install')
class TestCatalogMigration(MigrationFixture, TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls._migration_setup()

    def _wizard(self):
        action = self.template.with_user(self.config_user).action_construction_catalog_migration()
        return self.env[action['res_model']].with_user(self.config_user).browse(action['res_id'])

    def _posted_entry(self, task):
        """Asiento contabilizado con la clave combinada obra, especialidad,
        sub-especialidad y partida."""
        accounts = task.project_id.account_id | task._construction_path_accounts()
        key = ','.join(str(a) for a in accounts.ids)
        Account = self.env['account.account']
        expense = Account.search([('account_type', '=', 'expense'),
                                  ('company_ids', 'in', self.company.id)], limit=1) or \
            Account.create({'code': '6391999', 'name': 'Gasto ZZ (test)', 'account_type': 'expense'})
        other = Account.search([('account_type', '=', 'liability_current'),
                                ('company_ids', 'in', self.company.id)], limit=1)
        journal = self.env['account.journal'].search([('type', '=', 'general'),
                                                      ('company_id', '=', self.company.id)],
                                                     limit=1)
        move = self.env['account.move'].create({
            'move_type': 'entry', 'journal_id': journal.id, 'line_ids': [
                Command.create({'name': 'Costo (test)', 'account_id': expense.id, 'debit': 500.0,
                                'analytic_distribution': {key: 100}}),
                Command.create({'name': 'Contrapartida (test)', 'account_id': other.id,
                                'credit': 500.0})]})
        move.action_post()
        return move

    def test_groups_and_apply(self):
        andamio_a, muro_a = self.tasks_a
        andamio_b, muro_b = self.tasks_b
        old_account = andamio_a.construction_analytic_account_id
        self.assertTrue(andamio_a.construction_analytic_own)
        move = self._posted_entry(andamio_a)
        move_name = move.name
        analytic_total = sum(move.line_ids.analytic_line_ids.mapped('amount'))
        # Una tarea activa fuera del paso (otra plantilla) usa la cuenta.
        other_template = self.env['construction.level.template'].create({
            'name': 'Otra plantilla (test)', 'line_ids': [
                (0, 0, {'sequence': 1, 'name': 'Partida', 'role': 'space'})]})
        other = self.env['project.project'].create({'name': 'Otra (test)'})
        other.construction_level_template_id = other_template
        outside = self.env['project.task'].create({'name': 'Fuera del paso (test)',
                                                   'project_id': other.id})
        outside.construction_analytic_account_id = old_account
        self.assertEqual(self.env['project.task'].sudo().search_count(
            [('construction_analytic_account_id', '=', old_account.id)]), 2)
        wizard = self._wizard()
        partida_rows = wizard.level_ids.filtered(lambda r: r.catalog_role == 'partida')
        self.assertEqual(partida_rows.account_count, 4)
        wizard.action_next()
        groups = wizard.group_ids.filtered(lambda g: g.role == 'partida')
        # Criterio 9: mismo nombre en «und» y en «mes»: dos grupos.
        andamios = groups.filtered(lambda g: g.name == 'Andamios y escaleras')
        self.assertEqual(len(andamios), 2)
        # Criterio 3: los muros difieren en una palabra: «Parecido», por revisar.
        muros = groups.filtered(lambda g: g.match == 'similar')
        self.assertEqual(len(muros), 1)
        self.assertEqual(len(muros.member_ids), 2)
        # Criterio 2: mismo ítem 1.01, sub-especialidades distintas.
        subs = wizard.group_ids.filtered(lambda g: g.role == 'group')
        self.assertEqual(len(subs), 2)
        wizard.action_next()
        with self.assertRaises(UserError):
            wizard.action_apply()
        # Criterio 6: la vista previa no escribe nada.
        Account = self.env['account.analytic.account'].with_context(active_test=False)
        before = Account.search_count([])
        wizard.action_preview_excel()
        self.assertTrue(wizard.preview_file)
        self.assertEqual(Account.search_count([]), before)
        muros.action_confirm()
        # Criterio 8: la especialidad principal la elige el grupo.
        andamios.write({'specialty_account_id': self.opp.id})
        wizard.action_apply()
        # Criterio 1: una sola partida base, cada tarea con su ítem.
        Partida = self.env['construction.partida']
        base = Partida.search([('name', '=', 'Andamios y escaleras'), ('base_id', '=', False)])
        self.assertEqual(len(base), 1)
        self.assertTrue(base.code.startswith('OPP-'))
        variant = (andamio_a | andamio_b).construction_partida_id - base
        self.assertEqual(variant.base_id, base)
        self.assertTrue(variant.code.startswith(base.code + '-'))
        self.assertEqual(andamio_a.construction_item, '1.01.01')
        self.assertEqual(andamio_b.construction_item, '2.0105')
        self.assertEqual(andamio_a.name, '1.01.01 Andamios y escaleras')
        self.assertEqual(andamio_a.construction_analytic_account_id,
                         andamio_a.construction_partida_id.analytic_account_id)
        # La tarea conserva la especialidad de su obra (criterio 8).
        self.assertEqual(andamio_a.parent_id.parent_id.construction_analytic_account_id,
                         self.arq)
        # Parecidas: una partida y el otro nombre como alias del cliente.
        self.assertEqual(muro_a.construction_partida_id, muro_b.construction_partida_id)
        alias = muro_a.construction_partida_id.alias_ids
        self.assertEqual(len(alias), 1)
        self.assertEqual(alias.origin, 'migration')
        # Criterios 4 y 5: importes, número del asiento y clave combinada.
        self.assertEqual(move.name, move_name)
        self.assertEqual(move.state, 'posted')
        self.assertAlmostEqual(sum(move.line_ids.analytic_line_ids.mapped('amount')),
                               analytic_total, places=2)
        key = list(move.line_ids.filtered('analytic_distribution').analytic_distribution)[0]
        ids = {int(i) for i in key.split(',')}
        self.assertIn(self.site_a.account_id.id, ids)
        self.assertIn(self.arq.id, ids)
        self.assertIn(andamio_a.construction_partida_id.analytic_account_id.id, ids)
        self.assertIn(andamio_a.parent_id.construction_analytic_account_id.id, ids)
        self.assertNotIn(old_account.id, ids)
        # La cuenta que sigue usando una tarea fuera del paso no se archiva.
        self.assertTrue(old_account.active)
        self.assertEqual(outside.construction_analytic_account_id, old_account)
        # Las demás cuentas por obra de la partida quedan archivadas.
        self.assertFalse(muro_b.parent_id.construction_analytic_own)

    def test_audit_existing_partida_in_other_unit(self):
        """Revisión del 30-nov: con la partida ya en el catálogo (importada
        antes del paso) en otra unidad, el grupo crea su variante y no asigna
        las tareas a la base con la unidad equivocada."""
        base = self.env['construction.partida'].create({
            'name': 'Andamios y escaleras', 'uom_id': self.und.id,
            'specialty_account_id': self.opp.id})
        wizard = self._wizard()
        wizard.action_next()
        wizard.group_ids.filtered(lambda g: g.state == 'review').action_confirm()
        wizard.action_next()
        wizard.action_apply()
        andamio_a, andamio_b = self.tasks_a[0], self.tasks_b[0]
        self.assertEqual(andamio_a.construction_partida_id, base)
        variant = andamio_b.construction_partida_id
        self.assertEqual(variant.base_id, base)
        self.assertEqual(variant.uom_id, self.mes)

    def test_requires_prefix_and_feature(self):
        self.arq.construction_prefix = False
        wizard = self._wizard()
        wizard.action_next()
        wizard.group_ids.write({'state': 'confirmed', 'specialty_account_id': self.arq.id})
        wizard.action_next()
        with self.assertRaises(UserError):
            wizard.action_apply()
        # Sin la función, el asistente no abre (criterio 10).
        self.env.ref('base.group_user').sudo()._remove_group(self.env.ref(
            'al_construction_planner.group_planner_feature_partida_catalog'))
        with self.assertRaises(UserError):
            self.template.with_user(self.config_user).action_construction_catalog_migration()


@tagged('post_install', '-at_install')
class TestPackage10Tours(MigrationFixture, HttpCase):
    """Pruebas de pantalla del catálogo y del paso al catálogo, con usuarios
    sin derechos de administrador."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls._migration_setup()
        grp = 'al_construction_planner.group_planner_'
        cls.config_user.write({'group_ids': [(4, cls.env.ref(grp + 'catalog_admin').id)]})

    def test_tour_catalog(self):
        self.env['construction.partida'].with_user(self.config_user)._construction_propose(
            {'name': 'Tabique acústico doble placa', 'uom_id': self.m2.id,
             'specialty_account_id': self.arq.id, 'group_id': self.tabiqueria.id})
        self.start_tour('/odoo/action-al_construction_planner.action_construction_partida',
                        'al_construction_partida_catalog', login='zz_config_catalogo')

    def test_tour_migration(self):
        self.start_tour('/odoo/action-al_construction_planner.action_construction_level_template/%s'
                        % self.template.id, 'al_construction_catalog_migration',
                        login='zz_config_catalogo')
        self.assertTrue(self.tasks_a[0].construction_partida_id)
