# -*- coding: utf-8 -*-
"""Las importaciones no se vuelcan a boletas ya validadas.

La exportación de beneficios (gratificación, CTS, vacaciones…) a boletas
cerradas ya la cubren las pruebas de Odoo 20 (``ensure_slips_draft``)."""
from odoo.exceptions import UserError
from odoo.tests import tagged

from .test_fase3_benefits import BenefitsCaseBase


@tagged('post_install', '-at_install')
class TestExportOpenSlips(BenefitsCaseBase):

    def test_imports_need_open_slips(self):
        slip = self.batch_jun.slip_ids
        self.assertTrue(slip.filtered(lambda s: s.state != 'draft'))
        for method in ('import_advances', 'import_loans', 'import_subsidies',
                       'import_advance_quin', 'import_loan_quin'):
            with self.subTest(method=method), \
                    self.assertRaisesRegex(UserError, 'borrador'):
                getattr(slip, method)()
