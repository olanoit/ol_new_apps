# -*- coding: utf-8 -*-
"""Calendario e ingresos de la obra (P-21, fase 10): la orden de venta del
contrato con sus partidas, la frecuencia de valorización y los plazos de
presentación, confirmación, factura y cobro, el adelanto y el fondo de
garantía, y la tabla de valorizaciones previstas."""
from collections import defaultdict
from datetime import timedelta

from markupsafe import Markup, escape

from odoo import api, fields, models
from odoo.exceptions import UserError, ValidationError
from odoo.tools.misc import format_date, formatLang

from odoo.addons.al_construction_planner.models.common import GUARANTEE_RELEASES, VALUATION_UNITS

# Campos del calendario de la obra con su valor por defecto en la compañía.
INCOME_DEFAULTS = (
    'construction_valuation_every', 'construction_valuation_unit',
    'construction_valuation_submit_days', 'construction_client_confirm_days',
    'construction_invoice_days', 'construction_advance_pct',
    'construction_advance_amortization_pct', 'construction_guarantee_pct',
    'construction_guarantee_release',
)


class ConstructionValuationCutoff(models.Model):
    """Fecha de corte de la obra que valoriza en «fechas fijas»."""
    _name = 'construction.valuation.cutoff'
    _description = 'Corte de valorización de la obra'
    _order = 'project_id, date'
    _check_company_auto = True

    project_id = fields.Many2one(
        'project.project', string='Obra', required=True, ondelete='cascade', index=True,
        check_company=True)
    company_id = fields.Many2one(
        related='project_id.company_id', string='Compañía', store=True, index=True)
    date = fields.Date(string='Corte', required=True)

    _date_unique = models.Constraint(
        'UNIQUE(project_id, date)', 'La obra ya tiene ese corte de valorización.')


class SaleOrderLine(models.Model):
    _inherit = 'sale.order.line'

    # Paquete 1.17, M117-21: una línea por partida, con cantidad 1 (D23).
    construction_partida = fields.Char(string='Partida', copy=False)


class ProjectProject(models.Model):
    _inherit = 'project.project'

    construction_sale_order_id = fields.Many2one(
        'sale.order', string='Orden de venta del contrato', check_company=True, tracking=True,
        domain="[('state', '!=', 'cancel')]",
        help='Una línea por partida: sirve la cotización de la obra con sus metrados (la partida '
             'se valoriza por porcentaje de su subtotal). Las entregas semanales devengan el '
             'precio de cada partida y la factura de la valorización sale de esta orden.')
    @api.model_create_multi
    def create(self, vals_list):
        projects = super().create(vals_list)
        projects._construction_link_sale_order()
        return projects

    def write(self, vals):
        res = super().write(vals)
        if vals.get('is_construction_site') or 'sale_line_id' in vals:
            self._construction_link_sale_order()
        return res

    def _construction_home_extra(self):
        """M117-09: la venta de la obra en Inicio."""
        result = super()._construction_home_extra()
        # sudo: Inicio muestra solo el nombre de la venta de la obra; quien
        # consulta el plan no necesita el rol de Ventas para verlo.
        sale_sudo = self.construction_sale_order_id.sudo()
        result['sale'] = sale_sudo.display_name or ''
        return result

    def _construction_link_sale_order(self):
        """Una obra nacida de una venta toma esa venta como orden de venta
        del contrato si aún no tiene una."""
        for project in self.filtered(lambda p: p.is_construction_site
                                     and not p.construction_sale_order_id and p.sale_line_id):
            project.construction_sale_order_id = project.sale_line_id.order_id

    construction_valuation_every = fields.Integer(
        string='Valorizar cada', compute='_compute_construction_income_config', store=True,
        readonly=False)
    construction_valuation_unit = fields.Selection(
        VALUATION_UNITS, string='Frecuencia de valorización',
        compute='_compute_construction_income_config', store=True, readonly=False,
        help='Cada tantas semanas de la obra (el corte es el último día de la semana) o en las '
             'fechas fijas de la lista de cortes.')
    construction_valuation_cutoff_ids = fields.One2many(
        'construction.valuation.cutoff', 'project_id', string='Cortes de valorización')
    construction_valuation_submit_days = fields.Integer(
        string='Días para presentar', compute='_compute_construction_income_config', store=True,
        readonly=False, help='Desde el corte.')
    construction_client_confirm_days = fields.Integer(
        string='Días para la confirmación del cliente',
        compute='_compute_construction_income_config', store=True, readonly=False,
        help='Desde la presentación.')
    construction_invoice_days = fields.Integer(
        string='Días para facturar', compute='_compute_construction_income_config', store=True,
        readonly=False, help='Desde la confirmación.')
    construction_collection_days = fields.Integer(
        string='Plazo de cobro (días)', compute='_compute_construction_collection_days',
        store=True, readonly=False,
        help='Desde la factura. Por defecto, el plazo de pago del cliente del contrato.')
    construction_advance_pct = fields.Float(
        string='Adelanto (%)', compute='_compute_construction_income_config', store=True,
        readonly=False)
    construction_advance_amortization_pct = fields.Float(
        string='Amortización por valorización (%)',
        compute='_compute_construction_income_config', store=True, readonly=False,
        help='Previsión: la amortización la decide el cliente en cada valorización.')
    construction_guarantee_pct = fields.Float(
        string='Fondo de garantía (%)', compute='_compute_construction_income_config',
        store=True, readonly=False, help='Se retiene en cada valorización y se cobra al final.')
    construction_guarantee_release = fields.Selection(
        GUARANTEE_RELEASES, string='Cobro del fondo de garantía',
        compute='_compute_construction_income_config', store=True, readonly=False)
    construction_guarantee_release_date = fields.Date(string='Fecha de cobro del fondo')
    construction_valuation_forecast_html = fields.Html(
        string='Valorizaciones previstas', compute='_compute_construction_valuation_forecast',
        sanitize=False)
    construction_delivery_count = fields.Integer(
        string='Nº de entregas semanales', compute='_compute_construction_income_counts')
    construction_valuation_count = fields.Integer(
        string='Nº de valorizaciones', compute='_compute_construction_income_counts')

    @api.constrains('construction_sale_order_id', 'company_id')
    def _check_construction_sale_order_company(self):
        for project in self:
            order = project.construction_sale_order_id
            if order and project.company_id and order.company_id != project.company_id:
                raise ValidationError(self.env._(
                    'La orden de venta del contrato %(order)s es de %(company)s y la obra, de '
                    '%(project_company)s.', order=order.name, company=order.company_id.name,
                    project_company=project.company_id.name))

    @api.depends('company_id')
    def _compute_construction_income_config(self):
        for project in self:
            company = project.company_id or self.env.company
            for field in INCOME_DEFAULTS:
                if not project[field]:
                    project[field] = company[field]

    @api.depends('construction_sale_order_id.payment_term_id', 'partner_id', 'company_id')
    def _compute_construction_collection_days(self):
        for project in self:
            order = project.construction_sale_order_id
            term = order.payment_term_id or \
                (order.partner_id or project.partner_id).property_payment_term_id
            days = max(term.line_ids.mapped('nb_days'), default=0) if term else 0
            company = project.company_id or self.env.company
            project.construction_collection_days = days or \
                project.construction_collection_days or company.construction_collection_days

    def _compute_construction_income_counts(self):
        # Quien ve la obra puede no ver sus valorizaciones (la gerencia de
        # operaciones, por ejemplo): para él no hay contador.
        def count(model):
            if not self.env[model].has_access('read'):
                return {}
            return dict(self.env[model]._read_group(
                [('project_id', 'in', self.ids)], ['project_id'], ['__count']))

        deliveries = count('construction.weekly.delivery')
        valuations = count('construction.valuation')
        for project in self:
            project.construction_delivery_count = deliveries.get(project, 0)
            project.construction_valuation_count = valuations.get(project, 0)

    def action_view_construction_schedule_report(self):
        """Cronograma valorizado (P-22) de la obra."""
        self.ensure_one()
        return {
            'type': 'ir.actions.client',
            'tag': 'al_construction_planner.schedule_report',
            'name': self.env._('Cronograma valorizado'),
            'context': {'construction_project_id': self.id},
        }

    # ------------------------------------------------------------------
    # Partidas del contrato
    # ------------------------------------------------------------------
    def _construction_partida_lines(self):
        """Líneas de la OV del contrato que son partidas: las de producto
        (sin secciones, notas ni anticipos)."""
        self.ensure_one()
        return self.construction_sale_order_id.order_line.filtered(
            lambda l: not l.display_type and not l.is_downpayment and l.product_id)

    def _construction_lines_by_partida(self, plan=None):
        """{línea de la OV: líneas del plan de su partida}."""
        self.ensure_one()
        partidas = self._construction_partida_lines()
        plan = plan if plan is not None else self._construction_current_plan()
        result = {sale_line: self.env['construction.resource.plan.line'] for sale_line in partidas}
        if not partidas:
            return result
        resolve = self._construction_partida_resolver(partidas)
        # Primero la línea de venta de la tarea o de un nivel superior: la
        # partida creada desde la cotización (CREVAL, CR-01). Sin ella, el
        # resolvedor (receta, familia).
        by_task = {}

        def task_partida(task):
            if task.id not in by_task:
                node = task
                while node and node.sale_line_id not in partidas:
                    node = node.parent_id
                by_task[task.id] = node.sale_line_id if node else None
            return by_task[task.id]
        # Ids por partida y un solo browse al final: unir las líneas de una en
        # una (``|=``) crecía de forma cuadrática (2,5 s con 7.200 líneas).
        ids = defaultdict(list)
        for plan_line in plan.line_ids:
            sale_line = task_partida(plan_line.task_id) or resolve(plan_line)
            if sale_line:
                ids[sale_line].append(plan_line.id)
        PlanLine = self.env['construction.resource.plan.line']
        # Paquete 27, CR-207: lo que un cambio agrega mide su propia línea de
        # la venta, no la partida del contrato en la que se ejecuta.
        for sale_line, line_ids in self._construction_split_change_lines(partidas, ids).items():
            result[sale_line] = PlanLine.browse(line_ids)
        return result

    def _construction_partida_resolver(self, partidas):
        """Función línea del plan → partida (línea de la OV). Por defecto, la
        partida cuyo producto es el de la receta del nivel de la línea o de un
        nivel superior (v1.7, M17-04); lo que no tiene receta va a la única
        partida sin receta."""
        self.ensure_one()
        by_product = {}
        for line in partidas:
            by_product.setdefault(line.product_id, line)
        recipe_products = self.env['project.task'].search([
            ('project_id', '=', self.id),
            ('construction_execution_template_id.product_id', '!=', False),
        ]).construction_execution_template_id.product_id
        loose = partidas.filtered(lambda l: l.product_id not in recipe_products)
        catch_all = loose if len(loose) == 1 else partidas[:0]
        cache = {}

        def resolve(plan_line):
            task = plan_line.task_id
            if task.id in cache:
                return cache[task.id]
            sale_line = catch_all
            node = task
            while node:
                product = node.construction_execution_template_id.product_id
                if product and product in by_product:
                    sale_line = by_product[product]
                    break
                node = node.parent_id
            cache[task.id] = sale_line
            return sale_line
        return resolve

    # ------------------------------------------------------------------
    # Fechas del ingreso (P-21)
    # ------------------------------------------------------------------
    def _construction_income_period(self):
        """(inicio, fin) de la obra para el calendario: los del proyecto o,
        si faltan, los del plan vigente."""
        self.ensure_one()
        plan = self._construction_current_plan()
        return (self.date_start or plan.date_start or False,
                self.date or plan.date_end or False)

    def _construction_valuation_cutoffs(self):
        """Cortes de valorización de la obra, ordenados: los de su contrato
        (paquete 29, CR-211) o, sin él, los de la obra."""
        self.ensure_one()
        contract_sudo = self._construction_collection_contract()[0]
        if contract_sudo:
            return contract_sudo._construction_cutoffs()
        if self.construction_valuation_unit == 'dates':
            return sorted(self.construction_valuation_cutoff_ids.mapped('date'))
        return self._construction_week_cutoffs(self.construction_valuation_every)

    def _construction_week_cutoffs(self, weeks):
        """Cortes cada ``weeks`` semanas: el primer bloque empieza en el
        primer inicio de semana desde el inicio de la obra (los días
        anteriores entran en la primera valorización) y cada corte es el
        último día del bloque; el último bloque cubre el fin de la obra."""
        self.ensure_one()
        start, end = self._construction_income_period()
        if not start or not end or end < start:
            return []
        week_start = int(self.construction_week_start_day or '3')
        anchor = start + timedelta(days=(week_start - start.weekday()) % 7)
        step = timedelta(days=7 * max(weeks, 1))
        cutoffs = []
        cutoff = anchor + step - timedelta(days=1)
        while True:
            cutoffs.append(cutoff)
            if cutoff >= end or len(cutoffs) > 520:
                break
            cutoff += step
        return cutoffs

    def _construction_income_dates(self, cutoff, cache=None, collection_days=None):
        """Fechas previstas desde un corte: presentación = corte + días para
        presentar; confirmación = presentación + días del cliente; factura =
        confirmación + días para facturar; cobro = factura + plazo de cobro.
        Cada una pasa al siguiente día hábil y la siguiente cuenta desde ella.
        El plazo de cobro, si no se indica, es el de las condiciones de la obra."""
        self.ensure_one()
        if collection_days is None:
            collection_days = self._construction_collection_terms()['collection_days']
        company = self.company_id or self.env.company
        cache = {} if cache is None else cache
        submit = company._construction_next_working_day(
            cutoff + timedelta(days=self.construction_valuation_submit_days), cache)
        confirm = company._construction_next_working_day(
            submit + timedelta(days=self.construction_client_confirm_days), cache)
        invoice = company._construction_next_working_day(
            confirm + timedelta(days=self.construction_invoice_days), cache)
        collection = company._construction_next_working_day(
            invoice + timedelta(days=collection_days), cache)
        return {'submit': submit, 'confirm': confirm, 'invoice': invoice,
                'collection': collection}

    def _construction_guarantee_collection_date(self, cache=None):
        """Cobro del fondo de garantía: la fecha fija o el fin de la obra más
        el plazo de cobro, corridos al siguiente día hábil."""
        self.ensure_one()
        company = self.company_id or self.env.company
        if self.construction_guarantee_release == 'date':
            day = self.construction_guarantee_release_date
        else:
            end = self._construction_income_period()[1]
            day = end and end + timedelta(
                days=self._construction_collection_terms()['collection_days'])
        return day and company._construction_next_working_day(day, cache)

    def _construction_planned_by_day(self, lines_by_partida, cache=None):
        """{línea de la OV: {día: monto del plan}}: cada línea del plan
        repartida en partes iguales entre los días hábiles de la etapa de su
        ambiente (construction.space.stage) o, sin etapa, en su fecha de
        necesidad. Es el avance previsto de la partida (en el plan, cada
        semana devenga ingreso en la misma proporción que su costo)."""
        self.ensure_one()
        company = self.company_id or self.env.company
        cache = {} if cache is None else cache
        stages = {}
        for stage in self.env['construction.space.stage'].search([('project_id', '=', self.id)]):
            stages[(stage.space_task_id.id, stage.stage)] = (stage.date_start, stage.date_end)
        result = {}
        # Paquete 1.28, M128-13: los días de un mismo tramo se calculan una
        # vez (muchas líneas comparten la etapa de su ambiente).
        spans = {}
        for sale_line, plan_lines in lines_by_partida.items():
            amounts = defaultdict(float)
            for line in plan_lines:
                start, end = stages.get((line.space_task_id.id, line.stage),
                                        (line.date_needed, line.date_needed))
                if not start:
                    continue
                end = max(end or start, start)
                if (start, end) not in spans:
                    days = [start + timedelta(days=n) for n in range((end - start).days + 1)]
                    working = [d for d in days if company._construction_is_working_day(d, cache)]
                    spans[start, end] = working or days
                days = spans[start, end]
                share = line.amount_planned / len(days)
                for day in days:
                    amounts[day] += share
            result[sale_line] = amounts
        return result

    def _construction_get_valuation_forecast(self):
        """Valorizaciones previstas de la obra (P-21): una fila por corte con
        sus fechas, el monto previsto (precio de cada partida × avance
        previsto del periodo), la amortización del adelanto, el fondo de
        garantía y el neto a cobrar. La última absorbe el redondeo para
        cerrar en el precio."""
        self.ensure_one()
        company = self.company_id or self.env.company
        currency = company.currency_id
        cache = {}
        terms = self._construction_collection_terms()
        cutoffs = self._construction_valuation_cutoffs()
        rows = []
        if not cutoffs:
            return {'rows': rows, 'total': {}, 'currency': currency, 'terms': terms}
        lines_by_partida = self._construction_lines_by_partida()
        planned = self._construction_planned_by_day(
            self._construction_progress_lines(lines_by_partida), cache)
        # Paquete 29, CR-212: cada partida con su parte del pie. Los cambios de
        # obra, aparte: no entran en la base del adelanto ni lo amortizan.
        today = fields.Date.context_today(self)
        prices = self._construction_forecast_prices(today)
        changed = self.env['sale.order.line'].union(*lines_by_partida)._construction_from_change()
        total_price = currency.round(self._construction_sale_total(today))
        changed_price = currency.round(sum(prices[line] for line in changed))
        cumulative, cumulative_changed = [], []
        for cutoff in cutoffs:
            amount = amount_changed = 0.0
            for sale_line, by_day in planned.items():
                total = sum(by_day.values())
                if total:
                    done = prices[sale_line] * sum(
                        v for d, v in by_day.items() if d <= cutoff) / total
                    amount += done
                    if sale_line in changed:
                        amount_changed += done
            cumulative.append(currency.round(amount))
            cumulative_changed.append(currency.round(amount_changed))
        # La última cierra en la venta, con las partidas sin fechas en el plan.
        cumulative[-1], cumulative_changed[-1] = total_price, changed_price
        advance_left = currency.round(
            (total_price - changed_price) * terms['advance_pct'] / 100.0)
        previous = previous_changed = 0.0
        for index, cutoff in enumerate(cutoffs):
            amount = currency.round(cumulative[index] - previous)
            base = amount - (cumulative_changed[index] - previous_changed)
            previous, previous_changed = cumulative[index], cumulative_changed[index]
            guarantee = currency.round(amount * terms['guarantee_pct'] / 100.0)
            amortization = min(currency.round(
                base * terms['amortization_pct'] / 100.0), advance_left)
            if terms['contract'] and index == len(cutoffs) - 1:
                # Se amortiza el % del adelanto: la última absorbe el redondeo.
                amortization = currency.round(advance_left)
            advance_left = currency.round(advance_left - amortization)
            dates = self._construction_income_dates(cutoff, cache, terms['collection_days'])
            # CR-210, punto 5: cada fondo, a los días de su factura.
            dates['guarantee_date'] = company._construction_next_working_day(
                dates['invoice'] + timedelta(days=terms['guarantee_days']), cache) \
                if terms['guarantee_days'] else False
            rows.append(dict(dates, number=index + 1, cutoff=cutoff, amount=amount,
                             amortization=amortization, guarantee=guarantee,
                             net=amount - guarantee - amortization))
        total = {
            'amount': sum(r['amount'] for r in rows),
            'amortization': sum(r['amortization'] for r in rows),
            'guarantee': sum(r['guarantee'] for r in rows),
            'net': sum(r['net'] for r in rows),
            'guarantee_date': False if terms['guarantee_days']
            else self._construction_guarantee_collection_date(cache),
        }
        return {'rows': rows, 'total': total, 'currency': currency, 'terms': terms}

    @api.depends('construction_valuation_every', 'construction_valuation_unit',
                 'construction_valuation_cutoff_ids.date', 'construction_valuation_submit_days',
                 'construction_client_confirm_days', 'construction_invoice_days',
                 'construction_collection_days', 'construction_advance_pct',
                 'construction_advance_amortization_pct', 'construction_guarantee_pct',
                 'construction_guarantee_release', 'construction_guarantee_release_date',
                 'construction_sale_order_id', 'construction_week_start_day',
                 'date_start', 'date')
    def _compute_construction_valuation_forecast(self):
        for project in self:
            if not project.is_construction_site or not project.id:
                project.construction_valuation_forecast_html = False
                continue
            try:
                forecast = project._construction_get_valuation_forecast()
            except UserError as error:
                project.construction_valuation_forecast_html = Markup(
                    '<div class="alert alert-warning mb-0">%s</div>') % error.args[0]
                continue
            project.construction_valuation_forecast_html = project._construction_forecast_table(
                forecast)

    def _construction_forecast_table(self, forecast):
        """Tabla HTML de las valorizaciones previstas."""
        self.ensure_one()
        rows = forecast['rows']
        if not rows:
            return Markup('<p class="text-muted mb-0">%s</p>') % self.env._(
                'Sin cortes: indique el inicio y el fin de la obra (o del plan) o cargue las '
                'fechas fijas de corte.')
        currency = forecast['currency']
        with_advance = any(r['amortization'] for r in rows)
        with_return = any(r['guarantee_date'] and r['guarantee'] for r in rows)
        guarantee_pct = forecast['terms']['guarantee_pct']

        def money(value):
            return formatLang(self.env, value, currency_obj=currency)

        def day(value):
            return format_date(self.env, value) if value else ''

        # Paquete 29, CR-210: (título, derecha, valor de la fila, total).
        total = forecast['total']
        columns = [
            (self.env._('Val.'), False, lambda r: str(r['number']), None),
            (self.env._('Corte'), False, lambda r: day(r['cutoff']), None),
            (self.env._('Presentación'), False, lambda r: day(r['submit']), None),
            (self.env._('Confirmación'), False, lambda r: day(r['confirm']), None),
            (self.env._('Factura'), False, lambda r: day(r['invoice']), None),
            (self.env._('Cobro'), False, lambda r: day(r['collection']), None),
            (self.env._('Monto previsto'), True, lambda r: money(r['amount']), total['amount'])]
        if with_advance:
            columns.append((self.env._('Amortización'), True, lambda r: money(r['amortization']),
                            total['amortization']))
        columns.append((self.env._('Fondo %s %%') % formatLang(self.env, guarantee_pct, digits=2),
                        True, lambda r: money(r['guarantee']), total['guarantee']))
        if with_return:
            columns.append((self.env._('Devolución del fondo'), False,
                            lambda r: day(r['guarantee_date']), None))
        columns.append((self.env._('Neto a cobrar'), True, lambda r: money(r['net']),
                        total['net']))

        def cell(tag, value, right):
            css = Markup(' class="text-end"') if right else ''
            return Markup('<%s%s>%s</%s>') % (Markup(tag), css, value, Markup(tag))

        html = Markup('<div class="table-responsive"><table class="table table-sm table-hover '
                      'o_construction_forecast mb-1"><thead><tr>%s</tr></thead><tbody>') % \
            Markup('').join(cell('th', title, right) for title, right, _value, _total in columns)
        for row in rows:
            html += Markup('<tr>%s</tr>') % Markup('').join(
                cell('td', value(row), right) for _title, right, value, _total in columns)
        label = self.env._('Total · el fondo de garantía se cobra el %s',
                           day(total['guarantee_date'])) \
            if total.get('guarantee_date') and total['guarantee'] else self.env._('Total')
        html += Markup('</tbody><tfoot><tr class="fw-bold"><td colspan="6">%s</td>%s</tr></tfoot>'
                       '</table></div>') % (label, Markup('').join(
                           cell('td', '' if amount is None else money(amount), right)
                           for _title, right, _value, amount in columns[6:]))
        start = self._construction_income_period()[0]
        if with_advance:
            html += Markup('<p class="mb-1 o_construction_forecast_advance"><strong>%s</strong> %s'
                           '</p>') % (self.env._('Adelanto:'), self.env._(
                               '%(amount)s, se factura y se cobra al inicio de la obra (%(date)s). '
                               'Adelanto + neto + fondo = %(total)s, igual a la venta sin IGV.',
                               amount=money(total['amortization']), date=day(start),
                               total=money(total['amortization'] + total['net']
                                           + total['guarantee'])))
        undated = self._construction_undated_partidas()
        if undated:
            html += Markup('<p class="mb-1 o_construction_forecast_undated">%s</p>') % \
                undated['text']
        return html + Markup('<p class="text-muted small mb-0">%s</p>') % escape(self.env._(
            'Una fecha que cae en día no hábil (sin horario en el calendario de la compañía o '
            'feriado) pasa al siguiente día hábil. Monto previsto: precio de cada partida, con su '
            'parte de gastos generales, utilidad y descuento, × su avance previsto en el periodo, '
            'con las líneas del plan repartidas en los días hábiles de su etapa. Sin IGV ni '
            'detracción.'))

    # ------------------------------------------------------------------
    # Acciones
    # ------------------------------------------------------------------
    def action_view_construction_deliveries(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': self.env._('Entregas semanales de %s', self.display_name),
            'res_model': 'construction.weekly.delivery',
            'view_mode': 'list,form',
            'domain': [('project_id', '=', self.id)],
            'context': {'default_project_id': self.id},
        }

    def action_view_construction_valuations(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': self.env._('Valorizaciones de %s', self.display_name),
            'res_model': 'construction.valuation',
            'view_mode': 'list,form',
            'domain': [('project_id', '=', self.id)],
            'context': {'default_project_id': self.id},
        }

    def action_construction_prepare_valuation(self):
        """Preparar valorización (W-13) de la obra."""
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': self.env._('Preparar valorización'),
            'res_model': 'construction.valuation.prepare.wizard',
            'view_mode': 'form',
            'target': 'new',
            'context': {'default_project_id': self.id},
        }
