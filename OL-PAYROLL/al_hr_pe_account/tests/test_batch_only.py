# -*- coding: utf-8 -*-
"""«Contabilizar solo por lote»: diario en la estructura sin asiento doble."""
import importlib.util

from odoo.tests import tagged
from odoo.tools import file_path

from odoo.addons.al_hr_pe_account.tests.test_fase5_account import AccountCaseBase


@tagged('post_install', '-at_install')
class TestBatchOnly(AccountCaseBase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.struct = cls.structure.with_company(cls.company)
        cls.struct.journal_id = False
        cls.slip = cls.batch.slip_ids

    def _messages(self):
        # Odoo 20: los avisos de la boleta salen de hr.payroll.warning.
        self.slip.invalidate_recordset()
        self.slip.with_context(hr_payroll_force_compute_issue=True)._compute_issues()
        return [w['action_text'] for w in (self.slip.issues or {}).values()
                if w.get('action_text')
                and (w.get('action') or {}).get('res_model') == 'hr.payroll.structure']

    def _revalidate(self):
        self.slip.action_payslip_draft()
        self.slip.action_payslip_done()

    def test_fills_journal_and_clears_warning(self):
        self.assertTrue(self._messages())
        self.param.move_batch_only = True
        self.assertEqual(self.struct.journal_id, self.journal)
        self.assertFalse(self._messages())

    def test_validating_does_not_post_the_standard_entry(self):
        self.param.move_batch_only = True
        self._revalidate()
        self.assertFalse(self.slip.move_id)
        move = self.batch._pe_generate_batch_move(
            adjust_account=self.acc_ajuste)
        self.assertEqual(self.slip.move_id, move)

    def test_disabled_keeps_the_standard_entry(self):
        self.journal.default_account_id = self.acc_ajuste
        self.struct.journal_id = self.journal
        self._revalidate()
        self.assertTrue(self.slip.move_id)

    def test_does_not_override_a_chosen_journal(self):
        other = self.journal.copy({'code': 'PLA2'})
        self.struct.journal_id = other
        self.param.move_batch_only = True
        self.assertEqual(self.struct.journal_id, other)

    def test_other_company_is_untouched(self):
        other = self.env['res.company'].create({'name': 'PE Otra planilla'})
        before = self.structure.with_company(other).journal_id
        self.param.move_batch_only = True
        self.assertEqual(self.structure.with_company(other).journal_id, before)

    def test_new_structure_gets_the_journal(self):
        self.param.move_batch_only = True
        struct = self.env['hr.payroll.structure'].create({
            'name': 'Nueva PE', 'type_id': self.structure.type_id.id,
            'country_id': self.env.ref('base.pe').id, 'journal_id': False})
        self.assertEqual(
            struct.with_company(self.company).journal_id, self.journal)

    def test_migration_enables_only_where_batch_was_used(self):
        path = file_path(
            'al_hr_pe_account/migrations/20261203.16/post-migrate.py')
        spec = importlib.util.spec_from_file_location('post_migrate_16', path)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        structures = self.env['hr.payroll.structure'].search(
            [('country_id.code', '=', 'PE')]).with_company(self.company)
        structures.journal_id = self.journal
        self.env.flush_all()
        module.migrate(self.env.cr, '20.0.20261104.15')
        self.env.invalidate_all()
        self.assertFalse(self.param.move_batch_only)
        structures.journal_id = False
        self.env.flush_all()
        module.migrate(self.env.cr, '20.0.20261104.15')
        self.env.flush_all()
        self.env.invalidate_all()
        self.assertTrue(self.param.move_batch_only)
        self.assertEqual(self.struct.journal_id, self.journal)
