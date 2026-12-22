# -*- coding: utf-8 -*-
"""Paquete 21 de CREVAL, CR-166: número por obra de la orden de contrata, el
requerimiento, la valorización y el cambio. Datos ficticios."""
from datetime import date

from odoo import Command
from odoo.tests import new_test_user, tagged

from odoo.addons.al_construction_planner_subcontract.tests import test_contract_terms_creval as base

CODE = 'SO54-26-ZZB'


@tagged('post_install', '-at_install')
class TestCrevalPackage21Documents(base.ContractTermsCommon):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.project.write({'name': CODE + ' Oficina', 'construction_code': CODE})
        cls.company.construction_document_code = True
        cls.resident = new_test_user(
            cls.env, 'p21_r', name='Residente (test 21)',
            groups='al_construction_planner.group_planner_user,'
                   'al_construction_material_request.group_construction_requester')

    def _assign_new(self, task=None):
        task = task or self.partida
        wizard = self.env['construction.plan.contract.wizard'].with_context(
            default_plan_id=self.plan.id, construction_selection_task_ids=task.ids,
        ).create({
                'stage': 'creval_tab', 'partner_id': self.contractor.id, 'order_mode': 'new',
                'condition_id': self.condition.id, 'date_start': date(2026, 11, 2)})
        wizard.action_assign()
        return self.env['purchase.order'].search(
            [('construction_project_id', '=', self.project.id)], order='id desc', limit=1)

    def _material_order(self):
        return self.env['purchase.order'].create({'partner_id': self.contractor.id})

    def test_contract_order(self):
        """Criterios 1 y 2: dos contratas y la secuencia de Compras intacta."""
        before = self._material_order()
        first, second = self._assign_new(), self._assign_new(self.extra_task)
        self.assertEqual((first.name, second.name), (CODE + '-OC-01', CODE + '-OC-02'))
        after = self._material_order()
        self.assertEqual(int(after.name[1:]), int(before.name[1:]) + 1)
        first.button_confirm()
        self.assertEqual(first.name, CODE + '-OC-01')
        html = self.env['ir.actions.report']._render_qweb_html(
            'purchase.report_purchaseorder', first.ids)[0].decode()
        self.assertIn(CODE + '-OC-01', html)

    def _change(self, **vals):
        return self.env['construction.change.order'].create({
            'project_id': self.project.id, 'kind': 'additional', 'reason': 'Pedido (test)',
            'line_ids': [Command.create({
                'task_id': self.extra_task.id, 'resource_type': 'contract',
                'activity_id': self.act_seal.id, 'stage': 'creval_tab', 'qty': 5.0,
                'price_unit': 18.0})], **vals})

    def test_other_documents(self):
        """Criterios 3 y 4."""
        Request = self.env['construction.material.request']
        requests = Request.with_user(self.resident).create([
            {'project_id': self.project.id, 'date_required': date(2026, 12, 30)},
            {'project_id': self.project.id, 'date_required': date(2026, 12, 30)}])
        self.assertEqual(requests.mapped('name'), [CODE + '-RQO-0001', CODE + '-RQO-0002'])
        order = self.env['sale.order'].create({'partner_id': self.contractor.id})
        self.project.construction_sale_order_id = order
        valuation = self.env['construction.valuation'].create({
            'project_id': self.project.id, 'sale_order_id': order.id,
            'cutoff_date': date(2026, 12, 10)})
        self.assertEqual((valuation.name, valuation.sequence_number), (CODE + '-VAL-0001', 1))
        self.assertEqual(self._change().name, CODE + '-CAM-0001')
        other = self.env['project.project'].create({
            'name': 'SO55-26-ZZB Otra', 'construction_code': 'SO55-26-ZZB',
            'is_construction_site': True})
        self.assertEqual(Request.create({
            'project_id': other.id, 'date_required': date(2026, 12, 30)}).name,
            'SO55-26-ZZB-RQO-0001')

    def test_internal_request_and_switch_off(self):
        """El requerimiento interno y las compañías sin el interruptor."""
        Request = self.env['construction.material.request']
        vals = [{'date_required': date(2026, 12, 30)}]
        self.env['project.project']._construction_number_vals(vals, Request._name, 'RQO')
        self.assertNotIn('name', vals[0])
        self.company.construction_document_code = False
        self.assertNotIn(CODE, Request.create({
            'project_id': self.project.id, 'date_required': date(2026, 12, 30)}).name)
        self.assertNotIn(CODE, self._assign_new().name)
        self.assertNotIn(CODE, self._change().name)

    def test_order_from_an_additional_and_from_the_opening(self):
        """Criterio 6."""
        change = self._change(construction_contractor_id=self.contractor.id)
        change.action_approve()
        change.action_add_to_contract_order()
        self.assertEqual(change.construction_purchase_line_ids.order_id.name, CODE + '-OC-01')
        wizard = self.env['construction.contract.opening.wizard'].create({
            'file': base.TestContractOpening._book(self)})
        wizard.action_import()
        opening = self.env['purchase.order'].search([('partner_ref', '=', 'OC-ANT-01')])
        self.assertEqual(opening.name, CODE + '-OC-02')

    def test_one_number_at_a_time(self):
        """Criterio 5: cada número escribe la fila de la obra; dos personas a la
        vez chocan ahí y Odoo repite la segunda."""
        site = self.project.sudo()
        before = site.construction_number_count
        site._construction_document_name('construction.change.order', 'CAM')
        self.assertEqual(site.construction_number_count, before + 1)
