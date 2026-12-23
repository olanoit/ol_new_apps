# -*- coding: utf-8 -*-
"""Reportes de contratas (requerimiento CREVAL v1.0, 3.13): el resumen de
valorizaciones por orden (con IGV) con el despacho semanal y los indicadores,
y el análisis de valorizaciones (tabla dinámica de las líneas).

Paquete 25 de CREVAL, CR-193 a CR-195: el número por semana, los importes del
contrato con un solo «Pagado» y el despacho con la semana de cada obra."""
from datetime import timedelta

from odoo import api, fields, models
from odoo.fields import Domain
from odoo.tools import SQL


def _positive(operator, value):
    """¿El filtro booleano pide «sí»? Odoo 19 puede pasar ``in [True]``."""
    if operator in ('in', 'not in'):
        truthy = True in set(value)
    else:
        truthy = bool(value)
    return truthy if operator in ('=', 'in') else not truthy


class ConstructionContractSummaryReport(models.Model):
    _name = 'construction.contract.summary.report'
    _description = 'Resumen de valorizaciones de contratas'
    _auto = False
    _order = 'project_id, partner_id, order_id'
    # Lo que lee la consulta: se escribe en la base antes de leer la vista.
    _depends = {
        'purchase.order': [
            'partner_id', 'construction_project_id', 'company_id', 'currency_id',
            'construction_specialty', 'construction_uses_terms', 'state',
            'construction_amount_contract',
            'construction_is_service_order', 'construction_opening_valued',
            'construction_opening_paid', 'construction_opening_advance_granted',
            'construction_opening_advance_amortized'],
        'purchase.order.line': ['order_id', 'price_subtotal', 'construction_is_additional'],
        'construction.contract.settlement': [
            'purchase_order_id', 'state', 'settlement_type', 'uses_terms', 'amount_total',
            'amount_gross', 'amount_direct', 'amount_advance', 'amount_to_pay', 'amount_net',
            'payment_date', 'date_approved', 'date_submitted', 'invoice_id'],
        'account.move': ['state', 'move_type', 'amount_total', 'amount_residual',
                         'amount_total_signed', 'invoice_date_due', 'currency_id',
                         'statement_line_id', 'construction_advance_order_id'],
        'account.payment': ['state', 'move_id', 'amount', 'currency_id', 'payment_type',
                            'amount_company_currency_signed'],
        'account.partial.reconcile': ['debit_move_id', 'credit_move_id',
                                      'debit_amount_currency', 'credit_amount_currency'],
        'construction.guarantee.fund': ['purchase_order_id', 'amount', 'amount_residual',
                                        'move_id'],
        'construction.contract.deduction': ['purchase_order_id', 'state', 'signed_amount'],
        'project.project': ['date_start', 'date'],
    }

    order_id = fields.Many2one('purchase.order', string='Orden de contrata', readonly=True)
    partner_id = fields.Many2one('res.partner', string='Contratista', readonly=True)
    project_id = fields.Many2one('project.project', string='Obra', readonly=True)
    company_id = fields.Many2one('res.company', string='Compañía', readonly=True)
    currency_id = fields.Many2one('res.currency', string='Moneda', readonly=True)
    specialty = fields.Char(string='Especialidad', readonly=True)
    uses_terms = fields.Boolean(string='Con condiciones', readonly=True)
    amount_contract = fields.Monetary(string='P. base', readonly=True, aggregator='sum',
                                      help='Total contractual de la orden con IGV, según su '
                                           'esquema de cálculo. Sin condiciones de contrata, el '
                                           'total de la orden.')
    amount_valued = fields.Monetary(string='Valorizado', readonly=True, aggregator='sum')
    valued_pct = fields.Float(string='% valorizado', readonly=True, aggregator='avg',
                              help='Valorizado entre P. base; en un grupo, el de sus sumas.')
    amount_paid = fields.Monetary(
        string='Pagado', readonly=True, aggregator='sum',
        help='Pagos registrados contra las facturas del adelanto y de las valorizaciones, '
             'también los que están en proceso, más lo pagado de la apertura.')
    advance_granted = fields.Monetary(
        string='Adelanto otorgado', readonly=True, aggregator='sum',
        help='Facturas de adelanto publicadas y el adelanto de la apertura, con IGV.')
    advance_to_amortize = fields.Monetary(string='Adelanto por amortizar', readonly=True,
                                          aggregator='sum')
    guarantee_amount = fields.Monetary(string='Fondo de garantía', readonly=True,
                                       aggregator='sum',
                                       help='Fondo retenido a la fecha: lo que ya se devolvió '
                                            'cuenta en «Pagado».')
    amount_deductions = fields.Monetary(string='Deductivos', readonly=True, aggregator='sum')
    amount_balance = fields.Monetary(
        string='Saldo por pagar', readonly=True, aggregator='sum',
        help='Lo que falta pagar del contrato: P. base menos pagado, fondo de garantía y '
             'deductivos.')
    amount_to_pay = fields.Monetary(
        string='Por pagar aprobado', readonly=True, aggregator='sum',
        help='Total a pagar de las valorizaciones aprobadas que aún no se pagan.')
    next_payment_date = fields.Date(string='Próximo pago', readonly=True)
    progress_pct = fields.Float(string='Avance físico', readonly=True, aggregator='avg',
                                help='Costo directo valorizado entre el contractual.')
    time_pct = fields.Float(string='Plazo transcurrido', readonly=True, aggregator='avg',
                            help='Días transcurridos de la obra entre su plazo.')
    deductions_pct = fields.Float(string='Deductivos sobre valorizado', readonly=True,
                                  aggregator='avg')
    approval_days = fields.Float(string='Días de aprobación', readonly=True, aggregator='avg',
                                 help='Promedio de días entre la presentación y la aprobación.')
    payment_this_week = fields.Boolean(string='Despacho semanal',
                                       compute='_compute_payment_this_week',
                                       search='_search_payment_this_week')

    @property
    def _table_query(self):
        # Las facturas de las que se lee «Pagado»: las del adelanto y las de las
        # valorizaciones que cuentan.
        moves = SQL("""
            SELECT id FROM account_move WHERE construction_advance_order_id IS NOT NULL
             UNION
            SELECT invoice_id FROM construction_contract_settlement
             WHERE invoice_id IS NOT NULL AND state IN ('approved', 'paid')
        """)
        return SQL("""
            WITH paid AS MATERIALIZED (%(paid)s)
            SELECT base.*,
                   CASE WHEN amount_contract > 0 THEN amount_valued / amount_contract
                       ELSE 0 END AS valued_pct,
                   amount_contract - amount_paid - guarantee_amount - amount_deductions
                       AS amount_balance
              FROM (
            SELECT po.id AS id, po.id AS order_id, po.partner_id AS partner_id,
                   po.construction_project_id AS project_id, po.company_id AS company_id,
                   po.currency_id AS currency_id, po.construction_specialty AS specialty,
                   COALESCE(po.construction_uses_terms, FALSE) AS uses_terms,
                   COALESCE(po.construction_amount_contract, 0) AS amount_contract,
                   COALESCE(po.construction_opening_valued, 0) + COALESCE(s.valued, 0)
                       AS amount_valued,
                   COALESCE(po.construction_opening_paid, 0) + COALESCE(inv.paid, 0)
                       + COALESCE(adv.paid, 0) AS amount_paid,
                   COALESCE(po.construction_opening_advance_granted, 0)
                       + COALESCE(adv.granted, 0) AS advance_granted,
                   GREATEST(COALESCE(po.construction_opening_advance_granted, 0)
                       + COALESCE(adv.granted, 0)
                       - COALESCE(po.construction_opening_advance_amortized, 0)
                       - COALESCE(s.amortized, 0), 0) AS advance_to_amortize,
                   COALESCE(f.retained, 0) AS guarantee_amount,
                   COALESCE(d.amount, 0) AS amount_deductions,
                   COALESCE(s.to_pay, 0) AS amount_to_pay,
                   s.next_payment AS next_payment_date,
                   CASE WHEN COALESCE(l.direct, 0) > 0 THEN COALESCE(s.direct, 0) / l.direct
                       ELSE 0 END AS progress_pct,
                   CASE WHEN p.date_start IS NOT NULL AND p.date IS NOT NULL
                             AND p.date > p.date_start
                        THEN LEAST(GREATEST((CURRENT_DATE - p.date_start)::float
                                            / (p.date - p.date_start), 0), 1)
                        ELSE 0 END AS time_pct,
                   CASE WHEN COALESCE(s.valued, 0) > 0 THEN COALESCE(d.amount, 0) / s.valued
                       ELSE 0 END AS deductions_pct,
                   COALESCE(s.approval_days, 0) AS approval_days
              FROM purchase_order po
              LEFT JOIN project_project p ON p.id = po.construction_project_id
              LEFT JOIN (
                    SELECT purchase_order_id,
                           SUM(CASE WHEN uses_terms THEN amount_total ELSE amount_gross END)
                               AS valued,
                           SUM(amount_direct) AS direct,
                           SUM(amount_advance) AS amortized,
                           MIN(CASE WHEN state = 'approved' THEN payment_date END) AS next_payment,
                           AVG(EXTRACT(EPOCH FROM (date_approved - date_submitted)) / 86400.0)
                               AS approval_days,
                           SUM(CASE WHEN state = 'approved'
                                    THEN CASE WHEN uses_terms THEN amount_to_pay ELSE amount_net END
                                    ELSE 0 END) AS to_pay
                      FROM construction_contract_settlement
                     WHERE state IN ('approved', 'paid') AND settlement_type != 'opening'
                     GROUP BY purchase_order_id) s ON s.purchase_order_id = po.id
              LEFT JOIN (
                    SELECT st.purchase_order_id, SUM(paid.paid) AS paid
                      FROM (SELECT DISTINCT purchase_order_id, invoice_id
                              FROM construction_contract_settlement
                             WHERE state IN ('approved', 'paid')) st
                      JOIN paid ON paid.move_id = st.invoice_id
                     GROUP BY st.purchase_order_id) inv ON inv.purchase_order_id = po.id
              LEFT JOIN (
                    SELECT m.construction_advance_order_id AS order_id,
                           SUM(CASE WHEN m.move_type = 'in_refund' THEN -m.amount_total
                                    ELSE m.amount_total END) AS granted,
                           SUM(paid.paid) AS paid
                      FROM account_move m
                      JOIN paid ON paid.move_id = m.id
                     WHERE m.construction_advance_order_id IS NOT NULL
                     GROUP BY m.construction_advance_order_id) adv ON adv.order_id = po.id
              LEFT JOIN (
                    -- Lo devuelto sale del fondo desde que su pago se registra.
                    SELECT fund.purchase_order_id,
                           SUM(LEAST(fund.amount, COALESCE(fund.amount_residual, fund.amount),
                                     GREATEST(m.amount_total - paid.paid, 0))) AS retained
                      FROM construction_guarantee_fund fund
                      LEFT JOIN account_move m ON m.id = fund.move_id
                      LEFT JOIN paid ON paid.move_id = fund.move_id
                     GROUP BY fund.purchase_order_id) f ON f.purchase_order_id = po.id
              LEFT JOIN (
                    SELECT purchase_order_id, SUM(signed_amount) AS amount
                      FROM construction_contract_deduction
                     WHERE state = 'applied'
                     GROUP BY purchase_order_id) d ON d.purchase_order_id = po.id
              LEFT JOIN (
                    SELECT order_id, SUM(price_subtotal) AS direct
                      FROM purchase_order_line
                     WHERE NOT COALESCE(construction_is_additional, FALSE)
                     GROUP BY order_id) l ON l.order_id = po.id
             WHERE po.construction_is_service_order AND po.state != 'cancel'
              ) base
        """, paid=self.env['account.move']._construction_paid_query(moves))

    def _read_group_select(self, aggregate_spec, query):
        # CR-194: el % de un grupo es el de sus sumas, no el promedio de sus filas.
        if aggregate_spec == 'valued_pct:avg':
            return SQL('SUM(%(valued)s) / NULLIF(SUM(%(contract)s), 0)',
                       valued=self._field_to_sql(self._table, 'amount_valued', query),
                       contract=self._field_to_sql(self._table, 'amount_contract', query))
        return super()._read_group_select(aggregate_spec, query)

    @api.model
    def _week_domain(self, field_name, project_field='project_id'):
        """Dominio de las fechas ``field_name`` que caen en la semana en curso
        de su obra (CR-195): cada obra empieza su semana en su día."""
        today = fields.Date.context_today(self)
        domains = []
        for day, _label in self.env['project.project']._fields[
                'construction_week_start_day'].selection:
            start = today - timedelta(days=(today.weekday() - int(day)) % 7)
            domains.append(Domain('%s.construction_week_start_day' % project_field, '=', day)
                           & Domain(field_name, '>=', start)
                           & Domain(field_name, '<=', start + timedelta(days=6)))
        return Domain.OR(domains)

    @api.model
    def _in_project_week(self, project, day):
        """¿``day`` está en la semana en curso de la obra?"""
        if not project or not day:
            return False
        start, end = project.sudo()._construction_period(fields.Date.context_today(self))
        return start <= day <= end

    def _compute_payment_this_week(self):
        for row in self:
            row.payment_this_week = self._in_project_week(row.project_id, row.next_payment_date)

    def _search_payment_this_week(self, operator, value):
        domain = self._week_domain('next_payment_date')
        if _positive(operator, value):
            return domain
        return [('id', 'not in', self.search(domain).ids)]

    # ------------------------------------------------------------------
    # Impreso
    # ------------------------------------------------------------------
    @api.model
    def _report_date(self):
        """Fecha de impresión, en el huso de quien imprime."""
        return fields.Date.context_today(self)

    @api.model
    def _report_week(self, project):
        """Semana de la obra que contiene la fecha de impresión."""
        # sudo: solo el día en que empieza la semana de la obra.
        return project.sudo()._construction_period(self._report_date())

    @api.model
    def _report_number(self, project):
        """CR-193: «<código>-RV-<NNNN>», el lugar de la semana en curso entre
        las semanas de la obra con pagos de valorizaciones aprobadas o pagadas.
        Vacío en una semana sin pagos. No se guarda: se cuenta al imprimir."""
        # sudo: el número es de la obra y no depende de qué valorizaciones ve
        # quien imprime.
        project_sudo = project.sudo()
        dates = self.env['construction.contract.settlement'].sudo().search([
            ('project_id', '=', project.id), ('state', 'in', ('approved', 'paid')),
            ('settlement_type', '!=', 'opening'), ('payment_date', '!=', False),
        ]).mapped('payment_date')
        weeks = sorted({project_sudo._construction_period(day)[0] for day in dates})
        current = self._report_week(project)[0]
        if current not in weeks:
            return ''
        return '%s%04d' % (project_sudo._construction_document_prefix('RV'),
                           weeks.index(current) + 1)

    def _report_blocks(self):
        """Filas del impreso por moneda, con su total: ``[(moneda, filas,
        totales)]``."""
        keys = ('amount_contract', 'amount_valued', 'amount_paid', 'advance_granted',
                'guarantee_amount', 'amount_deductions', 'amount_balance')
        blocks = []
        for currency, rows in self.grouped('currency_id').items():
            totals = {key: sum(rows.mapped(key)) for key in keys}
            totals['valued_pct'] = totals['amount_valued'] / totals['amount_contract'] \
                if totals['amount_contract'] else 0.0
            blocks.append((currency, rows, totals))
        return blocks

    def _report_usd_rate(self):
        """Tipo de cambio del día (dólar) para el encabezado del impreso."""
        usd = self.env.ref('base.USD', raise_if_not_found=False)
        company = self.company_id or self.env.company
        if not usd or usd == company.currency_id:
            return 0.0
        return usd._get_conversion_rate(usd, company.currency_id, company,
                                        fields.Date.context_today(self))

    def _report_sale_order_name(self, project):
        if 'sale_order_id' in project._fields and project.sale_order_id:
            return project.sale_order_id.name
        return ''

    def _report_weekly_dispatch(self, project):
        """Pagos aprobados de la semana de la obra, por moneda:
        ``[(moneda, filas, total con IGV, total sin IGV)]``."""
        settlements = self.env['construction.contract.settlement'].search([
            ('project_id', '=', project.id), ('payment_this_week', '=', True)]).sorted(
            lambda s: (s.payment_date, s.partner_id.name or '', s.id))
        blocks = []
        for currency, group in settlements.grouped('currency_id').items():
            rows = [{
                'settlement': settlement,
                # sudo: solo el número y la especialidad de la orden, que quien
                # imprime no siempre abre en Compras.
                'order': ' · '.join(filter(None, [
                    settlement.sudo().purchase_order_id.name,
                    settlement.sudo().purchase_order_id.construction_specialty])),
                'amount': settlement._construction_amount_due(),
            } for settlement in group]
            untaxed = sum(currency.round(
                row['amount'] / (1 + row['settlement']._construction_tax_rate()))
                for row in rows)
            blocks.append((currency, rows, sum(row['amount'] for row in rows), untaxed))
        return blocks

    def _report_sign_boxes(self):
        Sign = self.env['construction.contract.settlement']
        return [Sign._construction_sign_box(self.env._('Elaboró'), self.env.user,
                                            fields.Datetime.now()),
                Sign._construction_sign_box(self.env._('Aprobó'), name='', job='')]

    def action_open_order(self):
        self.ensure_one()
        return {'type': 'ir.actions.act_window', 'res_model': 'purchase.order',
                'res_id': self.order_id.id, 'view_mode': 'form'}


class ConstructionContractSettlement(models.Model):
    _inherit = 'construction.contract.settlement'

    payment_this_week = fields.Boolean(
        string='Despacho semanal', compute='_compute_payment_this_week',
        search='_search_payment_this_week',
        help='Aprobada y con fecha de pago en la semana en curso de su obra.')

    def _compute_payment_this_week(self):
        Report = self.env['construction.contract.summary.report']
        for settlement in self:
            settlement.payment_this_week = settlement.state == 'approved' \
                and Report._in_project_week(settlement.project_id, settlement.payment_date)

    def _search_payment_this_week(self, operator, value):
        domain = Domain('state', '=', 'approved') & self.env[
            'construction.contract.summary.report']._week_domain('payment_date')
        if _positive(operator, value):
            return domain
        return [('id', 'not in', self.search(domain).ids)]

    def _construction_tax_rate(self):
        """Tasa del impuesto que lleva ``_construction_amount_due``, la que
        guardó el resumen de la valorización. El neto de una liquidación sin
        condiciones no incluye impuesto."""
        self.ensure_one()
        rate = 0.0
        # sudo: contabilidad imprime el despacho y no lee las filas del resumen.
        for row in self.sudo().summary_ids.filtered(lambda r: r.row_type == 'tax'):
            rate += row.percent * (-1 if row.amount_current * self.amount_subtotal < 0 else 1)
        return rate / 100.0 if self.uses_terms else 0.0


class ConstructionContractSettlementLine(models.Model):
    _inherit = 'construction.contract.settlement.line'

    # Análisis de valorizaciones (3.13): obra, contratista, partida,
    # especialidad, mes y estado.
    project_id = fields.Many2one(related='settlement_id.project_id', string='Obra', store=True,
                                 index=True)
    partner_id = fields.Many2one(related='settlement_id.partner_id', string='Contratista',
                                 store=True, index=True)
    state = fields.Selection(related='settlement_id.state', string='Estado', store=True)
    period_end = fields.Date(related='settlement_id.period_end', string='Corte', store=True)
    specialty = fields.Char(related='purchase_line_id.order_id.construction_specialty',
                            string='Especialidad', store=True)
