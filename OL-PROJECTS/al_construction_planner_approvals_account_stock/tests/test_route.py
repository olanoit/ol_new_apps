# -*- coding: utf-8 -*-
"""Paquete 23 de CREVAL, CR-183. Usuarios sin derechos de administrador."""
from odoo import Command
from odoo.tests import tagged

from odoo.addons.al_construction_planner_account_stock.tests.test_consumption import (
    ConsumptionCommon)


@tagged('post_install', '-at_install')
class TestRoute(ConsumptionCommon):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.env['tier.definition'].search([]).active = False
        Route = cls.env['construction.approval.route']
        Route.search([]).active = False
        cls.company.construction_approval_engine = 'approvals'
        cls.manager.group_ids += cls.env.ref(
            'al_construction_planner.group_planner_operations_manager')
        cls.site.construction_operations_manager_id = cls.manager
        for sequence, approver in ((10, {'document_role': 'coordinator'}),
                                   (20, {'document_role': 'operations_manager'})):
            Route.create({
                'name': 'Tramo %s (test)' % sequence, 'document_type': 'consumption',
                'change_type': 'all', 'sequence': sequence, 'company_id': cls.company.id,
                'approver_ids': [Command.create(approver)]})

    def test_consumption_route(self):
        """Criterio 9: el consumo pasa por el coordinador y la gerencia."""
        report = self._consumption(self._period(), self.site)
        report.line_ids.filtered('unplanned').sudo().write(
            {'treatment': 'foreign', 'reason': 'Material de otra obra'})
        report.with_user(self.resident).action_send()
        self.assertEqual(report.state, 'to_approve')
        self.assertFalse(report.review_ids)
        request = report.construction_approval_id
        self.assertEqual(request.approver_ids.filtered(
            lambda a: a.status == 'pending').user_id, self.coordinator)
        report.with_user(self.coordinator).action_return('Revise las placas')
        self.assertEqual((report.state, report.return_reason, request.request_status),
                         ('draft', 'Revise las placas', 'refused'))
        report.with_user(self.resident).action_send()
        report.invalidate_recordset()
        report.with_user(self.coordinator).action_approve()
        report.invalidate_recordset()
        self.assertEqual(report.state, 'to_approve')
        report.with_user(self.manager).action_approve()
        self.assertEqual(report.state, 'approved')
        self.assertTrue(report.with_user(self.manager)._accrual_can_return_approved())
