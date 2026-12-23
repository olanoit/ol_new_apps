# -*- coding: utf-8 -*-
"""Avance al corte (paquete 9, CR-88).

Uno por obra y periodo de cierre. Regla fija para el devengado: «Cantidad
validada» (lo validado con fecha hasta el corte, sin re-trabajos, ÷ lo
presupuestado), sea cual sea la regla que la obra usa para valorizar al
cliente. Se leen las funciones del puente de Ventas, sin repetir sus
fórmulas: la partida de cada línea del plan (``_construction_lines_by_partida``),
la cantidad validada (``_construction_validated_qty``), el avance de la
partida (``_construction_partida_progress``), su precio y la venta vigente.

Gastos generales, imprevistos, utilidad y descuento no son partidas: van en
proporción, como en la valorización al cliente. Por eso el ingreso acumulado
es el avance de la obra por la venta vigente.

Se puede recalcular mientras el periodo no esté cerrado (en la entrega 3,
mientras el cierre de ingresos de la obra no esté contabilizado)."""
from collections import defaultdict

from odoo import api, fields, models
from odoo.exceptions import AccessError, UserError

from odoo.addons.al_construction_planner.models.common import DRIVER_TYPES

PROGRESS_STATES = [('draft', 'Calculado'), ('fixed', 'Fijo')]


class ConstructionAccrualProgress(models.Model):
    _name = 'construction.accrual.progress'
    _description = 'Avance al corte de la obra'
    _inherit = ['construction.accrual.dashboard.mixin']
    _order = 'period_id desc, project_id'
    _check_company_auto = True

    name = fields.Char(compute='_compute_name', store=True)
    period_id = fields.Many2one('construction.accrual.period', string='Periodo', required=True,
                                ondelete='cascade', index=True, readonly=True, check_company=True)
    project_id = fields.Many2one('project.project', string='Obra', required=True, index=True,
                                 readonly=True, check_company=True)
    company_id = fields.Many2one(related='period_id.company_id', store=True, index=True)
    currency_id = fields.Many2one(related='company_id.currency_id')
    cutoff_date = fields.Date(related='period_id.cutoff_date', string='Fecha de corte')
    date_from = fields.Date(related='period_id.date_from', string='Desde')
    state = fields.Selection(PROGRESS_STATES, string='Estado', default='draft', readonly=True)
    # Paquete 10, CR-95, e: el avance de obras distintas no se suma en la
    # fila agrupada.
    progress = fields.Float(string='Avance al corte', digits=(16, 6), readonly=True,
                            aggregator=None,
                            help='Σ (avance de cada partida × su precio) ÷ Σ precio de las '
                                 'partidas.')
    progress_previous = fields.Float(string='Avance anterior', digits=(16, 6), readonly=True)
    sale_total = fields.Monetary(string='Precio vigente', readonly=True,
                                 help='La orden del contrato sin impuestos, con los cambios '
                                      'cobrables.')
    partidas_total = fields.Monetary(string='Precio de las partidas', readonly=True)
    income_cumulative = fields.Monetary(string='Ingreso acumulado', readonly=True,
                                        help='Avance al corte × precio vigente.')
    pending_count = fields.Integer(string='Pendientes', readonly=True,
                                   help='Avances reportados sin validar con fecha hasta el corte: '
                                        'si no se validan antes de cerrar, entran en el periodo '
                                        'siguiente.')
    indicators = fields.Json(string='Indicadores al corte', readonly=True)
    computed_date = fields.Datetime(string='Calculado el', readonly=True)
    computed_by_id = fields.Many2one('res.users', string='Calculado por', readonly=True)
    line_ids = fields.One2many('construction.accrual.progress.line', 'progress_id',
                               string='Partidas', readonly=True)

    _period_project_unique = models.Constraint(
        'unique(period_id, project_id)', 'La obra ya tiene su avance al corte en ese periodo.')

    @api.model
    def _accrual_dashboard_cards(self, domain, flags):
        cards = [
            self._accrual_card('sites', self.env._('Obras'), self.search_count(domain), tone='info'),
            self._accrual_card('pending', self.env._('Con avances por validar'),
                               self.search_count(domain + [('pending_count', '>', 0)]),
                               tone='warning', filter_name='with_pending'),
            self._accrual_card('fixed', self.env._('Fijos'),
                               self.search_count(domain + [('state', '=', 'fixed')]),
                               tone='success', filter_name='fixed'),
        ]
        if flags.get('see_sale'):
            cards.append(self._accrual_card('income', self.env._('Ingreso acumulado'),
                                            self._accrual_sum(domain, 'income_cumulative'),
                                            'amount', 'info'))
        return cards

    @api.depends('period_id.name', 'project_id.name')
    def _compute_name(self):
        for record in self:
            record.name = '%s · %s' % (record.project_id.name or '', record.period_id.name or '')

    # ------------------------------------------------------------------
    # Cálculo
    # ------------------------------------------------------------------
    @api.model
    def _accrual_compute(self, period, project):
        """Calcula (o recalcula) el avance al corte de la obra en el periodo.
        Lo llaman las acciones del periodo tras comprobar el alcance."""
        existing = self.sudo().search([('period_id', '=', period.id),
                                       ('project_id', '=', project.id)], limit=1)
        if existing.state == 'fixed':
            return existing
        values = self._accrual_values(period, project)
        lines = values.pop('lines')
        # sudo: el avance al corte lo escribe el sistema; las personas lo leen.
        record = existing or self.sudo().create(
            {'period_id': period.id, 'project_id': project.id})
        record.line_ids.unlink()
        values['line_ids'] = [fields.Command.create(line) for line in lines]
        record.write(values)
        return record.sudo(False)

    @api.model
    def _accrual_values(self, period, project):
        """Cifras del avance al corte (sin escribir)."""
        cutoff = period.cutoff_date
        # sudo: el cálculo lee el plan, los avances de todas las contratas, la
        # venta y la analítica de la obra aunque quien cierra no los vea.
        project_sudo = project.sudo()
        plan = project_sudo._construction_current_plan() or \
            project_sudo._construction_portfolio_plan()
        if not plan or not project_sudo.construction_sale_order_id:
            raise UserError(self.env._(
                'La obra %s no tiene plan vigente u orden de venta del contrato.',
                project.display_name))
        Valuation = self.env['construction.valuation'].sudo()
        lines_by_partida = project_sudo._construction_lines_by_partida(plan)
        PlanLine = self.env['construction.resource.plan.line'].sudo()
        all_lines = PlanLine.union(*lines_by_partida.values()) if lines_by_partida else PlanLine
        execution = all_lines._construction_valued_execution(cutoff)
        validated = Valuation._construction_validated_qty(all_lines, cutoff)
        # La regla del devengado es siempre la cantidad validada: la obra se
        # lee con esa regla en un registro en memoria, sin tocar la suya.
        qty_rule = project_sudo.new({'construction_progress_source': 'qty'}, origin=project_sudo)
        pending = self._accrual_pending(all_lines, cutoff)
        previous = self._accrual_previous(period, project)
        prices = {sale_line: sale_line._construction_price(cutoff)
                  for sale_line in lines_by_partida}
        partidas_total = sum(prices.values())
        sale_total = project_sudo._construction_sale_total(cutoff)
        factor = sale_total / partidas_total if partidas_total else 0.0
        currency = period.company_id.currency_id
        rows, weighted = [], 0.0
        # Un deductivo sigue el avance de la partida que reduce (CR-207).
        measured = project_sudo._construction_progress_lines(lines_by_partida)
        for sale_line, plan_lines in lines_by_partida.items():
            progress = Valuation._construction_partida_progress(
                qty_rule, measured[sale_line], execution, validated)
            price = prices[sale_line]
            drivers = plan_lines.filtered(lambda l: l.resource_type in DRIVER_TYPES)
            one_uom = len(drivers.product_uom_id) <= 1
            pending_qty = sum(pending[line.id][0] for line in drivers)
            rows.append({
                'sale_line_id': sale_line.id,
                'name': sale_line.name,
                'uom_name': drivers.product_uom_id[:1].name if drivers and one_uom else False,
                'qty_budgeted': sum(drivers.mapped('qty_planned')) if one_uom else 0.0,
                'qty_validated': sum(validated.get(l.id, 0.0) for l in drivers) if one_uom else 0.0,
                'progress': progress,
                'progress_previous': previous.get(sale_line.id, 0.0),
                'price': price,
                'weight': price / partidas_total if partidas_total else 0.0,
                'income_cumulative': currency.round(progress * price * factor),
                'pending_qty': pending_qty if one_uom else 0.0,
                'pending_count': sum(pending[line.id][1] for line in plan_lines),
                'plan_line_ids': [fields.Command.set(plan_lines.ids)],
            })
            weighted += progress * price
        total_progress = weighted / partidas_total if partidas_total else 0.0
        previous_record = self.sudo().search([
            ('project_id', '=', project.id), ('period_id.month', '<', period.month)],
            order='cutoff_date desc', limit=1) if period.month else self.browse()
        return {
            'progress': total_progress,
            'progress_previous': previous_record.progress,
            'sale_total': sale_total,
            'partidas_total': partidas_total,
            'income_cumulative': currency.round(total_progress * sale_total),
            'pending_count': sum(count for _qty, count in pending.values()),
            'indicators': self._accrual_indicators(project_sudo, cutoff),
            'computed_date': fields.Datetime.now(),
            'computed_by_id': self.env.uid,
            'lines': rows,
        }

    @api.model
    def _accrual_pending(self, plan_lines, cutoff):
        """{línea del plan: (cantidad, número)} de los avances reportados sin
        validar con fecha hasta el corte."""
        # sudo: se cuentan los avances de todas las contratas.
        groups = self.env['construction.task.progress'].sudo()._read_group(
            [('plan_line_id', 'in', plan_lines.ids), ('state', '=', 'draft'),
             ('date', '<=', cutoff)],
            ['plan_line_id'], ['qty_weighted:sum', '__count'])
        result = defaultdict(lambda: (0.0, 0))
        for line, qty, count in groups:
            result[line.id] = (qty or 0.0, count)
        return result

    @api.model
    def _accrual_previous(self, period, project):
        """{línea de venta: avance} del periodo anterior de la obra."""
        previous = self.sudo().search([
            ('project_id', '=', project.id), ('period_id.month', '<', period.month)],
            order='cutoff_date desc', limit=1)
        return {line.sale_line_id.id: line.progress for line in previous.line_ids}

    @api.model
    def _accrual_indicators(self, project_sudo, cutoff):
        """Indicadores de la obra a la fecha de corte, guardados: el Inicio
        los lee sin recalcular (CR-90, «una sola fuente por cifra»)."""
        try:
            values = project_sudo._construction_portfolio_values(cutoff, cutoff)
        except UserError:
            return {}
        if values and 'ev' not in values:
            # Paquete 10, CR-91: los indicadores de la cartera no guardan el
            # valor ganado; sale de CPI = EV ÷ AC (sin CPI no hay valor
            # ganado medible).
            cost = (values.get('executed') or {}).get('cost') or 0.0
            values['ev'] = round((values.get('cpi') or 0.0) * cost, 2)
        return values

    def _accrual_refresh_indicators(self):
        """Vuelve a calcular y guardar los indicadores a la fecha de corte,
        con lo contabilizado hasta ese momento (paquete 10, CR-91): al cerrar
        el cierre de costos del mes y al calcular el cierre de ingresos. Lo
        fijo no cambia."""
        for record in self.filtered(lambda r: r.state != 'fixed'):
            # sudo: los indicadores suman la contabilidad de la obra.
            record.sudo().indicators = self._accrual_indicators(
                record.project_id.sudo(), record.cutoff_date)
        return True

    # ------------------------------------------------------------------
    # Acciones
    # ------------------------------------------------------------------
    def action_recompute(self):
        """«Recalcular» del avance de una obra."""
        self.ensure_one()
        self.period_id._accrual_check()
        self.period_id._accrual_check_editable()
        if self.state == 'fixed':
            raise UserError(self.env._('El avance al corte de la obra ya quedó fijo.'))
        self._accrual_compute(self.period_id, self.project_id)
        self.period_id._accrual_refresh_status()
        return True

    def action_open_pending(self):
        self.ensure_one()
        return self.line_ids._accrual_reports_action(pending_only=True)


    @api.model
    def action_accrual_open_list(self):
        """Consulta › Avance al corte: solo las obras del alcance del puesto."""
        Scope = self.env['construction.accrual.scope']
        flags = Scope._accrual_flags()
        if not flags:
            raise AccessError(self.env._('Su puesto no tiene alcance en Costos de obra.'))
        domain = [('company_id', '=', self.env.company.id)]
        site_domain = Scope._accrual_site_domain(flags)
        if site_domain:
            sites = self.env['project.project'].sudo().search(site_domain)
            domain.append(('project_id', 'in', sites.ids))
        return {
            'type': 'ir.actions.act_window', 'name': self.env._('Avance al corte'),
            'res_model': self._name, 'view_mode': 'list,form', 'views': [(False, 'list'), (False, 'form')], 'domain': domain,
            'context': {'create': False, 'search_default_group_period': 1},
        }


class ConstructionAccrualProgressLine(models.Model):
    _name = 'construction.accrual.progress.line'
    _description = 'Avance al corte por partida'
    _order = 'progress_id, id'

    progress_id = fields.Many2one('construction.accrual.progress', required=True,
                                  ondelete='cascade', index=True)
    company_id = fields.Many2one(related='progress_id.company_id', store=True)
    currency_id = fields.Many2one(related='progress_id.currency_id')
    sale_line_id = fields.Many2one('sale.order.line', string='Línea de venta', readonly=True)
    name = fields.Char(string='Partida', readonly=True)
    uom_name = fields.Char(string='Unidad', readonly=True)
    qty_budgeted = fields.Float(string='Presupuestado', digits='Product Unit', readonly=True)
    qty_validated = fields.Float(string='Validado', digits='Product Unit', readonly=True)
    progress = fields.Float(string='Avance', digits=(16, 6), readonly=True)
    progress_previous = fields.Float(string='Avance anterior', digits=(16, 6), readonly=True)
    price = fields.Monetary(string='Precio de venta', readonly=True)
    weight = fields.Float(string='Peso', digits=(16, 6), readonly=True)
    income_cumulative = fields.Monetary(string='Ingreso acumulado', readonly=True)
    pending_qty = fields.Float(string='Pendiente', digits='Product Unit', readonly=True)
    pending_count = fields.Integer(string='Pendientes', readonly=True)
    plan_line_ids = fields.Many2many(
        'construction.resource.plan.line', 'construction_accrual_progress_line_plan_rel',
        'progress_line_id', 'plan_line_id', string='Líneas del plan', readonly=True)

    def _accrual_reports_action(self, pending_only=False):
        progress = self.progress_id[:1]
        domain = [('plan_line_id', 'in', self.plan_line_ids.ids),
                  ('date', '<=', progress.cutoff_date)]
        if pending_only:
            domain.append(('state', '=', 'draft'))
        else:
            domain.append(('date', '>=', progress.date_from))
        return {
            'type': 'ir.actions.act_window',
            'name': self.env._('Reportes de avance · %s', self[:1].name if len(self) == 1
                               else progress.project_id.display_name),
            'res_model': 'construction.task.progress', 'view_mode': 'list,form', 'views': [(False, 'list'), (False, 'form')],
            'domain': domain, 'context': {'create': False},
        }

    def action_open_reports(self):
        """Respaldo: los reportes de avance de la partida en el periodo, con
        sus fotos y su validador."""
        self.ensure_one()
        return self._accrual_reports_action()


