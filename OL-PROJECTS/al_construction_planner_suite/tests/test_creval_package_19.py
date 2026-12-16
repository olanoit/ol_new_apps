# -*- coding: utf-8 -*-
"""Paquete 19 de CREVAL, puente de venta: plazo de cobro (CR-149), cuotas
idempotentes (CR-150), importe escrito (CR-151), motivo solo en lo escrito
(CR-152), condiciones del contrato de obra (CR-153), «Actualizar» conserva
lo cerrado (CR-156) y cuenta del contrato por bloques (CR-157). Datos
ficticios."""
from datetime import date, timedelta

from odoo import Command, fields
from odoo.exceptions import UserError, ValidationError
from odoo.tests import Form, tagged

from .test_income import PHOTO, IncomeCommon
from . import test_package_117_invoice as package_117


@tagged('post_install', '-at_install')
class TestCrevalPackage19(IncomeCommon):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.company.construction_invoice_product_id = cls.env['product.product'].create(
            {'name': 'SERVICIO POR VALORIZACION (test 19)', 'type': 'service'})
        cls.company.construction_invoice_text = (
            'Valorización N° {numero} del proyecto {obra} según O.S. {os} F.G S/ {fondo}')
        if not cls.tax:
            cls.tax = cls.env['account.tax'].create({
                'name': 'IGV 18% (test 19)', 'amount': 18.0, 'amount_type': 'percent',
                'type_tax_use': 'sale', 'company_id': cls.company.id})
            cls.partida.tax_ids = cls.tax

    _valuation = package_117.TestPackage117Invoice._valuation

    def _terms(self, invoice):
        return invoice.line_ids.filtered(lambda l: l.display_type == 'payment_term').sorted(
            'date_maturity')

    def _works_contract(self, **vals):
        return self.env['construction.contract'].create(dict({
            'name': 'Contrato de obra 19 (test)', 'project_id': self.project.id,
            'partner_id': self.customer.id, 'sale_order_id': self.order.id,
            'invoice_form': 'by_partida', 'guarantee_pct': 5.0, 'detraction_pct': 4.0},
            **vals))

    def _draft_line(self):
        first = self._execute_until_week()
        self._confirm(first)
        valuation = self._prepare_valuation(date(2026, 10, 28))
        return valuation, valuation.line_ids.filtered(lambda l: l.sale_line_id == self.partida)

    # CR-149 -------------------------------------------------------------
    def test_cr149_collection_days_from_the_sale_and_minimum(self):
        term = self.env['account.payment.term'].create({
            'name': '30 días (test 19)', 'line_ids': [Command.create({
                'value': 'percent', 'value_amount': 100.0, 'nb_days': 30})]})
        self.order.payment_term_id = term
        contract = self._works_contract()
        self.assertEqual(contract.collection_days, 30)
        with self.assertRaisesRegex(ValidationError, '1 día como mínimo'):
            contract.collection_days = 0

    def test_cr149_first_installment_after_the_issue_date(self):
        valuation = self._valuation('by_partida', collection_days=15, guarantee_return_days=180)
        valuation.sudo().write({'guarantee_pct': 5.0})
        valuation.with_user(self.finance).action_create_invoice()
        invoice = valuation.invoice_id
        self.assertEqual(invoice.construction_collection_days, 15)
        invoice.with_user(self.finance).invoice_date = date(2026, 12, 16)
        terms = self._terms(invoice)
        self.assertEqual(terms.mapped('date_maturity'),
                         [date(2026, 12, 31), date(2026, 12, 16) + timedelta(days=180)])
        invoice.with_user(self.finance).action_post()
        self.assertTrue(all(t.date_maturity > invoice.invoice_date for t in self._terms(invoice)))

    def test_cr149_post_blocks_an_installment_due_on_the_issue_date(self):
        valuation = self._valuation('by_partida', collection_days=1)
        valuation.with_user(self.finance).action_create_invoice()
        invoice = valuation.invoice_id
        # Sin el plazo del contrato (factura armada a mano), la cuota vence el
        # día de emisión: no se publica.
        invoice.write({'construction_collection_days': 0, 'invoice_payment_term_id': False,
                       'invoice_date': date(2026, 12, 16), 'invoice_date_due': date(2026, 12, 16)})
        with self.assertRaisesRegex(UserError, 'Revise el plazo de cobro del contrato'):
            invoice.with_user(self.finance).action_post()

    # CR-150 -------------------------------------------------------------
    def test_cr150_terms_are_rebuilt_from_the_data(self):
        valuation = self._valuation('by_partida', collection_days=7, guarantee_return_days=365)
        valuation.sudo().write({'guarantee_pct': 5.0})
        valuation.with_user(self.finance).action_create_invoice()
        invoice = valuation.invoice_id
        with Form(invoice.with_user(self.finance)) as form:
            form.invoice_date = date(2026, 12, 20)
        with Form(invoice.with_user(self.finance)) as form:
            form.invoice_date = date(2026, 12, 16)
        with Form(invoice.with_user(self.finance)) as form:
            form.invoice_date = date(2026, 12, 16)
        terms = self._terms(invoice)
        self.assertEqual(len(terms), 2)
        self.assertEqual(terms.mapped('date_maturity'),
                         [date(2026, 12, 23), date(2026, 12, 16) + timedelta(days=365)])
        self.assertAlmostEqual(abs(terms[-1].amount_currency), valuation.amount_guarantee,
                               places=2)
        self.assertAlmostEqual(abs(sum(terms.mapped('amount_currency'))), invoice.amount_total,
                               places=2)

    def test_cr150_payment_term_change_warns(self):
        valuation = self._valuation('by_partida')
        valuation.with_user(self.finance).action_create_invoice()
        invoice = valuation.invoice_id
        invoice.invoice_payment_term_id = self.env.ref('account.account_payment_term_30days')
        self.assertTrue(invoice._onchange_construction_payment_term())

    # CR-151 -------------------------------------------------------------
    def test_cr151_written_amount_is_kept(self):
        valuation, line = self._draft_line()
        amount = round(line.price * 0.3, 2) + 0.07
        with Form(valuation.with_user(self.projects_user)) as form:
            with form.line_ids.edit(list(valuation.line_ids).index(line)) as row:
                row.amount_confirmed = amount
                row.manual_reason = 'Acta del cliente'
        self.assertAlmostEqual(line.amount_confirmed, amount, places=2)
        self.assertEqual(line.closed_by, 'amount')
        valuation.with_user(self.projects_user).action_refresh()
        self.assertAlmostEqual(line.amount_confirmed, amount, places=2)

    def test_cr151_written_pct_sets_the_amount_once(self):
        valuation, line = self._draft_line()
        line.with_user(self.projects_user).write({'pct_manual': 30.0, 'manual_reason': 'Acta'})
        self.assertEqual(line.closed_by, 'pct')
        self.assertAlmostEqual(line.amount_confirmed,
                               round(line.price * 0.30 - line.confirmed_before, 2), places=2)

    # CR-152 -------------------------------------------------------------
    def test_cr152_reason_only_on_written_lines(self):
        valuation, line = self._draft_line()
        valuation.with_user(self.projects_user).action_send()
        wizard = self.env['construction.valuation.confirm.wizard'].with_user(
            self.projects_user).with_context(default_valuation_id=valuation.id).create({
                'confirm_date': date(2026, 11, 18), 'confirm_name': 'Ing. Rosa Quispe',
                'confirm_role': 'Residente de obra',
                'attachment_ids': [Command.create({'name': 'conformidad.pdf', 'datas': PHOTO})]})
        row = wizard.line_ids.filtered(lambda l: l.valuation_line_id == line)
        self.assertFalse(row.is_edited)
        for footer in wizard.line_ids.filtered('is_footer'):
            self.assertTrue(footer.follows_partidas)
            self.assertEqual(footer.follow_note, 'Sigue a las partidas')
        row.amount_confirmed = line.amount_confirmed - 10.0
        self.assertTrue(row.is_edited)
        with self.assertRaisesRegex(UserError, 'Falta el motivo') as error:
            wizard.action_confirm()
        self.assertIn(line.sale_line_id._construction_line_label(), str(error.exception))
        row.manual_reason = 'Metrado observado'
        wizard.action_confirm()
        self.assertEqual(valuation.state, 'confirmed')

    # CR-153 -------------------------------------------------------------
    def test_cr153_valuation_takes_the_active_contract(self):
        contract = self._works_contract()
        contract.action_activate()
        valuation, _line = self._draft_line()
        self.assertEqual(valuation.works_contract_id, contract)
        self.assertEqual(valuation.guarantee_pct, 5.0)
        self.assertEqual(valuation.detraction_pct, 4.0)
        self.assertFalse(valuation.contract_warning)
        self.assertEqual(valuation._construction_invoice_form(), 'by_partida')

    def test_cr153_draft_contract_warns_and_activation_copies(self):
        contract = self._works_contract()
        valuation, _line = self._draft_line()
        self.assertEqual(valuation.works_contract_id, contract)
        self.assertIn('está en borrador', valuation.contract_warning)
        contract.guarantee_pct = 3.0
        contract.action_activate()
        self.assertEqual(valuation.guarantee_pct, 3.0)
        self.assertEqual(valuation.detraction_pct, 4.0)
        self.assertFalse(valuation.contract_warning)

    def test_cr153_invoice_needs_an_active_contract(self):
        contract = self._works_contract()
        valuation, _line = self._draft_line()
        valuation.with_user(self.projects_user).action_send()
        self._confirm_valuation(valuation)
        with self.assertRaisesRegex(UserError, 'está en borrador'):
            valuation.with_user(self.finance).action_create_invoice()
        contract.action_activate()
        # Confirmada: activar el contrato después no cambia sus condiciones.
        self.assertEqual(valuation.guarantee_pct, 5.0)
        valuation.with_user(self.finance).action_create_invoice()
        self.assertTrue(valuation.invoice_id)

    # CR-156 -------------------------------------------------------------
    def test_cr156_refresh_keeps_written_closures(self):
        valuation, line = self._draft_line()
        line.with_user(self.projects_user).write({'pct_manual': 30.0,
                                                  'manual_reason': 'Acta del cliente'})
        amount = line.amount_confirmed
        valuation.with_user(self.projects_user).action_refresh()
        line = valuation.line_ids.filtered(lambda l: l.sale_line_id == self.partida)
        self.assertTrue(line.is_manual)
        self.assertEqual(line.pct_manual, 30.0)
        self.assertAlmostEqual(line.amount_confirmed, amount, places=2)
        self.assertEqual(line.manual_reason, 'Acta del cliente')
        self.assertIn('Se conservaron 1 valorizaciones cerradas escritas',
                      valuation.message_ids[:1].body)

    # CR-157 -------------------------------------------------------------
    def test_cr157_account_by_blocks(self):
        valuation = self._valuation('by_partida')
        contract = valuation.contract_id
        contract.with_user(self.finance).action_refresh_account()
        rows = contract.account_line_ids
        self.assertEqual(rows[0].row_type, 'title')
        self.assertEqual(rows[0].block, 'partida')
        self.assertEqual(rows[-1].row_type, 'total')
        partidas = rows.filtered(lambda r: r.row_type == 'line' and r.block == 'partida')
        subtotal = rows.filtered(lambda r: r.row_type == 'subtotal' and r.block == 'partida')
        self.assertAlmostEqual(subtotal.amount_closed, sum(partidas.mapped('amount_closed')),
                               places=2)
        self.assertTrue(all(r.amount_pending >= 0 for r in rows))
        self.assertTrue(all(r.amount_ahead >= 0 for r in rows))
        self.assertAlmostEqual(contract.account_total_closed,
                               sum(rows.filtered(lambda r: r.row_type == 'line').mapped(
                                   'amount_closed')), places=2)
        pdf = self.env['ir.actions.report']._render_qweb_html(
            'al_construction_planner_sale.report_construction_contract_account', contract.ids)[0]
        self.assertIn(b'Valorizado por adelantado', pdf)
        self.assertLess(pdf.index(b'Partidas'), pdf.index(b'Total general'))
