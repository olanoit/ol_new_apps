# -*- coding: utf-8 -*-
"""Cierre de ingresos por obra (paquete 9, CR-77, NIIF 15).

Uno por obra y periodo de cierre. El ingreso se reconoce a lo largo del
tiempo con un método de producto: el avance al corte (CR-88), ponderado por
el precio de venta de cada partida, por el precio vigente de la obra.

Posición del contrato al corte (neto = ingreso acumulado − facturado):

* con neto positivo, «Valorizaciones aprobadas por facturar» = lo conformado
  por el cliente y sin factura (hasta el neto) y «Activo del contrato» = el
  resto;
* con neto negativo, «Pasivo del contrato» = lo facturado de más.

El asiento sale por diferencia contra la posición del cierre anterior de la
obra: el ingreso del periodo es lo que cambia la posición. Así el periodo
siguiente corrige solo. La factura al cliente sigue en su cuenta de ingreso,
como hoy.

Si el costo total estimado supera el precio vigente, la pérdida esperada va a
una provisión por contrato oneroso (NIC 37, párrafos 66 a 69) que se ajusta
cada periodo."""
from odoo import api, fields, models
from odoo.exceptions import UserError

INCOME_STATES = [('draft', 'Borrador'), ('reviewed', 'Revisado'), ('posted', 'Contabilizado'),
                 ('excluded', 'Excluido')]
CONFIRMED_VALUATIONS = ('confirmed', 'invoiced')


class ConstructionAccrualIncome(models.Model):
    _name = 'construction.accrual.income'
    _description = 'Cierre de ingresos por obra'
    _inherit = ['mail.thread', 'construction.accrual.dashboard.mixin']
    _order = 'period_id desc, project_id'
    _check_company_auto = True

    name = fields.Char(compute='_compute_name', store=True)
    period_id = fields.Many2one('construction.accrual.period', string='Periodo', required=True,
                                ondelete='cascade', readonly=True, check_company=True,
                                index=True)
    project_id = fields.Many2one('project.project', string='Obra', required=True, readonly=True,
                                 index=True)
    company_id = fields.Many2one(related='period_id.company_id', store=True)
    currency_id = fields.Many2one(related='company_id.currency_id')
    cutoff_date = fields.Date(related='period_id.cutoff_date', string='Fecha de corte')
    state = fields.Selection(INCOME_STATES, string='Estado', default='draft', required=True,
                             readonly=True, tracking=True)
    progress_id = fields.Many2one('construction.accrual.progress', string='Avance al corte',
                                  readonly=True)
    progress = fields.Float(string='Avance al corte', digits=(16, 6), readonly=True)
    price = fields.Monetary(string='Precio vigente', readonly=True)
    income_cumulative = fields.Monetary(string='Ingreso acumulado', readonly=True)
    income_booked = fields.Monetary(
        string='Ingreso contabilizado acumulado', readonly=True,
        help='Ingreso de la obra en la contabilidad hasta el corte, antes de este cierre.')
    income_period = fields.Monetary(string='Ingreso del periodo', readonly=True)
    invoiced = fields.Monetary(string='Facturado', readonly=True)
    conformed = fields.Monetary(string='Conformado por el cliente', readonly=True)
    collected = fields.Monetary(string='Cobrado', readonly=True)
    valued_to_bill = fields.Monetary(string='Valorizaciones por facturar', readonly=True)
    contract_asset = fields.Monetary(string='Activo del contrato', readonly=True)
    contract_liability = fields.Monetary(string='Pasivo del contrato', readonly=True)
    advance_received = fields.Monetary(string='Adelanto recibido', readonly=True)
    advance_pending = fields.Monetary(string='Adelanto por amortizar', readonly=True)
    cost_cumulative = fields.Monetary(
        string='Costo devengado acumulado', readonly=True,
        help='Costo contable de la obra a la fecha de corte, con los asientos del cierre de '
             'costos del mes (el «Real contable»), leído al calcular.')
    cost_budget = fields.Monetary(string='Presupuesto de costo (BAC)', readonly=True)
    cost_read_date = fields.Datetime(string='Costo leído el', readonly=True)
    can_review = fields.Boolean(compute='_compute_can_review')
    partida_html = fields.Html(
        string='Por partida', compute='_compute_partida_html', sanitize=False,
        help='Ingreso, costo y margen por partida del catálogo con la venta asignada a '
             'partidas (paquete 10, CR-79).')
    specialty_html = fields.Html(
        string='Por especialidad', compute='_compute_specialty_html', sanitize=False,
        help='Costo devengado acumulado y del periodo por especialidad, desde la analítica '
             'del primer nivel de la obra (paquete 10, CR-97).')
    sale_daily = fields.Monetary(
        string='Ingreso previsto por día', readonly=True,
        help='Ingreso devengado previsto de los 30 días siguientes al corte, según el '
             'Cronograma valorizado, entre 30; sin programa, lo que falta del precio entre los '
             'días hasta la fecha fin de la obra (paquete 10, CR-93).')
    sale_days = fields.Float(
        string='Días de venta', digits=(16, 1), readonly=True,
        help='Días de producción programada que representa lo devengado sin facturar, según el '
             'Cronograma valorizado.')
    sale_days_late = fields.Boolean(string='Fuera de plazo', readonly=True,
                                    help='Sin programa y con la fecha fin de la obra vencida.')
    cost_target = fields.Monetary(string='Costo meta del avance', readonly=True,
                                  help='Valor ganado: el avance de cada partida por su costo meta.')
    cpi = fields.Float(string='CPI', digits=(16, 2), readonly=True)
    cost_estimated = fields.Monetary(string='Costo total estimado', readonly=True)
    onerous_provision = fields.Monetary(string='Provisión por contrato oneroso', readonly=True)
    adjustment_ids = fields.One2many('construction.accrual.income.adjustment', 'income_id',
                                     string='Ajuste del contador')
    control = fields.Selection([('ok', 'Listo'), ('warning', 'Con observaciones'),
                                ('blocked', 'Falta algo')], string='Control', readonly=True)
    control_note = fields.Text(string='Controles', readonly=True)
    reviewed_by_id = fields.Many2one('res.users', string='Revisado por', readonly=True)
    exclusion_reason = fields.Text(string='Motivo de la exclusión', readonly=True)
    move_id = fields.Many2one('account.move', string='Asiento', readonly=True)
    proposed_html = fields.Html(string='Asiento propuesto', compute='_compute_proposed_html',
                                sanitize=False)

    _period_project_unique = models.Constraint(
        'unique(period_id, project_id)', 'La obra ya tiene su cierre de ingresos en el periodo.')

    @api.model
    def _accrual_dashboard_cards(self, domain, flags):
        """Las cinco tarjetas de la maqueta del CR-77."""
        live = domain + [('state', '!=', 'excluded')]
        cards = [self._accrual_card('sites', self.env._('Obras en curso'), self.search_count(live),
                                    tone='info', filter_name='not_excluded')]
        if flags.get('see_sale'):
            cards += [
                self._accrual_card('income', self.env._('Ingreso del periodo'),
                                   self._accrual_sum(live, 'income_period'), 'amount', 'info'),
                self._accrual_card('asset', self.env._('Activo del contrato'),
                                   self._accrual_sum(live, 'contract_asset'), 'amount', 'info',
                                   'with_asset'),
                self._accrual_card('liability', self.env._('Pasivo del contrato'),
                                   self._accrual_sum(live, 'contract_liability'), 'amount',
                                   'warning', 'with_liability'),
                self._accrual_card('onerous', self.env._('Pérdida esperada'),
                                   self._accrual_sum(live, 'onerous_provision'), 'amount',
                                   'danger', 'onerous'),
            ]
        return cards

    def write(self, vals):
        """El contador solo escribe sus ajustes; lo demás lo escriben los
        botones con sudo."""
        if not self.env.su:
            if set(vals) - {'adjustment_ids'}:
                raise UserError(self.env._('El cierre de ingresos se cambia con sus botones.'))
            for record in self:
                record.period_id._accrual_check()
                if record.state not in ('draft', 'reviewed'):
                    raise UserError(self.env._('Vuelva a borrador para ajustar.'))
        return super().write(vals)

    @api.depends_context('uid', 'allowed_company_ids')
    def _compute_can_review(self):
        """«Marcar como revisado» lo ve quien tiene «Revisa el cierre de
        ingresos» en «Alcance por puesto» (CR-91, punto 4)."""
        Scope = self.env['construction.accrual.scope']
        by_company = {}
        for record in self:
            company = record.company_id
            if company not in by_company:
                by_company[company] = bool((Scope._accrual_flags(company=company) or {})
                                           .get('review_income'))
            record.can_review = by_company[company]

    @api.depends('project_id.name', 'period_id.name')
    def _compute_name(self):
        for record in self:
            record.name = '%s · %s' % (record.project_id.name or '', record.period_id.name or '')

    # ------------------------------------------------------------------
    # Lecturas
    # ------------------------------------------------------------------
    def _accrual_previous(self):
        """Cierre contabilizado anterior de la obra (la posición de la que
        sale la diferencia)."""
        self.ensure_one()
        return self.search([('project_id', '=', self.project_id.id), ('state', '=', 'posted'),
                            ('period_id.month', '<', self.period_id.month)],
                           order='cutoff_date desc', limit=1)

    def _accrual_invoice_lines(self):
        """Líneas de las facturas al cliente de la orden del contrato,
        contabilizadas con fecha hasta el corte."""
        order = self.project_id.sudo().construction_sale_order_id
        # sudo: las facturas son de Contabilidad; solo se suman.
        return self.env['account.move.line'].sudo().search([
            ('sale_line_ids.order_id', '=', order.id), ('parent_state', '=', 'posted'),
            ('display_type', '=', 'product'),
            ('move_id.move_type', 'in', ('out_invoice', 'out_refund')),
            ('move_id.invoice_date', '<=', self.cutoff_date)]) if order else \
            self.env['account.move.line']

    def _accrual_invoicing(self):
        """{'invoiced', 'collected', 'advance_received', 'advance_amortized'}
        de las facturas al cliente hasta el corte (sin impuestos). Lo
        facturado no cuenta los anticipos."""
        self.ensure_one()
        lines = self._accrual_invoice_lines()
        advance_lines = lines.filtered('is_downpayment')
        normal = lines - advance_lines
        collected = 0.0
        for move in normal.move_id:
            total = move.amount_total or 1.0
            share = (move.amount_total - move.amount_residual) / total
            collected += -sum(normal.filtered(lambda l, m=move: l.move_id == m).mapped('balance')) \
                * share
        return {
            'invoiced': -sum(normal.mapped('balance')),
            'collected': collected,
            'advance_received': -sum(advance_lines.filtered(lambda l: l.balance < 0)
                                     .mapped('balance')),
            'advance_amortized': sum(advance_lines.filtered(lambda l: l.balance > 0)
                                     .mapped('balance')),
        }

    def _accrual_conformed(self):
        """Lo conformado por el cliente: valorizaciones confirmadas con corte
        hasta la fecha de corte."""
        self.ensure_one()
        # sudo: las valorizaciones al cliente son de Ventas.
        valuations = self.env['construction.valuation'].sudo().search([
            ('project_id', '=', self.project_id.id), ('state', 'in', CONFIRMED_VALUATIONS),
            ('cutoff_date', '<=', self.cutoff_date)])
        return sum(valuations.mapped('amount_confirmed'))

    def _accrual_amounts(self):
        """Cifras del cálculo (sin escribir)."""
        self.ensure_one()
        cutoff = self.cutoff_date
        project_sudo = self.project_id.sudo()
        progress = self.period_id.progress_ids.filtered(lambda p: p.project_id == self.project_id)
        if not progress:
            progress = self.env['construction.accrual.progress']._accrual_compute(
                self.period_id, self.project_id)
        currency = self.company_id.currency_id
        price = progress.sale_total
        cumulative = currency.round(progress.progress * price)
        billing = self._accrual_invoicing()
        invoiced, collected = billing['invoiced'], billing['collected']
        advance_received, advance_amortized = billing['advance_received'], \
            billing['advance_amortized']
        conformed = self._accrual_conformed()
        net = cumulative - invoiced
        if net >= 0:
            valued = min(max(conformed - invoiced, 0.0), net)
            asset, liability = net - valued, 0.0
        else:
            valued, asset, liability = 0.0, 0.0, -net
        previous = self._accrual_previous()
        previous_net = previous.contract_asset + previous.valued_to_bill - \
            previous.contract_liability if previous else 0.0
        booked = project_sudo._construction_accounting_amounts(date_to=cutoff)['income']
        # CR-91: el costo sale de la contabilidad en el momento del cálculo,
        # con los asientos del cierre de costos del mes, no de lo guardado
        # en el paso 1. Se guarda también en el avance: el Inicio y la
        # Cuenta del contrato leen esa misma cifra.
        indicators = self._accrual_cost_indicators(progress)
        eac = indicators.get('eac') or 0.0
        cost_cumulative = (indicators.get('executed') or {}).get('cost') or 0.0
        provision = max(eac - price, 0.0) if price else 0.0
        return {
            'progress_id': progress.id, 'progress': progress.progress, 'price': price,
            'income_cumulative': cumulative, 'income_booked': booked,
            'income_period': currency.round(net - previous_net),
            'invoiced': currency.round(invoiced), 'conformed': currency.round(conformed),
            'collected': currency.round(collected),
            'valued_to_bill': currency.round(valued), 'contract_asset': currency.round(asset),
            'contract_liability': currency.round(liability),
            'advance_received': currency.round(advance_received),
            'advance_pending': currency.round(advance_received - advance_amortized),
            'cost_cumulative': currency.round(cost_cumulative),
            'cost_budget': currency.round(indicators.get('bac') or 0.0),
            'cost_read_date': fields.Datetime.now(),
            'cost_target': currency.round(indicators.get('ev') or 0.0),
            'cpi': indicators.get('cpi') or 0.0,
            'cost_estimated': currency.round(eac),
            'onerous_provision': currency.round(provision),
            **self._accrual_sale_pace(cumulative, invoiced, price),
        }

    def _accrual_specialty_rows(self):
        """[(especialidad, acumulado, periodo)] del costo contable de la obra
        a la fecha de corte por la cuenta del primer nivel con plan analítico
        de su plantilla. Lo que no tiene esa cuenta va en «Sin especialidad»;
        la diferencia con el costo acumulado (las reversiones que el costo «a
        hoy» suma mientras el cierre siguiente está en borrador) va aparte."""
        self.ensure_one()
        project_sudo = self.project_id.sudo()
        if not project_sudo.account_id:
            return []
        template = project_sudo.construction_level_template_id
        level = template.line_ids.filtered('analytic_plan_id').sorted('sequence')[:1]
        plan = level.analytic_plan_id
        column = plan._column_name() if plan else False
        expense = ('expense', 'expense_direct_cost', 'expense_depreciation')
        # sudo: el costo de la obra por especialidad se lee de la contabilidad.
        Line_sudo = self.env['account.analytic.line'].sudo()

        from .accrual_cost_period import INCOME_ENTRY_DOMAIN

        def grouped(date_from):
            domain = list(project_sudo._construction_analytic_domain(
                expense, date_from, self.cutoff_date)) + ['!'] + INCOME_ENTRY_DOMAIN
            if not column:
                total = Line_sudo._read_group(domain, [], ['amount:sum'])[0][0] or 0.0
                return {False: -total}
            return {account: -(amount or 0.0) for account, amount in
                    Line_sudo._read_group(domain, [column], ['amount:sum'])}
        cumulative = grouped(None)
        period = grouped(self.period_id.date_from)
        # Paquete 10, CR-79, punto 4: con la venta asignada a partidas y
        # confirmada, el ingreso acumulado de la obra se reparte por
        # especialidad en la proporción del precio asignado.
        shares = self._accrual_revenue_shares()
        rows = []
        for account in sorted(set(cumulative) | set(period) | set(shares),
                              key=lambda a: (not a, a.display_name if a else '')):
            name = account.display_name if account else self.env._('Sin especialidad')
            income = self.currency_id.round(self.income_cumulative * shares[account]) \
                if account in shares else (0.0 if shares else None)
            rows.append((name, cumulative.get(account, 0.0), period.get(account, 0.0), income))
        difference = self.currency_id.round(self.cost_cumulative - sum(r[1] for r in rows))
        if difference:
            rows.append((self.env._('Reversiones del cierre siguiente en borrador'),
                         difference, 0.0, 0.0 if shares else None))
        return rows

    def _accrual_revenue_shares(self, by='specialty'):
        """{cuenta de la especialidad (o partida): parte del precio} de la
        venta asignada a partidas; vacío sin el puente de ventas o sin
        asignación confirmada."""
        self.ensure_one()
        Allocation = self.env.get('construction.contract.sale.allocation')
        if Allocation is None:
            return {}
        return Allocation._construction_revenue_shares(self.project_id, by=by)

    def _accrual_partida_rows(self):
        """[(partida, ingreso, costo acumulado)] de la obra al corte (CR-79,
        punto 4: margen por partida). El ingreso es el acumulado de la obra en
        la proporción del precio asignado a cada partida; el costo, el de los
        apuntes con la cuenta de la partida del catálogo (plan del nivel
        «Partida»). Vacío sin asignación confirmada."""
        self.ensure_one()
        shares = self._accrual_revenue_shares(by='partida')
        if not shares:
            return []
        project_sudo = self.project_id.sudo()
        costs = {}
        Partida = self.env.get('construction.partida')
        plan = Partida._construction_catalog_plan('partida', self.company_id) \
            if Partida is not None else False
        if plan and project_sudo.account_id:
            from .accrual_cost_period import INCOME_ENTRY_DOMAIN
            column = plan._column_name()
            # sudo: el costo por partida se lee de la contabilidad.
            Line_sudo = self.env['account.analytic.line'].sudo()
            domain = list(project_sudo._construction_analytic_domain(
                ('expense', 'expense_direct_cost', 'expense_depreciation'), None,
                self.cutoff_date)) + ['!'] + INCOME_ENTRY_DOMAIN
            costs = {account: -(amount or 0.0) for account, amount in
                     Line_sudo._read_group(domain, [column], ['amount:sum']) if account}
        rows = []
        for partida, share in sorted(shares.items(), key=lambda i: i[0].code or ''):
            income = self.currency_id.round(self.income_cumulative * share)
            cost = costs.get(partida.sudo().analytic_account_id, 0.0) if plan else None
            rows.append((partida, income, cost))
        return rows

    @api.depends('income_cumulative', 'cutoff_date', 'project_id')
    def _compute_partida_html(self):
        """Pestaña «Por partida» (CR-79, punto 4): ingreso, costo y margen por
        partida del catálogo con la venta asignada y confirmada."""
        from markupsafe import Markup
        for record in self:
            rows = record._accrual_partida_rows() if record.id else []
            if not rows:
                record.partida_html = False
                continue
            fmt = record.currency_id.format
            no_plan = self.env._('Sin plan de partida')

            def cost_cells(income, cost):
                if cost is None:
                    return Markup('<td class="text-muted">%s</td><td class="text-muted">%s</td>') % (
                        no_plan, no_plan)
                return Markup('<td class="text-end">%s</td><td class="text-end">%s</td>') % (
                    fmt(cost), fmt(income - cost))
            body = Markup('').join(Markup(
                '<tr><td>%s</td><td>%s</td><td class="text-end">%s</td>%s</tr>') % (
                partida.code or '', partida.name, fmt(income), cost_cells(income, cost))
                for partida, income, cost in rows)
            has_cost = rows[0][2] is not None
            income_total = sum(r[1] for r in rows)
            cost_total = sum(r[2] or 0.0 for r in rows)
            total = Markup('<tr class="fw-bold"><td></td><td>%s</td><td class="text-end">%s</td>%s</tr>') % (
                self.env._('Total'), fmt(income_total),
                cost_cells(income_total, cost_total if has_cost else None))
            record.partida_html = Markup(
                '<table class="table table-sm"><thead><tr><th>%s</th><th>%s</th>'
                '<th class="text-end">%s</th><th class="text-end">%s</th>'
                '<th class="text-end">%s</th></tr></thead><tbody>%s%s</tbody></table>') % (
                self.env._('Código'), self.env._('Partida'), self.env._('Ingreso'),
                self.env._('Costo devengado acumulado'), self.env._('Margen'), body, total)

    @api.depends('cost_cumulative', 'income_cumulative', 'cutoff_date', 'project_id')
    def _compute_specialty_html(self):
        """Pestaña «Por especialidad» (CR-97, punto 5). Ingreso y margen por
        especialidad cuando la venta está asignada a partidas (CR-79); sin
        asignación, lo dicen las columnas."""
        from markupsafe import Markup
        for record in self:
            rows = record._accrual_specialty_rows() if record.id else []
            if not rows:
                record.specialty_html = False
                continue
            fmt = record.currency_id.format
            unassigned = self.env._('Sin asignación de la venta')
            assigned = any(row[3] is not None for row in rows)

            def cells(income, cost):
                if income is None:
                    return Markup('<td class="text-muted">%s</td><td class="text-muted">%s</td>') % (
                        unassigned, unassigned)
                return Markup('<td class="text-end">%s</td><td class="text-end">%s</td>') % (
                    fmt(income), fmt(income - cost))
            body = Markup('').join(Markup(
                '<tr><td>%s</td><td class="text-end">%s</td><td class="text-end">%s</td>%s</tr>') % (
                name, fmt(cumulative), fmt(period), cells(income, cumulative))
                for name, cumulative, period, income in rows)
            total_cost = sum(r[1] for r in rows)
            total_income = sum(r[3] or 0.0 for r in rows)
            total = Markup(
                '<tr class="fw-bold"><td>%s</td><td class="text-end">%s</td>'
                '<td class="text-end">%s</td>%s</tr>') % (
                self.env._('Total'), fmt(total_cost), fmt(sum(r[2] for r in rows)),
                cells(total_income, total_cost) if assigned else Markup('<td></td><td></td>'))
            record.specialty_html = Markup(
                '<table class="table table-sm"><thead><tr><th>%s</th>'
                '<th class="text-end">%s</th><th class="text-end">%s</th>'
                '<th class="text-end">%s</th><th class="text-end">%s</th>'
                '</tr></thead><tbody>%s%s</tbody></table>') % (
                self.env._('Especialidad'), self.env._('Costo devengado acumulado'),
                self.env._('Costo del periodo'), self.env._('Ingreso'), self.env._('Margen'),
                body, total)

    def _accrual_revenue_by_day(self):
        """{día: ingreso devengado previsto} del plan vigente (Cronograma
        valorizado, reparto diario); vacío sin el puente de ventas."""
        self.ensure_one()
        project_sudo = self.project_id.sudo()
        plan = project_sudo._construction_current_plan()
        Report = self.env.get('construction.schedule.report')
        if not plan or Report is None or not project_sudo.construction_sale_order_id:
            return {}
        return Report.sudo()._construction_revenue_by_day(project_sudo, plan)[0]

    def _accrual_sale_pace(self, cumulative, invoiced, price):
        """Días de venta al corte (paquete 10, CR-93): lo devengado sin
        facturar entre el ingreso previsto por día de los 30 días que siguen
        al corte. Sin ingreso programado en esos días, el ritmo de lo que
        falta hasta la fecha fin de la obra; con la fecha fin vencida, «Fuera
        de plazo»."""
        self.ensure_one()
        from datetime import timedelta
        cutoff = self.cutoff_date
        unbilled = max(cumulative - invoiced, 0.0)
        revenue = self._accrual_revenue_by_day()
        window = sum(value for day, value in revenue.items()
                     if cutoff < day <= cutoff + timedelta(days=30))
        daily, late = window / 30.0, False
        if not daily:
            end = self.project_id.sudo()._construction_income_period()[1] \
                if hasattr(self.project_id, '_construction_income_period') else False
            if end and end > cutoff:
                daily = max(price - cumulative, 0.0) / (end - cutoff).days
            elif end:
                late = True
        return {'sale_daily': daily, 'sale_days': unbilled / daily if daily else 0.0,
                'sale_days_late': late}

    def _accrual_cost_indicators(self, progress):
        """Indicadores de la obra a la fecha de corte, leídos ahora de la
        contabilidad: costo acumulado, valor ganado, CPI y costo estimado
        (fórmula de ``_construction_indicators``)."""
        self.ensure_one()
        if progress.state != 'fixed':
            progress._accrual_refresh_indicators()
        return progress.sudo().indicators or {}

    def _accrual_controls(self):
        """(estado, notas) de los controles antes de «Revisado» (punto 7)."""
        self.ensure_one()
        notes, blocked = [], False
        if not self.progress_id:
            notes.append(self.env._('Falta el avance al corte.'))
            blocked = True
        closing = self.period_id._accrual_cost_closing(create=False)
        if not closing or closing.state != 'closed':
            notes.append(self.env._('El cierre de costos del mes no está cerrado.'))
            blocked = True
        plan = self.project_id.sudo()._construction_current_plan()
        if not plan or plan.state not in ('approved', 'in_progress'):
            notes.append(self.env._('El plan de la obra no está aprobado ni en ejecución.'))
            blocked = True
        account = self.project_id.account_id
        if account and self.env['account.move.line'].sudo().search_count([
                ('parent_state', '=', 'draft'), ('analytic_distribution', 'in', account.ids),
                ('date', '<=', self.cutoff_date)], limit=1):
            notes.append(self.env._('Hay asientos de la obra en borrador con fecha hasta el corte.'))
            blocked = True
        if self.onerous_provision:
            notes.append(self.env._('Contrato oneroso: pérdida esperada de %s.',
                                    self.currency_id.format(self.onerous_provision)))
        return ('blocked' if blocked else 'warning' if notes else 'ok'), '\n'.join(notes)

    # ------------------------------------------------------------------
    # Acciones
    # ------------------------------------------------------------------
    @api.model
    def _accrual_get_or_create(self, period, project):
        record = self.sudo().search([('period_id', '=', period.id),
                                     ('project_id', '=', project.id)], limit=1)
        if not record:
            # sudo: el documento lo crea el sistema.
            record = self.sudo().create({'period_id': period.id, 'project_id': project.id})
        return record.sudo(False)

    def _accrual_recompute(self):
        """Calcula y guarda las cifras y los controles (sin revisar permisos)."""
        for record in self:
            record_sudo = record.sudo()
            values = record_sudo._accrual_amounts()
            record_sudo.write(dict(values, state='draft', reviewed_by_id=False))
            control, note = record_sudo._accrual_controls()
            record_sudo.write({'control': control, 'control_note': note})

    def action_compute(self):
        """«Calcular el periodo» / «Recalcular»: lo pulsa quien hace el
        cierre. Con el cierre de costos abierto calcula como vista previa y
        el control queda bloqueado."""
        for record in self:
            record.period_id._accrual_check()
            record.period_id._accrual_check_editable()
            if record.state not in ('draft', 'reviewed'):
                raise UserError(self.env._('El cierre de ingresos de %s ya está contabilizado.',
                                           record.project_id.display_name))
        self._accrual_recompute()
        for period in self.period_id:
            period._accrual_handoff_done('compute')
            closing = period._accrual_cost_closing(create=False)
            if closing.state == 'closed' and period._accrual_incomes().filtered(
                    lambda r: r.state == 'draft'):
                period._accrual_handoff('review')
        return True

    def action_review(self):
        """El jefe de la línea marca como revisado (CR-91, punto 4): lo puede
        quien tiene «Revisa el cierre de ingresos»; antes de revisar se
        recalcula con permisos del sistema, así lo revisado tiene siempre el
        costo final."""
        for period in self.period_id:
            period._accrual_check('review_income')
            period._accrual_check_editable()
        for record in self:
            if record.state != 'draft':
                raise UserError(self.env._('Solo se revisa un cierre en borrador.'))
            record._accrual_recompute()
            if record.control == 'blocked':
                raise UserError(self.env._('%(project)s: %(note)s',
                                           project=record.project_id.display_name,
                                           note=record.control_note))
            record.sudo().write({'state': 'reviewed', 'reviewed_by_id': self.env.uid})
        for period in self.period_id:
            if not period._accrual_incomes().filtered(lambda r: r.state == 'draft'):
                period._accrual_handoff_done('review')
                if period._accrual_incomes().filtered(lambda r: r.state == 'reviewed'):
                    period._accrual_handoff('post')
        return True

    def action_post(self):
        """«Contabilizar»: asiento por diferencia con fecha de corte."""
        for record in self:
            record.period_id._accrual_check()
            record.period_id._accrual_check_editable()
            if record.state != 'reviewed':
                raise UserError(self.env._('%s debe estar revisado antes de contabilizar.',
                                           record.project_id.display_name))
            lines = record._accrual_move_lines()
            move = record.period_id._accrual_create_move(
                'income', lines, self.env._('Cierre de ingresos · %s', record.name),
                journal=record.company_id.construction_income_journal_id)
            record.sudo().write({'state': 'posted', 'move_id': move.id})
            record.progress_id.sudo().state = 'fixed'
        for period in self.period_id:
            if not period._accrual_incomes().filtered(lambda r: r.state in ('draft', 'reviewed')):
                period._accrual_handoff_done('post')
        return True

    def action_draft(self):
        """«Volver a borrador»: anula el asiento mientras el periodo esté
        abierto."""
        for record in self:
            record.period_id._accrual_check()
            record.period_id._accrual_check_editable()
            if record.move_id:
                record.period_id._accrual_cancel_moves(record.move_id)
            record.progress_id.sudo().state = 'draft'
            record.sudo().write({'state': 'draft', 'move_id': False, 'reviewed_by_id': False,
                                 'exclusion_reason': False})
        return True

    def action_exclude(self, reason):
        """Excluir la obra del cierre de ingresos del periodo, con motivo."""
        if not (reason or '').strip():
            raise UserError(self.env._('Escriba el motivo de la exclusión.'))
        for record in self:
            record.period_id._accrual_check()
            if record.state == 'posted':
                raise UserError(self.env._('Vuelva a borrador antes de excluir.'))
            record.sudo().write({'state': 'excluded', 'exclusion_reason': reason})
            record.sudo().message_post(body=self.env._('Excluido del cierre: %s', reason))
        return True

    def action_open_exclude(self):
        wizard = self.env['construction.accrual.reason.wizard'].create({
            'period_id': self[:1].period_id.id, 'kind': 'exclude',
            'income_ids': [(6, 0, self.ids)]})
        return {'type': 'ir.actions.act_window', 'name': self.env._('Excluir del cierre'),
                'res_model': wizard._name, 'res_id': wizard.id, 'view_mode': 'form',
                'views': [(False, 'form')], 'target': 'new'}

    # ------------------------------------------------------------------
    # Asiento
    # ------------------------------------------------------------------
    def _accrual_accounts(self):
        company = self.company_id
        names = ('construction_income_account_id', 'construction_contract_asset_account_id',
                 'construction_valued_to_bill_account_id',
                 'construction_contract_liability_account_id')
        missing = [company._fields[name].string for name in names if not company[name]]
        if missing:
            raise UserError(self.env._(
                'Configure en Ajustes › Planificación de obra › Cierre del devengado: %s.',
                ', '.join(missing)))
        return company

    def _accrual_move_lines(self):
        """Líneas del asiento: el ingreso del periodo y el cambio de cada
        saldo de la posición del contrato, más la provisión por contrato
        oneroso y los ajustes del contador."""
        self.ensure_one()
        company = self._accrual_accounts()
        currency = company.currency_id
        previous = self._accrual_previous()
        account = self.project_id.account_id
        distribution = {str(account.id): 100} if account else False
        lines = []

        def add(name, account, amount, analytic=False):
            amount = currency.round(amount)
            if currency.is_zero(amount):
                return
            lines.append({'name': name, 'account_id': account.id,
                          'debit': amount if amount > 0 else 0.0,
                          'credit': -amount if amount < 0 else 0.0,
                          'analytic_distribution': analytic})
        add(self.env._('Ingreso por avance · %s', self.project_id.name),
            company.construction_income_account_id, -self.income_period, distribution)
        add(self.env._('Valorizaciones aprobadas por facturar'),
            company.construction_valued_to_bill_account_id,
            self.valued_to_bill - (previous.valued_to_bill if previous else 0.0))
        add(self.env._('Activo del contrato'), company.construction_contract_asset_account_id,
            self.contract_asset - (previous.contract_asset if previous else 0.0))
        add(self.env._('Pasivo del contrato'), company.construction_contract_liability_account_id,
            -(self.contract_liability - (previous.contract_liability if previous else 0.0)))
        provision_delta = self.onerous_provision - (previous.onerous_provision if previous else 0.0)
        if provision_delta:
            if not (company.construction_onerous_expense_account_id
                    and company.construction_onerous_provision_account_id):
                raise UserError(self.env._(
                    'El contrato es oneroso: configure las cuentas de gasto y de provisión por '
                    'contrato oneroso en Ajustes.'))
            add(self.env._('Pérdida esperada por contrato oneroso'),
                company.construction_onerous_expense_account_id, provision_delta, distribution)
            add(self.env._('Provisión por contrato oneroso'),
                company.construction_onerous_provision_account_id, -provision_delta)
        for adjustment in self.adjustment_ids:
            add(adjustment.reason, adjustment.account_id, adjustment.amount,
                distribution if adjustment.account_id.internal_group in ('income', 'expense')
                else False)
        balance = currency.round(sum(l['debit'] - l['credit'] for l in lines))
        if balance:
            # Los ajustes del contador se compensan contra el activo del contrato.
            add(self.env._('Contrapartida de los ajustes'),
                company.construction_contract_asset_account_id, -balance)
        return lines

    @api.depends('income_period', 'contract_asset', 'valued_to_bill', 'contract_liability',
                 'onerous_provision', 'adjustment_ids.amount', 'state')
    def _compute_proposed_html(self):
        for record in self:
            try:
                lines = record._accrual_move_lines() if record.id else []
            except UserError as error:
                record.proposed_html = '<p class="text-muted">%s</p>' % error.args[0]
                continue
            accounts = self.env['account.account'].browse([l['account_id'] for l in lines])
            names = {a.id: '%s %s' % (a.code, a.name) for a in accounts}
            fmt = record.currency_id.format
            rows = ''.join(
                '<tr><td>%s</td><td>%s</td><td class="text-end">%s</td><td class="text-end">%s</td></tr>' % (
                    names.get(l['account_id'], ''), l['name'], fmt(l['debit']) if l['debit'] else '',
                    fmt(l['credit']) if l['credit'] else '') for l in lines)
            record.proposed_html = (
                '<table class="table table-sm"><thead><tr><th>Cuenta</th><th>Detalle</th>'
                '<th class="text-end">Debe</th><th class="text-end">Haber</th></tr></thead>'
                '<tbody>%s</tbody></table>' % rows) if rows else \
                '<p class="text-muted">Sin movimiento en el periodo.</p>'

    def action_open_partidas(self):
        self.ensure_one()
        return {'type': 'ir.actions.act_window', 'res_model': 'construction.accrual.progress',
                'res_id': self.progress_id.id, 'view_mode': 'form',
                'views': [(False, 'form')], 'target': 'current'}


class ConstructionAccrualIncomeAdjustment(models.Model):
    _name = 'construction.accrual.income.adjustment'
    _description = 'Ajuste del contador en el cierre de ingresos'

    income_id = fields.Many2one('construction.accrual.income', required=True,
                                ondelete='cascade', index=True)
    company_id = fields.Many2one(related='income_id.company_id', store=True)
    currency_id = fields.Many2one(related='income_id.currency_id')
    account_id = fields.Many2one('account.account', string='Cuenta', required=True)
    amount = fields.Monetary(string='Importe (debe +, haber −)', required=True)
    reason = fields.Char(string='Motivo', required=True)


class ResCompany(models.Model):
    _inherit = 'res.company'

    construction_income_journal_id = fields.Many2one(
        'account.journal', string='Diario «Ajustes de ingresos por avance»',
        domain="[('type', '=', 'general')]",
        help='Vacío: el diario del cierre del devengado.')
    construction_income_account_id = fields.Many2one(
        'account.account', string='Ingreso por avance de obra',
        domain="[('account_type', 'in', ('income', 'income_other'))]")
    construction_contract_asset_account_id = fields.Many2one(
        'account.account', string='Activo del contrato')
    construction_valued_to_bill_account_id = fields.Many2one(
        'account.account', string='Valorizaciones aprobadas por facturar')
    construction_contract_liability_account_id = fields.Many2one(
        'account.account', string='Pasivo del contrato')
    construction_onerous_expense_account_id = fields.Many2one(
        'account.account', string='Pérdida por contrato oneroso')
    construction_onerous_provision_account_id = fields.Many2one(
        'account.account', string='Provisión por contrato oneroso')


class ResConfigSettings(models.TransientModel):
    _inherit = 'res.config.settings'

    construction_income_journal_id = fields.Many2one(
        related='company_id.construction_income_journal_id', readonly=False)
    construction_income_account_id = fields.Many2one(
        related='company_id.construction_income_account_id', readonly=False)
    construction_contract_asset_account_id = fields.Many2one(
        related='company_id.construction_contract_asset_account_id', readonly=False)
    construction_valued_to_bill_account_id = fields.Many2one(
        related='company_id.construction_valued_to_bill_account_id', readonly=False)
    construction_contract_liability_account_id = fields.Many2one(
        related='company_id.construction_contract_liability_account_id', readonly=False)
    construction_onerous_expense_account_id = fields.Many2one(
        related='company_id.construction_onerous_expense_account_id', readonly=False)
    construction_onerous_provision_account_id = fields.Many2one(
        related='company_id.construction_onerous_provision_account_id', readonly=False)
