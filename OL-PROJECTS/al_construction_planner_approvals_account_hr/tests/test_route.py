# -*- coding: utf-8 -*-
"""Paquete 23 de CREVAL, CR-183. Usuarios sin derechos de administrador."""
from odoo import Command
from odoo.exceptions import UserError
from odoo.tests import tagged

from odoo.addons.al_construction_planner_account_hr.tests.test_timesheet_labor import (
    TestTimesheetLabor)


@tagged('post_install', '-at_install')
class TestRoute(TestTimesheetLabor):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.env['tier.definition'].search([]).active = False
        Route = cls.env['construction.approval.route']
        Route.search([]).active = False
        cls.company.construction_approval_engine = 'approvals'
        for sequence, approver in ((10, {'document_role': 'coordinator'}),
                                   (20, {'user_id': cls.hr_user.id})):
            Route.create({
                'name': 'Tramo %s (test)' % sequence, 'document_type': 'site_timesheet',
                'change_type': 'all', 'sequence': sequence, 'company_id': cls.company.id,
                'approver_ids': [Command.create(approver)]})

    def test_timesheet_route(self):
        """Criterio 9: el tareo pasa por el coordinador y RR. HH."""
        timesheet = self._week()
        timesheet.with_user(self.foreman).action_send()
        timesheet.with_user(self.resident).action_resident_approve()
        self.assertEqual(timesheet.state, 'to_approve')
        self.assertFalse(timesheet.review_ids)
        request = timesheet.construction_approval_id
        self.assertEqual(request.approver_ids.filtered(
            lambda a: a.status == 'pending').user_id, self.coordinator)
        with self.assertRaises(UserError):
            timesheet.with_user(self.hr_user).action_approve()
        self.assertIn(timesheet, timesheet.with_user(self.coordinator).search(
            [('can_review', '=', True)]))
        timesheet.with_user(self.coordinator).action_return('Falta la cuadrilla')
        self.assertEqual((timesheet.state, timesheet.return_reason, request.request_status),
                         ('sent', 'Falta la cuadrilla', 'refused'))
        timesheet.with_user(self.resident).action_resident_approve()
        timesheet.invalidate_recordset()
        timesheet.with_user(self.coordinator).action_approve()
        self.assertEqual(timesheet.state, 'to_approve')
        timesheet.invalidate_recordset()
        timesheet.with_user(self.hr_user).action_approve()
        self.assertEqual(timesheet.state, 'approved')


# Las pruebas heredadas ya corren en su módulo.
for _name in dir(TestTimesheetLabor):
    if _name.startswith('test_') and callable(getattr(TestTimesheetLabor, _name)):
        setattr(TestRoute, _name, None)
