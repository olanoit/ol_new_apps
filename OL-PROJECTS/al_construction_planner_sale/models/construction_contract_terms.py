# -*- coding: utf-8 -*-
"""Condiciones de cobro y fechas de corte del contrato de obra (paquete 29 de
CREVAL, CR-210 y CR-211).

El contrato manda: la previsión, el Cronograma valorizado, las metas, la
ficha, la cartera y el próximo hito leen las condiciones de
``_construction_collection_terms``, que dice de dónde salen. No se copian a la
obra: los valores de la obra se conservan y se usan sin contrato, con varios
contratos o con hitos por unidad."""
import calendar
from datetime import date, timedelta

from dateutil.relativedelta import relativedelta
from markupsafe import Markup

from odoo import Command, api, fields, models
from odoo.exceptions import ValidationError
from odoo.tools.misc import format_date

#: Datos del contrato de los que sale la previsión de la obra.
FORECAST_TERMS = frozenset({
    'state', 'project_id', 'sale_order_id', 'advance_pct', 'guarantee_pct',
    'guarantee_return_days', 'collection_days', 'valuation_frequency', 'valuation_weeks',
    'valuation_day', 'valuation_first_day', 'valuation_second_day', 'valuation_date_ids'})
#: Fechas que muestra «Próximos cortes».
NEXT_CUTOFFS = 6
#: Tope de cortes de una obra (diez años por semana).
MAX_CUTOFFS = 520


class ConstructionContractCutoff(models.Model):
    """Fecha de corte del contrato que valoriza en «Fechas fijas»."""
    _name = 'construction.contract.cutoff'
    _description = 'Corte de valorización del contrato'
    _order = 'contract_id, date'
    _check_company_auto = True

    contract_id = fields.Many2one(
        'construction.contract', string='Contrato', required=True, ondelete='cascade', index=True,
        check_company=True)
    company_id = fields.Many2one(related='contract_id.company_id', store=True, index=True)
    date = fields.Date(string='Corte', required=True)

    _date_unique = models.Constraint(
        'UNIQUE(contract_id, date)', 'El contrato ya tiene ese corte de valorización.')


class ConstructionContract(models.Model):
    _inherit = 'construction.contract'

    valuation_weeks = fields.Integer(
        string='Número de semanas', tracking=True,
        default=lambda self: max(self.env.company.construction_valuation_every, 1))
    valuation_day = fields.Integer(
        string='Día de corte', default=31, tracking=True,
        help='Día del mes, de 1 a 31. Si el mes tiene menos días, el último.')
    valuation_first_day = fields.Integer(
        string='Primer corte, día del mes', default=15, tracking=True,
        help='Día del mes, de 1 a 31. Si el mes tiene menos días, el último.')
    valuation_second_day = fields.Integer(
        string='Segundo corte, día del mes', default=31, tracking=True,
        help='Mayor que el primero. Si el mes tiene menos días, el último.')
    valuation_date_ids = fields.One2many(
        'construction.contract.cutoff', 'contract_id', string='Fechas de corte', copy=True)
    next_cutoffs = fields.Char(
        string='Próximos cortes', compute='_compute_next_cutoffs', compute_sudo=True)
    cutoff_warning = fields.Char(compute='_compute_next_cutoffs', compute_sudo=True)

    # ------------------------------------------------------------------
    # Contrato nuevo y cambios
    # ------------------------------------------------------------------
    @api.model
    def _construction_company_terms(self, vals):
        """CR-210, punto 6: adelanto, fondo y frecuencia por defecto de la
        compañía de la obra. El plazo de cobro, el de las condiciones de pago
        de la venta o, si no tiene, el de la compañía."""
        # sudo: solo se leen la compañía de la obra, sus fechas fijas y las
        # condiciones de pago; quien crea el contrato puede no ver Ventas.
        project_sudo = self.env['project.project'].sudo().browse(vals.get('project_id') or [])
        order_sudo = self.env['sale.order'].sudo().browse(vals.get('sale_order_id') or [])
        company = project_sudo.company_id \
            or self.env['res.company'].browse(vals.get('company_id') or []) or self.env.company
        company = company.sudo()
        terms = {
            'advance_pct': company.construction_advance_pct,
            'guarantee_pct': company.construction_guarantee_pct,
            'collection_days': self._construction_payment_term_days(order_sudo.payment_term_id)
            if order_sudo.payment_term_id else max(company.construction_collection_days, 1),
            'valuation_weeks': max(company.construction_valuation_every, 1),
        }
        if 'valuation_frequency' not in vals:
            terms['valuation_frequency'] = 'dates' \
                if company.construction_valuation_unit == 'dates' else 'weeks'
            dates = project_sudo.construction_valuation_cutoff_ids.mapped('date')
            if terms['valuation_frequency'] == 'dates' and dates:
                terms['valuation_date_ids'] = [Command.create({'date': day}) for day in dates]
        return terms

    @api.onchange('sale_order_id')
    def _onchange_sale_order_collection_days(self):
        if self.sale_order_id.payment_term_id and not self._origin:
            self.collection_days = self._construction_payment_term_days(
                self.sale_order_id.payment_term_id)

    @api.model_create_multi
    def create(self, vals_list):
        contracts = super().create(vals_list)
        contracts.project_id._construction_mark_indicators_stale()
        return contracts

    def write(self, vals):
        changed = FORECAST_TERMS.intersection(vals)
        projects = self.project_id if changed else self.env['project.project']
        res = super().write(vals)
        if changed:
            # CR-210, punto 8: los indicadores guardados se recalculan.
            (projects | self.project_id)._construction_mark_indicators_stale()
        return res

    @api.constrains('valuation_weeks', 'valuation_day', 'valuation_first_day',
                    'valuation_second_day')
    def _check_valuation_days(self):
        for contract in self:
            if contract.valuation_weeks < 1:
                raise ValidationError(self.env._('El número de semanas entre cortes es 1 o más.'))
            for name in ('valuation_day', 'valuation_first_day', 'valuation_second_day'):
                if not 1 <= contract[name] <= 31:
                    raise ValidationError(self.env._(
                        '«%(field)s» va de 1 a 31: se escribió %(day)s. Con 31 se toma el último '
                        'día de cada mes.', field=contract._fields[name]._description_string(
                            self.env), day=contract[name]))
            if contract.valuation_second_day <= contract.valuation_first_day:
                raise ValidationError(self.env._(
                    'El segundo corte del mes (día %(second)s) debe ser mayor que el primero (día '
                    '%(first)s).', second=contract.valuation_second_day,
                    first=contract.valuation_first_day))

    # ------------------------------------------------------------------
    # Cortes (CR-211)
    # ------------------------------------------------------------------
    def _construction_cutoffs(self):
        """Cortes del contrato, ordenados: desde el primero igual o posterior
        al inicio de la obra hasta el que cubre su fin."""
        self.ensure_one()
        if self.valuation_frequency == 'dates':
            return sorted(day for day in self.valuation_date_ids.mapped('date') if day)
        project = self.project_id
        if not project:
            return []
        if self.valuation_frequency == 'weeks':
            return project._construction_week_cutoffs(self.valuation_weeks)
        start, end = project._construction_income_period()
        if not start or not end or end < start:
            return []
        cutoffs = []
        for cutoff in self._construction_calendar_cutoffs(start):
            cutoffs.append(cutoff)
            if cutoff >= end or len(cutoffs) > MAX_CUTOFFS:
                return cutoffs

    def _construction_calendar_cutoffs(self, start):
        """Los días de corte desde ``start``, sin fin: por semana, el último de
        la semana de la obra; por mes, los días del mes del contrato."""
        self.ensure_one()
        if self.valuation_frequency == 'weekly':
            cutoff = self.project_id._construction_period(start)[1]
            while True:
                yield cutoff
                cutoff += timedelta(days=7)
        days = (self.valuation_first_day, self.valuation_second_day) \
            if self.valuation_frequency == 'biweekly' else (self.valuation_day,)
        month = start.replace(day=1)
        while True:
            last = calendar.monthrange(month.year, month.month)[1]
            # Con dos días que caen en el último del mes, un solo corte.
            for day in sorted({min(max(day, 1), last) for day in days}):
                cutoff = date(month.year, month.month, day)
                if cutoff >= start:
                    yield cutoff
            month += relativedelta(months=1)

    def _construction_frequency_label(self):
        """La frecuencia con su día de corte, para la obra."""
        self.ensure_one()

        def day_label(day):
            return self.env._('el último día del mes') if day == 31 else self.env._('el %s', day)

        if self.valuation_frequency == 'weeks':
            return self.env._('Cada %s semanas', self.valuation_weeks) \
                if self.valuation_weeks > 1 else self.env._('Cada semana')
        if self.valuation_frequency == 'biweekly':
            return self.env._('Quincenal, cortes %(first)s y %(second)s',
                              first=day_label(self.valuation_first_day),
                              second=day_label(self.valuation_second_day))
        if self.valuation_frequency == 'monthly':
            return self.env._('Mensual, corte %s', day_label(self.valuation_day))
        if self.valuation_frequency == 'dates':
            return self.env._('Fechas fijas del contrato')
        return self.env._('Semanal, corte el último día de la semana')

    @api.depends('valuation_frequency', 'valuation_weeks', 'valuation_day', 'valuation_first_day',
                 'valuation_second_day', 'valuation_date_ids.date', 'project_id.date_start',
                 'project_id.date', 'project_id.construction_week_start_day')
    def _compute_next_cutoffs(self):
        today = fields.Date.context_today(self)
        for contract in self:
            cutoffs = contract._construction_cutoffs()
            following = [day for day in cutoffs if day >= today][:NEXT_CUTOFFS]
            end = contract.project_id._construction_income_period()[1] \
                if contract.project_id else False
            contract.cutoff_warning = self.env._(
                'El último corte (%(last)s) es anterior al fin de la obra (%(end)s): agregue una '
                'fecha que lo cubra.', last=format_date(self.env, cutoffs[-1]),
                end=format_date(self.env, end)) \
                if contract.valuation_frequency == 'dates' and cutoffs and end \
                and cutoffs[-1] < end else False
            if following:
                contract.next_cutoffs = ' · '.join(format_date(self.env, day) for day in following)
            elif cutoffs:
                contract.next_cutoffs = self.env._('ninguno; el último fue el %s',
                                                   format_date(self.env, cutoffs[-1]))
            elif contract.valuation_frequency == 'dates':
                contract.next_cutoffs = self.env._('escriba las fechas de corte')
            else:
                contract.next_cutoffs = self.env._('indique el inicio y el fin de la obra')


class ProjectProject(models.Model):
    _inherit = 'project.project'

    # Condiciones de cobro en la pestaña «Calendario e ingresos» (CR-210): con
    # contrato se leen de él, en solo lectura.
    construction_terms_from_contract = fields.Boolean(
        string='Con condiciones del contrato', compute='_compute_construction_terms',
        compute_sudo=True)
    construction_terms_can_open = fields.Boolean(
        string='Puede abrir el contrato', compute='_compute_construction_terms', compute_sudo=True)
    construction_terms_contract_name = fields.Char(
        string='Contrato de obra', compute='_compute_construction_terms', compute_sudo=True)
    construction_terms_notice_html = fields.Html(
        string='Origen de las condiciones', compute='_compute_construction_terms',
        compute_sudo=True, sanitize=False)
    construction_terms_frequency = fields.Char(
        string='Frecuencia de valorización del contrato', compute='_compute_construction_terms',
        compute_sudo=True)
    construction_terms_collection_days = fields.Integer(
        string='Plazo de cobro del contrato (días)', compute='_compute_construction_terms',
        compute_sudo=True)
    construction_terms_advance_pct = fields.Float(
        string='Adelanto del contrato (%)', compute='_compute_construction_terms',
        compute_sudo=True)
    construction_terms_amortization_pct = fields.Float(
        string='Amortización del contrato (%)', compute='_compute_construction_terms',
        compute_sudo=True)
    construction_terms_guarantee_pct = fields.Float(
        string='Fondo de garantía del contrato (%)', compute='_compute_construction_terms',
        compute_sudo=True)
    construction_terms_guarantee_days = fields.Integer(
        string='Días de devolución del fondo', compute='_compute_construction_terms',
        compute_sudo=True)
    construction_terms_guarantee_return = fields.Char(
        string='Devolución del fondo', compute='_compute_construction_terms', compute_sudo=True)

    def _construction_collection_contract(self):
        """(contrato del que salen las condiciones, varios). El vigente de la
        venta de la obra; sin él, el que está en borrador; sin ninguno, el
        cerrado. Con varios, o con hitos por unidad, ninguno: rigen las de la
        obra."""
        self.ensure_one()
        # sudo: quien ve la obra ve sus condiciones de cobro aunque no tenga
        # acceso al contrato (CR-210, punto 10).
        Contract_sudo = self.env['construction.contract'].sudo()
        project_id = self._origin.id or self.id
        if not project_id:
            return Contract_sudo, False
        order = self.construction_sale_order_id
        contracts_sudo = Contract_sudo.search([
            ('project_id', '=', project_id), ('state', 'in', ('active', 'draft', 'closed'))
        ]).filtered(lambda c: not c.sale_order_id or c.sale_order_id.id == order._origin.id)
        for state in ('active', 'draft', 'closed'):
            chosen = contracts_sudo.filtered(lambda c, s=state: c.state == s)
            if chosen:
                several = len(chosen) > 1 or bool(self.env['construction.unit.milestone'].sudo()
                                                  .search_count([('contract_id', '=', chosen[:1].id)],
                                                                limit=1))
                return (Contract_sudo if several else chosen), several
        return Contract_sudo, False

    def _construction_collection_terms(self):
        """Condiciones de cobro de la obra y de dónde salen (CR-210, punto 2):
        el único lugar del que las leen la previsión y las pantallas."""
        self.ensure_one()
        contract_sudo, several = self._construction_collection_contract()
        if contract_sudo:
            return {
                'contract': contract_sudo, 'several': False,
                'advance_pct': contract_sudo.advance_pct,
                # Como en la valorización: se amortiza el % del adelanto.
                'amortization_pct': contract_sudo.advance_pct,
                'guarantee_pct': contract_sudo.guarantee_pct,
                'guarantee_days': contract_sudo.guarantee_return_days,
                'collection_days': contract_sudo.collection_days,
            }
        return {
            'contract': contract_sudo, 'several': several,
            'advance_pct': self.construction_advance_pct,
            'amortization_pct': self.construction_advance_amortization_pct,
            'guarantee_pct': self.construction_guarantee_pct,
            'guarantee_days': 0,
            'collection_days': self.construction_collection_days,
        }

    @api.depends('construction_sale_order_id')
    @api.depends_context('uid')
    def _compute_construction_terms(self):
        for project in self:
            terms = project._construction_collection_terms()
            contract_sudo = terms['contract']
            # Con los permisos de quien mira: el enlace es de quien abre la ficha.
            contract = contract_sudo.sudo(False)
            can_open = bool(contract) and contract.has_access('read') \
                and contract.env['construction.contract.account.line'].has_access('read')
            project.construction_terms_from_contract = bool(contract_sudo)
            project.construction_terms_can_open = can_open
            project.construction_terms_contract_name = contract_sudo.name
            project.construction_terms_notice_html = project._construction_terms_notice(
                terms, can_open)
            project.construction_terms_frequency = contract_sudo._construction_frequency_label() \
                if contract_sudo else False
            project.construction_terms_collection_days = terms['collection_days']
            project.construction_terms_advance_pct = terms['advance_pct']
            project.construction_terms_amortization_pct = terms['amortization_pct']
            project.construction_terms_guarantee_pct = terms['guarantee_pct']
            project.construction_terms_guarantee_days = terms['guarantee_days']
            project.construction_terms_guarantee_return = self.env._(
                '%s días desde cada factura', terms['guarantee_days']) \
                if terms['guarantee_days'] else False

    def _construction_terms_notice(self, terms, can_open):
        """Aviso de la pestaña: de qué contrato salen las condiciones y dónde
        se cambian; en amarillo, lo que hay que completar."""
        self.ensure_one()
        contract_sudo = terms['contract']
        block = Markup('<div class="alert alert-%s mb-2" role="alert">%s</div>')
        if terms['several']:
            return block % ('warning', self.env._(
                'La obra tiene varios contratos o cobra por hitos: la previsión usa las '
                'condiciones de la obra.'))
        if not contract_sudo:
            return False
        name = Markup('<strong>%s</strong>') % contract_sudo.name
        if can_open:
            name = Markup('<a href="/odoo/construction.contract/%s">%s</a>') % (
                contract_sudo.id, name)
        if contract_sudo.state == 'draft':
            html = block % ('warning', Markup(self.env._(
                'El contrato %s está en borrador. Las condiciones de cobro son las de ese '
                'contrato y se cambian en él.')) % name)
        else:
            state = dict(contract_sudo._fields['state']._description_selection(self.env))[
                contract_sudo.state]
            html = block % ('info', Markup(self.env._(
                'Las condiciones de cobro son las del contrato %(name)s (%(state)s). Se cambian '
                'en el contrato.')) % {'name': name, 'state': state})
        if terms['guarantee_pct'] and not terms['guarantee_days']:
            html += block % ('warning', self.env._(
                'El contrato no indica los días de devolución del fondo.'))
        return html

    def action_construction_open_terms_contract(self):
        self.ensure_one()
        contract = self._construction_collection_contract()[0].sudo(False)
        return {
            'type': 'ir.actions.act_window', 'res_model': 'construction.contract',
            'res_id': contract.id, 'view_mode': 'form', 'views': [(False, 'form')],
        }


class ConstructionValuation(models.Model):
    _inherit = 'construction.valuation'

    def _construction_collection_days(self):
        """Plazo de cobro de la valorización: el de su contrato o, sin él, el
        de la obra (CR-210, punto 9)."""
        self.ensure_one()
        # sudo: solo se lee el plazo; quien prepara la valorización puede no
        # tener acceso al contrato.
        contract_sudo = (self.contract_id or self.works_contract_id).sudo()
        return contract_sudo.collection_days if contract_sudo \
            else self.project_id.construction_collection_days
