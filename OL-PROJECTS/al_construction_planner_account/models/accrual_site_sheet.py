# -*- coding: utf-8 -*-
"""Cuenta del contrato y ficha de costos de la obra (paquete 9, CR-89 y CR-90,
punto 2).

Una pantalla de consulta que se arma al abrirla con lo que ya guardó el
cierre: los cierres de ingresos (devengado, posición del contrato), el
último avance al corte (por partida), las líneas del cierre de costos (por
fuente) y las valorizaciones, facturas y pagos de la obra. No recalcula:
lee."""
from dateutil.relativedelta import relativedelta

from odoo import api, fields, models
from odoo.exceptions import AccessError

from .accrual_cost import SOURCES


class ResCompany(models.Model):
    _inherit = 'res.company'

    construction_unbilled_days_amber = fields.Integer(
        string='Devengado por facturar en ámbar desde (días de venta)', default=30)
    construction_unbilled_days_red = fields.Integer(
        string='Devengado por facturar en rojo desde (días de venta)', default=60)


class ResConfigSettings(models.TransientModel):
    _inherit = 'res.config.settings'

    construction_unbilled_days_amber = fields.Integer(
        related='company_id.construction_unbilled_days_amber', readonly=False)
    construction_unbilled_days_red = fields.Integer(
        related='company_id.construction_unbilled_days_red', readonly=False)


class ProjectProject(models.Model):
    _inherit = 'project.project'

    construction_accrual_unbilled = fields.Monetary(
        string='Devengado por facturar', compute='_compute_construction_accrual_unbilled',
        currency_field='construction_accounting_currency_id',
        help='Ingreso devengado acumulado al último cierre menos lo facturado.')
    construction_accrual_unbilled_light = fields.Selection(
        [('green', 'Verde'), ('amber', 'Ámbar'), ('red', 'Rojo')],
        compute='_compute_construction_accrual_unbilled')

    def _construction_accrual_last_income(self):
        self.ensure_one()
        # sudo: lectura del último cierre de ingresos para el indicador.
        return self.env['construction.accrual.income'].sudo().search(
            [('project_id', '=', self.id), ('state', 'in', ('draft', 'reviewed', 'posted'))],
            order='cutoff_date desc', limit=1)

    def _construction_accrual_unbilled_days(self, income):
        """(días de venta, fuera de plazo) guardados en el cierre de
        ingresos (paquete 10, CR-93: una sola fuente)."""
        self.ensure_one()
        return income.sale_days, income.sale_days_late

    def _compute_construction_accrual_unbilled(self):
        for project in self:
            income = project._construction_accrual_last_income() if project.id else False
            if not income:
                project.construction_accrual_unbilled = 0.0
                project.construction_accrual_unbilled_light = False
                continue
            amount = income.income_cumulative - income.invoiced
            company = income.company_id
            days, late = project._construction_accrual_unbilled_days(income)
            project.construction_accrual_unbilled = amount
            project.construction_accrual_unbilled_light = (
                'red' if late or days >= company.construction_unbilled_days_red else
                'amber' if days >= company.construction_unbilled_days_amber else 'green')

    def action_construction_accrual_sheet(self, tab=None):
        """Botón de la ficha de la obra: «Costos de la obra»."""
        self.ensure_one()
        return self.env['construction.accrual.site.sheet']._accrual_open(self, tab)


class ConstructionAccrualSiteSheet(models.TransientModel):
    _name = 'construction.accrual.site.sheet'
    _description = 'Costos y cuenta del contrato de la obra'
    _rec_name = 'project_id'

    project_id = fields.Many2one('project.project', string='Obra', readonly=True)
    company_id = fields.Many2one('res.company', readonly=True)
    currency_id = fields.Many2one(related='company_id.currency_id')
    see_sale = fields.Boolean(readonly=True)
    see_cost = fields.Boolean(readonly=True)
    price = fields.Monetary(string='Precio vigente', readonly=True)
    income_cumulative = fields.Monetary(string='Devengado acumulado', readonly=True)
    invoiced = fields.Monetary(string='Facturado acumulado', readonly=True)
    unbilled = fields.Monetary(string='Devengado por facturar', readonly=True)
    unbilled_pct = fields.Float(string='% del precio', readonly=True)
    unbilled_days = fields.Float(
        string='Días de venta', digits=(16, 1), readonly=True,
        help='Días de producción programada que representa lo devengado sin facturar, según el '
             'Cronograma valorizado, a la fecha de corte del último cierre.')
    unbilled_late = fields.Boolean(string='Fuera de plazo', readonly=True)
    unbilled_cutoff = fields.Date(string='Corte de los días', readonly=True)
    advance_pending = fields.Monetary(string='Adelanto por amortizar', readonly=True)
    target_next = fields.Monetary(string='Meta de valorización del mes siguiente', readonly=True)
    progress = fields.Float(string='Avance al corte', readonly=True)
    cost_total = fields.Monetary(string='Costo devengado acumulado', readonly=True)
    cpi = fields.Float(string='CPI', digits=(16, 2), readonly=True)
    alerts = fields.Text(string='Alertas', readonly=True)
    reconciliation = fields.Text(string='Conciliación al liquidar', readonly=True)
    period_line_ids = fields.One2many('construction.accrual.site.sheet.period', 'sheet_id',
                                      string='Por periodo', readonly=True)
    partida_line_ids = fields.One2many('construction.accrual.site.sheet.partida', 'sheet_id',
                                       string='Por partida', readonly=True)
    move_line_ids = fields.One2many('construction.accrual.site.sheet.move', 'sheet_id',
                                    string='Movimientos', readonly=True)
    source_line_ids = fields.One2many('construction.accrual.site.sheet.source', 'sheet_id',
                                      string='Costo por fuente', readonly=True)

    @api.model
    def _accrual_open(self, project, tab=None):
        Scope = self.env['construction.accrual.scope']
        flags = Scope._accrual_flags(company=project.company_id or self.env.company)
        if not flags:
            raise AccessError(self.env._('Su puesto no tiene alcance en Costos de obra.'))
        domain = Scope._accrual_site_domain(flags)
        if domain and not self.env['project.project'].sudo().search_count(
                [('id', '=', project.id)] + domain):
            raise AccessError(self.env._('La obra no está en su alcance.'))
        sheet = self.create(self._accrual_values(project, flags))
        return {'type': 'ir.actions.act_window', 'name': project.display_name,
                'res_model': self._name, 'res_id': sheet.id, 'view_mode': 'form',
                'views': [(False, 'form')], 'target': 'current',
                'context': {'construction_sheet_tab': tab}}

    @api.model
    def _accrual_values(self, project, flags):
        # sudo: la ficha reúne documentos de varias áreas; el alcance ya se
        # comprobó y los montos que el puesto no ve se dejan en cero.
        project_sudo = project.sudo()
        Income = self.env['construction.accrual.income'].sudo()
        incomes = Income.search([('project_id', '=', project.id)], order='cutoff_date')
        last = incomes.filtered(lambda r: r.state != 'excluded')[-1:]
        company = project.company_id or project.construction_sale_order_id.company_id or \
            self.env.company
        see_sale, see_cost = flags['see_sale'], flags['see_cost']
        values = {'project_id': project.id, 'company_id': company.id, 'see_sale': see_sale,
                  'see_cost': see_cost}
        unbilled = (last.income_cumulative - last.invoiced) if last else 0.0
        if see_sale:
            next_month = fields.Date.context_today(self).replace(day=1) + relativedelta(months=1)
            target = project_sudo._construction_valuation_target(next_month)[0] \
                if project_sudo.construction_sale_order_id else 0.0
            values.update(
                price=last.price, income_cumulative=last.income_cumulative,
                invoiced=last.invoiced, unbilled=unbilled,
                unbilled_pct=unbilled / last.price * 100 if last.price else 0.0,
                unbilled_days=last.sale_days, unbilled_late=last.sale_days_late,
                unbilled_cutoff=last.cutoff_date,
                advance_pending=last.advance_pending, target_next=target)
            values['period_line_ids'] = [(0, 0, {
                'cutoff_date': income.cutoff_date, 'period_name': income.period_id.name,
                'state': dict(income._fields['state'].selection)[income.state],
                'income_period': income.income_period,
                'income_cumulative': income.income_cumulative, 'conformed': income.conformed,
                'invoiced': income.invoiced, 'collected': income.collected,
                'contract_asset': income.contract_asset, 'valued_to_bill': income.valued_to_bill,
                'contract_liability': income.contract_liability}) for income in incomes]
            values['move_line_ids'] = self._accrual_movements(project_sudo, incomes)
        progress = self.env['construction.accrual.progress'].sudo().search(
            [('project_id', '=', project.id)], order='cutoff_date desc', limit=1)
        values['progress'] = progress.progress
        valued = self._accrual_valued_by_line(project_sudo)
        rows = []
        for line in progress.line_ids:
            # Por partida, con su propio precio: los gastos generales y la
            # utilidad se valorizan en sus líneas.
            valued_amount = valued.get(line.sale_line_id.id, 0.0)
            income = line.progress * line.price
            rows.append((0, 0, {
                'name': line.name, 'progress': line.progress,
                'progress_valued': valued_amount / line.price if line.price else 0.0,
                'income': income if see_sale else 0.0,
                'valued': valued_amount if see_sale else 0.0,
                'to_value': (income - valued_amount) if see_sale else 0.0}))
        values['partida_line_ids'] = rows
        if see_cost:
            values.update(self._accrual_cost_values(project, progress))
        values['alerts'] = '\n'.join(
            self.env['construction.accrual.home']._accrual_alerts(project, progress)) or False
        if last and last.progress >= 0.9999 and see_sale:
            position = last.contract_asset + last.valued_to_bill - last.contract_liability
            values['reconciliation'] = self.env._(
                'Obra al 100 %%: posición del contrato %(amount)s. %(origin)s',
                amount=company.currency_id.format(position),
                origin=self.env._('Cuadrada.') if company.currency_id.is_zero(position) else
                self.env._('Origen: diferencia entre lo devengado (%(income)s) y lo facturado '
                           '(%(invoiced)s); revise la valorización final y sus deductivos.',
                           income=company.currency_id.format(last.income_cumulative),
                           invoiced=company.currency_id.format(last.invoiced)))
        return values

    @api.model
    def _accrual_valued_by_line(self, project_sudo):
        """{línea de venta: valorizado confirmado} de la obra."""
        lines = self.env['construction.valuation.line'].sudo().search([
            ('valuation_id.project_id', '=', project_sudo.id),
            ('valuation_id.state', 'in', ('confirmed', 'invoiced'))])
        result = {}
        for line in lines:
            result[line.sale_line_id.id] = result.get(line.sale_line_id.id, 0.0) + \
                line.amount_confirmed
        return result

    @api.model
    def _accrual_movements(self, project_sudo, incomes):
        rows = []
        for income in incomes.filtered('move_id'):
            rows.append((0, 0, {'date': income.move_id.date, 'kind': 'income',
                                'ref': income.move_id.name, 'amount': income.income_period}))
        for valuation in self.env['construction.valuation'].sudo().search(
                [('project_id', '=', project_sudo.id), ('state', 'in', ('confirmed', 'invoiced'))]):
            rows.append((0, 0, {'date': valuation.cutoff_date, 'kind': 'valuation',
                                'ref': valuation.display_name,
                                'amount': valuation.amount_confirmed}))
        order = project_sudo.construction_sale_order_id
        for move in order.invoice_ids.filtered(lambda m: m.state == 'posted'):
            rows.append((0, 0, {'date': move.invoice_date, 'kind': 'invoice', 'ref': move.name,
                                'amount': move.amount_untaxed_signed}))
            for payment in move._get_reconciled_payments():
                rows.append((0, 0, {'date': payment.date, 'kind': 'payment',
                                    'ref': payment.name, 'amount': payment.amount}))
        rows.sort(key=lambda r: r[2]['date'] or fields.Date.today())
        return rows

    @api.model
    def _accrual_cost_values(self, project, progress):
        lines = self.env['construction.accrual.cost.line'].sudo().search(
            [('project_id', '=', project.id)])
        last_period = lines.period_id.sorted('month')[-1:]
        rows = []
        for source, label in SOURCES:
            mine = lines.filtered(lambda l, s=source: l.source == s)
            period = sum(mine.filtered(lambda l: l.period_id == last_period).mapped('amount'))
            if mine:
                rows.append((0, 0, {'name': label, 'amount_period': period,
                                    'amount_cumulative': sum(mine.mapped('amount')),
                                    'calculated': sum(mine.filtered(
                                        lambda l: l.period_id == last_period
                                        and l.origin != 'approved').mapped('amount'))}))
        indicators = progress.indicators or {}
        return {'source_line_ids': rows,
                'cost_total': (indicators.get('executed') or {}).get('cost') or 0.0,
                'cpi': indicators.get('cpi') or 0.0}


class ConstructionAccrualSiteSheetPeriod(models.TransientModel):
    _name = 'construction.accrual.site.sheet.period'
    _description = 'Cuenta del contrato por periodo'
    _order = 'cutoff_date'

    sheet_id = fields.Many2one('construction.accrual.site.sheet', ondelete='cascade')
    currency_id = fields.Many2one(related='sheet_id.currency_id')
    period_name = fields.Char(string='Periodo')
    cutoff_date = fields.Date(string='Corte')
    state = fields.Char(string='Estado')
    income_period = fields.Monetary(string='Devengado del periodo')
    income_cumulative = fields.Monetary(string='Devengado acumulado')
    conformed = fields.Monetary(string='Conformado')
    invoiced = fields.Monetary(string='Facturado')
    collected = fields.Monetary(string='Cobrado')
    contract_asset = fields.Monetary(string='Activo del contrato')
    valued_to_bill = fields.Monetary(string='Conformado por facturar')
    contract_liability = fields.Monetary(string='Pasivo del contrato')


class ConstructionAccrualSiteSheetPartida(models.TransientModel):
    _name = 'construction.accrual.site.sheet.partida'
    _description = 'Cuenta del contrato por partida'

    sheet_id = fields.Many2one('construction.accrual.site.sheet', ondelete='cascade')
    currency_id = fields.Many2one(related='sheet_id.currency_id')
    name = fields.Char(string='Partida')
    progress = fields.Float(string='Avance devengado', digits=(16, 4))
    progress_valued = fields.Float(string='Avance valorizado', digits=(16, 4))
    income = fields.Monetary(string='Devengado')
    valued = fields.Monetary(string='Valorizado')
    to_value = fields.Monetary(string='Devengado por valorizar')


class ConstructionAccrualSiteSheetMove(models.TransientModel):
    _name = 'construction.accrual.site.sheet.move'
    _description = 'Movimientos de la cuenta del contrato'
    _order = 'date'

    sheet_id = fields.Many2one('construction.accrual.site.sheet', ondelete='cascade')
    currency_id = fields.Many2one(related='sheet_id.currency_id')
    date = fields.Date(string='Fecha')
    kind = fields.Selection([('income', 'Cierre de ingresos'), ('valuation', 'Valorización'),
                             ('invoice', 'Factura'), ('payment', 'Pago')], string='Movimiento')
    ref = fields.Char(string='Documento')
    amount = fields.Monetary(string='Importe')


class ConstructionAccrualSiteSheetSource(models.TransientModel):
    _name = 'construction.accrual.site.sheet.source'
    _description = 'Costo de la obra por fuente'

    sheet_id = fields.Many2one('construction.accrual.site.sheet', ondelete='cascade')
    currency_id = fields.Many2one(related='sheet_id.currency_id')
    name = fields.Char(string='Fuente')
    amount_period = fields.Monetary(string='Último periodo')
    calculated = fields.Monetary(string='Calculado por el sistema')
    amount_cumulative = fields.Monetary(string='Acumulado')
