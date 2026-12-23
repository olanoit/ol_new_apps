# -*- coding: utf-8 -*-
"""Valorización con el cliente (P-20, fase 10): las entregas semanales
confirmadas hasta un corte, valorizadas por partida; se envía al cliente,
recibe sus observaciones y su conformidad (fecha, nombre, cargo y documento)
y se factura lo confirmado desde la orden de venta del contrato. Lo no
confirmado queda por valorizar para la siguiente."""
import base64
from collections import defaultdict
from datetime import timedelta

from markupsafe import Markup

from odoo import Command, api, fields, models
from odoo.exceptions import UserError, ValidationError
from odoo.tools import float_round
from odoo.tools.misc import formatLang

from odoo.addons.al_construction_planner.models.common import PROJECT_HEAD_GROUPS

# Paquete 17 de CREVAL, CR-130: la factura copia el importe de cada línea de
# la valorización (cantidad 1 × importe) y ya no lleva línea de ajuste de
# redondeo ni tolerancia: debe sumar lo confirmado al céntimo.
# Revisión de cada línea antes de crear la factura (punto 10).
INVOICE_REVIEW = {
    'ok': ('Conforme', 'success'),
    'discount': ('Descuento global', 'info'),
    'advance': ('Deducción del anticipo', 'info'),
    'zero': ('Importe cero', 'danger'),
    'no_tax': ('Sin impuesto', 'danger'),
}
# Diferencia entre los hitos de una partida y su línea de la orden que se toma
# por redondeo (D1 del paquete 1.22): el factor de descuento guarda 6
# decimales y cada hito se redondea al céntimo. Es relativa al precio de la
# partida y se le suma un céntimo por hito.
MILESTONE_ROUNDING_RATIO = 1e-5

VALUATION_STATES = [
    ('draft', 'Borrador'),
    ('sent', 'Enviada'),
    ('observed', 'Observada'),
    ('confirmed', 'Confirmada'),
    ('invoiced', 'Facturada'),
    ('cancel', 'Anulada'),
]
# Valorizaciones cuyo monto confirmado ya cuenta («% anterior» de la siguiente).
DONE_STATES = ('confirmed', 'invoiced')


DEFAULT_INVOICE_TEXT = ('Valorización N° {numero} suministro e instalación de muebles de melamina '
                        'del proyecto {obra} según O.S. {os} F.G S/ {fondo}')


class ConstructionValuation(models.Model):
    _name = 'construction.valuation'
    _description = 'Valorización de obra'
    _inherit = ['mail.thread', 'mail.activity.mixin', 'construction.responsibles.mixin']
    _order = 'cutoff_date desc, id desc'
    _check_company_auto = True

    name = fields.Char(string='Número', required=True, readonly=True, copy=False, default='/')
    sequence_number = fields.Integer(
        string='Nº en la obra', readonly=True, copy=False,
        help='Valorización 1, 2… de la obra.')
    project_id = fields.Many2one(
        'project.project', string='Obra', required=True, index=True, check_company=True,
        domain=[('is_construction_site', '=', True)], tracking=True)
    company_id = fields.Many2one(
        'res.company', string='Compañía', required=True, index=True, store=True,
        compute='_compute_company_id', precompute=True, readonly=True)
    # Paquete 16 de CREVAL, CR-143: la valorización se lleva en la moneda de
    # la venta del contrato; la factura copia sus importes sin conversión.
    # Las valorizaciones anteriores conservan la moneda de la compañía.
    currency_id = fields.Many2one(
        'res.currency', string='Moneda', compute='_compute_currency_id', store=True,
        precompute=True, readonly=True)
    amount_confirmed_company = fields.Monetary(
        string='Valorización cerrada (moneda de la compañía)',
        compute='_compute_amount_confirmed_company', currency_field='company_currency_id',
        help='Al tipo de cambio de la fecha de conformidad: para los indicadores de la obra.')
    company_currency_id = fields.Many2one(related='company_id.currency_id',
                                          string='Moneda de la compañía')
    contract_id = fields.Many2one(
        'construction.contract', string='Contrato', index=True, check_company=True, tracking=True,
        help='Valorización por hitos de cobro del contrato (v1.5): lo ganado por los hitos de '
             'sus unidades, por partida.')
    milestone_line_ids = fields.One2many(
        'construction.valuation.milestone', 'valuation_id', string='Hitos valorizados')
    sale_order_id = fields.Many2one(
        'sale.order', string='Orden de venta del contrato', required=True, check_company=True,
        readonly=True)
    partner_id = fields.Many2one(related='sale_order_id.partner_id', string='Cliente', store=True)
    delivery_ids = fields.One2many(
        'construction.weekly.delivery', 'valuation_id', string='Entregas incluidas',
        readonly=True)
    delivery_count = fields.Integer(string='Nº de entregas', compute='_compute_delivery_count')
    cutoff_date = fields.Date(string='Corte', required=True, tracking=True)
    planned_submit_date = fields.Date(
        string='Presentación prevista', compute='_compute_planned_dates', store=True)
    planned_confirm_date = fields.Date(
        string='Confirmación prevista', compute='_compute_planned_dates', store=True)
    planned_invoice_date = fields.Date(
        string='Facturación prevista', compute='_compute_planned_dates', store=True)
    planned_collection_date = fields.Date(
        string='Cobro previsto', compute='_compute_planned_dates', store=True)
    submit_date = fields.Date(string='Enviada al cliente', readonly=True, copy=False,
                              tracking=True)
    state = fields.Selection(
        VALUATION_STATES, string='Estado', required=True, default='draft', tracking=True,
        copy=False)
    confirm_date = fields.Date(string='Fecha de conformidad', readonly=True, copy=False,
                               tracking=True)
    confirm_name = fields.Char(string='Confirmado por', readonly=True, copy=False,
                               tracking=True, help='Quién confirma por el cliente.')
    confirm_role = fields.Char(string='Cargo', readonly=True, copy=False, tracking=True)
    confirm_attachment_ids = fields.Many2many(
        'ir.attachment', 'construction_valuation_confirm_attachment_rel', 'valuation_id',
        'attachment_id', string='Documento de conformidad', readonly=True, copy=False)
    observation_ids = fields.One2many(
        'mail.message', 'res_id', string='Observaciones del cliente', readonly=True,
        domain=lambda self: [
            ('model', '=', self._name),
            ('subtype_id', '=', self.env.ref(
                'al_construction_planner_sale.mt_valuation_observation').id)])
    line_ids = fields.One2many(
        'construction.valuation.line', 'valuation_id', string='Líneas por partida')
    # Paquete 19 de CREVAL, CR-153: contrato de obra (por partidas) del que
    # salen las condiciones. «contract_id» es el de la valorización por hitos.
    works_contract_id = fields.Many2one(
        'construction.contract', string='Contrato de obra', readonly=True, index='btree_not_null',
        check_company=True, copy=False,
        help='Contrato de la obra del que la valorización toma el fondo de garantía, la '
             'amortización del adelanto, la detracción y la forma de la factura.')
    contract_warning = fields.Char(string='Aviso del contrato',
                                   compute='_compute_contract_warning')
    guarantee_pct = fields.Float(
        string='Fondo de garantía (%)', readonly=True,
        help='El de la obra al preparar la valorización.')
    advance_amortization_pct = fields.Float(
        string='Amortización del adelanto (%)', readonly=True,
        help='La previsión de la obra al preparar la valorización; el cliente la decide en la '
             'conformidad.')
    amount_delivered = fields.Monetary(
        string='Entregado', compute='_compute_amounts', store=True)
    amount_confirmed = fields.Monetary(
        string='Confirmado', compute='_compute_amounts', store=True)
    amount_pending = fields.Monetary(
        string='Por valorizar', compute='_compute_amounts', store=True,
        help='Entregado y no confirmado: entra en la siguiente valorización.')
    amount_amortization = fields.Monetary(
        string='Amortización del adelanto', compute='_compute_amounts', store=True)
    amount_guarantee = fields.Monetary(
        string='Fondo de garantía', compute='_compute_amounts', store=True)
    amount_net = fields.Monetary(string='Neto a cobrar', compute='_compute_amounts', store=True)
    invoice_id = fields.Many2one(
        'account.move', string='Factura', readonly=True, copy=False, check_company=True)
    invoice_state = fields.Selection(related='invoice_id.state', string='Estado de la factura')
    invoice_payment_state = fields.Selection(
        related='invoice_id.payment_state', string='Estado del cobro')
    # Paquete 16 de CREVAL, CR-134: orden de facturación. La valorización
    # confirmada entra a la cola de contabilidad (grupo «Factura
    # valorizaciones»), que la factura desde su menú.
    invoicing_status = fields.Selection(
        [('to_invoice', 'Por facturar'), ('invoiced', 'Facturada')], string='Facturación',
        compute='_compute_invoicing_status', store=True, index=True)
    invoice_user_id = fields.Many2one('res.users', string='Facturó', readonly=True, copy=False)
    invoice_datetime = fields.Datetime(string='Facturada el', readonly=True, copy=False)
    invoice_form_label = fields.Char(string='Forma de la factura',
                                     compute='_compute_invoice_form_label')
    waiting_days = fields.Integer(
        string='Espera', compute='_compute_waiting',
        help='Días desde la conformidad del cliente sin factura.')
    waiting_level = fields.Selection(
        [('ok', 'A tiempo'), ('warning', 'Atención'), ('danger', 'Atrasada')],
        string='Nivel de espera', compute='_compute_waiting')

    @api.depends('sale_order_id.currency_id', 'company_id')
    def _compute_currency_id(self):
        for valuation in self:
            valuation.currency_id = valuation.currency_id or \
                valuation.sale_order_id.currency_id or valuation.company_id.currency_id

    @api.depends('amount_confirmed', 'currency_id', 'confirm_date', 'cutoff_date')
    def _compute_amount_confirmed_company(self):
        for valuation in self:
            valuation.amount_confirmed_company = valuation._construction_company_amount(
                valuation.amount_confirmed)

    def _construction_company_amount(self, amount):
        """Un importe de la valorización en la moneda de la compañía, al tipo
        de cambio de la conformidad (o del corte, sin ella)."""
        self.ensure_one()
        company = self.company_id
        if not self.currency_id or self.currency_id == company.currency_id or not amount:
            return amount
        return self.currency_id._convert(
            amount, company.currency_id, company,
            self.confirm_date or self.cutoff_date or fields.Date.context_today(self))

    @api.depends('state')
    def _compute_invoicing_status(self):
        for valuation in self:
            valuation.invoicing_status = {'confirmed': 'to_invoice', 'invoiced': 'invoiced'}.get(
                valuation.state, False)

    def _compute_invoice_form_label(self):
        labels = dict(self._fields['invoice_form_used']._description_selection(self.env))
        for valuation in self:
            valuation.invoice_form_label = labels.get(valuation._construction_invoice_form(), '')

    @api.depends('state', 'confirm_date')
    def _compute_waiting(self):
        today = fields.Date.context_today(self)
        for valuation in self:
            company = valuation.company_id
            days = (today - valuation.confirm_date).days \
                if valuation.state == 'confirmed' and valuation.confirm_date else 0
            valuation.waiting_days = days
            if days >= (company.construction_invoice_wait_danger_days or 7):
                valuation.waiting_level = 'danger'
            elif days >= (company.construction_invoice_wait_warning_days or 3):
                valuation.waiting_level = 'warning'
            else:
                valuation.waiting_level = 'ok'

    _number_unique = models.UniqueIndex(
        '(project_id, sequence_number) WHERE state != \'cancel\'',
        'La obra ya tiene una valorización con ese número.')

    @api.depends('project_id')
    def _compute_company_id(self):
        for valuation in self:
            valuation.company_id = valuation.project_id.company_id or valuation.company_id \
                or self.env.company

    def _compute_delivery_count(self):
        for valuation in self:
            valuation.delivery_count = len(valuation.delivery_ids)

    @api.depends('cutoff_date', 'project_id.construction_valuation_submit_days',
                 'project_id.construction_client_confirm_days',
                 'project_id.construction_invoice_days',
                 'project_id.construction_collection_days', 'contract_id.collection_days',
                 'works_contract_id.collection_days')
    def _compute_planned_dates(self):
        for valuation in self:
            if valuation.state in DONE_STATES and valuation.planned_collection_date:
                # Paquete 29, CR-210, punto 9: lo confirmado conserva sus fechas.
                for name in ('planned_submit_date', 'planned_confirm_date',
                             'planned_invoice_date', 'planned_collection_date'):
                    valuation[name] = valuation[name]
                continue
            if not valuation.cutoff_date or not valuation.project_id:
                valuation.planned_submit_date = valuation.planned_confirm_date = False
                valuation.planned_invoice_date = valuation.planned_collection_date = False
                continue
            dates = valuation.project_id._construction_income_dates(
                valuation.cutoff_date, collection_days=valuation._construction_collection_days())
            valuation.planned_submit_date = dates['submit']
            valuation.planned_confirm_date = dates['confirm']
            valuation.planned_invoice_date = dates['invoice']
            valuation.planned_collection_date = dates['collection']

    @api.depends('line_ids.amount_delivered', 'line_ids.amount_confirmed',
                 'line_ids.amount_amortization', 'line_ids.amount_guarantee')
    def _compute_amounts(self):
        for valuation in self:
            lines = valuation.line_ids
            valuation.amount_delivered = sum(lines.mapped('amount_delivered'))
            valuation.amount_confirmed = sum(lines.mapped('amount_confirmed'))
            valuation.amount_pending = sum(lines.mapped('amount_pending'))
            valuation.amount_amortization = sum(lines.mapped('amount_amortization'))
            valuation.amount_guarantee = sum(lines.mapped('amount_guarantee'))
            valuation.amount_net = sum(lines.mapped('amount_net'))

    @api.depends('name', 'sequence_number')
    def _compute_display_name(self):
        for valuation in self:
            if valuation.name == '/':
                valuation.display_name = self.env._('Valorización nueva')
            else:
                valuation.display_name = self.env._(
                    '%(name)s · Valorización %(number)s', name=valuation.name,
                    number=valuation.sequence_number)

    @api.constrains('state', 'confirm_date', 'confirm_name', 'confirm_role',
                    'confirm_attachment_ids')
    def _check_confirmation(self):
        """Sin fecha, nombre, cargo y documento del cliente no pasa a
        Confirmada (especificación, P-20)."""
        for valuation in self:
            if valuation.state in DONE_STATES and not (
                    valuation.confirm_date and valuation.confirm_name
                    and valuation.confirm_role and valuation.confirm_attachment_ids):
                raise ValidationError(self.env._(
                    'La valorización %s necesita la fecha, el nombre, el cargo y el documento '
                    'de conformidad del cliente para quedar confirmada.', valuation.display_name))

    @api.model_create_multi
    def create(self, vals_list):
        # Paquete 21, CR-166.
        self.env['project.project']._construction_number_vals(vals_list, self._name, 'VAL')
        for vals in vals_list:
            if vals.get('name', '/') == '/':
                vals['name'] = self.env['ir.sequence'].next_by_code(
                    'construction.valuation') or '/'
            if vals.get('project_id') and not vals.get('sequence_number'):
                last = self.search([('project_id', '=', vals['project_id']),
                                    ('state', '!=', 'cancel')],
                                   order='sequence_number desc', limit=1)
                vals['sequence_number'] = last.sequence_number + 1
        return super().create(vals_list)

    @api.ondelete(at_uninstall=False)
    def _unlink_only_draft(self):
        if self.filtered(lambda v: v.state not in ('draft', 'cancel')):
            raise UserError(self.env._('Solo se borran valorizaciones en borrador o anuladas.'))

    def unlink(self):
        # sudo: ídem al borrar una valorización en borrador.
        self.delivery_ids.sudo().write({'valuation_id': False})
        return super().unlink()

    # ------------------------------------------------------------------
    # Preparación (W-13)
    # ------------------------------------------------------------------
    @api.model
    def _get_pending_deliveries(self, project, cutoff):
        """Entregas confirmadas de la obra hasta el corte que no están en una
        valorización vigente."""
        return self.env['construction.weekly.delivery'].search([
            ('project_id', '=', project.id), ('state', '=', 'confirmed'),
            ('period_end', '<=', cutoff),
            '|', ('valuation_id', '=', False), ('valuation_id.state', '=', 'cancel'),
        ], order='period_start')

    @api.model
    def _get_line_values(self, project, deliveries, cutoff, exclude=None):
        """Valores de las líneas por partida: el avance entregado es el de la
        última entrega incluida y el «% anterior», lo confirmado antes. Lo
        entregado del periodo es precio × avance entregado − confirmado antes,
        de modo que lo no confirmado vuelve en la siguiente."""
        previous = self.env['construction.valuation.line'].search([
            ('valuation_id.project_id', '=', project.id),
            ('valuation_id.state', 'in', DONE_STATES),
            ('valuation_id', 'not in', (exclude or self).ids)])
        delivered = {}
        for line in deliveries.sorted('period_start').line_ids:
            delivered[line.sale_line_id] = line.progress_end
        # CR-143: en la moneda de la venta del contrato.
        currency = project.construction_sale_order_id.currency_id \
            or project.company_id.currency_id or self.env.company.currency_id
        values = []
        for sale_line in project._construction_partida_lines():
            if sale_line not in delivered:
                continue
            price = sale_line._construction_price(cutoff, currency)
            before = previous.filtered(lambda l, s=sale_line: l.sale_line_id == s)
            confirmed_before = sum(before.mapped('amount_confirmed'))
            amount = currency.round(price * delivered[sale_line] - confirmed_before)
            values.append({
                'sale_line_id': sale_line.id,
                'price': price,
                'progress_delivered': delivered[sale_line],
                'confirmed_before': confirmed_before,
                'amortization_before': sum(before.mapped('amount_amortization')),
                'amount_delivered': amount,
                'amount_confirmed': amount,
            })
        return values

    @api.model
    def _create_from_deliveries(self, project, cutoff, deliveries):
        if not deliveries:
            raise UserError(self.env._(
                'La obra %s no tiene entregas semanales confirmadas sin valorizar hasta el '
                'corte.', project.display_name))
        valuation = self.create(dict(self._construction_contract_values(project), **{
            'project_id': project.id,
            'sale_order_id': project.construction_sale_order_id.id,
            'cutoff_date': cutoff,
            'line_ids': [Command.create(vals) for vals in self._get_line_values(
                project, deliveries, cutoff)],
        }))
        # sudo: incluir la entrega en la valorización es efecto del sistema;
        # Proyectos prepara la valorización sin poder editar las entregas.
        deliveries_sudo = deliveries.sudo()
        deliveries_sudo.write({'valuation_id': valuation.id})
        return valuation

    @api.model
    def _create_from_milestones(self, contract, cutoff):
        """Valorización por hitos del contrato al corte: por partida, lo ganado
        por los hitos de sus unidades (monto × avance) menos lo confirmado
        antes. Guarda el detalle por hito (avance cobrado y avance al corte).

        Paquete 1.22, anexo. D1: la valorización que lleva la partida a su
        100 % toma el total de la línea de la orden menos lo ya valorizado
        (el último céntimo del descuento). D2: una partida con dos líneas en
        la orden trae su hito partido entre las dos, y la línea de un
        deductivo se valoriza en negativo."""
        if contract.state != 'active':
            raise UserError(self.env._(
                'El contrato %s no está vigente.', contract.display_name))
        if not contract.sale_order_id:
            raise UserError(self.env._(
                'El contrato %s no tiene orden de venta.', contract.display_name))
        milestones = contract.milestone_ids.filtered(lambda m: m.sale_line_id)
        if not milestones:
            raise UserError(self.env._(
                'El contrato %s no tiene hitos con partida: genere los hitos y asigne la partida '
                'de cada precio.', contract.display_name))
        if self.search_count([('contract_id', '=', contract.id),
                              ('state', 'in', ('draft', 'sent', 'observed'))]):
            raise UserError(self.env._(
                'El contrato %s ya tiene una valorización en curso.', contract.display_name))
        project = contract.project_id
        currency = contract.sale_order_id.currency_id or contract.company_id.currency_id
        previous = self.env['construction.valuation.line'].search([
            ('valuation_id.contract_id', '=', contract.id),
            ('valuation_id.state', 'in', DONE_STATES)])
        details, earned = [], {}
        for milestone in milestones:
            now = milestone.progress_pct
            if now <= milestone.billed_pct:
                continue
            amount = milestone.amount * (now - milestone.billed_pct) / 100
            details.append(Command.create({
                'milestone_id': milestone.id, 'pct_before': milestone.billed_pct,
                'pct_now': now, 'amount': amount}))
        by_line = {}
        for milestone in milestones:
            earned[milestone.sale_line_id] = earned.get(milestone.sale_line_id, 0.0) + \
                milestone.amount * max(milestone.progress_pct, milestone.billed_pct) / 100
            by_line[milestone.sale_line_id] = by_line.get(
                milestone.sale_line_id, milestones.browse()) | milestone
        if not details:
            raise UserError(self.env._(
                'Los hitos del contrato %s no avanzaron desde la última valorización.',
                contract.display_name))
        lines = []
        for sale_line, value in earned.items():
            # Los hitos van en la moneda del contrato; la partida, en la de la compañía.
            value = contract.currency_id._convert(value, currency, contract.company_id, cutoff)
            price = sale_line._construction_price(cutoff, currency)
            before = previous.filtered(lambda l, s=sale_line: l.sale_line_id == s)
            confirmed_before = sum(before.mapped('amount_confirmed'))
            # Con signo: la línea de un deductivo tiene precio negativo y su
            # tope es ese precio (D2).
            sign = -1 if price < 0 else 1
            value = sign * min(sign * value, sign * price)
            if self._construction_milestones_complete(
                    by_line[sale_line], price, currency, cutoff):
                value = price
            amount = currency.round(value - confirmed_before)
            if currency.compare_amounts(sign * amount, 0.0) <= 0:
                continue
            lines.append(Command.create({
                'sale_line_id': sale_line.id, 'price': price,
                'progress_delivered': min(value / price, 1.0) if price else 0.0,
                'confirmed_before': confirmed_before,
                'amortization_before': sum(before.mapped('amount_amortization')),
                'amount_delivered': amount, 'amount_confirmed': amount,
            }))
        return self.create({
            'project_id': project.id, 'contract_id': contract.id,
            'sale_order_id': contract.sale_order_id.id, 'cutoff_date': cutoff,
            'guarantee_pct': contract.guarantee_pct,
            'advance_amortization_pct': contract.advance_pct,
            'line_ids': lines, 'milestone_line_ids': details,
        })

    @api.model
    def _construction_milestones_complete(self, milestones, price, currency, cutoff):
        """D1 del paquete 1.22: ¿los hitos de la partida están todos al 100 %
        y su suma solo difiere de la línea de la orden por redondeo? Entonces
        la partida se valoriza por el total de la línea. Una diferencia mayor
        no es redondeo (hitos que no cubren toda la línea) y se deja como
        está."""
        if not milestones or not price or any(
                max(milestone.progress_pct, milestone.billed_pct) < 100
                for milestone in milestones):
            return False
        contract = milestones.contract_id
        total = contract.currency_id._convert(
            sum(milestones.mapped('amount')), currency, contract.company_id, cutoff)
        tolerance = abs(price) * MILESTONE_ROUNDING_RATIO + currency.rounding * len(milestones)
        return currency.compare_amounts(abs(total - price), tolerance) <= 0

    def _construction_stage_progress(self):
        """Filas del avance por etapa y sub etapa del plan vigente de la obra
        (valorización impresa, M18-14): en el orden del árbol de etapas, con
        lo planificado y el avance valorizado. «planned» es costo: es de uso
        interno y no se imprime (CR-204)."""
        self.ensure_one()
        plan = self.project_id._construction_current_plan()
        if not plan:
            return []
        Plan = self.env['construction.resource.plan']
        Line = self.env['construction.resource.plan.line']
        planned = dict(Line._read_group([('plan_id', '=', plan.id)], ['stage'],
                                        ['amount_planned:sum']))
        rows = []
        for node in self.env['construction.stage']._get_tree(active_only=False):
            leaves = [code for code in node['leaves'] if code in planned]
            if not leaves:
                continue
            amounts = Plan._progress_amounts(
                [('plan_id', '=', plan.id), ('stage', 'in', leaves)])
            rows.append({
                'label': node['label'], 'depth': node['depth'], 'leaf': node['leaf'],
                'planned': sum(planned[code] for code in leaves),
                'progress': Plan._progress_ratio(amounts, False),
            })
        return rows

    def _construction_bill_milestones(self):
        """Al confirmar, cada hito queda cobrado hasta su avance al corte."""
        for valuation in self.filtered('milestone_line_ids'):
            for detail in valuation.milestone_line_ids:
                detail.milestone_id.billed_pct = max(detail.milestone_id.billed_pct, detail.pct_now)

    @api.model
    def _prepare_valuations(self, today=None, projects=None):
        """Corte de valorización según la obra (F-11): con entregas
        confirmadas sin valorizar hasta el último corte y sin otra
        valorización en borrador, la prepara en borrador."""
        today = today or fields.Date.context_today(self)
        if projects is None:
            projects = self.env['project.project'].search([
                ('is_construction_site', '=', True), ('construction_sale_order_id', '!=', False)])
        created = self.browse()
        for project in projects:
            cutoffs = [c for c in project._construction_valuation_cutoffs() if c < today]
            if not cutoffs or self.search_count([('project_id', '=', project.id),
                                                 ('state', '=', 'draft')], limit=1):
                continue
            deliveries = self._get_pending_deliveries(project, cutoffs[-1])
            if deliveries:
                created |= self._create_from_deliveries(project, cutoffs[-1], deliveries)
        return created

    def action_refresh(self):
        """Vuelve a tomar las entregas confirmadas hasta el corte."""
        for valuation in self:
            if valuation.state != 'draft':
                raise UserError(self.env._('Solo se actualizan valorizaciones en borrador.'))
            deliveries = valuation.delivery_ids | self._get_pending_deliveries(
                valuation.project_id, valuation.cutoff_date)
            deliveries = deliveries.filtered(lambda d: d.state == 'confirmed')
            # sudo: ídem, el enlace de las entregas lo mantiene el sistema.
            valuation.delivery_ids.sudo().write({'valuation_id': False})
            deliveries.sudo().write({'valuation_id': valuation.id})
            # Paquete 19, CR-156: lo cerrado a mano (importe o %, con su
            # motivo, autor y fecha) se conserva; lo demás se rehace.
            kept = valuation._construction_refresh_keep_manual(self._get_line_values(
                valuation.project_id, deliveries, valuation.cutoff_date, exclude=valuation))
            valuation.message_post(body=self.env._(
                'Se tomaron %(deliveries)s entregas. Se conservaron %(kept)s valorizaciones '
                'cerradas escritas.', deliveries=len(deliveries), kept=kept))

    def _construction_refresh_keep_manual(self, values):
        """Rehace las líneas desde «values» y conserva las cerradas a mano;
        devuelve cuántas se conservaron."""
        self.ensure_one()
        existing = {line.sale_line_id.id: line for line in self.line_ids}
        commands, kept = [], 0
        for vals in values:
            line = existing.pop(vals['sale_line_id'], None)
            if not line:
                commands.append(Command.create(vals))
                continue
            if line.is_manual:
                kept += 1
                amount = line.amount_confirmed if line.closed_by == 'amount' else \
                    self.currency_id.round(
                        vals['price'] * line.pct_manual / 100.0 - vals['confirmed_before'])
                vals = dict(vals, amount_confirmed=self._construction_signed_amount(
                    amount, vals['price']))
            commands.append(Command.update(line.id, vals))
        # Una línea cerrada a mano sin entregas al corte queda; las demás salen.
        commands += [Command.delete(line.id) for line in existing.values() if not line.is_manual]
        kept += len([line for line in existing.values() if line.is_manual])
        self.with_context(construction_proportional_sync=True).line_ids = commands
        return kept

    # ------------------------------------------------------------------
    # Estados
    # ------------------------------------------------------------------
    def write(self, vals):
        # El estado lo escriben las acciones de la valorización (con sudo,
        # tras sus comprobaciones) y la factura. Solo es de lectura en la
        # vista y quien ejecuta tiene permiso de escritura: una escritura
        # directa la daría por confirmada sin la conformidad del cliente.
        if 'state' in vals and not self.env.su and any(
                valuation.state != vals['state'] for valuation in self):
            raise UserError(self.env._(
                'El estado de la valorización cambia con sus acciones (enviar, observar, '
                'registrar la conformidad, anular).'))
        return super().write(vals)

    def _check_state(self, states):
        labels = dict(VALUATION_STATES)
        for valuation in self:
            if valuation.state not in states:
                raise UserError(self.env._(
                    'La valorización %(name)s está %(state)s: no admite esta acción.',
                    name=valuation.display_name, state=labels[valuation.state].lower()))

    def _check_group(self, group, label):
        if not self.env.user.has_groups(group):
            raise UserError(label)

    def _construction_advance_pct(self):
        """Adelanto del cliente (% del precio) que se amortiza: el del
        contrato de la valorización o el de la obra."""
        self.ensure_one()
        contract = self.contract_id or self.works_contract_id
        return contract.advance_pct if contract else self.project_id.construction_advance_pct

    # ------------------------------------------------------------------
    # Paquete 19, CR-153: condiciones del contrato de obra
    # ------------------------------------------------------------------
    @api.model
    def _construction_contract_values(self, project):
        """Contrato de la obra y sus condiciones para una valorización nueva,
        nazca de entregas o de avance: el vigente o, si solo hay uno en
        borrador, ese (con aviso). Sin contrato, las de la obra."""
        contract = project._construction_terms_contract(include_draft=True)
        if not contract:
            return {
                'guarantee_pct': project.construction_guarantee_pct,
                'advance_amortization_pct': project.construction_advance_amortization_pct,
            }
        return dict(contract._construction_valuation_conditions(),
                    works_contract_id=contract.id)

    @api.depends('works_contract_id.state', 'contract_id')
    def _compute_contract_warning(self):
        for valuation in self:
            contract = valuation.works_contract_id
            valuation.contract_warning = valuation._construction_contract_draft_text() \
                if contract and not valuation.contract_id and contract.state != 'active' \
                else False

    def _construction_contract_draft_text(self):
        self.ensure_one()
        return self.env._(
            'El contrato %s está en borrador. La valorización toma sus condiciones al activarlo; '
            'para facturar, el contrato debe estar vigente.', self.works_contract_id.display_name)

    def _construction_valued_by_progress(self):
        """Valorización por avance de la partida (CR-01): no lleva entregas
        ni hitos."""
        self.ensure_one()
        return False

    def action_send(self):
        """Enviar al cliente (o reenviar con la observación levantada): fecha
        de envío y el PDF de la valorización en el historial."""
        self._check_state(('draft', 'observed'))
        for valuation in self:
            if not valuation.delivery_ids and not valuation.milestone_line_ids \
                    and not valuation._construction_valued_by_progress():
                raise UserError(self.env._(
                    'La valorización %s no tiene entregas confirmadas.', valuation.display_name))
            missing = valuation.contract_id._missing_documents() if valuation.contract_id else []
            if missing:
                raise UserError(self.env._(
                    'Falta recibir %(docs)s del contrato %(contract)s: sin ellos no se envía la '
                    'valorización.', docs=', '.join(missing.mapped('name')),
                    contract=valuation.contract_id.display_name))
            resend = valuation.state == 'observed'
            # sudo: el estado lo escribe el sistema desde la acción.
            valuation.sudo().write(
                {'state': 'sent', 'submit_date': fields.Date.context_today(self)})
            # sudo: el PDF se adjunta al historial aunque quien envía no
            # administre los reportes.
            report_sudo = valuation._construction_client_report().sudo()
            content, _type = report_sudo._render_qweb_pdf(report_sudo.id, valuation.ids)
            valuation.message_post(
                body=self.env._('Observación levantada y valorización reenviada al cliente.')
                if resend else self.env._('Valorización enviada al cliente.'),
                attachments=[('%s.pdf' % valuation.name.replace('/', '-'), content)])

    def action_open_observe_wizard(self):
        self._check_state(('sent',))
        return {
            'type': 'ir.actions.act_window',
            'name': self.env._('Observación del cliente'),
            'res_model': 'construction.reason.wizard',
            'view_mode': 'form',
            'target': 'new',
            'context': {'active_model': self._name, 'active_ids': self.ids,
                        'construction_reason_action': 'observe'},
        }

    def _action_observe(self, reason):
        """El cliente observa: queda en el historial con fecha y autor, con el
        subtipo «Observación del cliente»."""
        self._check_state(('sent',))
        for valuation in self:
            valuation.sudo().state = 'observed'
            valuation.message_post(
                body=reason, message_type='comment',
                subtype_xmlid='al_construction_planner_sale.mt_valuation_observation')

    def action_open_confirm_wizard(self):
        """Confirmar valorización (W-14)."""
        self.ensure_one()
        self._check_state(('sent',))
        return {
            'type': 'ir.actions.act_window',
            'name': self.env._('Confirmar valorización'),
            'res_model': 'construction.valuation.confirm.wizard',
            'view_mode': 'form',
            'target': 'new',
            'context': {'default_valuation_id': self.id},
        }

    def _action_confirm(self, values, confirmed):
        """Conformidad del cliente: ``values`` con fecha, nombre, cargo y
        adjuntos; ``confirmed`` {línea: monto}. Las entregas pasan a
        Valorizada."""
        self.ensure_one()
        self._check_state(('sent',))
        for line, amount in confirmed.items():
            line.amount_confirmed = amount
        self.check_access('write')
        # CR-207: la amortización se calcula con lo que se confirma y queda
        # fija: editar después el contrato no la cambia.
        # sudo: importes calculados por el sistema.
        self.line_ids.sudo()._compute_amounts()
        self.line_ids.sudo().write({'amortization_locked': True})
        # sudo: «Confirmada» la escribe el sistema con la conformidad que
        # registra el asistente (fecha, nombre, cargo y adjuntos).
        self.sudo().write(dict(values, state='confirmed'))
        # sudo: la conformidad la registra Proyectos o Finanzas, que no
        # editan entregas; el paso a Valorizada es efecto del sistema.
        self.delivery_ids.sudo().write({'state': 'valued'})
        self._construction_bill_milestones()
        self._construction_refresh_contract_account()
        self._construction_notify_invoicing()

    def _construction_refresh_contract_account(self):
        """CR-133: la cuenta del contrato se rehace al confirmar y al
        facturar."""
        for valuation in self:
            contract = valuation._construction_terms_contract_for_invoice()
            if contract and contract.sale_order_id:
                contract.action_refresh_account()

    def action_cancel(self):
        """Anular (Jefatura): sin factura; las entregas vuelven a Confirmada."""
        self._check_group(PROJECT_HEAD_GROUPS, self.env._(
            'Anula la valorización la jefatura de proyectos.'))
        self._check_state(('draft', 'sent', 'observed'))
        if self.filtered(lambda v: v.invoice_id and v.invoice_id.state != 'cancel'):
            raise UserError(self.env._('Una valorización con factura no se anula.'))
        # sudo: las entregas vuelven a Confirmada como efecto de la anulación.
        self.delivery_ids.sudo().write({'valuation_id': False, 'state': 'confirmed'})
        self.sudo().write({'state': 'cancel'})

    # ------------------------------------------------------------------
    # Factura
    # ------------------------------------------------------------------
    def _construction_invoice_currency(self):
        """Moneda de la factura: la de la venta del contrato."""
        self.ensure_one()
        return self.sale_order_id.currency_id or self.currency_id

    def _construction_to_invoice_currency(self, amount, invoice_date):
        """Un importe de la valorización en la moneda de la factura. Con la
        valorización en la moneda del contrato (paquete 16, CR-143) no hay
        conversión: la factura copia el importe."""
        self.ensure_one()
        currency = self._construction_invoice_currency()
        if currency == self.currency_id:
            return currency.round(amount)
        return self.currency_id._convert(amount, currency, self.company_id, invoice_date)

    def _construction_from_move(self, move, amount):
        """Un importe de la factura en la moneda de la valorización."""
        self.ensure_one()
        if move.currency_id == self.currency_id:
            return amount
        return move.currency_id._convert(
            amount, self.currency_id, self.company_id,
            move.invoice_date or move.date or fields.Date.context_today(self))

    def _construction_inside_targets(self):
        """Partidas de la valorización que reciben el pie «Dentro de las
        partidas»: las de la factura, con valorización cerrada. Los cambios de
        obra no: su precio ya incluye el pie (CR-207)."""
        self.ensure_one()
        return self.line_ids.filtered(
            lambda l: not l.is_footer and not l.currency_id.is_zero(l.amount_confirmed)) \
            - self._construction_change_valuation_lines()

    def _construction_inside_lines(self):
        """Líneas del pie que la factura «por partida» reparte entre las
        partidas (paquete 16, CR-132): las marcadas «Dentro de las partidas»
        en la venta, si hay partidas que las reciban."""
        self.ensure_one()
        Line = self.env['construction.valuation.line']
        if self._construction_invoice_form() != 'by_partida' \
                or not self._construction_inside_targets():
            return Line
        return self.line_ids.filtered(
            lambda l: l.is_footer
            and l.sale_line_id.construction_invoice_presentation == 'inside'
            and not l.currency_id.is_zero(l.amount_confirmed))

    def _construction_inside_shares(self):
        """{línea de partida de la valorización: importe del pie que recibe}
        (paquete 16, CR-132): en proporción a la valorización cerrada de cada
        partida; la última lleva el saldo, así el reparto suma lo del pie."""
        self.ensure_one()
        shares = defaultdict(float)
        inside = self._construction_inside_lines()
        if not inside:
            return {}
        targets = self._construction_inside_targets()
        currency = self.currency_id
        base = sum(targets.mapped('amount_confirmed'))
        if currency.is_zero(base):
            return {}
        for footer in inside:
            left = footer.amount_confirmed
            for index, target in enumerate(targets):
                share = left if index == len(targets) - 1 else currency.round(
                    footer.amount_confirmed * target.amount_confirmed / base)
                shares[target] += share
                left -= share
        return dict(shares)

    def _construction_invoice_product_lines(self, move):
        """Líneas de la factura que cobran la valorización: sin la deducción
        del anticipo (paquete 17, CR-142)."""
        return move.invoice_line_ids.filtered(
            lambda l: l.display_type == 'product'
            and not any(l.sale_line_ids.mapped('is_downpayment')))

    def _construction_expected_by_sale_line(self):
        """{línea de la venta: lo que la factura «por partida» le asigna}: lo
        confirmado, más lo repartido del pie «dentro de las partidas»; el pie
        repartido no tiene línea propia."""
        self.ensure_one()
        result = defaultdict(float)
        inside = self._construction_inside_lines()
        for line in self.line_ids - inside:
            result[line.sale_line_id] += line.amount_confirmed
        for line, share in self._construction_inside_shares().items():
            result[line.sale_line_id] += share
        return result

    def _construction_check_invoice_balance(self):
        """La factura de la valorización no puede superar lo confirmado por
        el cliente, ni en el total ni en ninguna partida (gancho de la fase 7,
        §6.4). Paquete 17, CR-130: al céntimo, sin la tolerancia de S/ 1.00."""
        for valuation in self:
            currency = valuation.currency_id
            moves = self.env['account.move'].search([
                ('construction_valuation_id', '=', valuation.id), ('state', '!=', 'cancel')])
            product = valuation.company_id.construction_invoice_product_id
            confirmed = sum(valuation.line_ids.mapped('amount_confirmed'))
            expected = valuation._construction_expected_by_sale_line()
            errors = []
            invoiced = defaultdict(float)
            for move in moves:
                lines = valuation._construction_invoice_product_lines(move)
                billed = sum(valuation._construction_from_move(move, line.price_subtotal)
                             for line in lines)
                if currency.compare_amounts(billed, confirmed) > 0:
                    errors.append(self.env._(
                        '%(invoice)s: facturado %(invoiced)s, confirmado %(confirmed)s',
                        invoice=move.display_name, invoiced=currency.round(billed),
                        confirmed=currency.round(confirmed)))
                # M117-25: la línea única no se compara por partida.
                for line in lines.filtered(lambda l: not (product and l.product_id == product)):
                    # CR-132: con el pie dentro, la línea cobra su partida.
                    for sale_line in line.sale_line_ids.filtered(
                            lambda s: s.construction_line_role == 'partida')[:1] \
                            or line.sale_line_ids[:1]:
                        invoiced[sale_line] += valuation._construction_from_move(
                            move, line.price_subtotal)
            for sale_line, amount in invoiced.items():
                limit = expected.get(sale_line, 0.0)
                # Con signo: el descuento valorizado es negativo (CR-12).
                sign = -1 if limit < 0 else 1
                if currency.compare_amounts(sign * amount, sign * limit) > 0:
                    errors.append(self.env._(
                        '%(partida)s: facturado %(invoiced)s, confirmado %(confirmed)s',
                        partida=sale_line._construction_line_label(),
                        invoiced=currency.round(amount), confirmed=currency.round(limit)))
            if errors:
                raise UserError(self.env._(
                    'La factura de %(valuation)s supera lo confirmado por el cliente:\n%(lines)s',
                    valuation=valuation.display_name, lines='\n'.join(errors)))

    def _construction_sync_invoiced(self):
        """Confirmada ↔ Facturada según la factura publicada."""
        for valuation in self:
            posted = valuation.invoice_id.state == 'posted'
            # sudo: lo escribe el sistema según la factura.
            if valuation.state == 'confirmed' and posted:
                valuation.sudo().state = 'invoiced'
                valuation._construction_refresh_contract_account()
            elif valuation.state == 'invoiced' and not posted:
                valuation.sudo().state = 'confirmed'
                valuation._construction_refresh_contract_account()

    @api.model
    def _construction_format_qty(self, qty):
        """Metrado para la descripción: sin decimales que sobran (180, 48.68)."""
        text = formatLang(self.env, qty, digits=2)
        point = self.env['res.lang']._get_data(code=self.env.lang or 'en_US').decimal_point or '.'
        zeros = point + '00'
        return text[:-len(zeros)] if text.endswith(zeros) else text

    def _construction_invoice_line_name(self, line, period_qty):
        """CR-130, punto 3: el nombre de la línea de la venta y, debajo, el
        metrado del periodo, el de la venta, el porcentaje y el precio
        unitario; en el pie, solo el porcentaje."""
        self.ensure_one()
        sale_line = line.sale_line_id
        pct = formatLang(self.env, line.amount_confirmed / line.price * 100 if line.price else 0.0)
        label = sale_line._construction_line_label()
        if line.is_footer:
            detail = self.env._('Valorización %(number)s: %(pct)s %%',
                                number=self.sequence_number, pct=pct)
        else:
            uom = sale_line.product_uom_id.name or ''
            price = sale_line.price_unit * (1 - (sale_line.discount or 0.0) / 100.0)
            detail = self.env._(
                'Valorización %(number)s: %(qty)s %(uom)s de %(total)s %(uom)s (%(pct)s %%) · '
                'P.U. %(price)s', number=self.sequence_number,
                qty=self._construction_format_qty(period_qty), uom=uom,
                total=self._construction_format_qty(sale_line.product_uom_qty), pct=pct,
                price=formatLang(self.env, price,
                                 currency_obj=self._construction_invoice_currency()))
        return '%s\n%s' % (label, detail)

    def _prepare_invoice_lines(self, invoice_date):
        """Paquete 17 de CREVAL, CR-130: una línea por línea de la valorización
        con cantidad 1 («Unidades») y precio igual a su importe confirmado,
        en las partidas y en el pie. La suma de la factura es la de la
        valorización, sin residuo y sin línea de ajuste de redondeo. El
        metrado, el porcentaje y el precio unitario van en la descripción;
        lo facturado de cada línea de la venta se lleva por importe
        (construction.valuation.invoiced)."""
        self.ensure_one()
        unit = self.env.ref('uom.product_uom_unit', raise_if_not_found=False)
        vals_list, delivered, recorded = [], {}, []
        by_progress = self._construction_valued_by_progress()
        qty_digits = self.env['decimal.precision'].precision_get('Product Unit')
        inside = self._construction_inside_lines()
        shares = self._construction_inside_shares()
        for line in self.line_ids.filtered(lambda l: not l.currency_id.is_zero(l.amount_confirmed)):
            sale_line = line.sale_line_id
            cumulative = sale_line.product_uom_qty * line.progress_confirmed
            cumulative = float_round(cumulative, precision_digits=qty_digits) if by_progress \
                else sale_line.product_uom_id.round(cumulative)
            period_qty = float_round(
                sale_line.product_uom_qty * line.amount_confirmed / line.price
                if line.price else 0.0, precision_digits=qty_digits)
            amount = self._construction_to_invoice_currency(line.amount_confirmed, invoice_date)
            delivered[sale_line] = cumulative
            recorded.append({'sale_line': sale_line, 'qty': period_qty,
                             'amount': line.amount_confirmed, 'converted': amount})
            if line in inside:
                continue
            share = shares.get(line, 0.0)
            vals = sale_line._prepare_invoice_line(quantity=1.0)
            if share:
                # CR-132: la línea de la partida cobra también su parte del
                # pie «Dentro de las partidas»; la venta lo registra.
                vals['sale_line_ids'] = [Command.set((sale_line | inside.sale_line_id).ids)]
            vals.update({
                'price_unit': amount + (self._construction_to_invoice_currency(share, invoice_date)
                                        if share else 0.0),
                'discount': 0.0,
                'name': self._construction_invoice_line_name(line, period_qty),
            })
            if unit:
                vals['product_uom_id'] = unit.id
            vals_list.append(vals)
        if self._construction_invoice_form() != 'by_partida':
            vals_list = self._construction_single_lines(recorded, invoice_date)
        advance_vals, advance_rows = self._construction_advance_deduction(invoice_date)
        vals_list += advance_vals
        self.env.context.get('construction_invoice_recorded', []).extend(recorded + advance_rows)
        return vals_list, delivered

    # ------------------------------------------------------------------
    # Paquete 17, CR-142: adelanto y fondo de garantía fuera de las líneas
    # ------------------------------------------------------------------
    def _construction_downpayment_lines(self):
        """Líneas de anticipo de la venta con saldo facturado y publicado."""
        self.ensure_one()
        return self.sale_order_id.order_line.filtered(
            lambda l: l.is_downpayment and not l.display_type and l.price_unit > 0
            and l.qty_invoiced_posted > 0)

    def _construction_advance_deduction(self, invoice_date):
        """La amortización del adelanto se descuenta como deducción del
        anticipo de la venta, con el mecanismo de anticipos de la
        localización: una línea en negativo por cada anticipo, en proporción
        a su saldo. Sin anticipo facturado no se descuenta (la vista previa
        lo avisa).

        :return: (valores de las líneas, filas de lo facturado)"""
        self.ensure_one()
        if self.currency_id.is_zero(self.amount_amortization):
            return [], []
        currency = self._construction_invoice_currency()
        dp_lines = self._construction_downpayment_lines()
        available = {line: currency.round(line.price_unit * line.qty_invoiced_posted)
                     for line in dp_lines}
        total_available = sum(available.values())
        if not dp_lines or currency.compare_amounts(total_available, 0.0) <= 0:
            return [], []
        total = min(self._construction_to_invoice_currency(self.amount_amortization, invoice_date),
                    total_available)
        vals_list, rows, remaining = [], [], total
        for index, line in enumerate(dp_lines):
            share = remaining if index == len(dp_lines) - 1 \
                else currency.round(total * available[line] / total_available)
            share = min(share, available[line])
            remaining -= share
            if currency.is_zero(share):
                continue
            vals = line._prepare_invoice_line(quantity=-1.0)
            vals.update({
                'price_unit': share,
                'name': self.env._('Deducción del anticipo · Valorización %(number)s (%(name)s)',
                                   number=self.sequence_number, name=self.name),
            })
            vals_list.append(vals)
            rows.append({'sale_line': line, 'qty': -share / line.price_unit,
                         'amount': -(self.amount_amortization * share / total if total else 0.0),
                         'converted': -share})
        return vals_list, rows

    def _construction_advance_warning(self):
        """Aviso de la vista previa: la amortización no se puede descontar."""
        self.ensure_one()
        if self.currency_id.is_zero(self.amount_amortization) \
                or self._construction_downpayment_lines():
            return False
        return self.env._(
            'La amortización del adelanto (%s) no se descuenta en esta factura: la venta no tiene '
            'un anticipo facturado. Facture el adelanto como anticipo de la venta.',
            formatLang(self.env, self.amount_amortization, currency_obj=self.currency_id))

    def _construction_terms_contract_for_invoice(self):
        """Contrato del que salen el plazo y las condiciones de la factura."""
        self.ensure_one()
        return self.contract_id or self.works_contract_id \
            or self.project_id._construction_terms_contract()

    def _construction_guarantee_due(self, invoice_date):
        """Vencimiento del fondo de garantía: fecha de la factura más los días
        de devolución del contrato de obra."""
        self.ensure_one()
        contract = self._construction_terms_contract_for_invoice()
        return invoice_date + timedelta(days=contract.guarantee_return_days or 0)

    # ------------------------------------------------------------------
    # M117-25: forma de la factura
    # ------------------------------------------------------------------
    def _construction_invoice_form(self):
        self.ensure_one()
        return (self.contract_id or self.works_contract_id).invoice_form \
            or self.company_id.construction_invoice_form or 'by_partida'

    def _construction_invoice_text(self):
        """El texto de la línea, con la plantilla del contrato de obra o de la
        compañía (CR-173). Un dato vacío impide crear la factura y dice dónde
        se llena."""
        self.ensure_one()
        company = self.company_id
        # CR-209, punto 11: los importes son de la valorización, en su moneda.
        symbol = (self.currency_id or company.currency_id).symbol or ''
        text = self._construction_template_text()
        # Sin cuentas, los dos montos van en el texto.
        extras = []
        for field, account, label in (
                ('amount_guarantee', company.construction_guarantee_account_id,
                 self.env._('Fondo de garantía')),
                ('amount_amortization', company.construction_advance_account_id,
                 self.env._('Amortización del adelanto'))):
            if not account and not self.currency_id.is_zero(self[field]):
                extras.append('%s %s %s' % (label, symbol, formatLang(self.env, self[field])))
        return ' · '.join([text] + extras)

    def _construction_single_line_text(self):
        """Gancho (CR-209): el texto de la línea única."""
        return self._construction_invoice_text()

    def _construction_single_lines(self, recorded, invoice_date):
        """Una línea por valorización (una por impuesto si las partidas tienen
        distintos). La analítica de cada partida se reparte en proporción a lo
        confirmado de cada una."""
        self.ensure_one()
        product = self.company_id.construction_invoice_product_id
        if not product:
            raise UserError(self.env._(
                'Indique el producto de la factura de valorización en Ajustes › Planificación '
                'de obra.'))
        text = self._construction_single_line_text()
        unit = self.env.ref('uom.product_uom_unit', raise_if_not_found=False)
        groups = {}
        for row in recorded:
            key = tuple(sorted(row['sale_line'].tax_ids.ids))
            groups.setdefault(key, []).append(row)
        lines = []
        for taxes, rows in groups.items():
            total = sum(row['converted'] for row in rows)
            distribution = {}
            for row in rows:
                for key, pct in (row['sale_line'].analytic_distribution or {}).items():
                    share = row['converted'] / total if total else 0.0
                    distribution[key] = distribution.get(key, 0.0) + pct * share
            vals = {
                'display_type': 'product', 'product_id': product.id, 'name': text, 'quantity': 1.0,
                'price_unit': total, 'tax_ids': [Command.set(list(taxes))],
                'analytic_distribution': distribution or False,
                # Paquete 17, CR-130, punto 9: la venta registra la factura;
                # lo facturado de cada línea sale del registro por importe.
                'sale_line_ids': [Command.set([row['sale_line'].id for row in rows])],
            }
            if unit:
                vals['product_uom_id'] = unit.id
            lines.append(vals)
        return lines

    def _construction_annex_detail(self):
        """Detalle del avance por los niveles de la obra: cada vertical agrega lo suyo."""
        self.ensure_one()
        return [{'level': line.task_id.display_name, 'detail': '', 'pct': line.pct_now,
                 'amount': line.amount} for line in self.milestone_line_ids]

    def _construction_attach_annex(self, invoice):
        """El anexo de la valorización, junto a la factura, en cualquiera de sus
        formas."""
        report = self._construction_client_report()
        pdf, _kind = self.env['ir.actions.report'].sudo()._render_qweb_pdf(report, self.ids)
        self.env['ir.attachment'].create({
            'name': 'Anexo_%s.pdf' % (self.name or '').replace('/', '_'),
            'datas': base64.b64encode(pdf), 'res_model': invoice._name, 'res_id': invoice.id,
            'mimetype': 'application/pdf'})

    def action_open_invoice_preview(self):
        """Vista previa antes de crear la factura: un dato que falta se descubre aquí."""
        self.ensure_one()
        self._construction_check_invoice_group()
        wizard = self.env['construction.valuation.invoice.wizard'].create({'valuation_id': self.id})
        return self._construction_invoice_window(wizard)

    def _construction_invoice_window(self, wizard):
        return {'type': 'ir.actions.act_window', 'res_model': wizard._name, 'res_id': wizard.id,
                'name': self.env._('Crear factura'), 'view_mode': 'form',
                'views': [(False, 'form')], 'target': 'new'}

    def _construction_check_invoice_group(self):
        """Quién factura la valorización (paquete 16, CR-134): contabilidad,
        con el grupo «Factura valorizaciones»."""
        self._check_group('al_construction_planner.group_planner_invoicing', self.env._(
            'Factura la valorización contabilidad (grupo Planificación de obra: Factura '
            'valorizaciones).'))

    def _construction_notify_invoicing(self):
        """CR-134, punto 2: aviso a cada usuario del grupo que factura."""
        # sudo: quien confirma (proyectos) no lee los grupos ni los usuarios;
        # solo se buscan los destinatarios del aviso.
        group_sudo = self.env.ref('al_construction_planner.group_planner_invoicing',
                                  raise_if_not_found=False).sudo()
        if not group_sudo:
            return
        for valuation in self:
            users = group_sudo.all_user_ids.filtered(
                lambda u: not u.share and valuation.company_id in u.company_ids)
            if not users:
                continue
            currency = valuation.currency_id
            body = Markup(
                '<p><strong>%s</strong></p><ul><li>%s</li><li>%s</li><li>%s</li><li>%s</li>'
                '<li>%s</li></ul><p><a href="/odoo/action-%s/%s">%s</a> · '
                '<a href="/odoo/action-%s">%s</a></p>') % (
                self.env._('Valorización por facturar'),
                self.env._('Obra: %s', valuation.project_id.display_name),
                self.env._('Cliente: %s', valuation.partner_id.display_name),
                self.env._('Importe sin IGV: %s', formatLang(
                    self.env, valuation.amount_confirmed, currency_obj=currency)),
                self.env._('Forma de la factura: %s', valuation.invoice_form_label),
                self.env._('Conformidad: %s', valuation.confirm_date and
                           valuation.confirm_date.strftime('%d/%m/%Y') or ''),
                'al_construction_planner_sale.action_construction_valuation_to_invoice',
                valuation.id, self.env._('Abrir valorización'),
                'al_construction_planner_sale.action_construction_valuation_to_invoice',
                self.env._('Ver valorizaciones por facturar'))
            valuation.message_notify(
                partner_ids=users.partner_id.ids,
                subject=self.env._('Valorización por facturar: %s', valuation.display_name),
                body=body, model_description=self.env._('Valorización'))

    @api.model
    def _construction_vals_tax_ids(self, vals):
        """Los impuestos de los valores de una línea de factura."""
        ids = []
        for command in vals.get('tax_ids') or []:
            if command[0] == Command.SET:
                ids = list(command[2])
            elif command[0] == Command.LINK:
                ids.append(command[1])
            elif command[0] == Command.CLEAR:
                ids = []
        return ids

    @api.model
    def _construction_vals_sale_line_ids(self, vals):
        ids = []
        for command in vals.get('sale_line_ids') or []:
            if command[0] == Command.SET:
                ids = list(command[2])
            elif command[0] == Command.LINK:
                ids.append(command[1])
        return ids

    def _construction_invoice_review(self, vals_list, invoice_date):
        """Paquete 17, CR-130, puntos 6 y 10: cada línea tal como saldrá en
        la factura, con su importe, sus impuestos y su revisión para el
        comprobante electrónico, y los totales comparados con la valorización.

        :return: dict con ``lines`` (nombre, cantidad, precio, impuestos,
            importe, revisión), ``base``, ``tax``, ``total``, ``expected``,
            ``equal`` y ``problems`` (lo que impide crear la factura)."""
        self.ensure_one()
        currency = self._construction_invoice_currency()
        Tax = self.env['account.tax']
        downpayments = set(self.sale_order_id.order_line.filtered('is_downpayment').ids)
        rows, problems, rejected = [], [], []
        by_taxes = defaultdict(float)
        advance = 0.0
        for vals in vals_list:
            amount = currency.round((vals.get('quantity') or 0.0) * (vals.get('price_unit') or 0.0)
                                    * (1 - (vals.get('discount') or 0.0) / 100.0))
            tax_ids = self._construction_vals_tax_ids(vals)
            is_advance = bool(downpayments & set(self._construction_vals_sale_line_ids(vals)))
            if currency.is_zero(amount):
                review = 'zero'
            elif not tax_ids:
                review = 'no_tax'
            elif is_advance:
                review = 'advance'
            elif amount < 0:
                review = 'discount'
            else:
                review = 'ok'
            name = (vals.get('name') or '').split('\n')[0]
            if review == 'zero':
                rejected.append(self.env._('«%s» tiene importe cero', name))
            elif review == 'no_tax':
                rejected.append(self.env._('«%s» no tiene impuesto', name))
            if is_advance:
                advance += amount
            by_taxes[tuple(sorted(tax_ids))] += amount
            rows.append({
                'name': vals.get('name') or '', 'quantity': vals.get('quantity') or 0.0,
                'price_unit': vals.get('price_unit') or 0.0, 'amount': amount,
                'taxes': ', '.join(Tax.browse(tax_ids).mapped('name')), 'review': review,
            })
        base = currency.round(sum(by_taxes.values()))
        tax = 0.0
        for tax_ids, amount in by_taxes.items():
            if tax_ids and amount:
                res = Tax.browse(tax_ids).compute_all(amount, currency=currency)
                tax += res['total_included'] - res['total_excluded']
        tax = currency.round(tax)
        expected = currency.round(sum(
            self._construction_to_invoice_currency(line.amount_confirmed, invoice_date)
            for line in self.line_ids) + advance)
        if rejected:
            problems.append(self.env._(
                '%(count)s %(lines)s en el comprobante electrónico: %(detail)s. La factura se crea '
                'cuando todas las líneas estén conformes.', count=len(rejected),
                lines=self.env._('línea no se admite') if len(rejected) == 1
                else self.env._('líneas no se admiten'), detail='; '.join(rejected)))
        if currency.compare_amounts(base, 0.0) < 0:
            # CR-207, punto 12: los deductivos superan lo valorizado.
            problems.append(self.env._(
                'El total de la valorización es negativo (%s): los deductivos superan lo '
                'valorizado del periodo. Descuente el importe en la siguiente valorización o con '
                'una nota de crédito.', formatLang(self.env, base, currency_obj=currency)))
        equal = currency.compare_amounts(base, expected) == 0
        if not equal:
            problems.append(self.env._(
                'La base de la factura (%(base)s) difiere de lo confirmado en la valorización '
                '(%(expected)s).', base=formatLang(self.env, base, currency_obj=currency),
                expected=formatLang(self.env, expected, currency_obj=currency)))
        return {'lines': rows, 'base': base, 'tax': tax, 'total': currency.round(base + tax),
                'expected': expected, 'equal': equal, 'problems': problems,
                'currency': currency}

    def action_create_invoice(self):
        """Factura lo confirmado desde la OV del contrato (Administración y
        Finanzas): la factura guarda la valorización y la línea de la OV
        queda con la cantidad entregada al % acumulado confirmado.

        Paquete 17: antes de crearla se revisa al céntimo y por línea (sin
        importes cero ni líneas sin impuesto); el fondo de garantía va como
        cuota aparte de la cuenta por cobrar, no como línea."""
        self._construction_check_invoice_group()
        self.ensure_one()
        self._check_state(('confirmed',))
        if self.invoice_id and self.invoice_id.state != 'cancel':
            raise UserError(self.env._('La valorización %s ya tiene factura.', self.display_name))
        # CR-153, punto 4: sin contrato vigente no se factura.
        if not self.contract_id and self.works_contract_id \
                and self.works_contract_id.state != 'active':
            raise UserError(self._construction_contract_draft_text())
        self._construction_check_invoice_balance()
        order = self.sale_order_id.with_company(self.company_id)
        today = fields.Date.context_today(self)
        recorded = []
        lines, delivered = self.with_context(
            construction_invoice_recorded=recorded)._prepare_invoice_lines(today)
        if not lines:
            raise UserError(self.env._('No hay montos confirmados que facturar.'))
        review = self._construction_invoice_review(lines, today)
        if review['problems']:
            raise UserError('\n'.join(review['problems']))
        vals = order._prepare_invoice()
        vals.update({
            'construction_valuation_id': self.id,
            'ref': self.name,
            'invoice_origin': '%s, %s' % (order.name, self.name),
            'invoice_line_ids': [Command.create(line) for line in lines],
        })
        # Paquete 19, CR-149: la cuota que se cobra vence a «Plazo de cobro»
        # del contrato; la valorización por hitos sigue sus condiciones de pago.
        contract = self._construction_terms_contract_for_invoice()
        if not self.milestone_line_ids:
            vals.update({'invoice_payment_term_id': False,
                         'construction_collection_days': max(contract.collection_days or 1, 1)})
        guarantee = self._construction_to_invoice_currency(self.amount_guarantee, today)
        if not review['currency'].is_zero(guarantee):
            vals.update({'construction_guarantee_amount': guarantee,
                         'construction_guarantee_date': self._construction_guarantee_due(today)})
        invoice = self.env['account.move'].with_company(self.company_id).with_context(
            default_move_type='out_invoice').create(vals)
        for sale_line, qty in delivered.items():
            if sale_line.qty_delivered_method == 'manual':
                sale_line.qty_delivered = qty
        # sudo: la traza la escribe el sistema; contabilidad no edita la
        # valorización (CR-134, punto 4).
        self.sudo().write(self._construction_invoice_trace(invoice))
        self.env['construction.valuation.invoiced'].sudo().create([{
            'valuation_id': self.id, 'invoice_id': invoice.id,
            'sale_line_id': row['sale_line'].id, 'qty': row['qty'], 'amount': row['amount'],
        } for row in recorded])
        # Lo facturado se lleva por importe: se recalcula con el registro.
        self._construction_check_invoice_balance()
        self._construction_attach_annex(invoice)
        self._construction_after_invoice(invoice)
        self.message_post(body=Markup(self.env._('Factura creada: %s')) % invoice._get_html_link())
        return self.action_view_invoice()

    def _construction_invoice_trace(self, invoice):
        """Lo que la valorización guarda de su factura."""
        return {'invoice_id': invoice.id, 'invoice_user_id': self.env.uid,
                'invoice_datetime': fields.Datetime.now()}

    def _construction_after_invoice(self, invoice):
        """Gancho: lo que la valorización registra al crear su factura."""
        return True

    def action_view_invoice(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'res_model': 'account.move',
            'res_id': self.invoice_id.id,
            'view_mode': 'form',
        }

    def action_view_deliveries(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': self.env._('Entregas de %s', self.display_name),
            'res_model': 'construction.weekly.delivery',
            'view_mode': 'list,form',
            'domain': [('valuation_id', '=', self.id)],
            'context': {'create': False},
        }


class ConstructionValuationLine(models.Model):
    _name = 'construction.valuation.line'
    _description = 'Línea de la valorización (partida)'
    _order = 'valuation_id, is_footer, sale_line_id'
    _check_company_auto = True

    valuation_id = fields.Many2one(
        'construction.valuation', string='Valorización', required=True, ondelete='cascade',
        index=True, check_company=True)
    company_id = fields.Many2one(
        related='valuation_id.company_id', string='Compañía', store=True, index=True)
    currency_id = fields.Many2one(related='valuation_id.currency_id', string='Moneda')
    state = fields.Selection(related='valuation_id.state', string='Estado')
    sale_line_id = fields.Many2one(
        'sale.order.line', string='Partida', required=True, index=True, check_company=True)
    price = fields.Monetary(string='Precio')
    progress_delivered = fields.Float(
        string='Avance entregado', help='Avance al cierre de la última entrega incluida.')
    confirmed_before = fields.Monetary(
        string='Confirmado antes', help='Lo confirmado de la partida en las valorizaciones '
                                        'anteriores.')
    amortization_before = fields.Monetary(string='Adelanto amortizado antes')
    progress_prev = fields.Float(
        string='% anterior', compute='_compute_progress', store=True,
        help='Confirmado antes ÷ precio.')
    progress_period = fields.Float(
        string='% periodo', compute='_compute_progress', store=True,
        help='Entregado ÷ precio.')
    progress_cumulative = fields.Float(
        string='% acumulado', compute='_compute_progress', store=True)
    progress_confirmed = fields.Float(
        string='% acumulado confirmado', compute='_compute_progress', store=True,
        help='(Confirmado antes + confirmado) ÷ precio: la cantidad entregada de la OV.')
    # Paquete 16 de CREVAL, CR-131: dos valores por línea. «Valorización por
    # alcance» (lo que calcula la regla de la obra con el avance registrado,
    # de solo lectura) y «Valorización cerrada» (lo validado con el cliente,
    # nace igual a la de alcance). Solo la cerrada pasa adelante: factura,
    # cuenta del contrato e ingreso devengado.
    amount_delivered = fields.Monetary(
        string='Valorización por alcance',
        help='Valor del periodo que calcula la regla de la obra con el avance registrado.')
    amount_confirmed = fields.Monetary(
        string='Valorización cerrada',
        help='Valor del periodo validado con el cliente. Nace igual a la valorización por '
             'alcance; se escribe como importe o como «% cerrado».')
    amount_difference = fields.Monetary(
        string='Diferencia', compute='_compute_amounts', store=True,
        help='Valorización cerrada menos valorización por alcance.')
    amount_pending = fields.Monetary(
        string='Por valorizar', compute='_compute_amounts', store=True,
        help='Valorización por alcance acumulada menos valorización cerrada acumulada. Si es '
             'negativo, se valorizó por adelantado.')
    amount_amortization = fields.Monetary(
        string='Amortización del adelanto', compute='_compute_amounts', store=True)
    amortization_locked = fields.Boolean(string='Amortización fija', readonly=True, copy=False)
    amount_guarantee = fields.Monetary(
        string='Fondo de garantía', compute='_compute_amounts', store=True)
    amount_net = fields.Monetary(string='Neto', compute='_compute_amounts', store=True)
    # CR-133: la cuenta de la línea, acumulada a la valorización.
    amount_scope_cumulative = fields.Monetary(
        string='Valorización por alcance acumulada', compute='_compute_amounts', store=True)
    amount_closed_cumulative = fields.Monetary(
        string='Valorización cerrada acumulada', compute='_compute_amounts', store=True)
    amount_balance = fields.Monetary(
        string='Saldo del presupuesto', compute='_compute_amounts', store=True,
        help='Presupuestado menos valorización cerrada acumulada.')
    amount_invoiced = fields.Monetary(
        string='Facturado', compute='_compute_invoiced',
        help='Lo facturado de la línea de la venta, en las dos formas de la factura.')
    amount_to_invoice = fields.Monetary(
        string='Por facturar', compute='_compute_invoiced',
        help='Valorización cerrada acumulada menos facturado.')
    # Porcentaje arbitrario (v1.8, M18-09): la línea propone el % de su regla
    # (avance de la partida o hitos por unidad) y admite escribir otro, con
    # motivo, marcado como manual con quién y cuándo.
    pct_rule = fields.Float(
        string='% por alcance', digits=(16, 2), readonly=True,
        help='Avance acumulado que propone la regla de la obra al preparar la valorización.')
    pct_manual = fields.Float(
        string='% cerrado', digits=(16, 2),
        help='Porcentaje acumulado validado con el cliente, cuando difiere del de alcance; pide '
             'motivo. Al escribirlo se calcula la valorización cerrada; borrarlo devuelve la '
             'línea a la valorización por alcance.')
    manual_reason = fields.Text(string='Motivo')
    is_manual = fields.Boolean(string='Manual', readonly=True)
    # Paquete 19 de CREVAL, CR-151: lo que la persona escribió manda; el otro
    # valor se calcula para mostrarse y no lo recalcula.
    closed_by = fields.Selection(
        [('amount', 'Importe'), ('pct', '% cerrado')], string='Cerrada por', readonly=True,
        help='Qué escribió la persona: el importe (el % solo se muestra) o el % (el importe se '
             'calcula una vez, redondeado a la moneda).')
    manual_user_id = fields.Many2one('res.users', string='Escrito por', readonly=True)
    manual_date = fields.Datetime(string='Escrito el', readonly=True)

    @api.model_create_multi
    def create(self, vals_list):
        lines = super().create(vals_list)
        for line in lines.filtered(lambda l: not l.pct_rule and l.price):
            line.pct_rule = round((line.confirmed_before + line.amount_delivered)
                                  / line.price * 100, 2)
        return lines

    def _construction_closed_amount(self, pct):
        """Valorización cerrada del periodo para un % cerrado acumulado."""
        self.ensure_one()
        return self.currency_id.round(self.price * pct / 100.0 - self.confirmed_before)

    def _construction_closed_pct(self, amount):
        """% cerrado acumulado para una valorización cerrada del periodo."""
        self.ensure_one()
        if not self.price:
            return 0.0
        return round((self.confirmed_before + amount) / self.price * 100.0, 2)

    @api.onchange('pct_manual')
    def _onchange_pct_manual(self):
        for line in self:
            # CR-151: el % que sale de un importe escrito no lo recalcula.
            if line.pct_manual and line.currency_id.compare_amounts(
                    line.amount_confirmed, line.amount_delivered) and round(
                    line._construction_closed_pct(line.amount_confirmed), 2) == round(
                    line.pct_manual, 2):
                continue
            line.amount_confirmed = line._construction_closed_amount(line.pct_manual) \
                if line.pct_manual else line.amount_delivered

    @api.onchange('amount_confirmed')
    def _onchange_amount_confirmed(self):
        for line in self:
            if line.currency_id.compare_amounts(line.amount_confirmed, line.amount_delivered):
                line.pct_manual = line._construction_closed_pct(line.amount_confirmed)
            else:
                line.pct_manual = 0.0

    def write(self, vals):
        if self.env.context.get('construction_proportional_sync') or not (
                {'pct_manual', 'amount_confirmed'} & set(vals)):
            return super().write(vals)
        # Lo cerrado con el cliente no cambia después de la conformidad.
        if not self.env.su and any(line.state not in ('draft', 'sent', 'observed')
                                   for line in self):
            raise UserError(self.env._(
                'La valorización cerrada ya no se cambia: la valorización está confirmada.'))
        if 'pct_manual' in vals and 'amount_confirmed' not in vals and any(
                line.state != 'draft' for line in self):
            raise UserError(self.env._(
                'El «% cerrado» se escribe con la valorización en borrador o al confirmarla.'))
        before = {line: line.amount_confirmed for line in self}
        res = super().write({k: v for k, v in vals.items()
                             if k not in ('pct_manual', 'amount_confirmed')})
        for line in self:
            currency = line.currency_id
            if 'amount_confirmed' in vals:
                amount = vals['amount_confirmed']
            elif vals.get('pct_manual'):
                amount = line._construction_closed_amount(vals['pct_manual'])
            else:
                amount = line.amount_delivered
            amount = currency.round(amount or 0.0)
            changed = currency.compare_amounts(amount, before[line]) != 0 \
                or 'pct_manual' in vals
            if not changed:
                continue
            manual = currency.compare_amounts(amount, line.amount_delivered) != 0
            was_manual = line.is_manual
            line._construction_check_closed_range(amount)
            # CR-151: manda el %, si lo escribió y el importe es el que sale de
            # él; si no, el importe escrito.
            by_pct = bool(vals.get('pct_manual')) and currency.compare_amounts(
                amount, line._construction_closed_amount(vals['pct_manual'])) == 0
            values = {
                'amount_confirmed': amount,
                'pct_manual': (vals['pct_manual'] if by_pct
                               else line._construction_closed_pct(amount)) if manual else 0.0,
                'closed_by': ('pct' if by_pct else 'amount') if manual else False,
                'is_manual': manual,
                'manual_user_id': self.env.user.id if manual else False,
                'manual_date': fields.Datetime.now() if manual else False,
            }
            if not manual:
                # Vuelve al alcance: no queda motivo de una diferencia que ya no existe.
                values['manual_reason'] = False
            super(ConstructionValuationLine, line).write(values)
            if not manual and was_manual:
                line.valuation_id.message_post(body=self.env._(
                    '%(partida)s: la valorización cerrada vuelve a la valorización por alcance '
                    '(%(scope)s).', partida=line.sale_line_id._construction_line_label(),
                    scope=round(line.amount_delivered, 2)))
            if manual and not line.manual_reason:
                raise UserError(self.env._(
                    '%s: una valorización cerrada distinta de la valorización por alcance pide su '
                    'motivo.', line.sale_line_id._construction_line_label()))
            if manual:
                line.valuation_id.message_post(body=self.env._(
                    '%(partida)s: valorización cerrada %(closed)s (%(pct)s %% acumulado); por '
                    'alcance %(scope)s (%(rule)s %%). Motivo: %(reason)s',
                    partida=line.sale_line_id._construction_line_label(),
                    closed=round(amount, 2), pct=line.pct_manual,
                    scope=round(line.amount_delivered, 2), rule=round(line.pct_rule, 2),
                    reason=line.manual_reason))
        return res

    def _construction_check_closed_range(self, amount):
        """CR-131, punto 3: la valorización cerrada acumulada va de lo cerrado
        en las valorizaciones anteriores hasta el presupuesto de la línea."""
        self.ensure_one()
        currency = self.currency_id
        low, high = sorted((0.0, self.price - self.confirmed_before))
        if currency.compare_amounts(amount, low) < 0 or currency.compare_amounts(amount, high) > 0:
            raise ValidationError(self.env._(
                '%(line)s: la valorización cerrada acumulada va de lo cerrado antes (%(before)s) '
                'al presupuesto de la línea (%(budget)s).',
                line=self.sale_line_id._construction_line_label(),
                before=round(self.confirmed_before, 2), budget=round(self.price, 2)))

    @api.depends('price', 'confirmed_before', 'amount_delivered', 'amount_confirmed')
    def _compute_progress(self):
        for line in self:
            price = line.price
            if not price:
                line.progress_prev = line.progress_period = 0.0
                line.progress_cumulative = line.progress_confirmed = 0.0
                continue
            line.progress_prev = line.confirmed_before / price
            line.progress_period = line.amount_delivered / price
            line.progress_cumulative = (line.confirmed_before + line.amount_delivered) / price
            line.progress_confirmed = (line.confirmed_before + line.amount_confirmed) / price

    @api.depends('amount_delivered', 'amount_confirmed', 'price', 'amortization_before',
                 'confirmed_before', 'valuation_id.guarantee_pct',
                 'valuation_id.advance_amortization_pct',
                 'valuation_id.project_id.construction_advance_pct',
                 'valuation_id.contract_id.advance_pct', 'sale_line_id.construction_change_ids')
    def _compute_amounts(self):
        # CR-207: el adelanto se entregó sobre el contrato; un cambio de obra
        # no lo amortiza.
        change_lines = self.valuation_id._construction_change_valuation_lines()
        for line in self:
            currency = line.currency_id
            valuation = line.valuation_id
            confirmed = line.amount_confirmed
            line.amount_pending = line.amount_delivered - confirmed
            line.amount_difference = confirmed - line.amount_delivered
            line.amount_scope_cumulative = line.confirmed_before + line.amount_delivered
            line.amount_closed_cumulative = line.confirmed_before + confirmed
            line.amount_balance = line.price - line.confirmed_before - confirmed
            guarantee = confirmed * valuation.guarantee_pct / 100.0
            advance = line.price * valuation._construction_advance_pct() / 100.0
            amortization = min(confirmed * valuation.advance_amortization_pct / 100.0,
                               max(advance - line.amortization_before, 0.0))
            if currency:
                guarantee, amortization = currency.round(guarantee), currency.round(amortization)
            if line.amortization_locked:
                amortization = line.amount_amortization
            elif line in change_lines:
                amortization = 0.0
            line.amount_guarantee = guarantee
            line.amount_amortization = amortization
            line.amount_net = confirmed - guarantee - amortization

    @api.depends('sale_line_id', 'amount_confirmed', 'confirmed_before')
    def _compute_invoiced(self):
        # sudo: el registro de lo facturado se lee para la cuenta de la línea;
        # quien prepara la valorización no siempre ve contabilidad.
        Invoiced = self.env['construction.valuation.invoiced'].sudo()
        rows = Invoiced.search([('sale_line_id', 'in', self.sale_line_id.ids),
                                ('invoice_id.state', '=', 'posted')]) if self.sale_line_id \
            else Invoiced
        for line in self:
            mine = rows.filtered(lambda r, l=line: r.sale_line_id == l.sale_line_id)
            line.amount_invoiced = line.currency_id.round(
                sum(row.amount * row._net_factor() for row in mine)) if line.currency_id \
                else sum(row.amount * row._net_factor() for row in mine)
            line.amount_to_invoice = line.amount_closed_cumulative - line.amount_invoiced

    @api.constrains('amount_confirmed', 'price', 'confirmed_before')
    def _check_confirmed(self):
        for line in self:
            line._construction_check_closed_range(line.amount_confirmed)


class ConstructionValuationMilestone(models.Model):
    """Hito valorizado: lo que una valorización cobra de un hito de unidad."""
    _name = 'construction.valuation.milestone'
    _description = 'Hito de la valorización'
    _order = 'valuation_id, milestone_id'

    valuation_id = fields.Many2one(
        'construction.valuation', string='Valorización', required=True, ondelete='cascade',
        index=True)
    company_id = fields.Many2one(related='valuation_id.company_id', store=True, index=True)
    currency_id = fields.Many2one(related='milestone_id.currency_id', string='Moneda')
    milestone_id = fields.Many2one(
        'construction.unit.milestone', string='Hito', required=True, index=True)
    task_id = fields.Many2one(related='milestone_id.task_id', string='Unidad', store=True)
    template_line_id = fields.Many2one(
        related='milestone_id.template_line_id', string='Hito de cobro', store=True)
    pct_before = fields.Float(string='Cobrado antes %', digits=(16, 2))
    pct_now = fields.Float(string='Avance al corte %', digits=(16, 2))
    amount = fields.Monetary(string='Monto del periodo', currency_field='currency_id')


class ConstructionValuationInvoiced(models.Model):
    """Lo facturado por partida en cada factura (paquete 1.17, M117-25): con una línea
    por valorización, la factura no tiene vínculo con las líneas de venta."""
    _name = 'construction.valuation.invoiced'
    _description = 'Facturado por partida de la valorización'

    valuation_id = fields.Many2one('construction.valuation', required=True, index=True,
                                   ondelete='cascade')
    company_id = fields.Many2one(related='valuation_id.company_id', store=True, index=True)
    invoice_id = fields.Many2one('account.move', required=True, index=True, ondelete='cascade')
    sale_line_id = fields.Many2one('sale.order.line', string='Partida', required=True, index=True,
                                   ondelete='cascade')
    qty = fields.Float(string='Cantidad', digits='Product Unit',
                       help='Metrado del periodo en la unidad de la línea de la venta (paquete 17, '
                            'CR-130: cantidad de la venta × importe facturado ÷ precio de la línea).')
    amount = fields.Float(string='Importe', digits='Product Price',
                          help='En la moneda de la valorización.')

    @api.model_create_multi
    def create(self, vals_list):
        rows = super().create(vals_list)
        # Paquete 17, CR-130, punto 9: lo facturado de la línea de la venta se
        # calcula con este registro.
        rows.sale_line_id.modified(['invoice_lines'])
        return rows

    def _net_factor(self):
        """Lo que sigue facturado: 0 con la factura cancelada; una nota de crédito
        resta en proporción."""
        self.ensure_one()
        invoice = self.invoice_id
        if invoice.state == 'cancel':
            return 0.0
        refunds = invoice.reversal_move_ids.filtered(lambda move: move.state != 'cancel')
        if not refunds or not invoice.amount_untaxed:
            return 1.0
        return max(1.0 - sum(refunds.mapped('amount_untaxed')) / invoice.amount_untaxed, 0.0)

    @api.model
    def _recorded_qty(self, sale_line):
        rows = self.search([('sale_line_id', '=', sale_line.id)])
        return sum(row.qty * row._net_factor() for row in rows)
