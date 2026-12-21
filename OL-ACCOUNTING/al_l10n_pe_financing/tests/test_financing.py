"""Venta financiada de punta a punta: plan, asiento, intereses, cobro y comprobante."""
from datetime import date

from freezegun import freeze_time

from odoo import Command
from odoo.exceptions import UserError, ValidationError
from odoo.tests import Form, TransactionCase, tagged

from odoo.addons.al_account_base.tests.common import use_pe_company

START = date(2026, 6, 10)


@tagged('post_install', '-at_install')
class TestFinancing(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        use_pe_company(cls)
        cls.env = cls.env(context=dict(cls.env.context, tz='America/Lima'))
        cls.company = cls.env.company
        # Sin alza de la tasa moratoria general: cada prueba pacta la suya.
        cls.company.l10n_pe_collection_interest_rate = 0
        cls.company.l10n_pe_detraction_split = True
        cls.igv = cls.env.ref('account.%s_sale_tax_igv_18' % cls.company.root_id.id)
        cls.exo = cls.env.ref('account.%s_sale_tax_exo' % cls.company.root_id.id)
        caps = cls.env['l10n_pe.collection.rate.cap']
        caps.search([]).unlink()
        caps.create([{'date_from': '2026-01-01', 'date_to': '2027-12-31', 'currency_type': kind,
                      'compensatory_rate': 100.0} for kind in ('pen', 'foreign')])
        cls.partner = cls.env['res.partner'].create({'name': 'CLIENTE FINANCIADO SAC', 'is_company': True})
        cls.journal = cls.env['account.journal'].create({
            'name': 'Ventas a plazos', 'code': 'VTFI', 'type': 'sale', 'l10n_latam_use_documents': False})
        outstanding = cls.env['account.account'].create({
            'name': 'Pendientes (prueba)', 'code': '104177', 'account_type': 'asset_current', 'reconcile': True})
        cls.bank = cls.env['account.journal'].create({'name': 'Banco plazos', 'code': 'BKFI', 'type': 'bank'})
        cls.bank.inbound_payment_method_line_ids.payment_account_id = outstanding
        cls.plan = cls._plan()

    def setUp(self):
        super().setUp()
        self._freeze(START)

    # ------------------------------------------------------------------ ayuda
    def _freeze(self, day):
        # A mediodía de Lima, para que «hoy» sea el mismo en UTC y en Lima.
        self.startPatcher(freeze_time('%s 17:00:00' % day))

    @classmethod
    def _plan(cls, **values):
        return cls.env['account.payment.term'].create({
            'name': 'Plan 6 cuotas', 'l10n_pe_is_financing': True, 'l10n_pe_fin_installments': 6,
            'l10n_pe_fin_rate': 40.0, 'l10n_pe_fin_method': 'french',
            'line_ids': [Command.create({'value': 'percent', 'value_amount': 100, 'nb_days': 0})], **values})

    def _invoice(self, amount=10000.0, plan=None, post=True, taxes=None, **values):
        move = self.env['account.move'].create({
            'move_type': 'out_invoice', 'partner_id': self.partner.id, 'journal_id': self.journal.id,
            'invoice_date': START, 'date': START, 'invoice_payment_term_id': (plan or self.plan).id,
            'invoice_line_ids': [Command.create({
                'name': 'Maquinaria', 'price_unit': amount,
                'tax_ids': [Command.set((self.igv if taxes is None else taxes).ids)]})], **values})
        if post:
            move.action_post()
        return move

    def _wizard(self, move, **values):
        return self.env['l10n_pe.financing.payment.wizard'].create({
            'move_id': move.id, 'journal_id': self.bank.id, **values})

    @staticmethod
    def _terms(move):
        return move.line_ids.filtered(lambda l: l.display_type == 'payment_term').sorted('date_maturity')

    # ------------------------------------------------------------------ plan
    def test_plan_constraints(self):
        for values in ({'l10n_pe_fin_installments': 0}, {'l10n_pe_fin_rate': -1},
                       {'l10n_pe_fin_down_percent': 100},
                       {'l10n_pe_fin_due_type': 'specific_day', 'l10n_pe_fin_due_day': 32},
                       {'line_ids': [Command.create({'value': 'percent', 'value_amount': 0, 'nb_days': 30})]}):
            with self.assertRaises(ValidationError):
                self.plan.write(values)

    def test_native_term_untouched(self):
        term = self.env.ref('account.account_payment_term_30days')
        move = self._invoice(plan=term)
        self.assertFalse(move.l10n_pe_fin_active)
        self.assertFalse(move.l10n_pe_fin_line_ids)
        self.assertEqual(len(self._terms(move)), 1)

    # --------------------------------------------------------------- factura
    def test_invoice_schedule_is_capital_only(self):
        move = self._invoice()
        rows, terms = move.l10n_pe_fin_line_ids, self._terms(move)
        self.assertEqual(len(rows), 6)
        self.assertEqual(rows.mapped('date_due'), terms.mapped('date_maturity'))
        self.assertEqual([round(x, 2) for x in rows.mapped('principal')], terms.mapped('amount_currency'))
        self.assertAlmostEqual(sum(terms.mapped('balance')), 11800.0)
        self.assertEqual(rows[0].date_due, date(2026, 7, 10))
        self.assertAlmostEqual(rows[0].interest, 335.55)
        self.assertAlmostEqual(rows[0].interest_tax, 60.40)
        self.assertGreater(move.l10n_pe_fin_tcea, 47)
        self.assertIn('cuota 1/6', terms[0].name)
        self.assertEqual(move.invoice_date_due, date(2026, 12, 10))

    def test_down_payment(self):
        move = self._invoice(plan=self._plan(l10n_pe_fin_down_percent=20))
        self.assertEqual(move.l10n_pe_fin_down_payment, 2360)
        self.assertEqual(move.l10n_pe_fin_financed, 9440)
        terms = self._terms(move)
        self.assertEqual(len(terms), 7)
        self.assertEqual((terms[0].date_maturity, terms[0].balance), (START, 2360))
        self.assertIn('cuota inicial', terms[0].name)
        self.assertEqual(move.l10n_pe_fin_balance, 9440)

    def test_form_recomputes_draft(self):
        move = self._invoice(post=False)
        with Form(move) as form:
            form.l10n_pe_fin_installments = 3
            with form.invoice_line_ids.edit(0) as line:
                line.price_unit = 5000
        self.assertEqual(len(move.l10n_pe_fin_line_ids), 3)
        self.assertEqual(move.l10n_pe_fin_financed, 5900)
        self.assertEqual(self._terms(move).mapped('amount_currency'), move.l10n_pe_fin_line_ids.mapped('principal'))

    def test_specific_day_and_contract_date(self):
        plan = self._plan(l10n_pe_fin_start='contract_date', l10n_pe_fin_due_type='specific_day',
                          l10n_pe_fin_due_day=5)
        move = self._invoice(plan=plan, post=False)
        with self.assertRaisesRegex(UserError, 'fecha del contrato'):
            move.action_post()
        move.l10n_pe_fin_contract_date = date(2026, 5, 20)
        with self.assertRaisesRegex(UserError, 'primera cuota'):
            move.action_post()  # 05/06 es anterior a la factura
        move.l10n_pe_fin_first_due = date(2026, 7, 5)
        move.action_post()
        self.assertEqual(set(due.day for due in move.l10n_pe_fin_line_ids.mapped('date_due')), {5})
        self.assertAlmostEqual(move.l10n_pe_fin_line_ids[0].interest, round(11800 * (1.4 ** (46 / 360) - 1), 2))

    def test_weekly_installments_with_manual_first_due(self):
        plan = self._plan(l10n_pe_fin_interval_unit='week', l10n_pe_fin_rate=0, l10n_pe_fin_installments=7)
        move = self._invoice(plan=plan, post=False)
        self.assertEqual(move.l10n_pe_fin_first_due, date(2026, 6, 17))
        move.l10n_pe_fin_first_due = date(2026, 7, 8)
        move.action_post()
        dates = move.l10n_pe_fin_line_ids.mapped('date_due')
        self.assertEqual((dates[0], dates[1], dates[-1]), (date(2026, 7, 8), date(2026, 7, 15), date(2026, 8, 19)))
        self.assertFalse(move.l10n_pe_fin_total_interest)
        self.assertEqual(move.l10n_pe_fin_total_payable, move.amount_total)

    def test_down_payment_alone_charges_no_interest(self):
        move = self._invoice(plan=self._plan(l10n_pe_fin_down_percent=20))
        self._freeze('2026-06-13')
        for mode in ('installment', 'custom'):
            wizard = self._wizard(move, mode=mode)
            self.assertEqual((wizard.interest, wizard.amount, wizard.capital), (0, 2360, 2360))
        self.assertTrue(self._wizard(move, mode='full').interest)
        # Con un importe mayor que la inicial ya se amortiza capital: corren los intereses.
        self.assertTrue(self._wizard(move, mode='custom', amount=5000).interest)
        self._wizard(move).action_confirm()
        self.assertFalse(move.debit_note_ids)
        self.assertEqual(move.l10n_pe_fin_balance, 9440)
        # El interés de esos días se cobra con la primera cuota, como en el cronograma.
        first = move.l10n_pe_fin_line_ids[0]
        self._freeze(first.date_due)
        wizard = self._wizard(move)
        self.assertEqual((wizard.interest, wizard.amount), (first.interest, first.amount))

    def test_payment_from_invoice_button(self):
        """Como en pantalla: con el contexto de la acción y del menú de facturas."""
        move = self._invoice(plan=self._plan(l10n_pe_fin_down_percent=20))
        action = move.action_l10n_pe_fin_pay()
        context = dict(action['context'], default_move_type='out_invoice', active_model='account.move',
                       active_id=move.id, active_ids=move.ids)
        for amount in (2360, 1000):  # la cuota inicial y un adelanto con intereses
            wizard = self.env['l10n_pe.financing.payment.wizard'].with_context(**context).create({
                'journal_id': self.bank.id, 'mode': 'custom', 'amount': amount})
            payment = self.env['account.payment'].browse(wizard.action_confirm()['res_id'])
            self.assertNotEqual(payment.move_id, move)
            self.assertEqual(payment.move_id.move_type, 'entry')
            self._freeze('2026-06-20')
        self.assertEqual(len(move.debit_note_ids), 1)
        self.assertEqual(move.debit_note_ids.payment_state in ('paid', 'in_payment'), True)

    def test_archived_interest_account(self):
        account = self.company._l10n_pe_fin_interest_account()
        detail = account.copy({'code': '7722010', 'name': 'Terceros'})
        account.active = False
        self.assertEqual(self.company._l10n_pe_fin_interest_account(), detail)
        detail.active = False
        self.assertFalse(self.company._l10n_pe_fin_interest_account())

    def test_duplicate_with_another_plan(self):
        move = self._invoice(plan=self.env.ref('account.account_payment_term_immediate'), post=False)
        plan = self._plan(l10n_pe_fin_down_percent=20)
        copy = move.copy({'invoice_payment_term_id': plan.id, 'invoice_date': move.invoice_date})
        self.assertEqual(copy.l10n_pe_fin_installments, plan.l10n_pe_fin_installments)
        self.assertEqual(copy.l10n_pe_fin_rate, plan.l10n_pe_fin_rate)
        self.assertAlmostEqual(copy.l10n_pe_fin_down_payment, copy.amount_total * 0.2)

    def test_foreign_currency(self):
        usd = self.env.ref('base.USD')
        usd.active = True
        self.env['res.currency.rate'].search([('currency_id', '=', usd.id), ('name', '=', START)]).unlink()
        self.env['res.currency.rate'].create({'name': START, 'currency_id': usd.id, 'inverse_company_rate': 3.757,
                                              'company_id': self.company.root_id.id})
        move = self._invoice(1000, currency_id=usd.id)
        terms = self._terms(move)
        self.assertAlmostEqual(sum(terms.mapped('amount_currency')), 1180.0)
        self.assertAlmostEqual(sum(terms.mapped('balance')), move.amount_total_signed)

    def test_rate_cap_and_required_down_payment(self):
        with self.assertRaisesRegex(UserError, 'BCRP'):
            self._invoice(l10n_pe_fin_rate=120)
        with self.assertRaisesRegex(UserError, 'cuota inicial'):
            self._invoice(plan=self._plan(l10n_pe_fin_down_required=True))

    def test_conditions_locked_when_posted(self):
        move = self._invoice()
        with self.assertRaises(UserError):
            move.l10n_pe_fin_rate = 10
        self.plan.write({'l10n_pe_fin_rate': 5, 'l10n_pe_fin_installments': 2})
        self.assertEqual((move.l10n_pe_fin_rate, len(move.l10n_pe_fin_line_ids)), (40, 6))
        move.button_draft()
        move.l10n_pe_fin_installments = 4
        move.action_post()
        self.assertEqual((len(move.l10n_pe_fin_line_ids), len(self._terms(move))), (4, 4))

    def test_detraction_is_not_financed(self):
        det_type = self.env['l10n_pe.detraction.type'].search([('percentage', '>', 0)], limit=1)
        account = self.env['account.account'].create({
            'code': '1219077', 'name': 'Detracciones por cobrar', 'account_type': 'asset_receivable',
            'reconcile': True})
        self.company.l10n_pe_detraction_receivable_account_id = account
        product = self.env['product.product'].create({
            'name': 'Servicio afecto', 'type': 'service', 'l10n_pe_detraction_type_id': det_type.id})
        for percent in (0, 60):  # el vencimiento mayor es la última cuota o la inicial
            move = self._invoice(post=False, plan=self._plan(l10n_pe_fin_down_percent=percent))
            move.invoice_line_ids.product_id = product
            move.invoice_line_ids.write({'price_unit': 10000, 'tax_ids': [Command.set(self.igv.ids)]})
            move.action_post()
            detraction = move.l10n_pe_detraction_amount
            self.assertGreater(detraction, 0)
            split = self._terms(move).filtered(lambda l: l.account_id == account)
            self.assertAlmostEqual(split.balance, detraction)
            self.assertAlmostEqual(move.l10n_pe_fin_financed, 11800 - move.l10n_pe_fin_down_payment - detraction)
            self.assertAlmostEqual(move.l10n_pe_fin_balance, move.l10n_pe_fin_financed)
            amounts = move.l10n_pe_fin_line_ids.mapped('amount')
            self.assertLess(max(amounts) - min(amounts), 0.15)

    # -------------------------------------------------------------- intereses
    def test_interest_note_matches_schedule(self):
        move = self._invoice()
        first = move.l10n_pe_fin_line_ids[0]
        self._freeze('2026-07-15')
        wizard = self.env['l10n_pe.financing.interest.wizard'].create({'partner_ids': self.partner.ids})
        self.assertEqual((wizard.line_ids.move_id, wizard.line_ids.date_to), (move, first.date_due))
        wizard.action_create()
        note = move.debit_note_ids
        self.assertEqual((note.state, note.l10n_pe_edi_charge_reason), ('draft', '02'))
        self.assertAlmostEqual(note.amount_untaxed, first.interest)
        self.assertAlmostEqual(note.amount_tax, first.interest_tax)
        self.assertFalse(note.l10n_pe_fin_active)
        self.assertEqual(move.l10n_pe_fin_billed_to, first.date_due)
        # No se repite el periodo ya documentado.
        with self.assertRaises(UserError):
            self.env['l10n_pe.financing.interest.wizard'].create({'partner_ids': self.partner.ids}).action_create()
        with self.assertRaisesRegex(UserError, 'notas de débito'):
            move.button_draft()

    def test_interest_follows_sale_taxes(self):
        move = self._invoice(taxes=self.exo)
        self.assertFalse(move.l10n_pe_fin_total_tax)
        self._freeze('2026-07-10')
        note = move._l10n_pe_fin_create_interest_note(date(2026, 7, 10))
        self.assertEqual((note.invoice_line_ids.tax_ids, note.amount_tax), (self.exo, 0))

    def test_cron_only_when_enabled(self):
        move = self._invoice()
        self._freeze('2026-08-10')
        self.env['res.company'].search([]).l10n_pe_fin_auto_interest = False
        self.env['account.move']._cron_l10n_pe_fin_interest()
        self.assertFalse(move.debit_note_ids)
        self.company.l10n_pe_fin_auto_interest = True
        self.env['account.move']._cron_l10n_pe_fin_interest()
        self.env['account.move']._cron_l10n_pe_fin_interest()
        self.assertEqual(len(move.debit_note_ids), 1)

    # ------------------------------------------------------------------ cobro
    def test_pay_installment_on_time(self):
        move = self._invoice()
        first = move.l10n_pe_fin_line_ids[0]
        self._freeze(first.date_due)
        wizard = self._wizard(move)
        self.assertAlmostEqual(wizard.amount, first.amount)
        wizard.action_confirm()
        self.assertEqual(first.payment_state, 'paid')
        self.assertIn(move.debit_note_ids.payment_state, ('paid', 'in_payment'))
        self.assertAlmostEqual(move.l10n_pe_fin_balance, 11800 - first.principal)
        self.assertAlmostEqual(move.l10n_pe_fin_line_ids[1].current_interest, move.l10n_pe_fin_line_ids[1].interest)

    def test_whole_plan_on_time_matches_schedule(self):
        move = self._invoice()
        for row in move.l10n_pe_fin_line_ids:
            self._freeze(row.date_due)
            self._wizard(move).action_confirm()
        self.assertAlmostEqual(sum(move.debit_note_ids.mapped('amount_total')),
                               move.l10n_pe_fin_total_interest + move.l10n_pe_fin_total_tax)
        self.assertEqual((move.l10n_pe_fin_balance, move.amount_residual), (0, 0))

    def test_prepayment_reduces_interest(self):
        for application in ('next', 'last'):
            move = self._invoice()
            rows = move.l10n_pe_fin_line_ids
            planned = sum(rows[1:].mapped('interest'))
            self._freeze(rows[0].date_due)
            self._wizard(move, mode='custom', amount=6000, application=application).action_confirm()
            self.assertEqual(rows[0].payment_state, 'paid')
            self.assertEqual(rows[1].payment_state, 'paid' if application == 'next' else 'pending')
            self.assertEqual(rows[-1].payment_state, 'pending' if application == 'next' else 'paid')
            self.assertLess(sum(rows.mapped('current_interest')), planned)
            self._freeze(START)

    def test_full_cancellation_midway(self):
        move = self._invoice()
        self._freeze('2026-06-25')
        wizard = self._wizard(move, mode='full')
        self.assertAlmostEqual(wizard.interest, round(11800 * (1.4 ** (15 / 360) - 1), 2))
        wizard.action_confirm()
        self.assertEqual(move.amount_residual, 0)
        self.assertFalse(sum(move.l10n_pe_fin_line_ids.mapped('current_interest')))

    def test_late_payment_with_moratory(self):
        move = self._invoice(l10n_pe_fin_moratory_rate=12)
        first = move.l10n_pe_fin_line_ids[0]
        self._freeze('2026-07-30')
        wizard = self._wizard(move)
        self.assertAlmostEqual(wizard.moratory, round(first.principal * (1.12 ** (20 / 360) - 1), 2))
        self.assertAlmostEqual(
            wizard.interest, first.interest + round(11800 * (1.4 ** (20 / 360) - 1), 2))
        wizard.action_confirm()
        notes = move.debit_note_ids
        self.assertEqual(set(notes.mapped('l10n_pe_edi_charge_reason')), {'01', '02'})
        self.assertFalse(sum(notes.mapped('amount_residual')))
        self.assertEqual(first.payment_state, 'paid')

    def test_native_payment_also_counts(self):
        move = self._invoice()
        self._freeze('2026-07-10')
        self.env['account.payment.register'].with_context(
            active_model='account.move', active_ids=move.ids).create({
                'journal_id': self.bank.id, 'amount': move.l10n_pe_fin_line_ids[0].principal,
                'payment_date': date(2026, 7, 10)})._create_payments()
        self._freeze('2026-08-10')
        self.assertAlmostEqual(
            move._l10n_pe_fin_accrual(date(2026, 8, 10))['interest'],
            sum(move.l10n_pe_fin_line_ids[:2].mapped('interest')))

    def test_payment_limits(self):
        move = self._invoice()
        self._freeze('2026-07-10')
        for amount in (100, 20000):
            with self.assertRaises(UserError):
                self._wizard(move, mode='custom', amount=amount).action_confirm()

    def test_compensatory_notes_without_moratory(self):
        self.company.l10n_pe_collection_interest_rate = 12
        move = self._invoice()
        self._freeze('2026-07-10')
        note = move._l10n_pe_fin_create_interest_note(date(2026, 7, 10))
        note.action_post()
        self._freeze('2026-09-10')
        self.assertFalse(self.partner._l10n_pe_collection_interest(self._terms(note), date(2026, 9, 10))[0])
        self.assertTrue(self.partner._l10n_pe_collection_interest(self._terms(move)[0], date(2026, 9, 10))[0])

    def test_billing_user_can_collect(self):
        user = self.env['res.users'].create({
            'name': 'Facturación', 'login': 'fin_billing', 'company_id': self.company.id,
            'company_ids': [Command.set(self.company.ids)],
            'group_ids': [Command.set([self.env.ref('account.group_account_invoice').id])]})
        move = self._invoice(post=False, l10n_pe_fin_moratory_rate=12).with_user(user)
        move.action_post()
        self._freeze('2026-07-30')
        self.env['l10n_pe.financing.payment.wizard'].with_user(user).create({
            'move_id': move.id, 'journal_id': self.bank.id}).action_confirm()
        self.assertEqual(move.l10n_pe_fin_line_ids[0].payment_state, 'paid')

    # ------------------------------------------------------------ comprobante
    def _payment_terms_xml(self, move):
        builder = self.env['account.edi.xml.ubl_pe']
        node = {}
        builder._add_invoice_payment_terms_nodes(node, {'invoice': move})
        return node['cac:PaymentTerms']

    def test_xml_and_pdf_without_down_payment(self):
        move = self._invoice(plan=self._plan(l10n_pe_fin_down_percent=20))
        terms = self._payment_terms_xml(move)
        credit = next(t for t in terms if t['cbc:PaymentMeansID']['_text'] == 'Credito')
        quotas = [t for t in terms if t['cbc:PaymentMeansID']['_text'].startswith('Cuota')]
        self.assertEqual(len(quotas), 6)
        self.assertEqual(quotas[0]['cbc:PaymentMeansID']['_text'], 'Cuota001')
        self.assertAlmostEqual(float(credit['cbc:Amount']['_text']), 9440)
        self.assertAlmostEqual(sum(float(t['cbc:Amount']['_text']) for t in quotas), 9440)
        dues = move.get_data_dues()
        self.assertEqual([due['nro'] for due in dues], [1, 2, 3, 4, 5, 6])
        self.assertAlmostEqual(sum(due['amount'] for due in dues), 9440)
        self.assertAlmostEqual(move._l10n_pe_report_net_pending(), 9440)

    def test_schedule_report_and_mail(self):
        move = self._invoice()
        html = self.env['ir.actions.report']._render_qweb_html(
            'al_l10n_pe_financing.report_financing_schedule', move.ids)[0].decode()
        self.assertIn('TCEA', html)
        self.assertIn('10/12/2026', html)
        template = self.env.ref('account.email_template_edi_invoice')
        send = self.env['account.move.send']
        name = 'al_l10n_pe_financing.report_financing_schedule'
        data = send._get_placeholder_mail_template_dynamic_attachments_data(move, template)
        self.assertIn(name, [item.get('dynamic_report') for item in data])
        self.company.l10n_pe_fin_attach_schedule = False
        data = send._get_placeholder_mail_template_dynamic_attachments_data(move, template)
        self.assertNotIn(name, [item.get('dynamic_report') for item in data])

    def test_values_given_on_create_are_kept(self):
        move = self._invoice(post=False, l10n_pe_fin_installments=3)
        self.assertTrue(move.l10n_pe_fin_active)
        self.assertEqual((move.l10n_pe_fin_rate, len(move.l10n_pe_fin_line_ids)), (40, 3))
        note_term = self.env['account.move'].create({'move_type': 'entry', 'journal_id': self.env[
            'account.journal'].search([('type', '=', 'general'), ('company_id', '=', self.company.id)], limit=1).id})
        self.assertFalse(note_term.l10n_pe_fin_active)
