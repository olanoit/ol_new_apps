# -*- coding: utf-8 -*-
"""Propone el libro 10 (10.1–10.3) y el formato 3.19 desde la contabilidad.

Los valores quedan en los registros de captura de siempre: el contador los
revisa y corrige antes de exportar el TXT. Se leen los saldos por prefijo de
cuenta del PCGE (configurables en Ajustes) y, como el informe 3.19 de los
estados financieros, los asientos de diarios de naturaleza «Cierre» no
cuentan y los de «Apertura» del ejercicio van al saldo inicial.
"""
from collections import defaultdict
from datetime import date

from odoo import _, api, fields, models
from odoo.exceptions import UserError
from odoo.addons.al_l10n_pe_ple.models.ple_cost import GROUPING_CODES

RESULT_TYPES = ('income', 'income_other', 'expense', 'expense_direct_cost',
                'expense_depreciation', 'expense_other')

#: Columna del 3.19 de cada prefijo de cuenta de patrimonio (gana el más largo).
EQUITY_PREFIXES = {
    '50': 'capital',
    '51': 'investment_shares',
    '52': 'additional_capital',
    '56': 'unrealized_results',
    '57': 'revaluation_surplus',
    '581': 'legal_reserves',
    '58': 'other_reserves',
    '59': 'retained_earnings',
}

#: Rubros de la tabla 34 (catálogo 01) del estado de cambios en el
#: patrimonio. Bloque 01 = ejercicio anterior, 02 = ejercicio informado,
#: como la presentación comparativa de la SMV.
ROW_OPENING, ROW_DIVIDENDS, ROW_ISSUE, ROW_TRANSFERS = '01', '04', '05', '12'
ROW_RESULT, ROW_OCI, ROW_INTEGRAL, ROW_INVESTMENT = '29', '30', '31', '32'
ROW_TOTAL, ROW_CLOSING = '36', 'ST'
ALWAYS_ROWS = (ROW_OPENING, ROW_RESULT, ROW_INTEGRAL, ROW_TOTAL, ROW_CLOSING)


def _split(prefixes):
    return [p for p in (prefixes or '').replace(',', ' ').split() if p]


def _match(code, prefix_map):
    """Clave del prefijo más largo de ``prefix_map`` con el que empieza ``code``."""
    best = None
    for prefix, key in prefix_map.items():
        if code.startswith(prefix) and (best is None or len(prefix) > len(best[0])):
            best = (prefix, key)
    return best and best[1]


class L10nPePlePrefillWizard(models.TransientModel):
    _name = 'l10n_pe.ple.prefill.wizard'
    _description = 'Proponer el libro 10 y el 3.19 desde la contabilidad'
    _check_company_auto = True

    company_id = fields.Many2one(
        'res.company', string='Compañía', required=True,
        default=lambda self: self.env.company)
    year = fields.Integer(
        string='Ejercicio', required=True, aggregator=False,
        default=lambda self: fields.Date.context_today(self).year)
    do_cost = fields.Boolean(string='Registro de costos (10.1, 10.2 y 10.3)', default=True)
    do_equity = fields.Boolean(string='Cambios en el patrimonio neto (3.19)', default=True)
    process_code = fields.Char(
        string='Código del proceso (10.3)', size=10, default='01',
        help='Solo si aún no hay una fila del 10.3 en el ejercicio.')
    process_name = fields.Char(
        string='Descripción del proceso (10.3)', size=100,
        default=lambda self: _('Producción del ejercicio'))
    grouping_code = fields.Selection(
        GROUPING_CODES, string='Código de agrupamiento (T21)', default='1',
        help='Tabla 21 del Anexo 3 de SUNAT. Se pide solo si aún no hay una '
             'fila del 10.3 en el ejercicio; si la hay, se conserva el suyo.')
    needs_grouping = fields.Boolean(compute='_compute_needs_grouping')

    @api.depends('company_id', 'year', 'do_cost')
    def _compute_needs_grouping(self):
        for wizard in self:
            wizard.needs_grouping = wizard.do_cost and not self.env['l10n_pe.ple.cost.production'].search_count(
                wizard._year_domain(), limit=1)

    # ------------------------------------------------------------------
    # Lectura de saldos
    # ------------------------------------------------------------------
    def _year_domain(self):
        return [('company_id', 'child_of', self.company_id.root_id.id), ('year', '=', self.year)]

    def _line_domain(self):
        return [('company_id', 'child_of', self.company_id.root_id.id),
                ('parent_state', '=', 'posted'),
                ('journal_id.l10n_pe_journal_kind', '!=', 'closing')]

    def _codes(self, accounts):
        root = self.company_id.root_id
        return {account.id: account.with_company(root).code or '' for account in accounts}

    def _balances(self, domain, groupby=()):
        """{(account, *groupby): saldo} de los apuntes del dominio."""
        groups = self.env['account.move.line']._read_group(
            self._line_domain() + domain, ['account_id', *groupby], ['balance:sum'])
        return {tuple(group[:-1]): group[-1] for group in groups}

    def _opening_domain(self, year):
        """Antes del ejercicio, más los asientos de apertura del ejercicio."""
        start = date(year, 1, 1)
        return ['|', ('date', '<', start),
                '&', '&', ('date', '>=', start), ('date', '<=', date(year, 12, 31)),
                ('journal_id.l10n_pe_journal_kind', '=', 'opening')]

    def _movement_domain(self, year):
        return [('date', '>=', date(year, 1, 1)), ('date', '<=', date(year, 12, 31)),
                ('journal_id.l10n_pe_journal_kind', '!=', 'opening')]

    def _sum_prefixes(self, balances, prefixes):
        codes = self._codes(self.env['account.account'].browse({key[0].id for key in balances}))
        prefixes = _split(prefixes)
        return sum(amount for key, amount in balances.items()
                   if any(codes[key[0].id].startswith(p) for p in prefixes))

    # ------------------------------------------------------------------
    # Acción
    # ------------------------------------------------------------------
    def action_prefill(self):
        self.ensure_one()
        if not (self.do_cost or self.do_equity):
            raise UserError(_('Elija al menos un libro que proponer.'))
        if self.do_cost:
            self._prefill_cost()
        if self.do_equity:
            self._prefill_equity()
        xmlid = 'al_l10n_pe_ple.action_ple_cost_sales' if self.do_cost else 'al_l10n_pe_ple.action_ple_equity'
        action = self.env['ir.actions.act_window']._for_xml_id(xmlid)
        action['domain'] = [('year', '=', self.year)] if self.do_cost else [('date', '=', date(self.year, 12, 31))]
        return action

    # ------------------------------------------------------------------
    # Libro 10
    # ------------------------------------------------------------------
    def _element_prefixes(self):
        root = self.company_id.root_id
        prefix_map = {}
        for column in self.env['l10n_pe.ple.cost.element'].ELEMENT_COLUMNS:
            for prefix in _split(root['l10n_pe_ple_cost_%s' % column]):
                prefix_map[prefix] = column
        return prefix_map

    def _monthly_elements(self):
        """{mes: {columna: importe}} según los prefijos de Ajustes."""
        balances = self._balances(self._movement_domain(self.year), ['date:month'])
        codes = self._codes(self.env['account.account'].browse({key[0].id for key in balances}))
        prefix_map = self._element_prefixes()
        months = defaultdict(lambda: defaultdict(float))
        for (account, month), amount in balances.items():
            column = _match(codes[account.id], prefix_map)
            if column:
                months['%02d' % month.month][column] += amount
        return months

    def _prefill_cost(self):
        root = self.company_id.root_id
        currency = self.company_id.currency_id
        opening = self._balances(self._opening_domain(self.year))
        movement = self._balances(self._movement_domain(self.year))
        closing = defaultdict(float, opening)
        for key, amount in movement.items():
            closing[key] += amount

        # 10.1: inicial + producción − final + ajustes = costo de ventas.
        initial = self._sum_prefixes(opening, root.l10n_pe_ple_finished_goods_accounts)
        final = self._sum_prefixes(closing, root.l10n_pe_ple_finished_goods_accounts)
        production = -self._sum_prefixes(movement, root.l10n_pe_ple_production_variation_accounts)
        cost_of_sales = self._sum_prefixes(movement, root.l10n_pe_ple_cost_of_sales_accounts)
        sales_vals = {
            'initial_finished': currency.round(initial),
            'production_cost': currency.round(production),
            'final_finished': currency.round(final),
            'adjustments': currency.round(cost_of_sales - (initial + production - final)),
        }
        Sales = self.env['l10n_pe.ple.cost.sales']
        sales = Sales.search(self._year_domain(), limit=1)
        if sales:
            sales.write(sales_vals)
        else:
            Sales.create({**sales_vals, 'company_id': root.id, 'year': self.year})

        # 10.2: una fila por mes con movimiento.
        Element = self.env['l10n_pe.ple.cost.element']
        months = self._monthly_elements()
        existing = {record.month: record for record in Element.search(self._year_domain())}
        totals = defaultdict(float)
        for month in sorted(set(months) | set(existing)):
            vals = {column: currency.round(months[month][column]) for column in Element.ELEMENT_COLUMNS}
            for column, amount in vals.items():
                totals[column] += amount
            if month in existing:
                existing[month].write(vals)
            else:
                Element.create({**vals, 'company_id': root.id, 'year': self.year, 'month': month})

        # 10.3: un proceso con el total del año y los productos en proceso.
        Production = self.env['l10n_pe.ple.cost.production']
        rows = Production.search(self._year_domain())
        if len(rows) > 1:
            raise UserError(_(
                'El 10.3 del %(year)s tiene %(count)s procesos: la propuesta solo arma uno. '
                'Repártalo a mano o deje una sola fila.', year=self.year, count=len(rows)))
        production_vals = {column: currency.round(totals[column]) for column in Element.ELEMENT_COLUMNS}
        production_vals.update(
            initial_wip=currency.round(self._sum_prefixes(opening, root.l10n_pe_ple_wip_accounts)),
            final_wip=currency.round(self._sum_prefixes(closing, root.l10n_pe_ple_wip_accounts)),
        )
        if rows:
            rows.write(production_vals)
        else:
            if not self.grouping_code:
                raise UserError(_('Indique el código de agrupamiento (tabla 21) del 10.3.'))
            Production.create({
                **production_vals, 'company_id': root.id, 'year': self.year,
                'process_code': self.process_code or '01',
                'process_name': self.process_name or _('Producción del ejercicio'),
                'grouping_code': self.grouping_code,
            })

    # ------------------------------------------------------------------
    # 3.19
    # ------------------------------------------------------------------
    def _equity_column(self, account, code):
        if account.account_type in RESULT_TYPES:
            return 'net_result'
        if account.account_type == 'equity_unaffected':
            return 'retained_earnings'
        return _match(code, EQUITY_PREFIXES) or 'equity_adjustments'

    def _equity_accounts_domain(self):
        return [('account_id.account_type', 'in', ('equity', 'equity_unaffected', *RESULT_TYPES))]

    def _equity_block(self, year):
        """{fila: {columna: importe}} del ejercicio ``year`` (patrimonio en positivo)."""
        columns = self.env['l10n_pe.ple.equity'].EQUITY_COLUMNS
        rows = defaultdict(lambda: dict.fromkeys(columns, 0.0))
        domain = self._equity_accounts_domain()
        # Saldo inicial: el resultado del ejercicio anterior sin cerrar va a
        # «resultado neto» y se transfiere en el año; los de años anteriores,
        # a resultados acumulados.
        opening = self._balances(domain + self._opening_domain(year), ['date:year'])
        codes = self._codes(self.env['account.account'].browse({key[0].id for key in opening}))
        for (account, year_date), amount in opening.items():
            column = self._equity_column(account, codes[account.id])
            if column == 'net_result' and year_date.year < year - 1:
                column = 'retained_earnings'
            elif column == 'net_result' and year_date.year >= year:
                column = 'retained_earnings'  # apertura de resultados: ya acumulados
            rows[ROW_OPENING][column] -= amount
        carried = rows[ROW_OPENING]['net_result']
        if carried:
            rows[ROW_TRANSFERS]['net_result'] -= carried
            rows[ROW_TRANSFERS]['retained_earnings'] += carried

        movement = self._balances(domain + self._movement_domain(year), ['move_id'])
        codes = self._codes(self.env['account.account'].browse({key[0].id for key in movement}))
        dividend_moves = set()
        retained_moves = {move.id for (account, move) in movement
                          if codes[account.id].startswith('59')}
        if retained_moves:
            dividend_lines = self.env['account.move.line'].search([
                ('move_id', 'in', list(retained_moves))])
            line_codes = self._codes(dividend_lines.account_id)
            dividend_moves = {line.move_id.id for line in dividend_lines
                              if line_codes[line.account_id.id].startswith('44')}
        for (account, move), amount in movement.items():
            column = self._equity_column(account, codes[account.id])
            if column == 'net_result':
                row = ROW_RESULT
            elif column in ('unrealized_results', 'revaluation_surplus'):
                row = ROW_OCI
            elif column in ('capital', 'additional_capital'):
                row = ROW_ISSUE
            elif column == 'investment_shares':
                row = ROW_INVESTMENT
            elif column == 'retained_earnings' and move.id in dividend_moves:
                row = ROW_DIVIDENDS
            else:
                row = ROW_TRANSFERS
            rows[row][column] -= amount

        for column in columns:
            rows[ROW_INTEGRAL][column] = rows[ROW_RESULT][column] + rows[ROW_OCI][column]
            rows[ROW_TOTAL][column] = sum(rows[row][column] for row in (
                ROW_INTEGRAL, ROW_DIVIDENDS, ROW_ISSUE, ROW_TRANSFERS, ROW_INVESTMENT))
            rows[ROW_CLOSING][column] = rows[ROW_OPENING][column] + rows[ROW_TOTAL][column]
        return rows

    def _prefill_equity(self):
        Equity = self.env['l10n_pe.ple.equity']
        Rubric = self.env['l10n_pe_reports_lib.financial.rubric']
        currency = self.company_id.currency_id
        root = self.company_id.root_id
        balance_date = date(self.year, 12, 31)
        Equity.search([
            ('company_id', 'child_of', root.id), ('date', '=', balance_date),
            '|', ('rubric_id.name', '=like', '4D01%'), ('rubric_id.name', '=like', '4D02%'),
        ]).unlink()
        vals_list = []
        for block, year in (('01', self.year - 1), ('02', self.year)):
            for row, amounts in self._equity_block(year).items():
                amounts = {column: currency.round(amount) for column, amount in amounts.items()}
                if row not in ALWAYS_ROWS and not any(amounts.values()):
                    continue
                code = '4D%s%s' % (block, row)
                rubric = Rubric.search([('name', '=', code), ('sector', '=', '01')], limit=1)
                if not rubric:
                    raise UserError(_('Falta el rubro %s de la tabla 34.', code))
                vals_list.append({**amounts, 'company_id': root.id, 'date': balance_date,
                                  'rubric_id': rubric.id, 'catalog_code': '01'})
        Equity.create(vals_list)
