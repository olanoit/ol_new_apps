# -*- coding: utf-8 -*-
"""Valorización con el cliente (P-20, fase 10): las entregas semanales
confirmadas hasta un corte, valorizadas por partida; se envía al cliente,
recibe sus observaciones y su conformidad (fecha, nombre, cargo y documento)
y se factura lo confirmado desde la orden de venta del contrato. Lo no
confirmado queda por valorizar para la siguiente."""
import base64
from string import Formatter

from markupsafe import Markup

from odoo import Command, api, fields, models
from odoo.exceptions import UserError, ValidationError
from odoo.tools import float_round
from odoo.tools.misc import formatLang

from odoo.addons.al_construction_planner.models.common import PROJECT_HEAD_GROUPS

# Tope del ajuste de redondeo entre la valorización y su factura (CR-01): el
# precio por partida se redondea hacia abajo para no pasar lo confirmado.
MAX_INVOICE_ROUNDING = 1.0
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
    _inherit = ['mail.thread', 'mail.activity.mixin']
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
    currency_id = fields.Many2one(related='company_id.currency_id', string='Moneda', store=True)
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
                 'project_id.construction_collection_days')
    def _compute_planned_dates(self):
        for valuation in self:
            if not valuation.cutoff_date or not valuation.project_id:
                valuation.planned_submit_date = valuation.planned_confirm_date = False
                valuation.planned_invoice_date = valuation.planned_collection_date = False
                continue
            dates = valuation.project_id._construction_income_dates(valuation.cutoff_date)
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
        currency = project.company_id.currency_id or self.env.company.currency_id
        values = []
        for sale_line in project._construction_partida_lines():
            if sale_line not in delivered:
                continue
            price = sale_line._construction_price(cutoff)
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
        valuation = self.create({
            'project_id': project.id,
            'sale_order_id': project.construction_sale_order_id.id,
            'cutoff_date': cutoff,
            'guarantee_pct': project.construction_guarantee_pct,
            'advance_amortization_pct': project.construction_advance_amortization_pct,
            'line_ids': [Command.create(vals) for vals in self._get_line_values(
                project, deliveries, cutoff)],
        })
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
        currency = contract.company_id.currency_id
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
            price = sale_line._construction_price(cutoff)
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
        lo planificado y el avance valorizado."""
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
            valuation.line_ids = [Command.clear()] + [
                Command.create(vals) for vals in self._get_line_values(
                    valuation.project_id, deliveries, valuation.cutoff_date, exclude=valuation)]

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
        return self.contract_id.advance_pct if self.contract_id \
            else self.project_id.construction_advance_pct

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
            report_sudo = self.env.ref(
                'al_construction_planner_sale.action_report_construction_valuation').sudo()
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
        # sudo: «Confirmada» la escribe el sistema con la conformidad que
        # registra el asistente (fecha, nombre, cargo y adjuntos).
        self.sudo().write(dict(values, state='confirmed'))
        # sudo: la conformidad la registra Proyectos o Finanzas, que no
        # editan entregas; el paso a Valorizada es efecto del sistema.
        self.delivery_ids.sudo().write({'state': 'valued'})
        self._construction_bill_milestones()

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
    def _construction_check_invoice_balance(self):
        """La factura de la valorización no puede superar lo confirmado por
        el cliente en ninguna partida (gancho de la fase 7, §6.4)."""
        for valuation in self:
            company = valuation.company_id
            moves = self.env['account.move'].search([
                ('construction_valuation_id', '=', valuation.id), ('state', '!=', 'cancel')])
            errors = []
            # M117-25: una factura sin vínculo con las partidas (una línea por
            # valorización) se compara en su total: no hay línea por partida.
            single = moves.filtered(lambda move: not move.invoice_line_ids.filtered('sale_line_ids'))
            product = company.construction_invoice_product_id
            for move in single:
                billed = sum(move.invoice_line_ids.filtered(
                    lambda ml: product and ml.product_id == product).mapped('price_subtotal'))
                billed = move.currency_id._convert(
                    billed, company.currency_id, company,
                    move.invoice_date or move.date or fields.Date.context_today(self))
                if valuation.currency_id.compare_amounts(
                        billed, sum(valuation.line_ids.mapped('amount_confirmed'))
                        + MAX_INVOICE_ROUNDING) > 0:
                    errors.append(self.env._(
                        '%(invoice)s: facturado %(invoiced)s, confirmado %(confirmed)s',
                        invoice=move.display_name, invoiced=round(billed, 2),
                        confirmed=round(sum(valuation.line_ids.mapped('amount_confirmed')), 2)))
            for line in valuation.line_ids:
                invoiced = 0.0
                for move_line in (moves - single).invoice_line_ids.filtered(
                        lambda ml, s=line.sale_line_id: s in ml.sale_line_ids):
                    move = move_line.move_id
                    sign = -1 if move.move_type == 'out_refund' else 1
                    invoiced += sign * move.currency_id._convert(
                        move_line.price_subtotal, company.currency_id, company,
                        move.invoice_date or move.date or fields.Date.context_today(self))
                # Con signo: el descuento valorizado es negativo (CR-12) y no
                # puede facturarse por más de lo confirmado en valor absoluto.
                sign = -1 if line.amount_confirmed < 0 else 1
                if valuation.currency_id.compare_amounts(
                        sign * invoiced, sign * line.amount_confirmed) > 0:
                    errors.append(self.env._(
                        '%(partida)s: facturado %(invoiced)s, confirmado %(confirmed)s',
                        partida=line.sale_line_id._construction_line_label(),
                        invoiced=round(invoiced, 2), confirmed=round(line.amount_confirmed, 2)))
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
            elif valuation.state == 'invoiced' and not posted:
                valuation.sudo().state = 'confirmed'

    def _prepare_invoice_lines(self, invoice_date):
        """Una línea por partida con la cantidad entregada de la OV al %
        acumulado confirmado (OV por partida con cantidad 1, D23) menos lo ya
        facturado, por el monto confirmado. Con la precisión de la unidad (2
        decimales en la base del cliente) la cantidad se redondea y, si
        cantidad × precio no da lo confirmado, el precio unitario se ajusta
        hacia abajo para no superarlo."""
        self.ensure_one()
        order = self.sale_order_id
        company = self.company_id
        vals_list = []
        delivered = {}
        recorded = []
        # Con signo: el descuento valorizado en proporción es negativo (CR-12).
        # Por avance de la partida la línea se cobra por porcentaje (CR-01): la
        # cantidad lleva la precisión de la cantidad, no el redondeo de su
        # unidad (una línea de 1 «Unidad» al 49.08 %).
        by_progress = self._construction_valued_by_progress()
        qty_digits = self.env['decimal.precision'].precision_get('Product Unit')
        for line in self.line_ids.filtered(lambda l: not l.currency_id.is_zero(l.amount_confirmed)):
            sale_line = line.sale_line_id
            uom = sale_line.product_uom_id
            if by_progress:
                # La parte del periodo, sin depender de lo ya facturado (una
                # valorización facturada directo puede haber usado otra cantidad).
                cumulative = float_round(sale_line.product_uom_qty * line.progress_confirmed,
                                         precision_digits=qty_digits)
                quantity = float_round(
                    sale_line.product_uom_qty * line.amount_confirmed / line.price
                    if line.price else 0.0, precision_digits=qty_digits)
            else:
                cumulative = uom.round(sale_line.product_uom_qty * line.progress_confirmed)
                quantity = uom.round(cumulative - self.env[
                    'construction.valuation.invoiced'].sudo()._recorded_qty(sale_line))
            if quantity <= 0:
                raise UserError(self.env._(
                    '%(partida)s: el %% acumulado confirmado (%(pct)s %%) no alcanza una unidad '
                    'facturable con la precisión de la cantidad. Suba la precisión de «Product '
                    'Unit» o facture junto con la siguiente valorización.',
                    partida=sale_line._construction_line_label(),
                    pct=round(line.progress_confirmed * 100, 2)))
            amount = company.currency_id._convert(
                line.amount_confirmed, order.currency_id, company, invoice_date)
            vals = sale_line._prepare_invoice_line(quantity=quantity)
            price = sale_line.price_unit * (1 - (sale_line.discount or 0.0) / 100.0)
            if order.currency_id.compare_amounts(price * quantity, amount):
                digits = self.env['decimal.precision'].precision_get('Product Price')
                vals.update({
                    'price_unit': float_round(amount / quantity, precision_digits=digits,
                                              rounding_method='DOWN'),
                    'discount': 0.0,
                })
            vals['name'] = self.env._(
                '%(name)s\nValorización %(number)s: %(period)s %% del periodo, %(cumulative)s %% '
                'acumulado', name=sale_line.name, number=self.sequence_number,
                period=round(line.progress_period * 100, 2),
                cumulative=round(line.progress_confirmed * 100, 2))
            if line.is_manual:
                vals['name'] += self.env._(
                    ' (manual: %(pct)s %% escrito por %(user)s; motivo: %(reason)s)',
                    pct=round(line.pct_manual, 2), user=line.manual_user_id.name,
                    reason=line.manual_reason)
            vals_list.append(vals)
            delivered[sale_line] = cumulative
            recorded.append({'sale_line': sale_line, 'qty': quantity, 'amount': line.amount_confirmed,
                             'converted': amount})
        self.env.context.get('construction_invoice_recorded', []).extend(recorded)
        if self._construction_invoice_form() == 'single':
            vals_list = self._construction_single_lines(recorded, invoice_date)
        for field, account, label in (
                ('amount_guarantee', company.construction_guarantee_account_id,
                 self.env._('Fondo de garantía retenido (%s %%)', round(self.guarantee_pct, 2))),
                ('amount_amortization', company.construction_advance_account_id,
                 self.env._('Amortización del adelanto'))):
            if account and not self.currency_id.is_zero(self[field]):
                vals_list.append({
                    'display_type': 'product',
                    'name': '%s · %s' % (label, self.name),
                    'account_id': account.id,
                    'quantity': 1.0,
                    'price_unit': -company.currency_id._convert(
                        self[field], order.currency_id, company, invoice_date),
                    'tax_ids': [Command.clear()],
                })
        return vals_list, delivered

    # ------------------------------------------------------------------
    # M117-25: forma de la factura
    # ------------------------------------------------------------------
    def _construction_invoice_form(self):
        self.ensure_one()
        return self.contract_id.invoice_form or self.company_id.construction_invoice_form \
            or 'by_partida'

    def _construction_invoice_text(self):
        """El texto de la línea, con la plantilla de la compañía. Un dato vacío
        impide crear la factura y dice dónde se llena."""
        self.ensure_one()
        company = self.company_id
        template = company.construction_invoice_text or DEFAULT_INVOICE_TEXT
        symbol = company.currency_id.symbol or ''
        values = {
            'numero': ('%s' % self.sequence_number, False),
            'obra': (self.project_id.name or '', False),
            'os': (self.contract_id.client_order_ref or '', self.env._(
                'Falta la O.S. del cliente: llénela en el contrato %s.',
                self.contract_id.display_name or '')),
            'fondo': (formatLang(self.env, self.amount_guarantee), False),
            'amortizacion': (formatLang(self.env, self.amount_amortization), False),
        }
        for _literal, field, _spec, _conv in Formatter().parse(template):
            if field is None:
                continue
            if field not in values:
                raise UserError(self.env._(
                    'La plantilla del texto de la factura usa {%(field)s}, que no existe. Se '
                    'corrige en Ajustes › Planificación de obra.', field=field))
            value, message = values[field]
            if not value:
                raise UserError(message or self.env._('Falta el dato {%s} de la factura.', field))
            template = template.replace('{%s}' % field, value)
        # Sin cuentas, los dos montos van en el texto.
        extras = []
        for field, account, label in (
                ('amount_guarantee', company.construction_guarantee_account_id,
                 self.env._('Fondo de garantía')),
                ('amount_amortization', company.construction_advance_account_id,
                 self.env._('Amortización del adelanto'))):
            if not account and not self.currency_id.is_zero(self[field]):
                extras.append('%s %s %s' % (label, symbol, formatLang(self.env, self[field])))
        return ' · '.join([template] + extras)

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
        text = self._construction_invoice_text()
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
            lines.append({
                'display_type': 'product', 'product_id': product.id, 'name': text, 'quantity': 1.0,
                'price_unit': total, 'tax_ids': [Command.set(list(taxes))],
                'analytic_distribution': distribution or False,
            })
        return lines

    def _construction_annex_detail(self):
        """Detalle del avance por los niveles de la obra: cada vertical agrega lo suyo."""
        self.ensure_one()
        return [{'level': line.task_id.display_name, 'detail': '', 'pct': line.pct_now,
                 'amount': line.amount} for line in self.milestone_line_ids]

    def _construction_attach_annex(self, invoice):
        """El anexo de la valorización, junto a la factura, en las dos formas."""
        report = self.env.ref('al_construction_planner_sale.action_report_construction_valuation')
        pdf, _kind = self.env['ir.actions.report'].sudo()._render_qweb_pdf(report, self.ids)
        self.env['ir.attachment'].create({
            'name': 'Anexo_%s.pdf' % (self.name or '').replace('/', '_'),
            'datas': base64.b64encode(pdf), 'res_model': invoice._name, 'res_id': invoice.id,
            'mimetype': 'application/pdf'})

    def action_open_invoice_preview(self):
        """Vista previa antes de crear la factura: un dato que falta se descubre aquí."""
        self.ensure_one()
        wizard = self.env['construction.valuation.invoice.wizard'].create({'valuation_id': self.id})
        return {'type': 'ir.actions.act_window', 'res_model': wizard._name, 'res_id': wizard.id,
                'name': self.env._('Crear factura'), 'view_mode': 'form',
                'views': [(False, 'form')], 'target': 'new'}

    def action_create_invoice(self):
        """Factura lo confirmado desde la OV del contrato (Administración y
        Finanzas): la factura guarda la valorización y la línea de la OV
        queda con la cantidad entregada al % acumulado confirmado."""
        self._check_group('al_construction_planner.group_planner_revenue', self.env._(
            'Factura la valorización Administración y Finanzas (grupo Planificación de obra: '
            'ingresos).'))
        self.ensure_one()
        self._check_state(('confirmed',))
        if self.invoice_id and self.invoice_id.state != 'cancel':
            raise UserError(self.env._('La valorización %s ya tiene factura.', self.display_name))
        self._construction_check_invoice_balance()
        order = self.sale_order_id.with_company(self.company_id)
        today = fields.Date.context_today(self)
        recorded = []
        lines, delivered = self.with_context(
            construction_invoice_recorded=recorded)._prepare_invoice_lines(today)
        if not lines:
            raise UserError(self.env._('No hay montos confirmados que facturar.'))
        vals = order._prepare_invoice()
        vals.update({
            'construction_valuation_id': self.id,
            'ref': self.name,
            'invoice_origin': '%s, %s' % (order.name, self.name),
            'invoice_line_ids': [Command.create(line) for line in lines],
        })
        invoice = self.env['account.move'].with_company(self.company_id).with_context(
            default_move_type='out_invoice').create(vals)
        self._construction_invoice_rounding(invoice, today)
        for sale_line, qty in delivered.items():
            if sale_line.qty_delivered_method == 'manual':
                sale_line.qty_delivered = qty
        self.invoice_id = invoice
        self.env['construction.valuation.invoiced'].sudo().create([{
            'valuation_id': self.id, 'invoice_id': invoice.id,
            'sale_line_id': row['sale_line'].id, 'qty': row['qty'], 'amount': row['amount'],
        } for row in recorded])
        self._construction_check_invoice_balance()
        self._construction_attach_annex(invoice)
        self.message_post(body=Markup(self.env._('Factura creada: %s')) % invoice._get_html_link())
        return self.action_view_invoice()

    def _construction_invoice_expected(self, invoice_date):
        """Base que debe tener la factura: lo confirmado por partida menos el
        fondo de garantía y la amortización que van en la factura."""
        self.ensure_one()
        company = self.company_id
        currency = self.sale_order_id.currency_id

        def convert(amount):
            return company.currency_id._convert(amount, currency, company, invoice_date)
        expected = sum(convert(line.amount_confirmed) for line in self.line_ids)
        for field, account in (('amount_guarantee', company.construction_guarantee_account_id),
                               ('amount_amortization', company.construction_advance_account_id)):
            if account and not self.currency_id.is_zero(self[field]):
                expected -= convert(self[field])
        return currency.round(expected)

    def _construction_invoice_rounding(self, invoice, invoice_date):
        """La factura suma lo mismo que la valorización (CR-01): el precio de
        cada partida se ajusta hacia abajo para no pasar lo confirmado y el
        redondeo global de impuestos suma sin redondear; la diferencia va en
        una línea de ajuste sin partida."""
        self.ensure_one()
        currency = invoice.currency_id
        # Contra la base sin redondear (cantidad × precio): así cuadran también
        # el IGV y el total.
        lines = invoice.invoice_line_ids.filtered(lambda l: l.display_type == 'product')
        digits = self.env['decimal.precision'].precision_get('Product Price')
        raw = sum(line.quantity * line.price_unit * (1 - (line.discount or 0.0) / 100.0)
                  for line in lines)
        diff = float_round(self._construction_invoice_expected(invoice_date) - raw,
                           precision_digits=digits)
        if not diff:
            return
        if currency.compare_amounts(abs(diff), MAX_INVOICE_ROUNDING) > 0:
            self.message_post(body=self.env._(
                'La factura %(invoice)s difiere en %(diff)s de la valorización: pasa el ajuste de '
                'redondeo permitido y se revisa a mano.', invoice=invoice.display_name, diff=diff))
            return
        if self._construction_invoice_form() == 'single':
            # M117-25: en la forma de una línea, el ajuste va en esa línea.
            main = lines.filtered(lambda line: line.price_unit > 0)[:1]
            main.price_unit = main.price_unit + diff
            return
        main = invoice.invoice_line_ids.filtered('sale_line_ids')[:1]
        invoice.write({'invoice_line_ids': [Command.create({
            'display_type': 'product',
            'name': self.env._('Ajuste de redondeo (%s)', self.name),
            'account_id': main.account_id.id,
            'quantity': 1.0,
            'price_unit': diff,
            'tax_ids': [Command.set(main.tax_ids.ids)],
            'analytic_distribution': main.analytic_distribution,
        })]})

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
    amount_delivered = fields.Monetary(string='Entregado')
    amount_confirmed = fields.Monetary(string='Confirmado')
    amount_pending = fields.Monetary(
        string='Por valorizar', compute='_compute_amounts', store=True)
    amount_amortization = fields.Monetary(
        string='Amortización del adelanto', compute='_compute_amounts', store=True)
    amount_guarantee = fields.Monetary(
        string='Fondo de garantía', compute='_compute_amounts', store=True)
    amount_net = fields.Monetary(string='Neto', compute='_compute_amounts', store=True)
    # Porcentaje arbitrario (v1.8, M18-09): la línea propone el % de su regla
    # (avance de la partida o hitos por unidad) y admite escribir otro, con
    # motivo, marcado como manual con quién y cuándo.
    pct_rule = fields.Float(
        string='% de la regla', digits=(16, 2), readonly=True,
        help='Avance acumulado que propone la regla de la vertical al preparar la valorización.')
    pct_manual = fields.Float(
        string='% escrito', digits=(16, 2),
        help='Avance acumulado escrito a mano en lugar del de la regla; pide motivo.')
    manual_reason = fields.Text(string='Motivo del porcentaje')
    is_manual = fields.Boolean(string='Manual', readonly=True)
    manual_user_id = fields.Many2one('res.users', string='Escrito por', readonly=True)
    manual_date = fields.Datetime(string='Escrito el', readonly=True)

    @api.model_create_multi
    def create(self, vals_list):
        lines = super().create(vals_list)
        for line in lines.filtered(lambda l: not l.pct_rule and l.price):
            line.pct_rule = round((line.confirmed_before + line.amount_delivered)
                                  / line.price * 100, 2)
        return lines

    def write(self, vals):
        # Lo confirmado por el cliente no cambia después de la conformidad.
        if 'amount_confirmed' in vals and not self.env.su and any(
                line.state not in ('draft', 'sent', 'observed') for line in self):
            raise UserError(self.env._(
                'Lo confirmado por el cliente ya no se cambia: la valorización está confirmada.'))
        if 'pct_manual' not in vals:
            return super().write(vals)
        if any(line.state != 'draft' for line in self):
            raise UserError(self.env._('El porcentaje se escribe con la valorización en borrador.'))
        pct = vals['pct_manual']
        if pct and not (vals.get('manual_reason') or all(line.manual_reason for line in self)):
            raise UserError(self.env._('Un porcentaje escrito a mano pide su motivo.'))
        res = super().write(dict(vals, is_manual=bool(pct),
                                 manual_user_id=self.env.user.id if pct else False,
                                 manual_date=fields.Datetime.now() if pct else False))
        for line in self:
            target = pct if pct else line.pct_rule
            amount = line.currency_id.round(line.price * target / 100.0 - line.confirmed_before)
            if amount < 0:
                raise UserError(self.env._(
                    '%s: el porcentaje es menor que lo ya confirmado al cliente.',
                    line.sale_line_id._construction_line_label()))
            super(ConstructionValuationLine, line).write({
                'amount_delivered': amount, 'amount_confirmed': amount,
                'progress_delivered': target / 100.0})
            if pct:
                line.valuation_id.message_post(body=self.env._(
                    '%(partida)s: %(pct)s %% escrito a mano (la regla proponía %(rule)s %%). '
                    'Motivo: %(reason)s', partida=line.sale_line_id._construction_line_label(),
                    pct=round(pct, 2), rule=round(line.pct_rule, 2), reason=line.manual_reason))
        return res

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
                 'valuation_id.guarantee_pct', 'valuation_id.advance_amortization_pct',
                 'valuation_id.project_id.construction_advance_pct',
                 'valuation_id.contract_id.advance_pct')
    def _compute_amounts(self):
        for line in self:
            currency = line.currency_id
            valuation = line.valuation_id
            confirmed = line.amount_confirmed
            line.amount_pending = line.amount_delivered - confirmed
            guarantee = confirmed * valuation.guarantee_pct / 100.0
            advance = line.price * valuation._construction_advance_pct() / 100.0
            amortization = min(confirmed * valuation.advance_amortization_pct / 100.0,
                               max(advance - line.amortization_before, 0.0))
            if currency:
                guarantee, amortization = currency.round(guarantee), currency.round(amortization)
            line.amount_guarantee = guarantee
            line.amount_amortization = amortization
            line.amount_net = confirmed - guarantee - amortization

    @api.constrains('amount_confirmed', 'amount_delivered')
    def _check_confirmed(self):
        for line in self:
            low, high = sorted((0.0, line.amount_delivered))
            currency = line.currency_id
            if currency.compare_amounts(line.amount_confirmed, low) < 0 or \
                    currency.compare_amounts(line.amount_confirmed, high) > 0:
                raise ValidationError(self.env._(
                    '%s: lo confirmado va de cero a lo entregado.',
                    line.sale_line_id._construction_line_label()))


class ConstructionValuationMilestone(models.Model):
    """Hito valorizado: lo que una valorización cobra de un hito de unidad."""
    _name = 'construction.valuation.milestone'
    _description = 'Hito de la valorización'
    _check_company_auto = True
    _order = 'valuation_id, milestone_id'

    valuation_id = fields.Many2one(
        'construction.valuation', string='Valorización', required=True, ondelete='cascade',
        index=True,
        check_company=True)
    company_id = fields.Many2one(related='valuation_id.company_id', store=True, index=True)
    currency_id = fields.Many2one(related='milestone_id.currency_id', string='Moneda')
    milestone_id = fields.Many2one(
        'construction.unit.milestone', string='Hito', required=True, index=True,
        check_company=True)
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
    qty = fields.Float(string='Cantidad', digits='Product Unit')
    amount = fields.Float(string='Importe', digits='Product Price',
                          help='En la moneda de la compañía.')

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
