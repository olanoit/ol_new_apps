# -*- coding: utf-8 -*-
"""Contrato desde la venta y asignación de la venta a las partidas (paquete 10
de CREVAL, CR-79).

El contrato de obra guarda una línea de precio por cada línea de la orden de
venta (producto, partida del catálogo, cantidad, precio e importe); los cambios
cobrables entran como líneas con su origen. Cada línea se reparte por
porcentaje entre partidas del catálogo: directa al 100 % si la línea ya trae
su partida, o a mano (con «Sugerir por descripción») si es un ítem comercial.

Las líneas de precio por tipología (``construction.contract.price``) y los
hitos de cobro no cambian: este es otro modelo."""
from collections import defaultdict

from odoo import api, fields, models
from odoo.exceptions import UserError, ValidationError
from odoo.tools import float_compare


class ConstructionContractSalePrice(models.Model):
    _name = 'construction.contract.sale.price'
    _description = 'Línea de precio de la venta en el contrato'
    _order = 'contract_id, sequence, id'
    _check_company_auto = True
    _rec_name = 'name'

    contract_id = fields.Many2one(
        'construction.contract', string='Contrato', required=True, ondelete='cascade',
        index=True, check_company=True)
    company_id = fields.Many2one(related='contract_id.company_id', store=True, index=True)
    currency_id = fields.Many2one(related='contract_id.currency_id', string='Moneda')
    sequence = fields.Integer(default=10)
    sale_line_id = fields.Many2one(
        'sale.order.line', string='Línea de la orden', required=True, ondelete='cascade',
        index=True, check_company=True)
    item = fields.Char(string='Ítem')
    name = fields.Char(string='Línea de la venta', required=True)
    product_id = fields.Many2one('product.product', string='Producto', check_company=True)
    partida_id = fields.Many2one(
        'construction.partida', string='Partida del catálogo', check_company=True)
    quantity = fields.Float(string='Cantidad', digits='Product Unit')
    price_unit = fields.Monetary(string='Precio', currency_field='currency_id')
    amount = fields.Monetary(string='Importe', currency_field='currency_id')
    origin = fields.Char(string='Origen', help='«Venta» o el cambio cobrable que la agregó.')
    allocation_ids = fields.One2many(
        'construction.contract.sale.allocation', 'price_line_id', string='Asignación')
    allocated_pct = fields.Float(string='% asignado', compute='_compute_allocated_pct',
                                 store=True, digits=(16, 2))
    # Paquete 13 de CREVAL, CR-105: gastos generales, imprevistos, utilidad y
    # descuento no se asignan a partidas.
    line_role = fields.Selection(related='sale_line_id.construction_line_role', store=True,
                                 string='Rol en la obra')
    is_footer = fields.Boolean(string='Pie del presupuesto', compute='_compute_is_footer')

    _sale_line_unique = models.Constraint(
        'unique(contract_id, sale_line_id)',
        'Cada línea de la orden va una sola vez en el contrato.')

    @api.depends('allocation_ids.pct')
    def _compute_allocated_pct(self):
        for line in self:
            line.allocated_pct = sum(line.allocation_ids.mapped('pct'))

    @api.depends('line_role')
    def _compute_is_footer(self):
        for line in self:
            line.is_footer = bool(line.line_role) and line.line_role != 'partida'

    def _construction_is_complete(self):
        self.ensure_one()
        return self.is_footer or float_compare(self.allocated_pct, 100.0,
                                               precision_digits=2) == 0


class ConstructionContractSaleAllocation(models.Model):
    _name = 'construction.contract.sale.allocation'
    _description = 'Asignación de la venta a las partidas'
    _order = 'contract_id, price_line_id, id'
    _check_company_auto = True

    contract_id = fields.Many2one(
        'construction.contract', string='Contrato', required=True, ondelete='cascade',
        index=True, check_company=True)
    company_id = fields.Many2one(related='contract_id.company_id', store=True, index=True)
    currency_id = fields.Many2one(related='contract_id.currency_id', string='Moneda')
    project_id = fields.Many2one(related='contract_id.project_id', store=True, index=True)
    price_line_id = fields.Many2one(
        'construction.contract.sale.price', string='Línea de la venta', required=True,
        ondelete='cascade', index=True, check_company=True,
        domain="[('contract_id', '=', contract_id)]")
    line_amount = fields.Monetary(related='price_line_id.amount', string='Importe')
    partida_id = fields.Many2one(
        'construction.partida', string='Partida de ejecución', check_company=True,
        domain="[('state', '=', 'approved')]", index='btree_not_null')
    specialty_account_id = fields.Many2one(
        related='partida_id.specialty_account_id', string='Especialidad', store=True)
    pct = fields.Float(string='%', digits=(16, 2))
    amount = fields.Monetary(string='Importe asignado', compute='_compute_amount', store=True,
                             currency_field='currency_id')
    suggested = fields.Boolean(string='Sugerida', readonly=True, copy=False)
    out_of_sale = fields.Boolean(
        string='Fuera de la venta', compute='_compute_out_of_sale',
        help='La partida la agregó la obra y no estaba en la venta (CR-84, punto 11.5).')
    line_pct = fields.Float(related='price_line_id.allocated_pct', string='% de la línea')
    line_state = fields.Selection(
        [('complete', 'Completa'), ('partial', 'Incompleta'), ('footer', 'Pie')],
        string='Estado', compute='_compute_line_state')
    footer_amount = fields.Monetary(
        string='Pie', compute='_compute_line_state', currency_field='currency_id',
        help='Gastos generales, imprevistos, utilidad y descuento: no se asignan a partidas; el '
             'cierre de ingresos los reparte en proporción al costo directo (CR-105).')
    line_state_label = fields.Char(string='Estado de la línea', compute='_compute_line_state')

    @api.depends('partida_id', 'project_id')
    def _compute_out_of_sale(self):
        outside = {}
        for record in self:
            project = record.project_id
            if project.id not in outside:
                # sudo: se lee qué partidas agregó la obra; quien reparte no
                # siempre lee las tareas de la obra.
                outside[project.id] = set(self.env['project.task'].sudo().search(
                    [('project_id', '=', project.id), ('construction_out_of_sale', '=', True)]
                ).construction_partida_id.ids) if project else set()
            record.out_of_sale = record.partida_id.id in outside[project.id]

    @api.depends('pct', 'price_line_id.amount')
    def _compute_amount(self):
        for record in self:
            record.amount = record.currency_id.round(
                record.price_line_id.amount * record.pct / 100.0) if record.currency_id \
                else record.price_line_id.amount * record.pct / 100.0

    @api.depends('price_line_id.allocated_pct', 'price_line_id.line_role',
                 'price_line_id.amount')
    def _compute_line_state(self):
        for record in self:
            line = record.price_line_id
            if line.is_footer:
                record.line_state = 'footer'
                record.line_state_label = self.env._('Pie')
                record.footer_amount = line.amount
                continue
            complete = bool(line) and line._construction_is_complete()
            record.line_state = 'complete' if complete else 'partial'
            record.line_state_label = self.env._('%s %%', '%g' % round(line.allocated_pct, 2))
            record.footer_amount = 0.0

    @api.constrains('pct', 'partida_id', 'price_line_id')
    def _check_footer(self):
        for record in self:
            if record.price_line_id.is_footer and (record.pct or record.partida_id):
                raise ValidationError(self.env._(
                    '«%s» es del pie del presupuesto: no se asigna a partidas.',
                    record.price_line_id.name))

    @api.constrains('pct')
    def _check_pct(self):
        for record in self:
            if record.pct < 0 or record.pct > 100:
                raise ValidationError(self.env._(
                    'El porcentaje de «%s» va de 0 a 100.', record.price_line_id.name))

    @api.constrains('price_line_id', 'contract_id')
    def _check_contract(self):
        for record in self:
            if record.price_line_id.contract_id != record.contract_id:
                raise ValidationError(self.env._(
                    'La línea «%s» es de otro contrato.', record.price_line_id.name))

    def _construction_reopen(self):
        """Un cambio en el reparto vuelve la asignación a «Por confirmar»."""
        # sudo: quien reparte (presupuestos, coordinación) no siempre escribe
        # en el contrato; solo se marca que el reparto cambió.
        contracts_sudo = self.contract_id.sudo().filtered(
            lambda c: c.sale_allocation_state == 'confirmed')
        if contracts_sudo and not self.env.context.get('construction_allocation_confirm'):
            contracts_sudo.sale_allocation_state = 'pending'

    @api.model_create_multi
    def create(self, vals_list):
        records = super().create(vals_list)
        records._construction_reopen()
        return records

    def write(self, vals):
        res = super().write(vals)
        if {'pct', 'partida_id', 'price_line_id'} & set(vals):
            self._construction_reopen()
        return res

    def unlink(self):
        self._construction_reopen()
        return super().unlink()

    @api.model
    def _construction_contract_from_context(self):
        contract = self.env['construction.contract'].browse(
            self.env.context.get('default_contract_id')).exists()
        if not contract:
            raise UserError(self.env._('Abra la asignación desde el contrato de obra.'))
        # El contrato viene del cliente: las reglas de acceso deciden.
        contract.check_access('read')
        return contract

    def action_suggest(self):
        """Botón «Sugerir por descripción» de la lista."""
        self._construction_contract_from_context()._construction_suggest_allocation()
        return {'type': 'ir.actions.client', 'tag': 'soft_reload'}

    def action_confirm_allocation(self):
        """Botón «Confirmar asignación» de la lista."""
        self._construction_contract_from_context()._construction_confirm_allocation()
        return {'type': 'ir.actions.client', 'tag': 'soft_reload'}

    @api.model
    def _construction_revenue_shares(self, project, by='specialty'):
        """{cuenta de la especialidad: parte del precio} de la venta asignada
        y confirmada de la obra (CR-79, punto 4); con ``by='partida'``,
        {partida del catálogo: parte}. Vacío sin asignación confirmada. La usa
        el cierre de ingresos («Por especialidad» y «Por partida»)."""
        # sudo: el cierre de ingresos lee el reparto aunque el contador no
        # administre contratos.
        contracts_sudo = self.env['construction.contract'].sudo().search(
            [('project_id', '=', project.id), ('state', '!=', 'cancel'),
             ('sale_allocation_state', '=', 'confirmed')])
        amounts = defaultdict(float)

        def key(allocation_sudo):
            return allocation_sudo.partida_id if by == 'partida' \
                else allocation_sudo.specialty_account_id

        sections = project._construction_line_sections() \
            if project.construction_proportional_scope == 'section' else {}
        for contract_sudo in contracts_sudo:
            direct_sudo = contract_sudo.sale_allocation_ids.filtered(
                lambda a: not a.price_line_id.is_footer)
            for allocation_sudo in direct_sudo:
                amounts[key(allocation_sudo)] += allocation_sudo.amount
            # CR-105: el pie se reparte en proporción al costo directo, con
            # la regla de prorrateo de la obra (toda la venta o su sección;
            # sin partidas en la sección, toda la venta). Paquete 27: los
            # cambios de obra no llevan pie, ya va en su precio.
            changed_sudo = direct_sudo.price_line_id.sale_line_id._construction_from_change()
            contract_direct_sudo = direct_sudo.filtered(
                lambda a, c=changed_sudo: a.price_line_id.sale_line_id not in c) or direct_sudo
            for footer_sudo in contract_sudo.sale_price_line_ids.filtered('is_footer'):
                section = sections.get(footer_sudo.sale_line_id)
                base_sudo = contract_direct_sudo.filtered(
                    lambda a, s=section: s and sections.get(a.price_line_id.sale_line_id) == s) \
                    or contract_direct_sudo
                base_total = sum(base_sudo.mapped('amount'))
                if not base_total:
                    continue
                for allocation_sudo in base_sudo:
                    amounts[key(allocation_sudo)] += \
                        footer_sudo.amount * allocation_sudo.amount / base_total
        total = sum(amounts.values())
        if not total:
            return {}
        return {account: amount / total for account, amount in amounts.items()}


class ConstructionContract(models.Model):
    _inherit = 'construction.contract'

    sale_price_line_ids = fields.One2many(
        'construction.contract.sale.price', 'contract_id', string='Líneas de precio de la venta')
    sale_allocation_ids = fields.One2many(
        'construction.contract.sale.allocation', 'contract_id',
        string='Asignación de la venta a las partidas')
    sale_allocation_state = fields.Selection(
        [('none', 'Sin líneas'), ('pending', 'Por confirmar'), ('confirmed', 'Confirmada')],
        string='Asignación a partidas', default='none', copy=False, tracking=True)
    out_of_sale_task_ids = fields.Many2many(
        'project.task', string='Partidas fuera de la venta',
        compute='_compute_out_of_sale_task_ids',
        help='Partidas que la obra agregó en la hoja de planificación (paquete 10, CR-84, '
             'punto 11.5). Se les puede asignar parte de una línea de la venta.')
    sale_price_total = fields.Monetary(
        string='Importe de la venta', compute='_compute_sale_price_total',
        currency_field='currency_id')

    @api.depends('project_id')
    def _compute_out_of_sale_task_ids(self):
        Task = self.env['project.task']
        for contract in self:
            contract.out_of_sale_task_ids = Task.search(
                [('project_id', '=', contract.project_id.id),
                 ('construction_out_of_sale', '=', True)]) if contract.project_id else Task

    @api.depends('sale_price_line_ids.amount')
    def _compute_sale_price_total(self):
        for contract in self:
            contract.sale_price_total = sum(contract.sale_price_line_ids.mapped('amount'))

    def _construction_sale_price_enabled(self):
        """Las líneas de precio desde la venta van con la función «Catálogo de
        partidas» del perfil (vale para toda la base)."""
        return self.env['construction.partida']._construction_catalog_active()

    def _construction_sale_price_vals(self, line_sudo):
        change = self.env['construction.change.order'].sudo().search(
            [('sale_line_id', '=', line_sudo.id)], limit=1)
        name = (line_sudo.name or line_sudo.product_id.display_name or '').splitlines()[0]
        item = line_sudo.construction_budget_item or ''
        # La descripción de la orden empieza por el ítem: aquí va aparte.
        if item and name.startswith(item + ' ') and name[len(item):].strip():
            name = name[len(item):].strip()
        return {
            'sale_line_id': line_sudo.id, 'sequence': line_sudo.sequence,
            'item': line_sudo.construction_budget_item or False, 'name': name,
            'product_id': line_sudo.product_id.id,
            'partida_id': line_sudo.construction_catalog_partida_id.id,
            'quantity': line_sudo.product_uom_qty, 'price_unit': line_sudo.price_unit,
            'amount': line_sudo.price_subtotal,
            'origin': change.name if change else self.env._('Venta'),
        }

    def _construction_sync_sale_prices(self):
        """Llena o actualiza las líneas de precio desde la orden (CR-79,
        punto 1). La línea con partida del catálogo queda asignada al 100 %;
        el reparto ya hecho no se toca."""
        Price_sudo = self.env['construction.contract.sale.price'].sudo()
        Allocation_sudo = self.env['construction.contract.sale.allocation'].sudo()
        for contract in self:
            # sudo: las líneas las arma el sistema desde la orden; quien
            # confirma la venta o aprueba el cambio no administra contratos.
            contract_sudo = contract.sudo()
            lines_sudo = contract_sudo.sale_order_id.order_line.filtered(
                lambda l: not l.display_type and not l.is_downpayment and l.product_id)
            existing = {price.sale_line_id: price for price in contract_sudo.sale_price_line_ids}
            for line_sudo in lines_sudo:
                vals = contract._construction_sale_price_vals(line_sudo)
                price_sudo = existing.pop(line_sudo, False)
                if price_sudo:
                    price_sudo.write(vals)
                else:
                    price_sudo = Price_sudo.create(dict(vals, contract_id=contract.id))
                if price_sudo.is_footer:
                    # CR-105: el pie no se asigna; una fila sin partida ni
                    # porcentaje lo muestra en la lista con el estado «Pie».
                    price_sudo.allocation_ids.filtered(
                        lambda a: a.pct or a.partida_id).with_context(
                        construction_allocation_confirm=True).unlink()
                if not price_sudo.allocation_ids:
                    Allocation_sudo.create({
                        'contract_id': contract.id, 'price_line_id': price_sudo.id,
                        'partida_id': False if price_sudo.is_footer else price_sudo.partida_id.id,
                        'pct': 100.0 if price_sudo.partida_id and not price_sudo.is_footer
                        else 0.0})
            Price_sudo.browse([price.id for price in existing.values()]).unlink()
            contract_sudo._construction_refresh_allocation_state()
        return True

    def _construction_refresh_allocation_state(self):
        for contract in self:
            lines = contract.sale_price_line_ids
            if not lines:
                state = 'none'
            elif contract.sale_allocation_state == 'confirmed' and all(
                    line._construction_is_complete() for line in lines):
                state = 'confirmed'
            else:
                state = 'pending'
            if contract.sale_allocation_state != state:
                contract.sale_allocation_state = state

    def action_sync_sale_prices(self):
        self.ensure_one()
        if not self.sale_order_id:
            raise UserError(self.env._('El contrato %s no tiene orden de venta.',
                                       self.display_name))
        self.check_access('read')
        self._construction_sync_sale_prices()
        return True

    def action_open_sale_allocation(self):
        """«Asignar a partidas»: la pantalla del reparto."""
        self.ensure_one()
        if not self.sale_price_line_ids:
            self.action_sync_sale_prices()
        action = self.env['ir.actions.act_window']._for_xml_id(
            'al_construction_planner_sale.action_construction_contract_sale_allocation')
        action['domain'] = [('contract_id', '=', self.id)]
        action['context'] = {'default_contract_id': self.id}
        action['display_name'] = self.env._('Asignación de la venta a las partidas · %s',
                                            self.display_name)
        return action

    def _construction_suggest_allocation(self):
        """«Sugerir por descripción»: para cada línea sin repartir, la partida
        del catálogo cuyo nombre o alias se parece a la descripción, con su
        unidad. No toca lo ya repartido."""
        self.ensure_one()
        Allocation = self.env['construction.contract.sale.allocation']
        Allocation.check_access('write')
        Partida = self.env['construction.partida']
        suggested = 0
        for line in self.sale_price_line_ids.filtered(lambda l: not l.is_footer):
            if any(a.pct and a.partida_id for a in line.allocation_ids):
                continue
            # sudo: la unidad se lee de la línea de la orden.
            uom = line.sudo().sale_line_id.product_uom_id
            partida, match = Partida._construction_match(
                line.name, uom=uom, partner=self.partner_id, company=self.company_id)
            if match == 'none' or not partida or partida.state != 'approved':
                continue
            empty = line.allocation_ids.filtered(lambda a: not a.pct)
            vals = {'partida_id': partida.id, 'pct': 100.0, 'suggested': True}
            if empty:
                empty[0].write(vals)
                empty[1:].unlink()
            else:
                Allocation.create(dict(vals, contract_id=self.id, price_line_id=line.id))
            suggested += 1
        return suggested

    def _construction_confirm_allocation(self):
        """«Confirmar asignación»: cada línea debe sumar 100 % y cada
        porcentaje, tener su partida."""
        self.ensure_one()
        self.env['construction.contract.sale.allocation'].check_access('write')
        problems = []
        for line in self.sale_price_line_ids.filtered(lambda l: not l.is_footer):
            label = ' '.join(filter(None, [line.item, line.name]))
            if any(a.pct and not a.partida_id for a in line.allocation_ids):
                problems.append(self.env._('«%s»: hay un porcentaje sin partida.', label))
            elif not line._construction_is_complete():
                problems.append(self.env._(
                    '«%(line)s» suma %(pct)s %%; debe sumar 100 %%.',
                    line=label, pct='%g' % round(line.allocated_pct, 2)))
        if problems:
            raise UserError('\n'.join(
                [self.env._('La asignación no se confirmó:')] + problems))
        # Las filas del pie quedan, con su estado «Pie» (CR-105).
        self.sale_allocation_ids.filtered(
            lambda a: not a.pct and not a.price_line_id.is_footer).with_context(
            construction_allocation_confirm=True).unlink()
        # sudo: el estado del reparto lo marca el sistema; quien reparte no
        # siempre escribe en el contrato (ya se comprobó que puede repartir).
        self.sudo().sale_allocation_state = 'confirmed'
        return True


class SaleOrder(models.Model):
    _inherit = 'sale.order'

    def _construction_create_draft_contract(self):
        """CR-79, punto 1: el contrato de la venta confirmada nace con sus
        líneas de precio."""
        contract_sudo = super()._construction_create_draft_contract()
        if contract_sudo and contract_sudo._construction_sale_price_enabled():
            contract_sudo._construction_sync_sale_prices()
        return contract_sudo


class ConstructionChange(models.Model):
    _inherit = 'construction.change.order'

    def _construction_add_sale_line(self):
        """CR-79, punto 1: el cambio cobrable se suma al contrato como línea
        de precio con su origen."""
        line_sudo = super()._construction_add_sale_line()
        if line_sudo:
            contracts_sudo = self.env['construction.contract'].sudo().search(
                [('sale_order_id', '=', line_sudo.order_id.id), ('state', '!=', 'cancel')])
            contracts_sudo.filtered('sale_price_line_ids')._construction_sync_sale_prices()
        return line_sudo


class ConstructionPartida(models.Model):
    _inherit = 'construction.partida'

    def _construction_replace_with(self, target):
        """Al unir una propuesta, las líneas de precio y el reparto del
        contrato pasan a ``target``."""
        log = super()._construction_replace_with(target)
        for model in ('construction.contract.sale.price',
                      'construction.contract.sale.allocation'):
            # sudo: la unión la hace quien administra el catálogo, que no
            # siempre administra contratos; solo cambia la partida.
            records_sudo = self.env[model].sudo().search([('partida_id', 'in', self.ids)])
            self._construction_log_moved(records_sudo, 'partida_id')
            records_sudo.with_context(construction_allocation_confirm=True).write(
                {'partida_id': target.id})
        return log
