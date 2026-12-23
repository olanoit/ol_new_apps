# -*- coding: utf-8 -*-
"""Valorización al cliente por avance de la partida (requerimiento CREVAL
v1.0, CR-01) y gastos generales, imprevistos, utilidad y descuento en
proporción (CR-12).

* La obra elige la base de la valorización: las entregas semanales (como
  hasta ahora) o el avance validado de cada partida de la venta al corte,
  con el porcentaje escrito con motivo de siempre.
* Las líneas de la venta marcadas como gastos generales, imprevistos,
  utilidad o descuento no son partidas: quedan fuera de los niveles y del
  plan y se valorizan en la proporción del costo directo valorizado."""
import re
from collections import defaultdict

from odoo import Command, api, fields, models
from odoo.exceptions import UserError
from odoo.tools import float_round

from odoo.addons.al_construction_planner.models.common import DRIVER_TYPES, norm

from .construction_valuation import DONE_STATES

LINE_ROLES = [
    ('partida', 'Partida'),
    ('overhead', 'Gastos generales'),
    ('contingency', 'Imprevistos'),
    ('profit', 'Utilidad'),
    ('discount', 'Descuento'),
]
# Cómo empieza el nombre de la línea de la venta → su rol.
ROLE_PREFIXES = (
    ('gastos generales', 'overhead'), ('imprevistos', 'contingency'),
    ('utilidad', 'profit'), ('descuento', 'discount'),
)
VALUATION_BASES = [
    ('delivery', 'Entregas semanales'),
    ('progress', 'Avance validado de la partida'),
]
# Cómo se mide el avance de la partida (CR-01).
PROGRESS_SOURCES = [
    ('qty', 'Cantidad validada'),
    ('valued', 'Avance valorizado'),
]
# Costo directo sobre el que se prorratean gastos generales, utilidad y
# descuento (CR-01).
PROPORTIONAL_SCOPES = [
    ('order', 'Toda la venta'),
    ('section', 'Su especialidad (sección de la venta)'),
]


class SaleOrderLine(models.Model):
    _inherit = 'sale.order.line'

    construction_line_role = fields.Selection(
        LINE_ROLES, string='Rol en la obra', compute='_compute_construction_line_role',
        store=True, readonly=False, precompute=True,
        help='Partida: entra a los niveles y al plan. Gastos generales, imprevistos, utilidad o '
             'descuento: fuera de los niveles y del plan; se valorizan en proporción al costo '
             'directo. Se propone por el nombre de la línea.')

    # Paquete 13 de CREVAL, CR-104: el porcentaje de la línea del pie, que
    # escribe «Pasar a la cotización»; la impresión lo toma de aquí.
    construction_footer_pct = fields.Float(
        string='% del pie', digits=(16, 4), copy=True,
        help='Porcentaje de gastos generales, imprevistos, utilidad o descuento con que «Pasar a '
             'la cotización» calculó la línea.')

    # Paquete 16 de CREVAL, CR-132: cómo sale la línea del pie en la factura
    # «por partida». «Dentro de las partidas»: su valorización cerrada se
    # reparte entre las partidas de la factura y la línea no aparece.
    construction_invoice_presentation = fields.Selection(
        [('own', 'Línea propia'), ('inside', 'Dentro de las partidas')],
        string='En la factura', default='own', copy=True,
        help='Solo en las líneas del pie. «Dentro de las partidas»: la factura «por partida» '
             'reparte su valorización cerrada entre las partidas, en proporción a la valorización '
             'cerrada de cada una, y no la muestra como línea propia.')

    def write(self, vals):
        if 'construction_invoice_presentation' in vals:
            # sudo: solo se pregunta si la línea ya tiene valorizaciones
            # confirmadas; el vendedor no siempre ve las valorizaciones.
            done_sudo = self.env['construction.valuation.line'].sudo().search_count([
                ('sale_line_id', 'in', self.ids),
                ('valuation_id.state', 'in', DONE_STATES),
                ('sale_line_id.construction_invoice_presentation', '!=',
                 vals['construction_invoice_presentation'])], limit=1)
            if done_sudo:
                raise UserError(self.env._(
                    '«En la factura» se corrige mientras la línea del pie no tenga valorizaciones '
                    'confirmadas.'))
        return super().write(vals)

    @api.depends('name')
    def _compute_construction_line_role(self):
        for line in self:
            name = norm((line.name or '').splitlines()[0] if line.name else '')
            line.construction_line_role = next(
                (role for prefix, role in ROLE_PREFIXES if name.startswith(prefix)), 'partida')

    def _construction_line_label(self):
        """CR-109: cómo se lee la línea en la entrega semanal, la valorización
        y sus asistentes: la partida por su ítem y su descripción para el
        cliente; la línea del pie por su concepto y porcentaje."""
        self.ensure_one()
        first = (self.name or '').splitlines()[0].strip() if self.name else ''
        if self.construction_line_role and self.construction_line_role != 'partida':
            if self.construction_footer_pct and not re.search(r'\d\s*%', first):
                return '%s %s %%' % (first or dict(LINE_ROLES)[self.construction_line_role],
                                     round(self.construction_footer_pct, 4))
            return first or dict(LINE_ROLES)[self.construction_line_role]
        item = self.construction_budget_item or ''
        if item and first and not first.startswith(item):
            return '%s %s' % (item, first)
        return first or item or self.product_id.display_name or ''

    @api.depends('name', 'construction_line_role', 'construction_footer_pct')
    @api.depends_context('construction_line_label')
    def _compute_display_name(self):
        if not self.env.context.get('construction_line_label'):
            return super()._compute_display_name()
        for line in self:
            line.display_name = line._construction_line_label()


class ProjectProject(models.Model):
    _inherit = 'project.project'

    construction_valuation_basis = fields.Selection(
        VALUATION_BASES, string='Base de la valorización', default='delivery', required=True,
        help='Entregas semanales: lo entregado de cada partida en las entregas confirmadas. '
             'Avance validado de la partida: el avance validado de cada línea de la venta al '
             'corte (o el porcentaje que se escriba con motivo).')

    # Paquete 7 de CREVAL, CR-61, punto 4: las obras nuevas toman el valor de
    # la compañía («Avance valorizado» por defecto); las existentes conservan
    # el suyo.
    construction_progress_source = fields.Selection(
        PROGRESS_SOURCES, string='Avance de la partida', required=True,
        default=lambda self: self.env.company.construction_default_progress_source or 'valued',
        help='Cantidad validada: lo validado de la partida al corte ÷ lo presupuestado (sin '
             're-trabajos); p. ej., con la contrata validada al 100 % la partida queda al 100 % '
             'aunque falte el material. Avance valorizado: lo ejecutado valorizado al costo del '
             'plan ÷ lo planificado, que pondera contrata, personal propio y material; la misma '
             'partida queda debajo del 100 % mientras falte el material.')
    construction_physical_progress = fields.Float(
        string='Avance físico', compute='_compute_construction_physical_progress',
        compute_sudo=True, digits=(16, 4),
        help='Todas las partidas de la venta, según su precio. Es el avance de la ficha y de la '
             'valorización.')
    construction_has_sale = fields.Boolean(
        string='Con orden de venta', compute='_compute_construction_physical_progress',
        compute_sudo=True)
    construction_earned_value = fields.Monetary(
        string='Valor ganado', compute='_compute_construction_earned_value',
        currency_field='construction_accounting_currency_id',
        help='Σ (avance de cada partida × su costo meta).')
    construction_proportional_scope = fields.Selection(
        PROPORTIONAL_SCOPES, string='Prorrateo de gastos generales', default='order',
        required=True,
        help='Costo directo sobre el que se valorizan los gastos generales, la utilidad y el '
             'descuento: el de toda la venta o el de las partidas de su sección.')

    def _construction_physical_values(self, date=None, plan=None):
        """CR-61: avance de cada partida con la regla de la valorización a la
        fecha (hoy por defecto) y, con él, el avance físico y el valor ganado
        de la obra.

        :return: ``{'progress': ratio, 'earned_value': monto,
            'lines': {línea de venta: (avance, precio, costo meta)}}``
        """
        self.ensure_one()
        date = date or fields.Date.context_today(self)
        empty = {'progress': 0.0, 'earned_value': 0.0, 'lines': {}}
        plan = plan or self._construction_current_plan()
        if not plan or not self.construction_sale_order_id:
            return empty
        Valuation = self.env['construction.valuation']
        lines_by_partida = self._construction_lines_by_partida(plan)
        if not lines_by_partida:
            return empty
        all_lines = self.env['construction.resource.plan.line'].union(*lines_by_partida.values())
        execution = all_lines._construction_valued_execution(date)
        validated = Valuation._construction_validated_qty(all_lines, date) \
            if self.construction_progress_source == 'qty' else {}
        result, weighted, total, earned = {}, 0.0, 0.0, 0.0
        measured = self._construction_progress_lines(lines_by_partida)
        for sale_line, plan_lines in lines_by_partida.items():
            progress = Valuation._construction_partida_progress(
                self, measured[sale_line], execution, validated)
            price = sale_line._construction_price(date)
            target = sum(line.amount_budgeted or line.amount_planned for line in plan_lines)
            result[sale_line] = (progress, price, target)
            weighted += progress * price
            total += price
            earned += progress * target
        return {'progress': weighted / total if total else 0.0, 'earned_value': earned,
                'lines': result}

    def _compute_construction_physical_progress(self):
        """Paquete 29, CR-214: con permisos del sistema (lee los precios de la
        venta) y con el plan de la ficha y la cartera; sale solo el
        porcentaje."""
        for project in self:
            project.construction_has_sale = bool(project.construction_sale_order_id)
            project.construction_physical_progress = project._construction_physical_values(
                plan=project._construction_portfolio_plan())['progress'] \
                if project.id and project.is_construction_site else 0.0

    def _compute_construction_earned_value(self):
        for project in self:
            project.construction_earned_value = \
                project._construction_physical_values()['earned_value'] \
                if project.id and project.is_construction_site else 0.0

    def _construction_partida_lines(self):
        return super()._construction_partida_lines().filtered(
            lambda l: l.construction_line_role == 'partida')

    def _construction_line_sections(self):
        """{línea de la venta: su sección (la línea de sección anterior)}."""
        self.ensure_one()
        result, section = {}, None
        for line in self.construction_sale_order_id.order_line.sorted(lambda l: (l.sequence, l.id)):
            if line.display_type == 'line_section':
                section = line
            elif not line.display_type:
                result[line] = section
        return result

    def _construction_terms_contract(self, include_draft=False):
        """Contrato vigente de la obra del que salen el adelanto, el fondo de
        garantía y la detracción de la valorización (CR-01). Con
        «include_draft», si no hay vigente, el que está en borrador (CR-153)."""
        self.ensure_one()
        Contract = self.env['construction.contract']
        contract = Contract.search([('project_id', '=', self.id), ('state', '=', 'active')])
        # Paquete 29, CR-210: con varios, primero el de la venta de la obra.
        contract = (contract.filtered(
            lambda c: c.sale_order_id == self.construction_sale_order_id) or contract)[:1]
        if not contract and include_draft:
            contract = Contract.search([('project_id', '=', self.id), ('state', '=', 'draft')],
                                       order='id desc', limit=1)
        return contract

    def _construction_proportional_lines(self):
        """Líneas de la venta que se valorizan en proporción al costo directo."""
        self.ensure_one()
        return self.construction_sale_order_id.order_line.filtered(
            lambda l: not l.display_type and not l.is_downpayment
            and l.construction_line_role != 'partida')


class ConstructionValuation(models.Model):
    _inherit = 'construction.valuation'

    # Resumen con las condiciones del contrato (CR-01): IGV, detracción y lo
    # que cobra la obra.
    detraction_pct = fields.Float(
        string='Detracción (%)', readonly=True,
        help='La del contrato vigente de la obra al preparar la valorización.')
    amount_tax = fields.Monetary(
        string='IGV', compute='_compute_collection',
        help='El del comprobante: sobre lo confirmado menos la amortización del adelanto.')
    # Paquete 17 de CREVAL, CR-140: el resumen anuncia lo que tendrá el
    # comprobante.
    amount_invoice_total = fields.Monetary(
        string='Total del comprobante', compute='_compute_collection',
        help='Lo confirmado menos la amortización del adelanto, más el IGV.')
    amount_detraction = fields.Monetary(
        string='Detracción', compute='_compute_collection',
        help='Con el criterio de la localización: sobre el total del comprobante y, en soles, sin '
             'decimales. El cliente la deposita en la cuenta de detracciones.')
    amount_to_collect = fields.Monetary(
        string='Por cobrar ahora', compute='_compute_collection',
        help='Total del comprobante menos la detracción y el fondo de garantía retenido.')

    # Monto desde el que se aplica la detracción en la localización (soles).
    DETRACTION_MIN_AMOUNT = 700.0

    @api.depends('line_ids.amount_confirmed', 'amount_guarantee', 'amount_amortization',
                 'detraction_pct', 'currency_id')
    def _compute_collection(self):
        for valuation in self:
            currency = valuation.currency_id
            # Paquete 17: el IGV como en la vista previa y la factura, sobre la
            # base agrupada por impuestos (si no, céntimos de diferencia).
            by_taxes = defaultdict(float)
            for line in valuation.line_ids:
                if line.amount_confirmed:
                    by_taxes[tuple(sorted(line.sale_line_id.tax_ids.ids))] += line.amount_confirmed
            tax = 0.0
            for tax_ids, amount in by_taxes.items():
                if tax_ids and amount:
                    res = self.env['account.tax'].browse(tax_ids).compute_all(
                        amount, currency=currency)
                    tax += res['total_included'] - res['total_excluded']
            tax = currency.round(tax) if currency else tax
            confirmed = valuation.amount_confirmed
            total = confirmed + tax
            amortization = valuation.amount_amortization
            if amortization and confirmed:
                amortization += amortization * tax / confirmed
            amortization = currency.round(amortization) if currency else amortization
            # Paquete 27, CR-205, punto 12: el comprobante sale sin la
            # amortización del adelanto ni su IGV.
            total -= amortization
            valuation.amount_invoice_total = total
            valuation.amount_tax = total - (confirmed - valuation.amount_amortization)
            valuation.amount_detraction = valuation._construction_detraction(total)
            valuation.amount_to_collect = total - valuation.amount_detraction \
                - valuation.amount_guarantee

    def _construction_detraction(self, total):
        """La detracción como la calcula la localización
        (al_l10n_pe_detraction): sobre el total del comprobante en soles,
        desde 700, sin decimales."""
        self.ensure_one()
        if not self.detraction_pct or not total or not self.currency_id:
            return 0.0
        company = self.company_id
        company_currency = company.currency_id
        day = self.cutoff_date or fields.Date.context_today(self)
        total_company = total if self.currency_id == company_currency else \
            self.currency_id._convert(total, company_currency, company, day)
        if company_currency.name == 'PEN' and total_company <= self.DETRACTION_MIN_AMOUNT:
            return 0.0
        amount = float_round(total_company * self.detraction_pct / 100.0,
                             precision_rounding=1.0 if company_currency.name == 'PEN'
                             else company_currency.rounding)
        if self.currency_id == company_currency:
            return amount
        return company_currency._convert(amount, self.currency_id, company, day)

    @api.model
    def _get_progress_line_values(self, project, cutoff, exclude=None):
        """Una línea por partida con su avance validado al corte: lo ejecutado
        valorizado al costo del plan ÷ lo planificado de la partida."""
        plan = project._construction_current_plan()
        if not plan:
            raise UserError(self.env._('La obra %s no tiene un plan vigente.',
                                       project.display_name))
        lines_by_partida = project._construction_lines_by_partida(plan)
        all_lines = self.env['construction.resource.plan.line'].union(*lines_by_partida.values())
        execution = all_lines._construction_valued_execution(cutoff)
        outside = self._construction_invoiced_outside(project, cutoff)
        previous = self.env['construction.valuation.line'].search([
            ('valuation_id.project_id', '=', project.id),
            ('valuation_id.state', 'in', DONE_STATES),
            ('valuation_id', 'not in', (exclude or self).ids)])
        # CR-143: en la moneda de la venta del contrato.
        currency = project.construction_sale_order_id.currency_id \
            or project.company_id.currency_id or self.env.company.currency_id
        validated = self._construction_validated_qty(all_lines, cutoff) \
            if project.construction_progress_source == 'qty' else {}
        values = []
        measured = project._construction_progress_lines(lines_by_partida)
        for sale_line, plan_lines in measured.items():
            progress = self._construction_partida_progress(
                project, plan_lines, execution, validated)
            price = sale_line._construction_price(cutoff, currency)
            before = previous.filtered(lambda l, s=sale_line: l.sale_line_id == s)
            confirmed_before = sum(before.mapped('amount_confirmed')) + outside[sale_line][0]
            amount = self._construction_signed_amount(
                currency.round(price * progress - confirmed_before), price)
            values.append({
                'sale_line_id': sale_line.id, 'price': price,
                'progress_delivered': progress, 'pct_rule': round(progress * 100, 2),
                'confirmed_before': confirmed_before,
                'amortization_before': sum(before.mapped('amount_amortization'))
                + outside[sale_line][1],
                'amount_delivered': amount, 'amount_confirmed': amount,
            })
        return values

    @api.model
    def _construction_invoiced_outside(self, project, cutoff):
        """{línea de venta: [monto, amortización]} facturado desde la orden del
        contrato fuera de una valorización (una valorización anterior a la
        herramienta o facturada directo). Cuenta como confirmado antes; el
        anticipo descontado en esas facturas se reparte entre sus líneas en
        proporción a su monto."""
        result = defaultdict(lambda: [0.0, 0.0])
        if project.construction_valuation_basis != 'progress':
            return result
        company = project.company_id or self.env.company
        # sudo: quien prepara o confirma la valorización (Proyectos) no lee
        # facturas; solo se toman los montos de las de la orden del contrato.
        moves_sudo = project.construction_sale_order_id.sudo().invoice_ids.filtered(
            lambda m: m.state != 'cancel' and not m.construction_valuation_id
            and m.move_type in ('out_invoice', 'out_refund'))
        for move in moves_sudo:
            sign = -1 if move.move_type == 'out_refund' else 1
            date = move.invoice_date or move.date or cutoff

            def convert(amount, move=move, date=date):
                # CR-143: a la moneda de la venta del contrato.
                return move.currency_id._convert(
                    amount, project.construction_sale_order_id.currency_id or company.currency_id,
                    company, date)
            # M117-25: lo facturado desde una valorización está en el registro
            # (paquete 17: también la forma por partida, que factura importes).
            Recorded = self.env['construction.valuation.invoiced'].sudo()
            recorded = Recorded.search([('invoice_id', '=', move.id)])
            if not recorded and move.reversed_entry_id:
                recorded = Recorded.search([('invoice_id', '=', move.reversed_entry_id.id)])
            recorded = recorded.filtered(lambda r: not r.sale_line_id.is_downpayment)
            if recorded:
                ratio = 1.0
                if move.move_type == 'out_refund' and move.reversed_entry_id.amount_untaxed:
                    ratio = move.amount_untaxed / move.reversed_entry_id.amount_untaxed
                for row in recorded:
                    result[row.sale_line_id.sudo(False)][0] += sign * row.amount * ratio
                continue
            lines = move.invoice_line_ids.filtered(lambda l: l.sale_line_ids)
            advance = lines.filtered(lambda l: any(l.sale_line_ids.mapped('is_downpayment')))
            lines -= advance
            total = sum(lines.mapped('price_subtotal'))
            deducted = -sum(advance.filtered(lambda l: l.price_subtotal < 0).mapped('price_subtotal'))
            for line in lines:
                share = result[line.sale_line_ids[:1].sudo(False)]
                share[0] += sign * convert(line.price_subtotal)
                if total and deducted:
                    share[1] += sign * convert(deducted * line.price_subtotal / total)
        return result

    @api.model
    def _construction_validated_qty(self, plan_lines, cutoff):
        """{línea del plan: cantidad validada hasta el corte, sin re-trabajos}."""
        # sudo: se cuenta lo validado de todas las contratas aunque quien
        # prepara la valorización no vea sus avances.
        progress_sudo = self.env['construction.task.progress'].sudo()
        groups = progress_sudo._read_group(
            [('plan_line_id', 'in', plan_lines.ids), ('state', '=', 'validated'),
             ('is_rework', '=', False), ('date', '<=', cutoff)],
            ['plan_line_id'], ['qty_weighted:sum'])
        return {line.id: qty or 0.0 for line, qty in groups}

    @api.model
    def _construction_partida_progress(self, project, plan_lines, execution, validated):
        """Avance de la partida al corte (CR-01). Por cantidad: lo validado de
        sus contratas y personal propio ÷ lo presupuestado, si van en una sola
        unidad; si no, o sin esas líneas, el avance valorizado."""
        if project.construction_progress_source == 'qty':
            drivers = plan_lines.filtered(lambda l: l.resource_type in DRIVER_TYPES)
            planned = sum(drivers.mapped('qty_planned'))
            if drivers and planned and len(drivers.product_uom_id) <= 1:
                done = sum(validated.get(line.id, 0.0) for line in drivers)
                return min(done / planned, 1.0)
        planned = sum(plan_lines.mapped('amount_planned'))
        executed = sum(sum(execution[line].values()) for line in plan_lines)
        return min(executed / planned, 1.0) if planned else 0.0

    @api.model
    def _create_from_progress(self, project, cutoff):
        if self.search_count([('project_id', '=', project.id), ('state', '=', 'draft')]):
            raise UserError(self.env._(
                'La obra %s ya tiene una valorización en borrador.', project.display_name))
        if not project.construction_sale_order_id:
            raise UserError(self.env._(
                'Indique la «Orden de venta del contrato» de la obra %s (pestaña Calendario e '
                'ingresos): sirve la cotización de la obra con sus metrados.',
                project.display_name))
        values = self._get_progress_line_values(project, cutoff)
        # Paquete 19, CR-153: las condiciones salen del método común.
        valuation = self.create(dict(self._construction_contract_values(project), **{
            'project_id': project.id,
            'sale_order_id': project.construction_sale_order_id.id,
            'cutoff_date': cutoff,
            'line_ids': [Command.create(vals) for vals in values],
        }))
        valuation._construction_sync_proportional()
        return valuation

    def _construction_sync_proportional(self):
        """Gastos generales, imprevistos, utilidad y descuento: el mismo
        porcentaje acumulado que el costo directo (las partidas) de la venta,
        en lo entregado y en lo confirmado."""
        Line = self.env['construction.valuation.line']
        for valuation in self.filtered(lambda v: v.state in ('draft', 'sent')):
            project = valuation.project_id
            proportional = project._construction_proportional_lines()
            if not proportional:
                continue
            cutoff = valuation.cutoff_date
            currency = valuation.currency_id
            # CR-207: los cambios de obra ya llevan su pie en el precio; no
            # mueven el avance del pie del contrato.
            all_partidas = project._construction_partida_lines()
            all_partidas -= all_partidas._construction_from_change()
            previous = Line.search([
                ('valuation_id.project_id', '=', project.id),
                ('valuation_id.state', 'in', DONE_STATES),
                ('valuation_id', '!=', valuation.id)])
            sections = project._construction_line_sections() \
                if project.construction_proportional_scope == 'section' else {}
            outside = self._construction_invoiced_outside(project, cutoff)
            for sale_line in proportional:
                # Con prorrateo por especialidad, las partidas de su sección;
                # sin partidas en la sección, las de toda la venta.
                partidas = all_partidas.filtered(
                    lambda l, s=sections.get(sale_line): s and sections.get(l) == s) \
                    or all_partidas
                direct = sum(line._construction_price(cutoff, currency) for line in partidas)
                if not direct:
                    continue
                mine = valuation.line_ids.filtered(lambda l, p=partidas: l.sale_line_id in p)
                before = sum(previous.filtered(lambda l, p=partidas: l.sale_line_id in p).mapped(
                    'amount_confirmed')) + sum(outside[line][0] for line in partidas)
                delivered_ratio = (before + sum(mine.mapped('amount_delivered'))) / direct
                confirmed_ratio = (before + sum(mine.mapped('amount_confirmed'))) / direct
                price = sale_line._construction_price(cutoff, currency)
                line_before = previous.filtered(lambda l, s=sale_line: l.sale_line_id == s)
                confirmed_before = sum(line_before.mapped('amount_confirmed')) \
                    + outside[sale_line][0]
                delivered = currency.round(price * delivered_ratio - confirmed_before)
                confirmed = currency.round(price * confirmed_ratio - confirmed_before)
                line = valuation.line_ids.filtered(lambda l, s=sale_line: l.sale_line_id == s)
                if line and line.is_manual:
                    # CR-132: el pie cerrado a mano conserva su % cerrado; con
                    # importe escrito, el importe (CR-151).
                    confirmed = line.amount_confirmed if line.closed_by == 'amount' \
                        else currency.round(price * line.pct_manual / 100.0 - confirmed_before)
                vals = {
                    'price': price, 'confirmed_before': confirmed_before,
                    'amortization_before': sum(line_before.mapped('amount_amortization'))
                    + outside[sale_line][1],
                    'progress_delivered': delivered_ratio,
                    'pct_rule': round(delivered_ratio * 100, 2),
                    'amount_delivered': delivered, 'amount_confirmed': confirmed,
                }
                if line:
                    line.with_context(construction_proportional_sync=True).write(vals)
                else:
                    valuation.write({'line_ids': [Command.create(
                        dict(vals, sale_line_id=sale_line.id))]})

    @api.model
    def _create_from_deliveries(self, project, cutoff, deliveries):
        valuation = super()._create_from_deliveries(project, cutoff, deliveries)
        valuation._construction_sync_proportional()
        return valuation

    @api.model
    def _prepare_valuations(self, today=None, projects=None):
        """Las obras que valorizan por avance de la partida preparan la
        valorización al último corte sin esperar entregas."""
        today = today or fields.Date.context_today(self)
        if projects is None:
            projects = self.env['project.project'].search([
                ('is_construction_site', '=', True), ('construction_sale_order_id', '!=', False)])
        by_progress = projects.filtered(lambda p: p.construction_valuation_basis == 'progress')
        created = super()._prepare_valuations(today=today, projects=projects - by_progress)
        for project in by_progress:
            cutoffs = [c for c in project._construction_valuation_cutoffs() if c < today]
            if not cutoffs or self.search_count([('project_id', '=', project.id),
                                                 ('state', '=', 'draft')], limit=1):
                continue
            valuation = self._create_from_progress(project, cutoffs[-1])
            if valuation.currency_id.is_zero(valuation.amount_delivered):
                valuation.unlink()
                continue
            created |= valuation
        return created

    def action_refresh(self):
        by_progress = self.filtered(
            lambda v: v.project_id.construction_valuation_basis == 'progress'
            and not v.contract_id and not v.delivery_ids)
        res = super(ConstructionValuation, self - by_progress).action_refresh() \
            if self - by_progress else True
        for valuation in by_progress:
            if valuation.state != 'draft':
                raise UserError(self.env._('Solo se actualizan valorizaciones en borrador.'))
            valuation._construction_sync_progress_lines(self._get_progress_line_values(
                valuation.project_id, valuation.cutoff_date, exclude=valuation))
        (self - by_progress).filtered(lambda v: v.state == 'draft')._construction_sync_proportional()
        by_progress._construction_sync_proportional()
        return res

    def _construction_sync_progress_lines(self, values):
        """Actualiza las líneas por partida en vez de rehacerlas: el %
        escrito a mano, con su motivo, autor y fecha, se conserva y su monto
        se recalcula sobre lo confirmado antes (CR-01)."""
        self.ensure_one()
        existing = {line.sale_line_id.id: line for line in self.line_ids}
        partidas = self.project_id._construction_partida_lines()
        commands = []
        for vals in values:
            line = existing.pop(vals['sale_line_id'], None)
            if not line:
                commands.append(Command.create(vals))
                continue
            if line.is_manual:
                # CR-131: la valorización por alcance sigue la regla; la
                # cerrada conserva su % cerrado sobre lo cerrado antes, o el
                # importe escrito (CR-151).
                if line.closed_by == 'amount':
                    amount = line.amount_confirmed
                else:
                    amount = self.currency_id.round(
                        vals['price'] * line.pct_manual / 100.0 - vals['confirmed_before'])
                vals = dict(vals, amount_confirmed=self._construction_signed_amount(
                    amount, vals['price']))
            commands.append(Command.update(line.id, vals))
        # Las partidas que ya no están (sin plan) salen; las de prorrateo las
        # rehace _construction_sync_proportional.
        commands += [Command.delete(line.id) for line in existing.values()
                     if line.sale_line_id in partidas and not line.is_manual]
        self.with_context(construction_proportional_sync=True).line_ids = commands

    def _construction_advance_pct(self):
        """Por avance de la partida, el adelanto del contrato vigente de la
        obra, como el fondo y la detracción (CR-01)."""
        self.ensure_one()
        if not self.contract_id and self.project_id.construction_valuation_basis == 'progress':
            contract = self.works_contract_id or self.project_id._construction_terms_contract()
            if contract:
                return contract.advance_pct
        return super()._construction_advance_pct()

    def _construction_valued_by_progress(self):
        self.ensure_one()
        return self.project_id.construction_valuation_basis == 'progress' \
            and not self.contract_id and bool(self.line_ids)

    def _action_confirm(self, values, confirmed):
        """Lo que el cliente confirma de las partidas arrastra a los gastos
        generales, la utilidad y el descuento."""
        partidas = {line: amount for line, amount in confirmed.items()
                    if line.sale_line_id.construction_line_role == 'partida'}
        # CR-132: el pie también se cierra en el asistente. Lo que se cambió
        # ahí se escribe después de la proporción; lo demás la sigue.
        footer = {line: amount for line, amount in confirmed.items()
                  if line not in partidas
                  and line.currency_id.compare_amounts(amount, line.amount_confirmed)}
        for line, amount in partidas.items():
            line.amount_confirmed = amount
        self._construction_sync_proportional()
        for line, amount in footer.items():
            line.amount_confirmed = amount
        return super()._action_confirm(values, partidas)


class ConstructionValuationLine(models.Model):
    _inherit = 'construction.valuation.line'

    line_role = fields.Selection(related='sale_line_id.construction_line_role',
                                 string='Rol en la obra')
    invoice_presentation = fields.Selection(
        related='sale_line_id.construction_invoice_presentation', string='En la factura')
    # CR-109: las líneas del pie van al final de la lista.
    is_footer = fields.Boolean(string='Pie del presupuesto', compute='_compute_is_footer',
                               store=True)

    # Paquete 19, CR-152: el pie que no se cerró a mano sigue a las partidas.
    follows_partidas = fields.Boolean(string='Sigue a las partidas',
                                      compute='_compute_follows_partidas')
    follow_note = fields.Char(string='Nota', compute='_compute_follows_partidas')

    @api.depends('sale_line_id.construction_line_role')
    def _compute_is_footer(self):
        for line in self:
            line.is_footer = line.line_role not in (False, 'partida')

    @api.depends('is_footer', 'is_manual')
    def _compute_follows_partidas(self):
        for line in self:
            line.follows_partidas = line.is_footer and not line.is_manual
            line.follow_note = self.env._('Sigue a las partidas') \
                if line.follows_partidas else False

    def write(self, vals):
        # Paquete 16, CR-132: el pie admite «% cerrado» y «Valorización
        # cerrada» como las partidas; su valorización por alcance sigue la
        # proporción del costo directo.
        res = super().write(vals)
        if ({'pct_manual', 'amount_confirmed'} & set(vals)) and not self.env.context.get(
                'construction_proportional_sync') and any(
                line.line_role == 'partida' for line in self):
            self.valuation_id.filtered(lambda v: v.state == 'draft')._construction_sync_proportional()
        return res

