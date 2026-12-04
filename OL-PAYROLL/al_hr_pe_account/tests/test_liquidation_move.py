# -*- coding: utf-8 -*-
"""Asiento de liquidación de cese y flag analítico del asiento de lote.

Con la liquidación exportada a la boleta, el asiento del lote ya registra
el gasto de los truncos, el neto por pagar y las retenciones: el asiento
de liquidación no puede repetirlos, solo aplica la provisión acumulada.
"""
from odoo.tests import tagged

from odoo.addons.al_hr_pe_account.tests.test_fase5_account import AccountCaseBase


@tagged('post_install', '-at_install')
class TestLiquidationMove(AccountCaseBase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.acc_liq_payable = cls.env['account.account'].create({
            'code': '411500', 'name': 'Liquidaciones por pagar',
            'account_type': 'liability_current'})
        cls.param.liquidation_payable_account_id = cls.acc_liq_payable
        cls.liquidation = cls.env['hr.liquidation'].create({
            'company_id': cls.company.id, 'year': 2026,
            'gratification_type': '07', 'cts_type': '11',
            'payslip_run_id': cls.batch.id,
        })
        cls.env['hr.liquidation.vacation.line'].create({
            'liquidation_id': cls.liquidation.id,
            'employee_id': cls.employee.id,
            'total_vacation': 1000.0, 'afp_jub': 100.0,
            'total': 900.0, 'prov_acumulado': 250.0,
        })
        cls.row = cls.env['hr.liquidation.move'].create({
            'liquidation_id': cls.liquidation.id,
            'employee_id': cls.employee.id,
            'version_id': cls.employee.version_id.id,
        })

    def _balance(self, lines, account):
        return round(sum(line['debit'] - line['credit'] for line in lines
                         if line['account_id'] == account.id), 2)

    def test_in_payslip_only_applies_the_provision(self):
        """Truncos en la boleta: provisión al debe contra el gasto, sin
        deuda ni retenciones repetidas."""
        self.param.liquidation_in_payslip = True
        lines = self.row._get_move_lines()
        self.assertEqual(self._balance(lines, self.acc_vaca_haber), 250.0)
        self.assertEqual(self._balance(lines, self.acc_vaca_debe), -250.0)
        self.assertEqual({line['account_id'] for line in lines},
                         {self.acc_vaca_haber.id, self.acc_vaca_debe.id})

    def test_without_payslip_books_expense_and_payable(self):
        """Modo anterior: gasto neto de provisión, deuda y retención."""
        self.param.liquidation_in_payslip = False
        lines = self.row._get_move_lines()
        self.assertEqual(self._balance(lines, self.acc_vaca_debe), 750.0)
        self.assertEqual(self._balance(lines, self.acc_liq_payable), -900.0)
        self.assertEqual(self._balance(lines, self.acc_afp), -100.0)

    def test_row_button_opens_the_wizard(self):
        """El botón de cada cesado abre el asistente (antes se llamaba a
        sí mismo sin fin)."""
        self.param.liquidation_in_payslip = True
        action = self.row.action_open_move_wizard()
        self.assertEqual(action['res_model'], 'hr.benefits.move.wizard')

    def test_batch_wizard_created_without_form_takes_the_flag(self):
        """El asistente creado por código toma el flag analítico de los
        Parámetros Principales, igual que desde el formulario."""
        for flag in (True, False):
            self.param.detail_analytic = flag
            wizard = self.env['hr.payslip.run.move.wizard'].create(
                {'payslip_run_id': self.batch.id})
            self.assertEqual(wizard.with_analytic, flag)
