# -*- coding: utf-8 -*-
"""Paquete 1.28, entrega 4: «Plan» con traducción propia (M128-10), asistente
con ambientes ya en una orden (M128-11), textos de la vista de trabajo y de
Manufactura (M128-12) y carga del Inicio (M128-13).

Obra de test_stage_chain_v110 con el árbol de 1.27 (jefatura de proyectos y
jefe de planta; sin administrador)."""
from datetime import timedelta
from unittest.mock import patch

from odoo import fields
from odoo.tests import tagged
from odoo.tools.translate import CodeTranslations

from odoo.addons.al_construction_planner.models.common import PLAN_FORCE

from .test_package_127_e1 import M, TestPackage127Tree

REQUEST = 'construction.manufacturing.request'


@tagged('post_install', '-at_install')
class TestPackage128Delivery4(TestPackage127Tree):

    def _wizard(self, tasks):
        return self.env['construction.plan.production.wizard'].with_user(
            self.project_head).with_context(
            default_plan_id=self.plan.id, construction_selection_task_ids=tasks.ids).create({})

    # ------------------------------------------------------------------
    # M128-10
    # ------------------------------------------------------------------
    def test_plan_label_has_its_own_translation(self):
        translations = CodeTranslations()
        for lang in ('es_PE', 'es_419', 'es_ES'):
            translations._load_web_translations(M[:-1], lang)
            messages = translations.web_translations[(M[:-1], lang)]['messages']
            self.assertIn({'id': 'Plan', 'string': 'Plan'}, [dict(m) for m in messages], lang)

    # ------------------------------------------------------------------
    # M128-11
    # ------------------------------------------------------------------
    def test_wizard_with_everything_in_an_order(self):
        request, _wizard = self._request(self.floor)
        wizard = self._wizard(self.floor)
        self.assertFalse(wizard.line_ids)
        self.assertTrue(wizard.nothing_new)
        self.assertTrue(wizard.busy_production_ids)
        spaces = request.space_task_ids
        self.assertIn('Los %s ambientes elegidos ya están en una orden de fabricación'
                      % len(spaces), wizard.note)
        for production in wizard.busy_production_ids:
            self.assertIn(production.name, wizard.note)
        action = wizard.action_view_busy_orders()
        self.assertEqual(action['domain'], [('id', 'in', wizard.busy_production_ids.ids)])
        # El botón real solo se ve con líneas; sin ellas queda el deshabilitado.
        arch = wizard.get_view(view_type='form')['arch']
        self.assertIn('o_cp_create_disabled', arch)

    def test_wizard_labels_carry_the_apartment(self):
        space = self._space('Dpto 301')
        label = space.with_context(construction_space_label=True).display_name
        self.assertTrue(label.startswith('Dpto 301 · %s' % space.name), label)
        self.assertEqual(label, self._wizard(self.floor)._space_label(space))
        self.assertEqual(space.display_name, space.name)

    def test_resource_tree_marks_spaces_in_an_order(self):
        request, _wizard = self._request(self.floor)
        plan = self.plan.with_user(self.project_head)
        apartment = self._space('Dpto 301').construction_apartment_task_id
        nodes = plan.get_tree_nodes(str(apartment.id))
        marked = {node['task_id'] for node in nodes if 'En OF' in node.get('marks', [])}
        self.assertEqual(marked, set((request.space_task_ids & apartment.child_ids).ids))
        summary = plan.get_selection_summary([str(self.floor.id)])
        self.assertIn('%s ya en OF' % len(request.space_task_ids), summary['marks_text'])

    # ------------------------------------------------------------------
    # M128-12
    # ------------------------------------------------------------------
    def test_need_in_the_past_says_late(self):
        request, _wizard = self._request(self.floor)
        past = fields.Date.context_today(request) - timedelta(days=3)
        with patch.object(type(self.env[REQUEST]), '_needed_date', lambda self: past):
            meta = request.with_user(self.manager).get_work_data()['header']['meta']
        self.assertIn('Atrasado 3 días', [item[2] for item in meta if len(item) > 2])

    def test_single_type_is_not_repeated(self):
        request, _wizard = self._request(self.floor)
        tree = request.with_user(self.manager).get_work_data()['tree']
        apartment = next(n for n in tree if n['name'] == 'Dpto 302')
        children = [n for n in tree if n['parent'] == apartment['key']]
        self.assertEqual(len(children), 1)
        self.assertTrue(children[0]['space'])
        self.assertTrue(children[0]['sub'].startswith('modelo '))

    def test_read_only_line_without_the_group(self):
        request, _wizard = self._request(self.floor)
        self.assertFalse(request.with_user(self.manager).get_work_data()['readonly_text'])
        self.assertEqual(request.with_user(self.project_head).get_work_data()['readonly_text'],
                         'Solo lectura: analiza y pide el jefe de planta de producción')

    def test_review_note_day_and_overdue(self):
        production = self.env['mrp.production']
        past = fields.Date.context_today(production) - timedelta(days=2)
        future = fields.Date.context_today(production) + timedelta(days=2)
        self.assertRegex(production._construction_review_day(past), r'^\w+ \d{2}/\d{2} \(vencida\)$')
        self.assertRegex(production._construction_review_day(future), r'^\w+ \d{2}/\d{2}$')

    def test_manufacturing_menu_opens_the_board(self):
        data = self.env[REQUEST].with_user(self.project_head).get_home_data()
        self.assertEqual(data['legacy_action'], M + 'action_construction_request_board')
        self.company.construction_block_board = False
        data = self.env[REQUEST].with_user(self.project_head).get_home_data()
        self.assertEqual(data['legacy_action'],
                         'al_construction_planner_mrp.action_construction_manufacturing_request')

    def test_home_column_follows_the_board_stage(self):
        """Visto en dev1: piezas por recibir con un armado empezado salían en
        «Despacho de piezas» en el tablero y en «Armado» en el inicio."""
        request, _wizard = self._request(self.floor)
        cases = [('analysis', 0, 'analysis'), ('cut', 0, 'order'), ('cut', 1, 'wait'),
                 ('cut', 2, 'cut'), ('cut_packing', 3, 'cut_packing'), ('transfer', 4, 'transfer'),
                 ('assembly', 4, 'assembly'), ('assembly_packing', 5, 'assembly_packing')]
        for stage, step, column in cases:
            request.sudo().write({
                'board_stage': stage, 'board_stage_id': self.env['construction.request.stage'].search([
                    ('company_id', '=', request.company_id.id), ('key', '=', stage)], limit=1).id})
            self.assertEqual(request._home_column(step), column, (stage, step))

    def test_form_shows_the_analysis_state(self):
        arch = self.env[REQUEST].get_view(view_type='form')['arch']
        self.assertIn('o_cr_analysis_tag', arch)

    # ------------------------------------------------------------------
    # M128-13
    # ------------------------------------------------------------------
    def _old_progress_amounts(self, line_domain, group_field=None):
        """El cálculo de antes del 1.28: la unidad se miraba línea por línea."""
        Line = self.env['construction.resource.plan.line']
        Progress = self.env['construction.task.progress']
        domain = list(line_domain) + [('resource_type', 'in', ('contract', 'labor'))]
        groupby = [group_field] if group_field else []
        planned = {}
        for row in Line._read_group(domain, groupby, ['amount_planned:sum']):
            planned[row[0].id if group_field else False] = row[-1] or 0.0
        executed = dict.fromkeys(planned, 0.0)
        for row in Progress._read_group(
                [('state', '=', 'validated'), ('is_rework', '=', False),
                 ('plan_line_id', 'any', domain)], groupby, ['amount:sum']):
            group = row[0].id if group_field else False
            executed[group] = executed.get(group, 0.0) + (row[-1] or 0.0)
        for line in Line.search(domain + [('resource_type', '=', 'labor')]):
            if line._is_hour_based():
                group = line[group_field].id if group_field else False
                executed[group] = executed.get(group, 0.0) + \
                    line.qty_executed * line.price_unit_planned
        return {group: (executed.get(group, 0.0), planned.get(group, 0.0))
                for group in set(planned) | set(executed)}

    def test_progress_amounts_are_the_same(self):
        Plan = self.env['construction.resource.plan']
        Line = self.env['construction.resource.plan.line']
        # Dos líneas de personal propio: una por horas y otra en su unidad.
        source = self.plan.line_ids.filtered(lambda l: l.resource_type == 'contract')[:1] \
            or self.plan.line_ids[:1]
        hour = self.env.ref('uom.product_uom_hour')
        force = source.sudo().with_context(construction_plan_force=PLAN_FORCE)
        force.copy({'resource_type': 'labor', 'product_uom_id': hour.id, 'qty_planned': 4.0,
                    'price_unit_planned': 12.0})
        force.copy({'resource_type': 'labor', 'qty_planned': 2.0, 'price_unit_planned': 5.0})
        self.assertEqual(len(Line.search([('plan_id', '=', self.plan.id),
                                          ('resource_type', '=', 'labor')])), 2)
        domain = [('plan_id', '=', self.plan.id)]
        for group in (False, 'space_task_id', 'floor_task_id'):
            self.assertEqual(Plan._progress_amounts(domain, group or None),
                             self._old_progress_amounts(domain, group or None), group)
