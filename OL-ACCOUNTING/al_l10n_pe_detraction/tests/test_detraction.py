# -*- coding: utf-8 -*-
from datetime import date

from odoo.exceptions import UserError, ValidationError
from odoo.tools.safe_eval import safe_eval
from odoo.tests import tagged
from odoo.tests.common import TransactionCase
from odoo.addons.al_account_base.tests.common import use_pe_company


@tagged('post_install', '-at_install')
class TestDetraction(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        use_pe_company(cls)
        cls.company = cls.env.company
        if not (cls.company.vat and len(cls.company.vat) == 11):
            cls.company.vat = '20512528458'
        cls.dtype_12 = cls.env.ref('al_l10n_pe_detraction.detraction_037')
        cls.dtype_4 = cls.env.ref('al_l10n_pe_detraction.detraction_030')
        Account = cls.env['account.account'].with_company(cls.company)
        cls.account_inc = Account.search(
            [('account_type', '=', 'income')], limit=1)
        cls.account_exp = Account.search(
            [('account_type', '=', 'expense')], limit=1)
        cls.tax_sale = cls.env['account.tax'].search([
            ('company_id', '=', cls.company.id),
            ('type_tax_use', '=', 'sale'), ('amount', '=', 18.0)], limit=1)
        cls.tax_purchase = cls.env['account.tax'].search([
            ('company_id', '=', cls.company.id),
            ('type_tax_use', '=', 'purchase'), ('amount', '=', 18.0)],
            limit=1)
        cls.journal_sale = cls.env['account.journal'].create({
            'name': 'DET Ventas Test', 'code': 'DTV', 'type': 'sale',
            'company_id': cls.company.id, 'l10n_latam_use_documents': False})
        cls.journal_purchase = cls.env['account.journal'].create({
            'name': 'DET Compras Test', 'code': 'DTC', 'type': 'purchase',
            'company_id': cls.company.id, 'l10n_latam_use_documents': False})
        cls.journal_bank = cls.env['account.journal'].search(
            [('company_id', '=', cls.company.id), ('type', '=', 'bank')],
            limit=1) or cls.env['account.journal'].create({
                'name': 'DET Banco Test', 'code': 'DTB', 'type': 'bank',
                'company_id': cls.company.id})
        cls.partner = cls.env['res.partner'].create({
            'name': 'Detracción Test SAC', 'vat': '20131312955'})
        cls.service = cls.env['product.product'].create({
            'name': 'Servicio Detracción Test', 'type': 'service',
            'l10n_pe_detraction_type_id': cls.dtype_12.id})
        cls.service_4 = cls.env['product.product'].create({
            'name': 'Construcción Test', 'type': 'service',
            'l10n_pe_detraction_type_id': cls.dtype_4.id})

    def _invoice(self, move_type, price, products=None):
        products = products or [self.service]
        journal = (self.journal_sale if move_type == 'out_invoice'
                   else self.journal_purchase)
        tax = (self.tax_sale if move_type == 'out_invoice'
               else self.tax_purchase)
        account = (self.account_inc if move_type == 'out_invoice'
                   else self.account_exp)
        move = self.env['account.move'].create({
            'move_type': move_type,
            'partner_id': self.partner.id,
            'journal_id': journal.id,
            'invoice_date': date(2025, 6, 10),
            'date': date(2025, 6, 10),
            'ref': 'F001-00000555' if move_type == 'in_invoice' else False,
            'invoice_line_ids': [(0, 0, {
                'name': product.name,
                'product_id': product.id,
                'quantity': 1.0,
                'price_unit': price,
                'account_id': account.id,
                'tax_ids': [(6, 0, tax.ids)] if tax else False,
            }) for product in products],
        })
        return move

    # ------------------------------------------------------------------
    # Catálogo y productos
    # ------------------------------------------------------------------
    def test_catalog_percentage_constraint(self):
        with self.assertRaises(ValidationError):
            self.env['l10n_pe.detraction.type'].create({
                'code': '998', 'name': 'Inválido', 'percentage': 150.0})

    def test_type_searchable_by_code(self):
        """El tipo se muestra con su código y se encuentra escribiéndolo."""
        dtype = self.env['l10n_pe.detraction.type'].search([], limit=1)
        found = self.env['l10n_pe.detraction.type'].name_search(dtype.code)
        self.assertIn(dtype.id, [r[0] for r in found])

    def test_product_sync_native_fields(self):
        self.assertEqual(self.service.l10n_pe_withhold_code, '037')
        self.assertEqual(self.service.l10n_pe_withhold_percentage, 12.0)
        # cambio de tipo re-sincroniza
        self.service.l10n_pe_detraction_type_id = self.dtype_4
        self.assertEqual(self.service.l10n_pe_withhold_code, '030')
        self.assertEqual(self.service.l10n_pe_withhold_percentage, 4.0)
        self.service.l10n_pe_detraction_type_id = self.dtype_12

    def test_catalog_sync_action(self):
        self.dtype_12.percentage = 13.0
        self.dtype_12.action_sync_products()
        self.assertEqual(self.service.l10n_pe_withhold_percentage, 13.0)
        self.dtype_12.percentage = 12.0
        self.dtype_12.action_sync_products()

    # ------------------------------------------------------------------
    # Cálculo en factura
    # ------------------------------------------------------------------
    def test_invoice_detraction_applies(self):
        move = self._invoice('out_invoice', 1000.0)  # total 1180 > 700
        self.assertTrue(move.l10n_pe_detraction_applies)
        self.assertEqual(move.l10n_pe_detraction_type_id, self.dtype_12)
        self.assertEqual(move.l10n_pe_detraction_percent, 12.0)
        # 1180 * 12% = 141.6 → redondeo a soles enteros = 142
        self.assertEqual(move.l10n_pe_detraction_amount, 142.0)
        self.assertEqual(move.l10n_pe_detraction_net, 1180.0 - 142.0)

    def test_credit_note_does_not_inherit_detraction(self):
        """La nota de crédito no lleva detracción: ni tipo ni porcentaje.

        Son campos calculados editables y se copiaban al revertir, así que la
        nota de crédito mostraba la pestaña con el tipo de la factura.
        """
        for move_type in ('in_invoice', 'out_invoice'):
            with self.subTest(move_type=move_type):
                move = self._invoice(move_type, 3000.0)
                move.action_post()
                reversal = self.env['account.move.reversal'].with_context(
                    active_model='account.move', active_ids=move.ids).create({
                        'reason': 'Prueba', 'journal_id': move.journal_id.id})
                refund = self.env['account.move'].browse(
                    reversal.refund_moves()['res_id'])
                self.assertFalse(refund.l10n_pe_detraction_type_id)
                self.assertFalse(refund.l10n_pe_detraction_percent)
                self.assertFalse(refund.l10n_pe_detraction_applies)

    def test_invoice_below_minimum(self):
        move = self._invoice('out_invoice', 500.0)  # total 590 <= 700
        self.assertFalse(move.l10n_pe_detraction_applies)
        self.assertEqual(move.l10n_pe_detraction_amount, 0.0)

    def test_invoice_dominant_percentage(self):
        move = self._invoice('out_invoice', 1000.0,
                             products=[self.service_4, self.service])
        self.assertEqual(move.l10n_pe_detraction_type_id, self.dtype_12)
        self.assertEqual(move.l10n_pe_detraction_percent, 12.0)

    def test_product_with_only_native_code(self):
        """Un producto con solo el código del catálogo 54 de l10n_pe_edi
        (configurado antes del módulo o importado) da a la factura el tipo
        del catálogo con ese código: antes quedaba sin tipo y el TXT sin
        código."""
        native = self.env['product.product'].create({
            'name': 'Solo código nativo', 'type': 'service',
            'l10n_pe_withhold_code': '037', 'l10n_pe_withhold_percentage': 12.0})
        self.assertFalse(native.l10n_pe_detraction_type_id)
        move = self._invoice('out_invoice', 1000.0, products=[native])
        self.assertEqual(move.l10n_pe_detraction_type_id, self.dtype_12)
        self.assertEqual(move.l10n_pe_detraction_percent, 12.0)
        self.assertTrue(move.l10n_pe_detraction_applies)

    def test_product_form_detraction_in_accounting_tab(self):
        """Tipo, código y porcentaje juntos en la pestaña Contabilidad."""
        from lxml import etree
        arch = etree.fromstring(self.env['product.template'].get_view(
            self.env.ref('product.product_template_form_view').id, 'form')['arch'])
        group = arch.xpath("//page[@name='invoicing']//group[@name='l10n_pe_detraction']")
        self.assertEqual(len(group), 1)
        for fname in ('l10n_pe_detraction_type_id', 'l10n_pe_withhold_code',
                      'l10n_pe_withhold_percentage'):
            self.assertEqual(len(arch.xpath("//field[@name='%s']" % fname)), 1, fname)
            self.assertTrue(group[0].xpath(".//field[@name='%s']" % fname), fname)

    def test_post_sets_operation_type(self):
        move = self._invoice('out_invoice', 1000.0)
        self.assertNotIn(move.l10n_pe_edi_operation_type,
                         ('1001', '1002', '1003', '1004'))
        move.action_post()
        self.assertEqual(move.l10n_pe_edi_operation_type, '1001')

    def test_purchase_no_operation_type_change(self):
        move = self._invoice('in_invoice', 1000.0)
        self.assertTrue(move.l10n_pe_detraction_applies)
        operation_before = move.l10n_pe_edi_operation_type
        move.action_post()
        self.assertEqual(move.l10n_pe_edi_operation_type, operation_before)

    # ------------------------------------------------------------------
    # Reparto en el asiento de la factura (opción de Ajustes)
    # ------------------------------------------------------------------
    def _enable_split(self):
        Account = self.env['account.account'].with_company(self.company)
        receivable = Account.search(
            [('code', '=', '121901')], limit=1) or Account.create({
                'code': '121901', 'name': 'Detracciones por cobrar Test',
                'account_type': 'asset_receivable', 'reconcile': True})
        payable = Account.search(
            [('code', '=', '424901')], limit=1) or Account.create({
                'code': '424901', 'name': 'Detracciones por pagar Test',
                'account_type': 'liability_payable', 'reconcile': True})
        self.company.write({
            'l10n_pe_detraction_split': True,
            'l10n_pe_detraction_receivable_account_id': receivable.id,
            'l10n_pe_detraction_payable_account_id': payable.id,
        })
        return receivable, payable

    def test_split_customer_invoice(self):
        receivable, _payable = self._enable_split()
        move = self._invoice('out_invoice', 1000.0)  # total 1180, det 142
        move.action_post()
        term_lines = move.line_ids.filtered(
            lambda l: l.display_type == 'payment_term')
        self.assertEqual(len(term_lines), 2)
        det_line = term_lines.filtered(lambda l: l.account_id == receivable)
        main_line = term_lines - det_line
        self.assertEqual(det_line.balance, 142.0)     # detracción al debe
        self.assertEqual(main_line.balance, 1038.0)   # neto en la cuenta 12
        # mismo asiento: total, balance y residual intactos
        self.assertEqual(move.amount_total, 1180.0)
        self.assertEqual(move.amount_residual, 1180.0)
        self.assertEqual(sum(move.line_ids.mapped('balance')), 0.0)

    def test_split_vendor_bill(self):
        _receivable, payable = self._enable_split()
        move = self._invoice('in_invoice', 1000.0)
        move.action_post()
        term_lines = move.line_ids.filtered(
            lambda l: l.display_type == 'payment_term')
        self.assertEqual(len(term_lines), 2)
        det_line = term_lines.filtered(lambda l: l.account_id == payable)
        main_line = term_lines - det_line
        self.assertEqual(det_line.balance, -142.0)    # detracción al haber
        self.assertEqual(main_line.balance, -1038.0)  # neto al proveedor
        self.assertEqual(move.amount_residual, 1180.0)

    def test_split_requires_accounts(self):
        from odoo.exceptions import UserError
        self.company.l10n_pe_detraction_split = True
        self.company.l10n_pe_detraction_receivable_account_id = False
        move = self._invoice('out_invoice', 1000.0)
        with self.assertRaises(UserError):
            move.action_post()

    def test_split_disabled_keeps_single_line(self):
        self.company.l10n_pe_detraction_split = False
        move = self._invoice('out_invoice', 1000.0)
        move.action_post()
        term_lines = move.line_ids.filtered(
            lambda l: l.display_type == 'payment_term')
        self.assertEqual(len(term_lines), 1)

    def test_split_lifecycle_draft_edit_repost(self):
        """Publicar → borrador → cambiar monto → republicar: el reparto se
        recalcula y el asiento queda balanceado (la sincronización de
        términos en borrador puede reutilizar la línea de detracción)."""
        receivable, _payable = self._enable_split()
        move = self._invoice('out_invoice', 1000.0)
        move.action_post()
        for price, det_expected in ((2000.0, 240.0), (500.0, 0.0),
                                    (3000.0, 425.0)):
            move.button_draft()
            move.invoice_line_ids.write({'price_unit': price})
            move.action_post()
            term_lines = move.line_ids.filtered(
                lambda l: l.display_type == 'payment_term')
            det_lines = term_lines.filtered(
                lambda l: l.account_id == receivable)
            total = move.amount_total
            self.assertEqual(sum(move.line_ids.mapped('balance')), 0.0,
                             'asiento desbalanceado con precio %s' % price)
            if det_expected:
                det = round(total * 0.12)
                self.assertEqual(len(term_lines), 2)
                self.assertEqual(det_lines.balance, det)
                self.assertEqual((term_lines - det_lines).balance,
                                 total - det)
            else:
                self.assertEqual(len(term_lines), 1)
                self.assertFalse(det_lines)
                self.assertNotEqual(term_lines.account_id, receivable)
        # re-publicación sin cambios: reparto estable
        move.button_draft()
        move.action_post()
        term_lines = move.line_ids.filtered(
            lambda l: l.display_type == 'payment_term')
        self.assertEqual(len(term_lines), 2)
        self.assertEqual(sum(move.line_ids.mapped('balance')), 0.0)

    def test_split_not_applied_below_minimum(self):
        self._enable_split()
        move = self._invoice('out_invoice', 500.0)  # 590 <= 700: no aplica
        move.action_post()
        term_lines = move.line_ids.filtered(
            lambda l: l.display_type == 'payment_term')
        self.assertEqual(len(term_lines), 1)

    # ------------------------------------------------------------------
    # Depósito y constancia
    # ------------------------------------------------------------------
    def test_deposit_refused_below_minimum(self):
        """Bajo el mínimo no hay detracción: ni botón ni depósito a mano."""
        move = self._invoice('in_invoice', 500.0)  # 590 <= 700
        move.action_post()
        self.assertFalse(move.l10n_pe_detraction_applies)
        wizard = self.env['l10n_pe.detraction.deposit.wizard'].create({
            'move_id': move.id,
            'journal_id': self.journal_bank.id,
            'payment_date': date(2025, 6, 15),
            'constancy_number': '2025-000999',
            'amount': 50.0,
        })
        with self.assertRaises(UserError):
            wizard.action_confirm()
        self.assertFalse(move.l10n_pe_detraction_number)

    def test_deposit_wizard_purchase(self):
        move = self._invoice('in_invoice', 1000.0)
        move.action_post()
        wizard = self.env['l10n_pe.detraction.deposit.wizard'].create({
            'move_id': move.id,
            'journal_id': self.journal_bank.id,
            'payment_date': date(2025, 6, 15),
            'constancy_number': '2025-000123',
        })
        self.assertEqual(wizard.amount, move.l10n_pe_detraction_amount)
        wizard.action_confirm()
        self.assertEqual(move.l10n_pe_detraction_number, '2025-000123')
        self.assertEqual(move.l10n_pe_detraction_date, date(2025, 6, 15))
        # v19: el pago queda registrado y vinculado (el asiento contable
        # nace al conciliar el extracto); la factura pasa a "En proceso de
        # pago" por el parcial de la detracción
        self.assertIn(move.payment_state, ('in_payment', 'paid', 'partial'))
        payment = self.env['account.payment'].search(
            [('partner_id', '=', self.partner.id),
             ('amount', '=', move.l10n_pe_detraction_amount)], limit=1)
        self.assertTrue(payment)
        self.assertIn(payment.state, ('in_process', 'paid'))
        self.assertEqual(payment.payment_type, 'outbound')
        # Queda enlazado a su comprobante: Perú ▸ Detracciones ▸ Depósitos
        self.assertEqual(payment.l10n_pe_detraction_move_id, move)
        deposits = self._action_records('al_l10n_pe_detraction.action_detraction_deposits')
        self.assertIn(payment, deposits)

    def _action_records(self, xmlid):
        action = self.env.ref(xmlid)
        return self.env[action.res_model].search(safe_eval(action.domain or '[]'))

    def test_detraction_menu_actions(self):
        """Perú ▸ Detracciones: cada lista muestra lo suyo."""
        sale = self._invoice('out_invoice', 1000.0)
        bill = self._invoice('in_invoice', 1000.0)
        small = self._invoice('out_invoice', 100.0)
        (sale | bill | small).action_post()
        out = self._action_records('al_l10n_pe_detraction.action_detraction_out_invoices')
        self.assertIn(sale, out)
        self.assertNotIn(bill, out)
        self.assertNotIn(small, out)
        self.assertIn(bill, self._action_records('al_l10n_pe_detraction.action_detraction_in_invoices'))
        analysis = self._action_records('al_l10n_pe_detraction.action_detraction_analysis')
        self.assertTrue({sale, bill} <= set(analysis))
        products = self._action_records('al_l10n_pe_detraction.action_detraction_products')
        self.assertIn(self.service.product_tmpl_id, products)

    def test_deposit_wizard_with_split_pays_only_detraction(self):
        """Depositar la detracción no puede saldar la deuda con el tercero.

        Con el reparto activo la factura tiene dos líneas de plazo, y
        Odoo 19 las trata como cuotas: registrar el pago sobre el
        comprobante entero emitía una por cuota, de modo que el depósito
        de la detracción daba por pagado también el neto del proveedor.
        """
        _receivable, payable = self._enable_split()
        move = self._invoice('in_invoice', 2000.0)
        move.action_post()
        detraccion = move.l10n_pe_detraction_amount
        neto = move.l10n_pe_detraction_net

        # Odoo 19 solo genera el asiento del pago —y por tanto concilia—
        # si el método de pago tiene cuenta de pagos pendientes.
        metodo = self.journal_bank.outbound_payment_method_line_ids[:1]
        if metodo and not metodo.payment_account_id:
            Account = self.env['account.account'].with_company(self.company)
            metodo.payment_account_id = Account.search(
                [('code', '=', '104902')], limit=1) or Account.create({
                    'code': '104902', 'name': 'Pagos pendientes Test',
                    'account_type': 'asset_current', 'reconcile': True})

        pagos_antes = self.env['account.payment'].search_count(
            [('company_id', '=', self.company.id)])
        wizard = self.env['l10n_pe.detraction.deposit.wizard'].create({
            'move_id': move.id,
            'journal_id': self.journal_bank.id,
            'payment_date': date(2025, 6, 15),
            'constancy_number': '2025-000456',
        })
        wizard.action_confirm()

        pagos_nuevos = self.env['account.payment'].search(
            [('company_id', '=', self.company.id)],
            order='id desc', limit=5)
        creados = self.env['account.payment'].search_count(
            [('company_id', '=', self.company.id)]) - pagos_antes
        self.assertEqual(
            creados, 1,
            'El depósito debe emitir un único pago, no uno por cuota')
        self.assertEqual(pagos_nuevos[0].amount, detraccion)

        term_lines = move.line_ids.filtered(
            lambda l: l.display_type == 'payment_term')
        linea_det = term_lines.filtered(lambda l: l.account_id == payable)
        linea_prov = term_lines - linea_det
        self.assertTrue(linea_det.reconciled,
                        'La línea de la detracción queda saldada')
        self.assertFalse(linea_prov.reconciled,
                         'La deuda con el proveedor sigue viva')
        self.assertAlmostEqual(abs(linea_prov.amount_residual), neto, 2)
        self.assertAlmostEqual(move.amount_residual, neto, 2)

    # ------------------------------------------------------------------
    # Correcciones de la auditoría (19.0.12)
    # ------------------------------------------------------------------
    def test_operation_type_follows_catalog_51(self):
        """El tipo de operación 100x depende del código (catálogo 51)."""
        cargo = self.env['product.product'].create({
            'name': 'Transporte de carga Test', 'type': 'service',
            'l10n_pe_detraction_type_id':
                self.env.ref('al_l10n_pe_detraction.detraction_027').id})
        move = self._invoice('out_invoice', 1000.0, products=[cargo])
        move.action_post()
        self.assertEqual(move.l10n_pe_edi_operation_type, '1004')

    def test_manual_type_drives_percent_and_applies(self):
        """Elegir el tipo a mano recalcula el porcentaje y la aplicabilidad."""
        plain = self.env['product.product'].create({
            'name': 'Servicio sin SPOT Test', 'type': 'service'})
        move = self._invoice('out_invoice', 1000.0, products=[plain])
        self.assertFalse(move.l10n_pe_detraction_applies)
        move.l10n_pe_detraction_type_id = self.dtype_4
        self.assertEqual(move.l10n_pe_detraction_percent, 4.0)
        self.assertTrue(move.l10n_pe_detraction_applies)
        self.assertEqual(move.l10n_pe_detraction_amount, 47.0)  # 1180 × 4 %

    def test_spot_follows_invoice_percent(self):
        """El bloque «Detraccion» del XML usa el % corregido en la factura."""
        move = self._invoice('out_invoice', 1000.0)
        move.l10n_pe_detraction_percent = 10.0
        move.l10n_pe_edi_operation_type = '1001'
        self.assertEqual(move.l10n_pe_detraction_amount, 118.0)
        spot = move._l10n_pe_edi_get_spot()
        self.assertEqual(spot['payment_percent'], 10.0)
        self.assertEqual(spot['amount'], 118.0)
        self.assertEqual(spot['payment_means_id'], self.dtype_12.code)

    def test_split_edi_installments_exclude_detraction(self):
        """Con reparto, las cuotas del XML de crédito son solo el neto."""
        self._enable_split()
        move = self._invoice('out_invoice', 1000.0)  # total 1180, det 142
        move.invoice_date_due = date(2025, 7, 10)
        move.action_post()
        node = {}
        self.env['account.edi.xml.ubl_pe']._add_invoice_payment_terms_nodes(
            node, {'invoice': move})
        cuotas = [term for term in node['cac:PaymentTerms']
                  if str(term['cbc:PaymentMeansID']['_text']).startswith('Cuota')]
        self.assertEqual(len(cuotas), 1)
        self.assertEqual(float(cuotas[0]['cbc:Amount']['_text']), 1038.0)

    def test_split_raises_when_installment_smaller_than_detraction(self):
        self._enable_split()
        term = self.env['account.payment.term'].create({
            'name': '10 cuotas Test',
            'line_ids': [(0, 0, {'value': 'percent', 'value_amount': 10.0,
                                 'nb_days': 30 * (i + 1)})
                         for i in range(10)],
        })
        move = self._invoice('out_invoice', 1000.0)
        move.invoice_payment_term_id = term
        from odoo.exceptions import UserError
        with self.assertRaises(UserError):
            move.action_post()

    def test_deposit_wizard_refuses_second_deposit(self):
        from odoo.exceptions import UserError
        move = self._invoice('in_invoice', 1000.0)
        move.action_post()
        values = {
            'move_id': move.id, 'journal_id': self.journal_bank.id,
            'payment_date': date(2025, 6, 15),
            'constancy_number': '2025-000777'}
        Wizard = self.env['l10n_pe.detraction.deposit.wizard']
        Wizard.create(values).action_confirm()
        with self.assertRaises(UserError):
            Wizard.create(dict(values, constancy_number='2025-000778')
                          ).action_confirm()

    def test_register_payment_leaves_detraction_out(self):
        """Pagar la factura con reparto no incluye la línea de detracción."""
        _receivable, payable = self._enable_split()
        move = self._invoice('in_invoice', 1000.0)
        move.action_post()
        wizard = self.env['account.payment.register'].with_context(
            active_model='account.move', active_ids=move.ids).create({})
        self.assertTrue(wizard.line_ids)
        self.assertNotIn(payable, wizard.line_ids.account_id)
        self.assertAlmostEqual(wizard.amount, 1038.0, 2)

    # ------------------------------------------------------------------
    # Líneas sin producto (anticipo de Odoo 19): el XML salía con 1001 y
    # sin el bloque «Detraccion» (rechazo 3127 del OSE) y el PDF sin recuadro
    # ------------------------------------------------------------------

    def _invoice_without_product(self, price):
        move = self._invoice('out_invoice', price)
        move.invoice_line_ids.product_id = False
        return move

    def test_post_operation_type_without_detraction_refused(self):
        product = self.env['product.product'].create({
            'name': 'Sin detracción', 'type': 'service'})
        move = self._invoice('out_invoice', 1000.0, products=[product])
        move.l10n_pe_edi_operation_type = '1001'
        self.assertFalse(move.l10n_pe_detraction_applies)
        with self.assertRaisesRegex(UserError, 'no tiene detracción'):
            move.action_post()

    def test_line_without_product_manual_type_builds_spot(self):
        move = self._invoice_without_product(1000.0)
        self.assertFalse(move.l10n_pe_detraction_applies)
        move.l10n_pe_detraction_type_id = self.dtype_4
        move.l10n_pe_edi_operation_type = '1001'
        self.assertTrue(move.l10n_pe_detraction_applies)
        self.assertEqual(move.l10n_pe_detraction_percent, 4.0)
        spot = move._l10n_pe_edi_get_spot()
        self.assertEqual(spot['id'], 'Detraccion')
        self.assertEqual(spot['payment_means_id'], '030')
        self.assertEqual(spot['payment_percent'], 4.0)
        # 1180 * 4 % = 47.2 → 47 en soles enteros
        self.assertEqual(spot['amount'], 47.0)

    def test_view_shows_tab_in_draft_with_operation_type(self):
        from lxml import etree
        arch = etree.fromstring(self.env['account.move'].get_view(
            self.env.ref('account.view_move_form').id, 'form')['arch'])
        page = arch.xpath("//page[@name='l10n_pe_detraction']")[0]
        self.assertIn("l10n_pe_edi_operation_type in ('1001'", page.get('invisible'))

    def test_downpayment_from_sale_order(self):
        if 'sale.order' not in self.env:
            self.skipTest('sale no está instalado')
        order = self.env['sale.order'].create({
            'partner_id': self.partner.id,
            'company_id': self.company.id,
            'order_line': [(0, 0, {
                'product_id': self.service_4.id,
                'product_uom_qty': 1.0,
                'price_unit': 10000.0,
                'tax_ids': [(6, 0, self.tax_sale.ids)],
            })],
        })
        order.action_confirm()
        wizard = self.env['sale.advance.payment.inv'].with_context(
            active_model='sale.order', active_ids=order.ids).create({
                'advance_payment_method': 'percentage',
                'amount': 30.0,
            })
        wizard.create_invoices()
        invoice = order.invoice_ids
        self.assertEqual(len(invoice), 1)
        self.assertFalse(invoice.invoice_line_ids.filtered(
            lambda l: l.display_type == 'product').product_id)
        self.assertEqual(invoice.l10n_pe_detraction_type_id, self.dtype_4)
        self.assertEqual(invoice.l10n_pe_detraction_percent, 4.0)
        self.assertTrue(invoice.l10n_pe_detraction_applies)
        invoice.l10n_pe_edi_operation_type = '1001'
        self.assertEqual(invoice._l10n_pe_edi_get_spot()['payment_means_id'], '030')
