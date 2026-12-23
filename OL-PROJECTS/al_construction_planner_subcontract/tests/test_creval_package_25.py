# -*- coding: utf-8 -*-
"""Paquete 25 de CREVAL: formato del valorizado de contrata (CR-191, CR-192) y
del resumen de valorizaciones (CR-193 a CR-195), con las cifras de la obra de
ejemplo ZZ-FMT del requerimiento. Datos ficticios."""
from datetime import date

from freezegun import freeze_time

from odoo import Command
from odoo.tests import new_test_user, tagged

from .test_contract_terms_creval import PHOTO, ContractTermsCommon

PARTIDAS = [
    # (título, ítem, nombre, metrado, precio, valorizado)
    ('01 TABIQUERÍA DRYWALL', '01.01', 'Tabique drywall 12 cm', 100.0, 80.0, 40.0),
    ('01 TABIQUERÍA DRYWALL', '01.02', 'Tabique drywall resistente al fuego', 50.0, 120.0, 0.0),
    ('02 FALSO CIELO RASO', '02.01', 'Falso cielo raso de baldosa acústica', 200.0, 45.0, 50.0),
    ('02 FALSO CIELO RASO', '02.02', 'Cenefa de drywall', 80.0, 25.0, 0.0),
]
REPORT = 'al_construction_planner_subcontract.report_contract_'


@tagged('post_install', '-at_install')
class TestCrevalPackage25(ContractTermsCommon):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        env = cls.env
        group = 'al_construction_planner.group_planner_'
        cls.resident = new_test_user(env, 'residente_p25', name='ZZ Residente (test 25)',
                                     groups=f'{group}user')
        cls.coordinator = new_test_user(env, 'coordinador_p25', name='ZZ Coordinador (test 25)',
                                        groups=f'{group}user')
        cls.treasury = new_test_user(env, 'tesoreria_p25', name='ZZ Tesorería (test 25)',
                                     groups='account.group_account_invoice')
        for user in cls.resident | cls.coordinator | cls.treasury:
            user.write({'company_ids': [Command.set(cls.company.ids)],
                        'company_id': cls.company.id})
        cls.customer = env['res.partner'].create({
            'name': 'ZZ BANCO S.A.', 'street': 'Jr. Central 456', 'city': 'Lima'})
        cls.site_contact = env['res.partner'].create({
            'name': 'Obra piso 16', 'type': 'delivery', 'parent_id': cls.customer.id,
            'street': 'Av. Ejemplo 123, piso 16', 'city': 'San Isidro'})
        cls.site = env['project.project'].create({
            'name': 'ZZ-FMT ZZ Oficina piso 16 (Prueba)', 'is_construction_site': True,
            'partner_id': cls.customer.id, 'user_id': cls.coordinator.id})
        if 'allow_billable' in cls.site._fields:
            cls.site.write({'allow_billable': True, 'partner_id': cls.customer.id})
        if not cls.site.account_id:
            cls.site._create_analytic_account()
        cls.site.construction_level_template_id = cls.project.construction_level_template_id
        cls.site.write({'construction_week_start_day': '0', 'construction_settlement_day': '0',
                        'construction_payment_day': '4'})
        cls.levels = cls.site.construction_level_template_id.line_ids.sorted('sequence')
        cls.floor = cls._node('PISO 16', 0)
        cls.site_plan = env['construction.resource.plan'].create({'project_id': cls.site.id})
        cls.tasks, titles, lines = [], {}, []
        for title, item, name, qty, price, _valued in PARTIDAS:
            if title not in titles:
                titles[title] = cls._node(title, 1, cls.floor)
            task = cls._node('%s %s' % (item, name), 2, titles[title], item)
            cls.tasks.append(task)
            lines.append(cls._plan_line(task, cls.act_wall, qty, price, 'creval_tab'))
        cls.electric_stage = env['construction.stage'].create({
            'name': 'Eléctricas (test 25)', 'code': 'creval_ele', 'sequence': 501})
        cls.act_electric = cls.act_seal.copy({
            'code': 'TC-ELE25', 'name': 'Instalaciones eléctricas (test 25)',
            'stage': 'creval_ele', 'default_price': 100.0})
        cls.electric_task = cls._node('03 Instalaciones eléctricas', 1, cls.floor)
        cls.electric = cls._node('Salidas de luz', 2, cls.electric_task)
        lines.append(cls._plan_line(cls.electric, cls.act_electric, 100.0, 100.0, 'creval_ele'))
        env['construction.resource.plan.line'].create(lines)
        cls.site_plan.action_request_approval()
        cls.terms = cls._condition('Contrato de obra (test 25)', 30.0, 2.0, 'all')
        cls.terms_electric = cls._condition('Solo fondo (test 25)', 0.0, 0.0, 'first')
        cls.drywall = env['res.partner'].create({'name': 'ZZ DRYWALL S.A.C.'})
        cls.electrician = env['res.partner'].create({'name': 'ZZ ELÉCTRICA S.A.C.'})
        # Pago sin cuenta de tránsito: no tiene asiento hasta conciliar el banco.
        cls.bank = env['account.journal'].create({
            'name': 'Banco (test 25)', 'code': 'BT25', 'type': 'bank',
            'company_id': cls.company.id})
        cls.bank.outbound_payment_method_line_ids.payment_account_id = False

    # ------------------------------------------------------------------
    # Datos
    # ------------------------------------------------------------------
    @classmethod
    def _node(cls, name, level, parent=None, item=False):
        return cls.env['project.task'].create({
            'name': name, 'project_id': cls.site.id, 'construction_item': item,
            'construction_level_line_id': cls.levels[level].id,
            'parent_id': parent.id if parent else False})

    @classmethod
    def _plan_line(cls, task, activity, qty, price, stage):
        return {'plan_id': cls.site_plan.id, 'task_id': task.id, 'resource_type': 'contract',
                'activity_id': activity.id, 'stage': stage, 'qty_planned': qty,
                'price_unit_planned': price, 'product_uom_id': activity.uom_id.id}

    @classmethod
    def _condition(cls, name, advance, discount, titles):
        scheme = [
            {'sequence': 30, 'name': 'Deductivos', 'kind': 'deduction', 'base': 'own',
             'sign': 'subtract', 'invoice_mode': 'own_line'},
            {'sequence': 40, 'name': 'IGV', 'kind': 'tax', 'base': 'subtotal', 'percent': 18.0,
             'sign': 'add', 'invoice_mode': 'tax'},
            {'sequence': 60, 'name': 'Fondo de garantía', 'kind': 'retention', 'base': 'total',
             'sign': 'subtract', 'invoice_mode': 'installment'}]
        if discount:
            scheme.append({'sequence': 20, 'name': 'Descuento', 'kind': 'price_adjustment',
                           'base': 'direct_additional', 'percent': discount, 'sign': 'subtract',
                           'invoice_mode': 'service_line'})
        if advance:
            scheme.append({'sequence': 50, 'name': 'Adelanto', 'kind': 'advance', 'base': 'total',
                           'sign': 'subtract', 'invoice_mode': 'regularization'})
        return cls.env['construction.contract.condition'].create({
            'name': name, 'advance_pct': advance, 'guarantee_pct': 5.0, 'guarantee_days': 365,
            'frequency': 'weekly', 'valuation_titles': titles,
            'scheme_line_ids': [Command.create(vals) for vals in scheme]})

    def _contract(self, partner, terms, stage, name, specialty):
        self.env['construction.plan.contract.wizard'].with_context(
            default_plan_id=self.site_plan.id, construction_selection_project=True,
        ).create({'stage': stage, 'partner_id': partner.id, 'condition_id': terms.id,
                  'date_start': date(2027, 1, 4)}).action_assign()
        order = self.env['purchase.order'].search([
            ('partner_id', '=', partner.id),
            ('construction_project_id', '=', self.site.id)])
        order.write({'name': name, 'construction_specialty': specialty})
        order.button_confirm()
        return order

    def _site_progress(self, task, activity, qty, day):
        self.env['construction.task.progress'].create({
            'task_id': task.id, 'activity_id': activity.id, 'date': day, 'qty': qty,
            'attachment_ids': [Command.create({'name': 'foto.jpg', 'datas': PHOTO})],
        }).action_validate()

    def _pay(self, moves, amount=None, day=date(2027, 1, 15), group=False):
        """Registra el pago con «Registrar pago»."""
        wizard = self.env['account.payment.register'].with_context(
            active_model='account.move', active_ids=moves.ids).create({
                'journal_id': self.bank.id, 'payment_date': day, 'group_payment': group})
        if amount is not None:
            wizard.amount = amount
        return wizard._create_payments()

    def _approve(self, settlement):
        settlement.action_submit()
        settlement.action_validate()
        self.assertEqual(settlement.state, 'approved')
        settlement.payment_date = date(2027, 1, 15)
        invoice = settlement.invoice_id
        if invoice.state == 'draft':
            self._post(invoice, date(2027, 1, 12))
        return settlement

    def _zz(self, pay_advance=True, advance=True):
        """Las dos órdenes de ZZ-FMT con su valorización del 04 al 10/01/2027."""
        self.order = self._contract(self.drywall, self.terms, 'creval_tab', 'P00091', 'Drywall')
        self.order2 = self._contract(self.electrician, self.terms_electric, 'creval_ele',
                                     'P00092', 'Instalaciones eléctricas')
        self.advance = self.env['account.move']
        if advance:
            self.advance = self.env['account.move'].browse(
                self.order.action_construction_register_advance()['res_id'])
            self._post(self.advance, date(2027, 1, 4))
            if pay_advance:
                self._pay(self.advance, day=date(2027, 1, 5))
        for task, partida in zip(self.tasks, PARTIDAS):
            if partida[5]:
                self._site_progress(task, self.act_wall, partida[5], date(2027, 1, 6))
        self._site_progress(self.electric, self.act_electric, 20.0, date(2027, 1, 6))
        settlements = self.env['construction.contract.settlement']._prepare_terms_settlements(
            today=date(2027, 1, 13)).filtered(lambda s: s.project_id == self.site)
        self.valuation = settlements.filtered(lambda s: s.purchase_order_id == self.order)
        self.valuation2 = settlements.filtered(lambda s: s.purchase_order_id == self.order2)
        self.assertEqual((len(self.valuation), len(self.valuation2)), (1, 1))
        self._approve(self.valuation)
        self._approve(self.valuation2)

    def _row(self, order):
        self.env.flush_all()
        self.env['construction.contract.summary.report'].invalidate_model()
        return self.env['construction.contract.summary.report'].search(
            [('order_id', '=', order.id)])

    def _sale(self, shipping):
        """Enlaza la obra con su venta S00091 (solo con Ventas instalada)."""
        if 'sale_order_id' not in self.site._fields:
            self.skipTest('La base no tiene ventas con proyecto.')
        product = self.env['product.product'].create({
            'name': 'Obra (test 25)', 'type': 'service', 'sale_ok': True})
        sale = self.env['sale.order'].create({
            'name': 'S00091', 'partner_id': self.customer.id,
            'partner_shipping_id': shipping.id,
            'order_line': [Command.create({'product_id': product.id})]})
        self.site.sale_line_id = sale.order_line[:1]
        self.assertEqual(self.site.sale_order_id, sale)
        return sale

    def _html(self, name, records, user=None):
        report = self.env['ir.actions.report']
        if user:
            report = report.with_user(user)
        return report._render_qweb_html(REPORT + name, records.ids)[0].decode()

    def _assert_amounts(self, row, expected):
        keys = ('amount_contract', 'amount_valued', 'amount_paid', 'advance_granted',
                'guarantee_amount', 'amount_deductions', 'amount_balance')
        self.assertEqual([round(row[key], 2) for key in keys], expected)

    # ------------------------------------------------------------------
    # CR-191
    # ------------------------------------------------------------------
    def test_cr191_site_address(self):
        """Dirección de entrega de la venta, sede y contacto, en ese orden."""
        self.assertEqual(self.site._construction_site_address(), 'Jr. Central 456, Lima')
        sale = self._sale(self.site_contact)
        address = 'Av. Ejemplo 123, piso 16, San Isidro'
        self.assertEqual(self.site._construction_site_address(), address)
        self.assertEqual(self.site.with_user(self.resident)._construction_site_address(), address)
        sale.partner_shipping_id = self.customer
        self.assertEqual(self.site._construction_site_address(), 'Jr. Central 456, Lima')

    def test_cr191_titles_and_items(self):
        self._zz()
        groups = self.valuation._report_groups()
        self.assertEqual([(g[0].name, g[2], len(g[1])) for g in groups], [
            ('PISO 16', 0, 0), ('01 TABIQUERÍA DRYWALL', 1, 1), ('02 FALSO CIELO RASO', 1, 1)])
        line = groups[1][1]
        self.assertEqual(line._report_item(), ('01.01', 'Tabique drywall 12 cm'))
        # Sin código, la celda queda vacía y el nombre completo.
        line2 = self.valuation2.line_ids
        self.assertEqual(line2._report_item(), ('', 'Salidas de luz'))
        # El código solo se quita si es el de la partida.
        line.task_id.write({'construction_item': '01.0'})
        self.assertEqual(line._report_item(), ('01.0', '01.01 Tabique drywall 12 cm'))
        line.task_id.write({'construction_item': '01'})
        self.assertEqual(line._report_item(), ('01', '01.01 Tabique drywall 12 cm'))
        line.task_id.write({'construction_item': '01.01'})
        # «Primer nivel»: se corrige en la condición y lo toma el siguiente impreso.
        self.terms.valuation_titles = 'first'
        self.assertEqual([(g[0].name, len(g[1])) for g in self.valuation._report_groups()],
                         [('PISO 16', 2)])

    def test_cr191_five_levels(self):
        template = self.env['construction.level.template'].create({
            'name': 'Cinco niveles (test 25)', 'line_ids': [
                Command.create({'sequence': i, 'name': name, 'role': role})
                for i, (name, role) in enumerate([
                    ('Torre', 'group'), ('Piso', 'group'), ('Frente', 'group'),
                    ('Título', 'group'), ('Partida', 'space')], start=1)]})
        site = self.env['project.project'].create({
            'name': 'ZZ-CIN (test 25)', 'is_construction_site': True,
            'construction_level_template_id': template.id})
        parent, nodes = self.env['project.task'], []
        for level in template.line_ids.sorted('sequence'):
            parent = self.env['project.task'].create({
                'name': level.name, 'project_id': site.id, 'parent_id': parent.id,
                'construction_level_line_id': level.id})
            nodes.append(parent)
        self._zz()
        self.valuation.line_ids[0].task_id = nodes[-1]
        groups = self.valuation._report_groups()
        titles = [(g[0].name, g[2]) for g in groups]
        for depth, name in enumerate(['Torre', 'Piso', 'Frente', 'Título']):
            self.assertEqual(titles.count((name, depth)), 1)
        self.assertNotIn('Partida', [name for name, _depth in titles])
        self.assertEqual(sum(len(g[1]) for g in groups), len(self.valuation.line_ids))

    def test_cr191_printed_by_resident(self):
        self._sale(self.site_contact)
        self._zz()
        html = self._html('valuation', self.valuation, self.resident)
        for text in ('Av. Ejemplo 123, piso 16, San Isidro', '01 TABIQUERÍA DRYWALL',
                     '02 FALSO CIELO RASO', 'Tabique drywall 12 cm', '28,910.00', '8,673.00',
                     '30.00 %', '14.17 %', '44.17 %', '12,769.55'):
            self.assertIn(text, html)
        self.assertNotIn('01.01 Tabique', html)
        self.assertEqual(html.count('01 TABIQUERÍA DRYWALL'), 1)

    # ------------------------------------------------------------------
    # CR-192
    # ------------------------------------------------------------------
    def test_cr192_payments(self):
        self._zz()
        self.assertEqual(self.order.amount_total, 29500.0)
        self.assertEqual(self.valuation.amount_to_pay, 4096.55)
        rows = self.valuation.with_user(self.resident)._report_payments()

        def read(rows):
            return [(round(r['amount'], 2), round(r['paid'], 2), round(r['pct'] * 100, 2),
                     round(r['balance'], 2)) for r in rows]
        self.assertEqual(read(rows), [(8673.0, 8673.0, 30.0, 0.0), (4096.55, 0.0, 14.17, 4096.55)])
        self.assertEqual(rows[0]['invoice'], self.advance.name)
        self.assertEqual(read([self.valuation._report_payments_total(rows)]),
                         [(12769.55, 8673.0, 44.17, 4096.55)])
        payment = self._pay(self.valuation.invoice_id, 4096.55)
        self.assertFalse(payment.move_id)
        self.assertEqual(self.valuation.invoice_id.payment_state, 'in_payment')
        self.assertEqual(self.valuation.invoice_id.amount_residual,
                         self.valuation.invoice_id.amount_total)
        rows = self.valuation._report_payments()
        self.assertEqual(read(rows)[1], (4096.55, 4096.55, 14.17, 0.0))
        # Sin adelanto en las condiciones no hay fila «Adelanto».
        self.assertEqual(read(self.valuation2._report_payments()), [(2242.0, 0.0, 19.0, 2242.0)])

    def test_cr192_advance_not_requested(self):
        self._zz(advance=False)
        row = self.valuation._report_payments()[0]
        self.assertEqual((row['name'], row['amount'], row['paid'], row['invoice'], row['state']),
                         ('Adelanto', 8673.0, 0.0, '', 'Por solicitar'))

    def test_cr192_guarantee_returned(self):
        """El fondo devuelto tiene su fila: el total sigue siendo el pagado."""
        self._zz()
        invoice = self.valuation.invoice_id
        self._pay(invoice, 4096.55)
        self._pay(invoice, 315.12)
        rows = self.valuation._report_payments()
        self.assertEqual([round(r['paid'], 2) for r in rows], [8673.0, 4096.55, 315.12])
        self.assertEqual(round(self.valuation._report_payments_total(rows)['balance'], 2), 0.0)
        self._assert_amounts(self._row(self.order),
                             [28910.0, 6302.38, 13084.67, 8673.0, 0.0, 0.0, 15825.33])

    # ------------------------------------------------------------------
    # CR-193
    # ------------------------------------------------------------------
    def test_cr193_number_by_week(self):
        self._zz()
        report = self._row(self.order).with_user(self.treasury)
        with freeze_time('2027-01-13 15:00:00'):
            self.assertEqual(report._report_number(self.site), 'ZZ-FMT-RV-0001')
        with freeze_time('2027-01-16 15:00:00'):
            self.assertEqual(report._report_number(self.site), 'ZZ-FMT-RV-0001')
        with freeze_time('2027-01-20 15:00:00'):
            self.assertEqual(report._report_number(self.site), '')
        self.valuation2.payment_date = date(2027, 1, 22)
        with freeze_time('2027-01-20 15:00:00'):
            self.assertEqual(report._report_number(self.site), 'ZZ-FMT-RV-0002')

    def test_cr193_resident(self):
        self.assertEqual(self.site._construction_site_resident(), self.coordinator)
        # El residente del portal se prueba en al_construction_portal.

    # ------------------------------------------------------------------
    # CR-194
    # ------------------------------------------------------------------
    def test_cr194_summary(self):
        self._zz()
        rows = self._row(self.order) | self._row(self.order2)
        self._assert_amounts(rows[0], [28910.0, 6302.38, 8673.0, 8673.0, 315.12, 0.0, 19921.88])
        self._assert_amounts(rows[1], [11800.0, 2360.0, 0.0, 0.0, 118.0, 0.0, 11682.0])
        self.assertEqual([round(r.valued_pct * 100, 2) for r in rows], [21.80, 20.0])
        [(_currency, _rows, totals)] = rows._report_blocks()
        self.assertEqual({key: round(value, 4) for key, value in totals.items()}, {
            'amount_contract': 40710.0, 'amount_valued': 8662.38, 'amount_paid': 8673.0,
            'advance_granted': 8673.0, 'guarantee_amount': 433.12, 'amount_deductions': 0.0,
            'amount_balance': 31603.88, 'valued_pct': 0.2128})
        # El grupo de la lista: el % de las sumas.
        [(pct, balance)] = rows._read_group(
            [('project_id', '=', self.site.id)], [], ['valued_pct:avg', 'amount_balance:sum'])
        self.assertEqual((round(pct * 100, 2), round(balance, 2)), (21.28, 31603.88))
        contract = self.valuation.summary_ids.filtered(lambda r: r.key == 'total').amount_contract
        self.assertEqual(rows[0].amount_contract, contract)
        # El pago en proceso ya cuenta, en los cuatro lugares.
        self._pay(self.valuation.invoice_id, 4096.55)
        self._assert_amounts(self._row(self.order),
                             [28910.0, 6302.38, 12769.55, 8673.0, 315.12, 0.0, 15825.33])
        self.order.invalidate_recordset()
        self.assertEqual(self.order.construction_amount_paid, 12769.55)
        self.assertEqual(round(self.order.construction_statement_paid, 2), 12769.55)
        self.assertEqual(round(sum(r['paid'] for r in self.valuation._report_payments()), 2),
                         12769.55)

    def _reconcile_with_bank(self, invoice, amount):
        """El extracto del banco se concilia con la factura."""
        line = self.env['account.bank.statement.line'].create({
            'journal_id': self.bank.id, 'date': date(2027, 1, 18), 'amount': -amount,
            'partner_id': invoice.partner_id.id, 'payment_ref': 'Extracto (test 25)'})
        payable = invoice.line_ids.filtered(
            lambda l: l.account_id.account_type == 'liability_payable').sorted('date_maturity')
        _liquidity, suspense, _other = line._seek_for_lines()
        suspense.account_id = payable.account_id[:1]
        (suspense | payable[:1]).reconcile()

    def test_cr194_paid_once_after_bank(self):
        """Conciliado el banco, el mismo pago no se cuenta dos veces."""
        self._zz()
        invoice = self.valuation.invoice_id
        payment = self._pay(invoice, 4096.55)
        self.assertEqual(invoice._construction_paid_amounts()[invoice], 4096.55)
        self._reconcile_with_bank(invoice, 4096.55)
        self.assertLess(invoice.amount_residual, invoice.amount_total)
        self.assertEqual(payment.state, 'paid')
        self.assertEqual(invoice._construction_paid_amounts()[invoice], 4096.55)
        self._assert_amounts(self._row(self.order),
                             [28910.0, 6302.38, 12769.55, 8673.0, 315.12, 0.0, 15825.33])
        self.order.invalidate_recordset()
        self.assertEqual(round(self.order.construction_statement_paid, 2), 12769.55)

    def test_cr194_payment_with_entry_and_group(self):
        """Un pago con asiento cuenta igual; uno de varias facturas se reparte."""
        self._zz()
        first, second = self.valuation.invoice_id, self.valuation2.invoice_id
        account = self.company.transfer_account_id or self.env['account.account'].create({
            'name': 'Pagos en tránsito (test 25)', 'code': '104901',
            'account_type': 'asset_current', 'reconcile': True})
        self.bank.outbound_payment_method_line_ids.payment_account_id = account
        payment = self._pay(first, 1000.0, group=True)
        self.assertTrue(payment.move_id)
        self.assertEqual(first._construction_paid_amounts()[first], 1000.0)
        self.bank.outbound_payment_method_line_ids.payment_account_id = False
        other = second.copy({'invoice_date': date(2027, 1, 12)})
        self._post(other, date(2027, 1, 12))
        both = second | other
        payment = self._pay(both, group=True)
        self.assertEqual(len(payment), 1)
        paid = both._construction_paid_amounts()
        self.assertEqual(round(sum(paid.values()), 2), round(payment.amount, 2))
        self.assertTrue(all(0 < paid[move] <= move.amount_total for move in both))

    def test_cr194_deduction_opening_and_currency(self):
        self._zz()
        self.order.write({'construction_opening_paid': 100.0,
                          'construction_opening_advance_granted': 50.0})
        self._deduction(self.order, 650.0).write({'state': 'applied'})
        self._assert_amounts(self._row(self.order),
                             [28910.0, 6302.38, 8773.0, 8723.0, 315.12, 650.0, 19171.88])
        # Sin condiciones, el total de la orden; en otra moneda, otro total.
        currency = self.env['res.currency'].with_context(active_test=False).search(
            [('id', '!=', self.company.currency_id.id)], limit=1)
        currency.active = True
        third = self.env['purchase.order'].create({
            'partner_id': self.contractor.id, 'currency_id': currency.id,
            'construction_is_service_order': True, 'construction_project_id': self.site.id,
            'order_line': [Command.create({
                'product_id': self.act_wall.product_id.id, 'product_qty': 1.0,
                'price_unit': 1000.0, 'tax_ids': [Command.set(self.igv.ids)]})]})
        self.assertEqual(self._row(third).amount_contract, third.amount_total)
        rows = self.env['construction.contract.summary.report'].search(
            [('project_id', '=', self.site.id)])
        blocks = {block[0]: block[2]['amount_contract'] for block in rows._report_blocks()}
        self.assertEqual(blocks, {self.company.currency_id: 40710.0, currency: 1180.0})
        html = self._html('summary', rows, self.treasury)
        self.assertIn('Total %s' % currency.name, ' '.join(html.replace('<t>', '').split()))

    # ------------------------------------------------------------------
    # CR-195
    # ------------------------------------------------------------------
    def test_cr195_weekly_dispatch(self):
        self._zz()
        Settlement = self.env['construction.contract.settlement'].with_user(self.treasury)
        report = self._row(self.order).with_user(self.treasury)
        week = [('project_id', '=', self.site.id), ('payment_this_week', '=', True)]
        both = self.valuation | self.valuation2
        with freeze_time('2027-01-13 15:00:00'):
            self.assertEqual(report._report_week(self.site), (date(2027, 1, 11), date(2027, 1, 17)))
            [(_currency, rows, total, untaxed)] = report._report_weekly_dispatch(self.site)
            self.assertEqual([(r['order'], r['amount']) for r in rows], [
                ('P00091 · Drywall', 4096.55),
                ('P00092 · Instalaciones eléctricas', 2242.0)])
            self.assertEqual((round(total, 2), round(untaxed, 2)), (6338.55, 5371.65))
            self.assertEqual(Settlement.search(week), both)
            self.assertTrue(self.valuation.payment_this_week)
            self.assertEqual(len(report.search(week)), 2)
            self.assertFalse(both & Settlement.search([('payment_this_week', '=', False)]))
        # Semana de viernes a jueves.
        self.site.construction_week_start_day = '4'
        # El cambio de semana recalcula la fecha de pago: se deja la del ejemplo.
        both.payment_date = date(2027, 1, 15)
        both.invalidate_recordset(['payment_this_week'])
        with freeze_time('2027-01-13 15:00:00'):
            self.assertEqual(report._report_week(self.site), (date(2027, 1, 8), date(2027, 1, 14)))
            self.assertFalse(report._report_weekly_dispatch(self.site))
            self.assertFalse(Settlement.search(week))
            self.assertFalse(self.valuation.payment_this_week)
        with freeze_time('2027-01-15 15:00:00'):
            self.assertEqual(len(report._report_weekly_dispatch(self.site)[0][1]), 2)

    def test_cr195_exempt_valuation(self):
        """Una valorización sin impuesto suma lo mismo con IGV y sin IGV."""
        self.terms_electric.scheme_line_ids.filtered(lambda l: l.kind == 'tax').percent = 0.0
        self._zz()
        with freeze_time('2027-01-13 15:00:00'):
            [(_currency, rows, total, untaxed)] = self._row(
                self.order)._report_weekly_dispatch(self.site)
        self.assertEqual([r['amount'] for r in rows], [4096.55, 1900.0])
        self.assertEqual((round(total, 2), round(untaxed, 2)), (5996.55, 5371.65))

    def test_summary_printed_by_treasury(self):
        self._sale(self.site_contact)
        self._zz()
        rows = self._row(self.order) | self._row(self.order2)
        with freeze_time('2027-01-13 15:00:00'):
            html = self._html('summary', rows, self.treasury)
        for text in ('ZZ-FMT-RV-0001', '13/01/2027', 'Av. Ejemplo 123, piso 16, San Isidro',
                     self.coordinator.name, 'S00091', '28,910.00', '19,921.88', '31,603.88',
                     '21.28 %', '6,338.55', '5,371.65', 'P00091 · Drywall'):
            self.assertIn(text, html)
        self.assertIn('Despacho semanal del 11/01/2027 al 17/01/2027', ' '.join(html.split()))
        with freeze_time('2027-02-10 15:00:00'):
            html = self._html('summary', rows, self.treasury)
        self.assertIn('Sin pagos programados en la semana', html)
        self.assertNotIn('-RV-', html)
