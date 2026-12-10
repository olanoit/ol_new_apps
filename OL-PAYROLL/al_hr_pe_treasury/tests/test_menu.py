# -*- coding: utf-8 -*-
from odoo.tests import tagged
from odoo.tests.common import TransactionCase


@tagged('post_install', '-at_install')
class TestTreasuryPayrollMenu(TransactionCase):

    def test_menu_en_tesoreria(self):
        """Los pagos de planilla cuelgan de Tesorería ‣ Operaciones ‣ Pagos
        masivos, con la acción de Nómina y su grupo."""
        menu = self.env.ref('al_hr_pe_treasury.menu_treasury_payroll_multipayment')
        self.assertEqual(menu.parent_id, self.env.ref(
            'al_l10n_pe_treasury.menu_treasury_operations_mass'))
        self.assertEqual(menu.action, self.env.ref(
            'al_hr_pe_reports.action_hr_automate_multipayment'))
        self.assertIn(self.env.ref('hr_payroll.group_hr_payroll_user'), menu.group_ids)
