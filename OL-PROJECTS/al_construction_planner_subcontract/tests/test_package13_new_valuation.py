# -*- coding: utf-8 -*-
"""Paquete 13 de CREVAL, CR-106: la valorización de contrata creada con
«Nuevo» toma su orden de contrata. Datos ficticios."""
from datetime import date

from odoo.tests import Form, new_test_user, tagged

from .test_contract_terms_creval import ContractTermsCommon


@tagged('post_install', '-at_install')
class TestPackage13NewValuation(ContractTermsCommon):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        grp = 'al_construction_planner.group_planner_'
        # Planificación sin derechos de administrador.
        cls.planner = new_test_user(
            cls.env, 'p13_planificador', name='Planificador P13 (test)',
            groups=f'base.group_user,{grp}planner,{grp}amounts,{grp}exec_approver,'
                   # El resumen de la orden lee sus adelantos (previo al paquete).
                   'account.group_account_readonly')

    def _new_form(self, user=None):
        Settlement = self.env['construction.contract.settlement']
        if user:
            Settlement = Settlement.with_user(user)
        return Form(Settlement, view='al_construction_planner_subcontract.'
                                     'construction_contract_settlement_view_form')

    def _confirmed_order(self):
        _wizard, order = self._assign()
        order.button_confirm()
        self._report(self.partida, self.act_wall, 500.0, date(2026, 11, 4))
        return order

    def _second_order(self, first):
        """Otra orden confirmada con condiciones de la misma contrata en la
        obra."""
        second = first.copy()
        second.write({'construction_project_id': self.project.id,
                      'construction_terms_id': first.construction_terms_id.id})
        second.button_confirm()
        if second.state != 'purchase':
            # Sin aprobación de compras en la prueba.
            second.state = 'purchase'
        return second

    def test_new_proposes_single_order(self):
        """Criterio 1: con una sola orden abierta con condiciones, «Nuevo»
        propone la orden, el periodo siguiente y «Con condiciones»;
        «Actualizar avances» trae el avance validado."""
        order = self._confirmed_order()
        form = self._new_form()
        form.partner_id = self.contractor
        form.project_id = self.project
        self.assertEqual(form.purchase_order_id, order)
        self.assertTrue(form.uses_terms)
        self.assertTrue(form.period_start)
        settlement = form.save()
        self.assertEqual(settlement.purchase_order_id, order)
        self.assertTrue(settlement.uses_terms)
        self.assertEqual(settlement.number, 1)
        settlement.action_refresh()
        self.assertTrue(settlement.line_ids)
        self.assertEqual(settlement.amount_direct, 500 * 38.20)

    def test_contractor_alone_proposes_order(self):
        """Con la contrata sola, su única orden abierta se propone y trae la
        obra."""
        order = self._confirmed_order()
        form = self._new_form()
        form.partner_id = self.contractor
        self.assertEqual(form.purchase_order_id, order)
        self.assertEqual(form.project_id, self.project)
        self.assertTrue(form.uses_terms)

    def test_two_orders_must_choose(self):
        """Criterio 2: con dos órdenes en la obra no se propone ninguna; se
        elige y llena contrata, obra y periodo."""
        first = self._confirmed_order()
        second = self._second_order(first)
        self.assertTrue(second.construction_uses_terms)
        form = self._new_form()
        form.partner_id = self.contractor
        form.project_id = self.project
        self.assertFalse(form.purchase_order_id)
        form.purchase_order_id = first
        self.assertTrue(form.uses_terms)
        settlement = form.save()
        self.assertEqual(settlement.purchase_order_id, first)

    def test_refresh_without_order_warns(self):
        """Criterio 3: sin orden, «Actualizar avances» avisa."""
        self._second_order(self._confirmed_order())
        settlement = self.env['construction.contract.settlement'].create({
            'partner_id': self.contractor.id, 'project_id': self.project.id,
            'period_start': self.project._construction_period(date(2026, 11, 4))[0]})
        action = settlement.action_refresh()
        self.assertEqual(action['tag'], 'display_notification')
        self.assertIn('Elija la orden de contrata', action['params']['message'])
        self.assertFalse(settlement.line_ids)

    def test_order_editable_only_in_empty_draft(self):
        """La orden se elige en borrador sin líneas, con un usuario de
        Planificación sin derechos de administrador."""
        order = self._confirmed_order()
        form = self._new_form(self.planner)
        form.partner_id = self.contractor
        form.project_id = self.project
        self.assertEqual(form.purchase_order_id, order)
        settlement = form.save()
        settlement.with_user(self.planner).action_refresh()
        self.assertTrue(settlement.line_ids)
        form = Form(settlement.with_user(self.planner), view='al_construction_planner_subcontract.'
                    'construction_contract_settlement_view_form')
        self.assertTrue(form._get_modifier('purchase_order_id', 'readonly'))
