# -*- coding: utf-8 -*-
"""Paquete 10 de CREVAL, CR-84, punto 11 y criterio 7: subpartidas de la obra
desde la pestaña PLAN de la hoja de planificación."""
import base64
from io import BytesIO

from odoo.exceptions import UserError
from odoo.tests import tagged
from odoo.tests.common import TransactionCase

from .test_budget_book_creval import TestBudgetBook


@tagged('post_install', '-at_install')
class TestPackage10Subpartidas(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        env = cls.env
        env.ref('product.decimal_price').digits = 4
        env['tier.definition'].search([('model', '=', 'construction.resource.plan')]).active = False
        cls.stage = env['construction.stage'].create({
            'name': 'Muros (test libro)', 'code': 'book_test_stage', 'sequence': 930})
        template = env['construction.level.template'].create({
            'name': 'Con subpartida (test)', 'line_ids': [
                (0, 0, {'sequence': 1, 'name': 'Especialidad', 'role': 'group'}),
                (0, 0, {'sequence': 2, 'name': 'Sub-especialidad', 'role': 'group'}),
                (0, 0, {'sequence': 3, 'name': 'Partida', 'role': 'space'}),
                (0, 0, {'sequence': 4, 'name': 'Subpartida 1', 'role': 'furniture'})]})
        cls.project = env['project.project'].create({
            'name': 'OBR-10 Subpartidas (test)', 'is_construction_site': True,
            'construction_level_template_id': template.id, 'allow_billable': True,
            'construction_apu_source': 'excel'})
        if not cls.project.account_id:
            cls.project._create_analytic_account()
        cls.customer = env['res.partner'].create({'name': 'Cliente subpartidas (test)'})
        cls.order = env['sale.order'].create({'partner_id': cls.customer.id,
                                              'project_id': cls.project.id})

    def _book(self, children):
        from openpyxl import load_workbook
        book = load_workbook(BytesIO(base64.b64decode(TestBudgetBook._book(self))))
        book.remove(book['PLAN'])
        sheet = book.create_sheet('PLAN')
        sheet.append(['Ítem', 'Partida', 'Modalidad final', 'Contratista sugerido', 'Inicio',
                      'Fin', 'Frente o ambiente', 'Metrado de obra'])
        sheet.append(['01.01', 'Muro del eje A', None, None, None, None, None, None])
        for item, name, qty in children:
            sheet.append([item, name, None, None, None, None, None, qty])
        output = BytesIO()
        book.save(output)
        return base64.b64encode(output.getvalue())

    def _written(self, children):
        """(nombre, unidad) de las partidas del libro que faltan en el
        catálogo."""
        wizard = self.env['construction.budget.book.wizard'].create({
            'sale_order_id': self.order.id, 'target': 'plan', 'file': self._book(children)})
        issues = wizard._parse()[0]['catalog_issues']
        unit = self.env.ref('uom.product_uom_unit')
        return [(issue['name'], issue['uom'] or unit) for issue in issues]

    def _send(self, children):
        wizard = self.env['construction.budget.book.wizard'].create({
            'sale_order_id': self.order.id, 'target': 'plan', 'file': self._book(children),
            'filename': 'obr10.xlsx'})
        wizard.action_preview()
        html = '%s %s' % (wizard.warnings_html, wizard.preview_html)
        wizard.accept_warnings = True
        wizard.action_import()
        return html

    def test_subpartidas_from_plan(self):
        html = self._send([('01.01.01', 'Muro A · tramo 1', 60), ('01.01.02', 'Muro A · tramo 2', 40)])
        self.assertNotIn('subpartidas suman', html)
        Task = self.env['project.task']
        parent = Task.search([('project_id', '=', self.project.id),
                              ('sale_line_id.construction_budget_item', '=', '01.01'),
                              ('construction_item', 'in', (False, '01.01'))])
        children = Task.search([('parent_id', '=', parent.id)], order='construction_item')
        self.assertEqual(children.mapped('construction_item'), ['01.01.01', '01.01.02'])
        self.assertEqual(children.mapped('construction_qty'), [60.0, 40.0])
        self.assertEqual(children[0].name, '01.01.01 Muro A · tramo 1')
        self.assertEqual(children.construction_level_line_id.name, 'Subpartida 1')
        self.assertTrue(all(children.mapped('construction_execution_template_id')))
        plan = self.env['construction.resource.plan'].search(
            [('project_id', '=', self.project.id)])
        # El costo de la partida sale de sus subpartidas, sin duplicarse.
        self.assertFalse(plan.line_ids.filtered(lambda l: l.task_id == parent))
        self.assertTrue(plan.line_ids.filtered(lambda l: l.task_id == children[0]))
        other = Task.search([('project_id', '=', self.project.id),
                             ('sale_line_id.construction_budget_item', '=', '01.02')])
        self.assertTrue(plan.line_ids.filtered(lambda l: l.task_id == other))
        # Un segundo envío no duplica subpartidas ni confunde la partida.
        self._send([('01.01.01', 'Muro A · tramo 1', 60), ('01.01.02', 'Muro A · tramo 2', 40)])
        self.assertEqual(len(Task.search([('parent_id', '=', parent.id)])), 2)
        self.assertFalse(plan.line_ids.filtered(lambda l: l.task_id == parent))
        qty = sum(plan.line_ids.filtered(
            lambda l: l.task_id in children and l.resource_type == 'material').mapped(
            'qty_planned'))
        self.assertAlmostEqual(qty, 54 * 100, places=2)

    def test_subpartidas_warning(self):
        """Criterio 7: 200 + 100 de 340 → aviso (aquí 60 + 30 de 100)."""
        wizard = self.env['construction.budget.book.wizard'].create({
            'sale_order_id': self.order.id, 'target': 'plan',
            'file': self._book([('01.01.01', 'Tramo 1', 60), ('01.01.02', 'Tramo 2', 30)]),
            'filename': 'obr10.xlsx'})
        wizard.action_preview()
        self.assertIn('las subpartidas suman 90.00 de 100.00', '%s %s' % (wizard.warnings_html, wizard.preview_html))

    def test_out_of_sale_partida(self):
        """CR-84, punto 11.5: una partida de PLAN que no estaba en la venta
        entra a la obra con la marca «Fuera de la venta», junto a sus hermanas
        vendidas, y con la partida del catálogo que se reconoce por nombre."""
        env = self.env
        env.ref('base.group_user').sudo()._apply_group(
            env.ref('al_construction_planner.group_planner_feature_partida_catalog'))
        plan = env['account.analytic.plan'].create({'name': 'Especialidad fuera (test)'})
        specialty = env['account.analytic.account'].create({
            'name': 'Obras provisionales (test)', 'plan_id': plan.id, 'construction_prefix': 'OPT'})
        partida = env['construction.partida'].create({
            'name': 'Cerco perimétrico de obra', 'uom_id': env.ref('uom.product_uom_unit').id,
            'specialty_account_id': specialty.id})
        children = [('01.05', 'Cerco perimétrico de obra', 25),
                    ('07.01', 'Partida sin título vendido', 3)]
        # Paquete 30, CR-226: con una partida fuera del catálogo no pasa.
        with self.assertRaises(UserError):
            self._send(children)
        env['construction.partida'].create([{
            'name': name, 'uom_id': uom.id, 'specialty_account_id': specialty.id}
            for name, uom in self._written(children)])
        self._send(children)
        Task = env['project.task']
        outside = Task.search([('project_id', '=', self.project.id),
                               ('construction_out_of_sale', '=', True)])
        self.assertEqual(outside.mapped('construction_item'), ['01.05'])
        self.assertEqual(outside.construction_qty, 25.0)
        self.assertEqual(outside.construction_partida_id, partida)
        sibling = Task.search([('project_id', '=', self.project.id),
                               ('sale_line_id.construction_budget_item', '=', '01.01'),
                               ('construction_item', 'in', (False, '01.01'))])
        self.assertEqual(outside.parent_id, sibling.parent_id)
        self.assertEqual(outside.construction_level_line_id, sibling.construction_level_line_id)
        self.assertFalse(outside.sale_line_id)
        # Sin partida vendida con su mismo título no se agrega (lo avisa).
        self.assertFalse(Task.search([('project_id', '=', self.project.id),
                                      ('construction_item', '=', '07.01')]))
        # Un segundo envío no la duplica.
        self._send([('01.05', 'Cerco perimétrico de obra', 30)])
        again = Task.search([('project_id', '=', self.project.id),
                             ('construction_out_of_sale', '=', True)])
        self.assertEqual(again, outside)
        self.assertEqual(again.construction_qty, 30.0)
