# -*- coding: utf-8 -*-
"""Los beneficios no se vuelcan a boletas ya validadas."""
from datetime import date

from odoo.exceptions import UserError
from odoo.tests import tagged

from .test_fase3_benefits import BenefitsCaseBase


@tagged('post_install', '-at_install')
class TestExportOpenSlips(BenefitsCaseBase):

    def _gratification(self):
        types = {code: self.env['hr.payslip.input.type'].search([('code', '=', code)], limit=1)
                 for code in ('GRA', 'BON9')}
        self.param.write({'gratification_input_id': types['GRA'].id,
                          'bonus_nine_input_id': types['BON9'].id})
        lot = self.env['hr.gratification'].create({
            'name': 'Gratificación', 'company_id': self.company.id, 'year': 2026,
            'type': '07', 'deposit_date': date(2026, 7, 15), 'payslip_run_id': self.batch_jun.id})
        self.env['hr.gratification.line'].create({
            'gratification_id': lot.id, 'employee_id': self.employee.id,
            'version_id': self.employee.version_id.id,
            'total_grat': 3000.0, 'bonus_essalud': 270.0})
        return lot

    def test_closed_slip_is_rejected(self):
        lot = self._gratification()
        slip = self.batch_jun.slip_ids
        with self.assertRaisesRegex(UserError, 'validadas o pagadas'):
            lot.action_export_to_payslips()
        self.assertEqual(lot.state, 'draft')
        self.assertFalse(slip.input_line_ids.filtered('amount'))

    def test_open_slip_receives_the_amount(self):
        lot = self._gratification()
        slip = self.batch_jun.slip_ids
        slip.action_payslip_draft()
        gross = slip.gross_wage
        lot.action_export_to_payslips()
        slip.compute_sheet()
        self.assertEqual(lot.state, 'exported')
        self.assertIn(3000.0, slip.input_line_ids.mapped('amount'))
        # El neto no cambia: la gratificación se paga aparte (ADE_GRA).
        self.assertAlmostEqual(slip.gross_wage, gross + 3270.0, 2)

    def test_other_employees_do_not_block(self):
        lot = self._gratification()
        lot.line_ids.unlink()
        lot.action_export_to_payslips()
        self.assertEqual(lot.state, 'exported')

    def test_imports_need_open_slips(self):
        slip = self.batch_jun.slip_ids
        for method in ('import_advances', 'import_loans', 'import_subsidies',
                       'import_advance_quin', 'import_loan_quin'):
            with self.assertRaisesRegex(UserError, 'validadas o pagadas'):
                getattr(slip, method)()
