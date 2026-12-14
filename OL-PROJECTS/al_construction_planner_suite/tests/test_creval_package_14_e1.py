# -*- coding: utf-8 -*-
"""Paquete 14 de CREVAL, entrega 1 · CR-118: solo las etapas del perfil de la
obra, sin las archivadas, en los filtros y los asistentes."""
from odoo.tests import new_test_user, tagged

from .test_package_116_stage1 import TestPackage116Stage1 as _Base


@tagged('post_install', '-at_install')
class TestCrevalPackage14Stages(_Base):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.site_plan = cls.env['construction.resource.plan'].create({'project_id': cls.site.id})
        cls.works_codes = set(cls.works.filtered('active').mapped('code'))
        cls.planner = new_test_user(
            cls.env, 'p14_planner', name='Planificación (test)',
            groups='al_construction_planner.group_planner_user')

    def _codes(self, tree):
        return {node['code'] for node in tree if node['leaf']}

    def test_filters_show_only_the_stages_of_the_site(self):
        plan = self.site_plan.with_user(self.planner)
        self.assertEqual(self._codes(plan.get_tree_filters()['stage_tree']), self.works_codes)
        self.assertEqual(self._codes(plan.get_tree_terms()['stage_tree']), self.works_codes)

    def test_archived_stage_is_not_offered(self):
        stage = self.ref('stage_works_finishing')
        stage.active = False
        tree = self.site_plan.get_tree_terms()['stage_tree']
        self.assertNotIn(stage.code, {node['code'] for node in tree})

    def test_wizard_stages_follow_the_plan(self):
        self.site_plan.state = 'approved'
        Wizard = self.env['construction.plan.reschedule.wizard'].with_user(self.planner)
        wizard = Wizard.with_context(default_plan_id=self.site_plan.id).create({'days': 3})
        leaves = wizard.stage_ids.filtered(lambda s: not s.is_group)
        self.assertEqual(set(leaves.mapped('code')), self.works_codes)
        self.assertTrue(wizard.move_tasks, 'con todas las etapas de la obra mueve las tareas')

    def test_all_stages_keeps_lines_of_archived_stages(self):
        """Con todas las casillas no se filtra: la línea de una etapa archivada
        sigue entrando al asistente."""
        stage = self.ref('stage_works_finishing')
        line = self.env['construction.resource.plan.line'].create({
            'plan_id': self.site_plan.id, 'resource_type': 'material',
            'product_id': self.p_screw.id, 'qty_planned': 1,
            'product_uom_id': self.unit.id, 'stage': stage.code})
        stage.active = False
        self.site_plan.state = 'approved'
        Wizard = self.env['construction.plan.reschedule.wizard']
        wizard = Wizard.with_context(default_plan_id=self.site_plan.id).create(
            {'whole_project': True})
        self.assertNotIn(stage, wizard.stage_ids)
        self.assertIn(line, wizard._get_selected_lines())
        wizard.stage_ids = wizard.stage_ids.filtered(lambda s: s.code == 'works_execution')
        self.assertNotIn(line, wizard._get_selected_lines())

    def test_without_site_uses_the_company_profile(self):
        Stage = self.env['construction.stage']
        self.env.company.construction_profile_id = self.works_profile
        self.assertEqual(set(Stage._offered_codes()), self.works_codes)
        self.assertEqual(Stage._default_code(), 'works_execution')
        # Cada obra sigue con el suyo.
        self.assertFalse(set(Stage._offered_codes(self.project)) & self.works_codes)

    def test_duplicate_row_message_uses_the_level_name(self):
        from odoo.addons.al_construction_planner.models import construction_space_stage as mod
        node = self._node('1.01.01 Muro', 3, self._node('1.01 Muros', 2, self._node('1', 1)))

        class Diagnostics:
            message_detail = 'Key (space_task_id, stage)=(%s, x) already exists.' % node.id
        self.assertEqual(mod._unique_message(self.env, Diagnostics),
                         'Cada partida tiene una sola fila por etapa.')


for _name in dir(_Base):
    if _name.startswith('test_') and callable(getattr(_Base, _name)) \
            and _name not in vars(TestCrevalPackage14Stages):
        setattr(TestCrevalPackage14Stages, _name, None)
del _Base
