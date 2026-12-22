# -*- coding: utf-8 -*-
"""Consumo de materiales en obra (paquete 9, CR-76).

Un reporte por obra y periodo de cierre. Nace con lo calculado por el
sistema: por partida y material, el avance al corte (CR-88) × lo planificado
− lo ya consumido, limitado por el saldo de la ubicación de la obra (sin
«Dañados») y valorizado al costo del producto. Se proyectan las líneas de
material que se abastecen a la obra (compra o almacén), fuera de las etapas
que consumen en la producción en taller y sin «Suministro del cliente».

El residente corrige «Reportado» (con motivo si pasa la tolerancia), agrega
material fuera del plan y clasifica el «Material sin partida» (reemplaza,
complementa o no es de esta obra); al enviar, los reemplazos y complementos
arman un cambio de obra en borrador. Lo aprueban el coordinador y la
gerencia con la validación por niveles; al aprobarse, el sistema mueve el
material de la ubicación de la obra a su ubicación de consumo con fecha de
corte y la analítica de la partida, y el cierre periódico de la localización
lo costea. Un reporte sin aprobar al cierre se devenga con lo calculado
(CR-87)."""
from collections import defaultdict

from odoo import api, fields, models
from odoo.exceptions import AccessError, UserError

STATES = [
    ('draft', 'Con el residente'),
    ('to_approve', 'En aprobación'),
    ('approved', 'Aprobado'),
    ('cancel', 'Anulado'),
]
TREATMENTS = [('replace', 'Reemplaza a'), ('complement', 'Complementa'),
              ('foreign', 'No es de esta obra')]
#: Abastecimientos que llegan a la obra y se proyectan.
SITE_SUPPLY = ('purchase', 'stock')


class ConstructionAccrualConsumption(models.Model):
    _name = 'construction.accrual.consumption'
    _description = 'Reporte de consumo de obra'
    _inherit = ['mail.thread', 'mail.activity.mixin', 'tier.validation',
                'construction.accrual.dashboard.mixin', 'construction.responsibles.mixin']
    _order = 'period_id desc, project_id'
    _check_company_auto = True

    _state_from = ['to_approve']
    _state_to = ['approved']
    _cancel_state = 'cancel'
    # Paquete 10, CR-94: un solo juego de botones («Aprobar» y «Devolver»);
    # OCA no agrega su franja ni sus botones. Los niveles siguen decidiendo
    # quién aprueba y en qué orden.
    _tier_validation_manual_config = True

    name = fields.Char(compute='_compute_name', store=True)
    period_id = fields.Many2one('construction.accrual.period', string='Periodo', required=True,
                                ondelete='cascade', readonly=True, check_company=True)
    project_id = fields.Many2one('project.project', string='Obra', required=True, readonly=True,
                                 index=True)
    company_id = fields.Many2one(related='period_id.company_id', store=True)
    currency_id = fields.Many2one(related='company_id.currency_id')
    cutoff_date = fields.Date(related='period_id.cutoff_date', string='Fecha de corte')
    construction_coordinator_id = fields.Many2one(
        'res.users', string='Coordinador de obra (regla)', store=True,
        related='project_id.construction_coordination_id')
    state = fields.Selection(STATES, string='Estado', default='draft', required=True,
                             readonly=True, tracking=True, copy=False)
    location_id = fields.Many2one('stock.location', string='Ubicación de la obra', readonly=True)
    consumption_location_id = fields.Many2one('stock.location', string='Ubicación de consumo',
                                              readonly=True)
    tolerance = fields.Float(string='Tolerancia (%)', readonly=True)
    line_ids = fields.One2many('construction.accrual.consumption.line', 'consumption_id',
                               string='Materiales', readonly=True)
    amount_planned = fields.Monetary(string='Planificado', compute='_compute_amounts',
                                     store=True)
    amount_calculated = fields.Monetary(string='Calculado por el sistema',
                                        compute='_compute_amounts', store=True)
    amount_reported = fields.Monetary(string='Reportado', compute='_compute_amounts', store=True)
    amount_difference = fields.Monetary(string='Diferencia', compute='_compute_amounts',
                                        store=True)
    count_requested = fields.Boolean(string='Conteo pedido', readonly=True)
    line_move_ids = fields.One2many(
        'construction.accrual.consumption.line', 'consumption_id', string='Con movimiento',
        domain=[('has_movement', '=', True)], readonly=True)
    show_all_lines = fields.Boolean(
        string='Todas las líneas',
        help='Apagado (por defecto): solo las líneas con calculado, reportado o existencia '
             '(paquete 10, CR-94).')
    change_ids = fields.One2many('construction.change.order', 'construction_consumption_id',
                                 string='Cambios de material', readonly=True)
    change_count = fields.Integer(string='N.º de cambios de material', compute='_compute_amounts',
                                  store=True)
    picking_id = fields.Many2one('stock.picking', string='Consumo en inventario', readonly=True)
    return_reason = fields.Text(string='Motivo de la última devolución', readonly=True)
    # Paquete 10, CR-94, punto 3: la validación por niveles borra sus
    # revisiones al devolver; quién devolvió y cuándo quedan aquí.
    returned_by_id = fields.Many2one('res.users', string='Devuelto por', readonly=True,
                                     copy=False)
    returned_date = fields.Datetime(string='Devuelto el', readonly=True, copy=False)
    sent_by_id = fields.Many2one('res.users', string='Conformidad de', readonly=True)
    conformity_warning = fields.Boolean(compute='_compute_conformity_warning')

    _period_project_unique = models.Constraint(
        'unique(period_id, project_id)', 'La obra ya tiene su reporte de consumo en el periodo.')

    approval_label = fields.Char(string='Situación', compute='_compute_approval_label',
                                 help='Estado y, en aprobación, quién debe aprobar ahora.')

    approval_turn = fields.Char(
        string='Le toca a', compute='_compute_approval_label',
        help='Nivel pendiente de la validación por niveles y quién lo aprueba (paquete 10, '
             'CR-94).')

    @api.depends('state', 'review_ids.status', 'review_ids.sequence')
    def _compute_approval_label(self):
        labels = dict(self._fields['state'].selection)
        for record in self:
            label = labels.get(record.state, '')
            if record.state == 'to_approve':
                # Como OCA (_can_review_value): le toca al nivel «pending» de
                # secuencia de revisión más baja.
                pending = record.review_ids.filtered(
                    lambda r: r.status in ('waiting', 'pending')).sorted(
                    lambda r: (r.status != 'pending', r.sequence))[:1]
                name = pending.definition_id.name or ''
                who = name.split(':', 1)[-1].strip() if name else ''
                label = self.env._('Por aprobar: %s', who) if who else label
            turn = ''
            if record.state == 'to_approve':
                users = pending.reviewer_ids[:2]
                turn = ' · '.join(filter(None, [label, ', '.join(users.mapped('name'))]))
            record.approval_label = label
            record.approval_turn = turn

    over_tolerance = fields.Boolean(string='Sobre la tolerancia', compute='_compute_over_tolerance',
                                    search='_search_over_tolerance')

    def _compute_over_tolerance(self):
        for record in self:
            record.over_tolerance = any(record.line_ids.mapped('over_tolerance'))

    def _search_over_tolerance(self, operator, value):
        if operator not in ('=', '!=') or not isinstance(value, bool):
            return NotImplemented
        positive = (operator == '=') == value
        lines = [('over_tolerance', '=', True)]
        return [('line_ids', 'any' if positive else 'not any', lines)]

    @api.model
    def _accrual_dashboard_cards(self, domain, flags):
        """Dónde está cada reporte de la lista (patrón del tablero de Compras)."""
        count = self.search_count
        cards = [
            self._accrual_card('mine', self.env._('Por aprobar: yo'),
                               count(domain + [('state', '=', 'to_approve'),
                                               ('reviewer_ids', 'in', self.env.user.ids)]),
                               tone='warning', filter_name='to_review_me'),
            self._accrual_card('draft', self.env._('Con el residente'),
                               count(domain + [('state', '=', 'draft')]), tone='info',
                               filter_name='draft'),
            self._accrual_card('tolerance', self.env._('Sobre la tolerancia'),
                               count(domain + [('over_tolerance', '=', True)]), tone='danger',
                               filter_name='over_tolerance'),
            self._accrual_card('count', self.env._('Conteo pendiente'),
                               count(domain + [('count_requested', '=', True),
                                               ('state', '=', 'draft')]),
                               tone='warning', filter_name='count_pending'),
            self._accrual_card('changes', self.env._('Con cambios de material'),
                               count(domain + [('change_ids', '!=', False)]), tone='info',
                               filter_name='with_changes'),
        ]
        if flags.get('see_cost'):
            cards.append(self._accrual_card('amount', self.env._('Reportado'),
                                            self._accrual_sum(domain, 'amount_reported'),
                                            'amount', 'info'))
        return cards

    @api.depends('project_id.name', 'period_id.name')
    def _compute_name(self):
        for record in self:
            record.name = '%s · %s' % (record.project_id.name or '', record.period_id.name or '')

    @api.depends('line_ids.amount_planned', 'line_ids.amount_calculated',
                 'line_ids.amount_reported', 'change_ids')
    def _compute_amounts(self):
        for record in self:
            lines = record.line_ids
            record.amount_planned = sum(lines.mapped('amount_planned'))
            record.amount_calculated = sum(lines.mapped('amount_calculated'))
            record.amount_reported = sum(lines.mapped('amount_reported'))
            record.amount_difference = record.amount_reported - record.amount_calculated
            record.change_count = len(record.change_ids)

    def _compute_conformity_warning(self):
        for record in self:
            record.conformity_warning = any(
                line.treatment == 'replace' and line.replaced_plan_line_id.construction_client_agreed
                and not line.conformity_attachment_ids for line in record.line_ids)

    # ------------------------------------------------------------------
    # Armado
    # ------------------------------------------------------------------
    @api.model
    def _accrual_get_or_create(self, period, project):
        record = self.sudo().search([('period_id', '=', period.id),
                                     ('project_id', '=', project.id)], limit=1)
        if record:
            return record
        company = period.company_id
        # sudo: el reporte lo crea el sistema al iniciar el cierre.
        record = self.sudo().create({
            'period_id': period.id, 'project_id': project.id,
            'location_id': project.sudo().construction_location_id.id,
            'consumption_location_id': project._accrual_consumption_location().id,
            'tolerance': project.construction_consumption_tolerance or
            company.construction_consumption_tolerance,
        })
        record._accrual_build()
        return record

    def _accrual_site_stock(self):
        """{producto: cantidad} en la ubicación de la obra, sin «Dañados»."""
        self.ensure_one()
        site = self.location_id
        if not site:
            return {}
        project_sudo = self.project_id.sudo()
        damaged = project_sudo._construction_damaged_location() \
            if hasattr(project_sudo, '_construction_damaged_location') else False
        result = defaultdict(float)
        # sudo: el saldo de la obra lo lee el sistema; el residente no entra a
        # Inventario.
        for quant in self.env['stock.quant'].sudo().search([('location_id', 'child_of', site.id),
                                                           ('quantity', '>', 0)]):
            if damaged and quant.location_id._child_of(damaged):
                continue
            result[quant.product_id] += quant.quantity
        return result

    def _accrual_location_costs(self):
        """Paquete 10, CR-92: {producto: costo promedio ponderado móvil} de
        la ubicación de la obra y sus hijas (sin «Dañados») hasta el corte.

        Cada entrada recalcula el promedio: una transferencia interna con el
        costo del producto en la fecha del movimiento (Odoo 19 no valoriza las
        transferencias internas) y una compra recibida en la obra con su
        valor entre su cantidad. Las salidas salen al promedio y no lo
        cambian. Solo se lee el inventario: su valorización no cambia."""
        self.ensure_one()
        site = self.location_id
        if not site:
            return {}
        project_sudo = self.project_id.sudo()
        damaged = project_sudo._construction_damaged_location() \
            if hasattr(project_sudo, '_construction_damaged_location') else False
        inside_ids = set(self.env['stock.location'].sudo().search(
            [('id', 'child_of', site.id)]).ids)
        if damaged:
            inside_ids -= set(self.env['stock.location'].sudo().search(
                [('id', 'child_of', damaged.id)]).ids)
        moment = self.company_id._construction_site_datetime(self.cutoff_date, end=True) \
            if hasattr(self.company_id, '_construction_site_datetime') else self.cutoff_date
        # sudo: el costo lo lee el sistema; el residente no entra a Inventario.
        moves = self.env['stock.move'].sudo().search([
            ('state', '=', 'done'), ('date', '<=', moment), '|',
            ('location_dest_id', 'in', list(inside_ids)),
            ('location_id', 'in', list(inside_ids))], order='date, id')
        balance = {}
        for move in moves:
            entering = move.location_dest_id.id in inside_ids
            leaving = move.location_id.id in inside_ids
            if entering == leaving:
                continue
            product = move.product_id
            qty = move.product_uom._compute_quantity(move.quantity, product.uom_id)
            on_hand, average = balance.get(product, (0.0, 0.0))
            if leaving:
                balance[product] = (max(on_hand - qty, 0.0), average)
                continue
            if move.picking_type_id.code == 'incoming' and move.quantity and \
                    'value' in move._fields and move.value:
                unit = abs(move.value) / qty
            else:
                unit = self._accrual_price_at(product, move.date)
            total = on_hand + qty
            average = (on_hand * average + qty * unit) / total if total else unit
            balance[product] = (total, average)
        return {product: average for product, (_qty, average) in balance.items()}

    def _accrual_price_at(self, product, moment):
        """Costo del producto en la compañía en ``moment``: el último valor
        de su historial de costos hasta esa fecha o, sin historial, el costo
        actual. No usa ``_get_standard_price_at_date``, que solo admite
        productos de costo estándar."""
        product = product.with_company(self.company_id)
        if hasattr(product, '_get_last_product_value'):
            value = product._get_last_product_value(moment).get(product)
            if value:
                return value.value
        return product.standard_price

    def _accrual_cost_values(self, product, location_costs):
        """Costo unitario de la línea y su origen (CR-92, punto 2.4)."""
        if product in location_costs:
            return {'cost': location_costs[product], 'cost_source': 'location'}
        return {'cost': product.with_company(self.company_id).sudo().standard_price,
                'cost_source': 'company'}

    def _accrual_progress_map(self):
        """{línea del plan: avance al corte} del avance al corte del periodo."""
        self.ensure_one()
        snapshot = self.period_id.progress_ids.filtered(lambda p: p.project_id == self.project_id)
        if not snapshot:
            snapshot = self.env['construction.accrual.progress']._accrual_compute(
                self.period_id, self.project_id)
        result = {}
        for line in snapshot.sudo().line_ids:
            for plan_line in line.plan_line_ids:
                result[plan_line.id] = line.progress
        return result

    @api.model
    def _accrual_projectable(self, plan_line):
        """¿La línea se abastece a la obra y se consume en ella?"""
        if plan_line.resource_type != 'material' or not plan_line.product_id:
            return False
        if getattr(plan_line, 'is_client_supply', False):
            return False
        if plan_line.resource_type_id and plan_line.resource_type_id.supply_method not in SITE_SUPPLY:
            return False
        stage = self.env['construction.stage']._by_code([plan_line.stage])[:1] \
            if plan_line.stage else False
        return not (stage and stage.production_consumption)

    def _accrual_previous(self):
        """{(partida, producto): cantidad} ya consumida antes de este reporte:
        lo consumido en el plan más lo de reportes anteriores aprobados."""
        self.ensure_one()
        previous = defaultdict(float)
        for report in self.sudo().search([('project_id', '=', self.project_id.id),
                                          ('state', '=', 'approved'), ('id', '!=', self.id),
                                          ('period_id.month', '<', self.period_id.month)]):
            for line in report.line_ids:
                previous[(line.task_id.id, line.product_id.id)] += line.qty_reported
        return previous

    def _accrual_build(self):
        """Arma las líneas con lo calculado por el sistema (en borrador)."""
        Line_sudo = self.env['construction.accrual.consumption.line'].sudo()
        for record in self.sudo():
            if record.state != 'draft':
                continue
            record.line_ids.filtered(lambda l: not l.manual).unlink()
            project = record.project_id
            plan = project._construction_current_plan()
            progress = record._accrual_progress_map()
            stock = record._accrual_site_stock()
            previous = record._accrual_previous()
            kept = {(line.task_id.id, line.product_id.id) for line in record.line_ids}
            location_costs = record._accrual_location_costs()
            groups = defaultdict(lambda: self.env['construction.resource.plan.line'])
            for plan_line in plan.line_ids:
                if record._accrual_projectable(plan_line):
                    groups[(plan_line.task_id, plan_line.product_id)] |= plan_line
            rows = []
            for (task, product), plan_lines in groups.items():
                if (task.id, product.id) in kept:
                    continue
                planned = sum(plan_lines.mapped('qty_planned'))
                ratio = max((progress.get(line.id, 0.0) for line in plan_lines), default=0.0)
                consumed = sum(plan_lines.mapped('qty_consumed')) + previous.get(
                    (task.id, product.id), 0.0)
                projected = max(ratio * planned - consumed, 0.0)
                available = stock.get(product, 0.0)
                calculated = min(projected, available)
                stock[product] = available - calculated
                rows.append({
                    'consumption_id': record.id, 'task_id': task.id,
                    'plan_line_id': plan_lines[:1].id, 'product_id': product.id,
                    'uom_id': (plan_lines[:1].product_uom_id or product.uom_id).id,
                    'qty_planned': planned, 'progress': ratio, 'qty_previous': consumed,
                    'qty_calculated': calculated, 'qty_reported': calculated,
                    **record._accrual_cost_values(product, location_costs),
                })
            # Material sin partida: existencias que no tienen línea en el plan.
            planned_products = {product for (_task, product) in groups}
            planned_products |= set(plan.line_ids.product_id)
            for product, qty in stock.items():
                if product in planned_products or qty <= 0 or (False, product.id) in kept:
                    continue
                rows.append({
                    'consumption_id': record.id, 'product_id': product.id,
                    'uom_id': product.uom_id.id, 'qty_stock': qty, 'unplanned': True,
                    **record._accrual_cost_values(product, location_costs),
                })
            Line_sudo.create(rows)

    # ------------------------------------------------------------------
    # Quién hace qué
    # ------------------------------------------------------------------
    def _accrual_resident_check(self):
        """El residente de la obra (en el portal) da la conformidad. Devuelve
        los reportes con sudo: la persona del portal no tiene acceso interno."""
        records_sudo = self.sudo()
        for record in records_sudo:
            members = self.env['construction.portal.member'].sudo().search([
                ('project_id', '=', record.project_id.id), ('user_id', '=', self.env.user.id)])
            if 'resident' not in members._effective_roles():
                raise AccessError(self.env._('Da la conformidad el residente de la obra.'))
        return records_sudo

    def _accrual_write_state(self, values):
        # sudo: el estado lo escribe la acción tras comprobar el papel.
        self.sudo().with_context(skip_validation_check=True).write(values)

    def action_send(self):
        """Residente: «Dar conformidad y enviar»."""
        records_sudo = self._accrual_resident_check()
        for record in records_sudo:
            if record.state != 'draft':
                raise UserError(self.env._('El reporte %s ya fue enviado.', record.name))
            record._accrual_check_reasons()
            record._accrual_build_changes()
        records_sudo._accrual_write_state({'state': 'to_approve',
                                           'sent_by_id': self.env.user.id})
        for record in records_sudo:
            record.message_post(body=self.env._('Conformidad del residente: enviado.'))
            # need_validation no tiene depends: se recalcula con el estado nuevo.
            record.invalidate_recordset(['need_validation', 'review_ids'])
            reviews = record.request_validation() if record.need_validation else False
            if not reviews:
                record._write_approved()
        return True

    def _accrual_check_reasons(self):
        self.ensure_one()
        for line in self.line_ids:
            if line.unplanned:
                if not line.treatment:
                    raise UserError(self.env._(
                        'Clasifique el material sin partida %s.', line.product_id.display_name))
                if line.treatment in ('replace', 'complement') and not line.task_id:
                    raise UserError(self.env._('Elija la partida de %s.',
                                               line.product_id.display_name))
                if line.treatment == 'replace' and not line.replaced_plan_line_id:
                    raise UserError(self.env._('Elija el material que reemplaza %s.',
                                               line.product_id.display_name))
                if not (line.reason or '').strip():
                    raise UserError(self.env._('Escriba el motivo de %s.',
                                               line.product_id.display_name))
            elif line.over_tolerance and not (line.reason or '').strip():
                raise UserError(self.env._(
                    'La diferencia de %(product)s (%(pct).1f %%) supera la tolerancia: escriba el '
                    'motivo.', product=line.product_id.display_name, pct=line.difference_pct))

    def _accrual_build_changes(self):
        """Reemplazos y complementos: un cambio de obra en borrador con las
        funciones que ya existen."""
        self.ensure_one()
        lines = self.line_ids.filtered(lambda l: l.unplanned and l.treatment in
                                       ('replace', 'complement') and not l.change_id)
        if not lines:
            return
        vals = []
        for line in lines:
            vals.append((0, 0, {
                'task_id': line.task_id.id, 'resource_type': 'material',
                'product_id': line.product_id.id, 'product_uom_id': line.uom_id.id,
                'qty': line.qty_reported or line.qty_stock, 'price_unit': line.cost}))
            if line.treatment == 'replace':
                original = line.replaced_plan_line_id
                pending = max(original.qty_planned - original.qty_consumed, 0.0)
                if pending:
                    vals.append((0, 0, {
                        'task_id': original.task_id.id, 'resource_type': 'material',
                        'product_id': original.product_id.id,
                        'product_uom_id': original.product_uom_id.id, 'qty': -pending,
                        'price_unit': original.price_unit_planned}))
        # sudo: el cambio lo arma el sistema con lo que clasificó el residente.
        change = self.env['construction.change.order'].sudo().create({
            'project_id': self.project_id.id, 'kind': 'net', 'requested_by': 'internal',
            'reason': self.env._('Material sin partida en el consumo %s', self.name),
            'construction_consumption_id': self.id, 'line_ids': vals})
        lines.sudo().write({'change_id': change.id})

    def action_approve(self):
        """Coordinador o gerencia: aprueba su nivel, en varios reportes."""
        for record in self:
            if record.state != 'to_approve':
                raise UserError(self.env._('El reporte %s no está en aprobación.', record.name))
            if not record.can_review:
                raise AccessError(self.env._('No le toca aprobar el reporte %s.', record.name))
            # El siguiente nivel puede dejar de verlo («Ve solo sus obras»).
            target = record._construction_reviewing()
            target._validate_tier(target.review_ids.filtered(
                lambda r: r.sequence in record._get_sequences_to_approve(self.env.user)))
        return True

    def action_toggle_lines(self):
        """Filtro «Solo con movimiento» de la ficha (CR-94, punto 5)."""
        for record in self:
            # sudo: es una preferencia de la vista; no cambia el reporte.
            record.sudo().with_context(skip_validation_check=True).show_all_lines = \
                not record.show_all_lines
        return True

    def action_open_return(self):
        wizard = self.env['construction.consumption.return.wizard'].create(
            {'consumption_ids': [(6, 0, self.ids)]})
        return {'type': 'ir.actions.act_window', 'name': self.env._('Devolver al residente'),
                'res_model': wizard._name, 'res_id': wizard.id, 'view_mode': 'form',
                'views': [(False, 'form')], 'target': 'new'}

    def action_return(self, reason):
        """«Devolver al residente», con motivo. La gerencia puede devolver un
        reporte aprobado mientras el periodo esté abierto: se anulan sus
        movimientos."""
        if not (reason or '').strip():
            raise UserError(self.env._('Escriba el motivo de la devolución.'))
        for record in self:
            if record.state == 'approved':
                if not record._accrual_can_return_approved():
                    raise AccessError(self.env._('Devuelve un reporte aprobado la gerencia.'))
                record.period_id._accrual_check_editable()
                record._accrual_undo_moves()
                # Paquete 10, CR-92, punto 1.2: su cambio de material ya entró
                # al plan; se registra al revés (otro cambio, aprobado por el
                # sistema) y el material vuelve a «sin partida».
                record._accrual_revert_changes()
            elif record.state != 'to_approve':
                raise UserError(self.env._('El reporte %s no está en aprobación.', record.name))
            elif not record.can_review:
                raise AccessError(self.env._('No le toca devolver el reporte %s.', record.name))
        return self._accrual_do_return(reason)

    def _accrual_do_return(self, reason):
        """Regresa el reporte al residente, comprobado quién lo devuelve."""
        for record in self.sudo():
            record.restart_validation()
            # CR-92, punto 1.2: el cambio sin aprobar se anula y el material
            # vuelve a «sin partida»; al reenviar se arma otro.
            record.change_ids.filtered(lambda c: c.state == 'draft').action_cancel()
        self._accrual_write_state({'state': 'draft', 'return_reason': reason, 'returned_by_id': self.env.uid, 'returned_date': fields.Datetime.now()})
        for record in self.sudo():
            record.message_post(body=self.env._('Devuelto al residente: %s', reason))
        return True

    def _accrual_revert_changes(self):
        """Por cada cambio aprobado del consumo, un cambio neto con las
        cantidades al revés, aprobado por el sistema (mismo camino que la
        aprobación: plan y presupuesto analítico). Las líneas del consumo
        quedan sin cambio para armar uno nuevo al reenviar."""
        self.ensure_one()
        # sudo: lo hace el sistema al devolver; quien devuelve ya pasó la
        # comprobación de la gerencia.
        record_sudo = self.sudo()
        Change_sudo = self.env['construction.change.order'].sudo()
        for change_sudo in record_sudo.change_ids.filtered(lambda c: c.state == 'approved'):
            vals = [(0, 0, {
                'task_id': line.task_id.id, 'resource_type': line.resource_type,
                'product_id': line.product_id.id, 'product_uom_id': line.product_uom_id.id,
                'qty': -line.qty, 'price_unit': line.price_unit})
                for line in change_sudo.line_ids]
            if not vals:
                continue
            inverse_sudo = Change_sudo.create({
                'project_id': change_sudo.project_id.id, 'kind': 'net',
                'requested_by': 'internal',
                'reason': self.env._('Reversión de %(change)s: se devolvió el consumo %(name)s',
                                     change=change_sudo.name, name=record_sudo.name),
                'line_ids': vals})
            inverse_sudo.action_approve()
            change_sudo.message_post(body=self.env._(
                'Revertido con %(inverse)s al devolver el consumo %(name)s.',
                inverse=inverse_sudo.name, name=record_sudo.name))
        record_sudo.line_ids.filtered('change_id').write({'change_id': False})

    def _write_approved(self):
        self.invalidate_recordset(['need_validation', 'review_ids', 'validation_status'])
        self.with_context(al_construction_approving=True)._accrual_write_state(
            {'state': 'approved'})
        for record in self.sudo():
            # Paquete 10, CR-92: el cambio de material que nace del consumo
            # queda aprobado con el último nivel del consumo, sin aprobación
            # propia.
            drafts = record.change_ids.filtered(lambda c: c.state == 'draft')
            if drafts:
                drafts.action_approve()
            record._accrual_create_moves()

    def _accrual_can_return_approved(self):
        """Devuelve un consumo aprobado el grupo del nivel de gerencia del
        consumo (o la jefatura de proyectos)."""
        user = self.env.user
        if user.has_group('al_construction_planner.group_planner_project_head'):
            return True
        tier = self.env.ref('al_construction_planner_account_stock.tier_consumption_management',
                            raise_if_not_found=False)
        group = tier.sudo().reviewer_group_id if tier else False
        return bool(group) and group in user.all_group_ids

    def _validate_tier(self, tiers=False):
        res = super()._validate_tier(tiers)
        if not self.env.context.get('al_construction_approving'):
            if self.state == 'to_approve' and self.validation_status == 'validated':
                self._write_approved()
        return res

    def _rejected_tier(self, tiers=False):
        res = super()._rejected_tier(tiers)
        if self.state == 'to_approve' and self.validation_status == 'rejected':
            self.sudo().restart_validation()
            self._accrual_write_state({'state': 'draft'})
        return res

    # ------------------------------------------------------------------
    # Inventario
    # ------------------------------------------------------------------
    def _accrual_create_moves(self):
        """Movimientos de la ubicación de la obra a su ubicación de consumo,
        por material y partida, con fecha de corte y la analítica de la
        partida. Después, el ajuste nativo de lo contado."""
        self.ensure_one()
        lines = self.line_ids.filtered(
            lambda l: l.qty_reported > 0 and (not l.unplanned or l.treatment != 'foreign'))
        if not lines:
            return
        if not self.location_id or not self.consumption_location_id:
            raise UserError(self.env._(
                'La obra %s no tiene ubicación o ubicación de consumo: configúrelas en la obra '
                '(pestaña del planificador) o la ubicación de consumo por defecto en Ajustes.',
                self.project_id.display_name))
        picking_type = self.env['stock.picking.type'].sudo().search([
            ('code', '=', 'internal'), ('company_id', '=', self.company_id.id)], limit=1)
        Picking_sudo = self.env['stock.picking'].sudo()
        picking = Picking_sudo.create({
            'picking_type_id': picking_type.id, 'location_id': self.location_id.id,
            'location_dest_id': self.consumption_location_id.id,
            'origin': self.name, 'company_id': self.company_id.id,
            'move_ids': [(0, 0, {
                'product_id': line.product_id.id, 'product_uom': line.uom_id.id,
                'product_uom_qty': line.qty_reported, 'location_id': self.location_id.id,
                'location_dest_id': self.consumption_location_id.id,
                'company_id': self.company_id.id,
                'analytic_distribution': line._accrual_distribution(),
                'construction_consumption_line_id': line.id,
            }) for line in lines],
        })
        picking.action_confirm()
        for move in picking.move_ids:
            move.quantity = move.product_uom_qty
            move.picked = True
        picking.with_context(skip_backorder=True, cancel_backorder=True).button_validate()
        moment = self.company_id._construction_site_datetime(self.cutoff_date, end=True) \
            if hasattr(self.company_id, '_construction_site_datetime') else self.cutoff_date
        picking.write({'date_done': moment})
        picking.move_ids.write({'date': moment})
        picking.move_ids.move_line_ids.write({'date': moment})
        self.sudo().picking_id = picking
        self._accrual_apply_count()

    def _accrual_apply_count(self):
        """Lo contado por el residente se ajusta con el inventario nativo."""
        self.ensure_one()
        quants = self.env['stock.quant'].sudo().search([
            ('location_id', 'child_of', self.location_id.id), ('inventory_quantity_set', '=', True)])
        if quants:
            quants.action_apply_inventory()

    def _accrual_undo_moves(self):
        """Devuelve a la obra lo consumido por un reporte aprobado: una
        transferencia inversa, de la ubicación de consumo a la de la obra, con
        las mismas cantidades y analítica. El asistente de devolución de Odoo
        19 no devuelve movimientos hacia una ubicación de inventario (paquete
        10: «Devolver» un consumo aprobado fallaba)."""
        self.ensure_one()
        picking = self.picking_id.sudo()
        if not picking or picking.state != 'done':
            return
        # sudo: el inventario lo mueve el sistema al devolver el reporte.
        returned = picking.copy({
            'location_id': picking.location_dest_id.id,
            'location_dest_id': picking.location_id.id,
            'origin': self.env._('Devolución de %s', picking.name),
            'move_ids': [(0, 0, {
                'product_id': move.product_id.id, 'product_uom': move.product_uom.id,
                'product_uom_qty': move.quantity, 'location_id': move.location_dest_id.id,
                'location_dest_id': move.location_id.id, 'company_id': move.company_id.id,
                'analytic_distribution': move.analytic_distribution,
            }) for move in picking.move_ids if move.state == 'done' and move.quantity],
        })
        returned.action_confirm()
        for move in returned.move_ids:
            move.quantity = move.product_uom_qty
            move.picked = True
        returned.with_context(skip_backorder=True, cancel_backorder=True).button_validate()
        self.sudo().picking_id = False

    def action_request_count(self):
        """«Pedir conteo físico»: la solicitud nativa de Inventario sobre la
        ubicación de la obra; el residente cuenta en el portal."""
        for record in self:
            if not (record.can_review or record.construction_coordinator_id == self.env.user
                    or self.env['construction.accrual.scope']._accrual_is_admin()):
                raise AccessError(self.env._('Pide el conteo el coordinador de obra.'))
            quants = self.env['stock.quant'].sudo().search([
                ('location_id', 'child_of', record.location_id.id), ('quantity', '>', 0)])
            quants.write({'inventory_date': record.cutoff_date,
                          'user_id': record.construction_coordinator_id.id or self.env.user.id})
            record.sudo().count_requested = True
            record.sudo().message_post(body=self.env._('Conteo físico pedido al residente.'))
        return True

    # ------------------------------------------------------------------
    # Para el cierre de costos (CR-87)
    # ------------------------------------------------------------------
    def _accrual_calculated_lines(self):
        """[(distribución, importe)] de lo calculado por el sistema de un
        reporte sin aprobar."""
        self.ensure_one()
        return [(line._accrual_distribution(), line.amount_calculated)
                for line in self.line_ids if line.amount_calculated and not line.unplanned]


class ConstructionAccrualConsumptionLine(models.Model):
    _name = 'construction.accrual.consumption.line'
    _description = 'Material del reporte de consumo'
    _order = 'consumption_id, unplanned, task_id, id'

    consumption_id = fields.Many2one('construction.accrual.consumption', required=True,
                                     ondelete='cascade', index=True)
    company_id = fields.Many2one(related='consumption_id.company_id', store=True)
    currency_id = fields.Many2one(related='consumption_id.currency_id')
    project_id = fields.Many2one(related='consumption_id.project_id', store=True)
    state = fields.Selection(related='consumption_id.state', store=True)
    task_id = fields.Many2one('project.task', string='Partida')
    plan_line_id = fields.Many2one('construction.resource.plan.line', string='Línea del plan')
    product_id = fields.Many2one('product.product', string='Material', required=True)
    uom_id = fields.Many2one('uom.uom', string='Unidad')
    qty_planned = fields.Float(string='Planificado', digits='Product Unit')
    progress = fields.Float(string='Avance al corte', digits=(16, 6))
    qty_previous = fields.Float(string='Consumo anterior', digits='Product Unit')
    qty_calculated = fields.Float(string='Calculado', digits='Product Unit')
    qty_reported = fields.Float(string='Reportado', digits='Product Unit')
    qty_stock = fields.Float(string='Existencia', digits='Product Unit')
    cost = fields.Float(string='Costo unitario', digits='Product Price')
    has_movement = fields.Boolean(
        string='Con movimiento', compute='_compute_has_movement', store=True,
        help='Tiene calculado, reportado o existencia.')
    cost_source = fields.Selection(
        [('location', 'Ubicación de la obra'), ('company', 'Costo de la compañía')],
        string='Origen del costo',
        help='Ubicación de la obra: promedio ponderado móvil de las entradas a la ubicación hasta '
             'el corte. Costo de la compañía: el material no tuvo entradas en la ubicación.')
    difference = fields.Float(string='Diferencia', compute='_compute_difference', store=True,
                              digits='Product Unit')
    difference_pct = fields.Float(string='Diferencia (%)', compute='_compute_difference',
                                  store=True)
    over_tolerance = fields.Boolean(compute='_compute_difference', store=True)
    amount_planned = fields.Monetary(string='Planificado S/', compute='_compute_amounts',
                                     store=True)
    amount_calculated = fields.Monetary(string='Calculado S/', compute='_compute_amounts',
                                        store=True)
    amount_reported = fields.Monetary(string='Reportado S/', compute='_compute_amounts',
                                      store=True)
    reason = fields.Char(string='Motivo')
    manual = fields.Boolean(string='Agregado por el residente')
    unplanned = fields.Boolean(string='Material sin partida')
    treatment = fields.Selection(TREATMENTS, string='Tratamiento')
    replaced_plan_line_id = fields.Many2one('construction.resource.plan.line',
                                            string='Material reemplazado')
    conformity_attachment_ids = fields.Many2many(
        'ir.attachment', 'construction_consumption_conformity_rel', 'line_id', 'attachment_id',
        string='Conformidad del cliente')
    change_id = fields.Many2one('construction.change.order', string='Cambio de obra',
                                readonly=True)
    qty_counted = fields.Float(string='Contado', digits='Product Unit')
    qty_by_count = fields.Float(string='Consumo por conteo', digits='Product Unit')

    @api.depends('qty_calculated', 'qty_reported', 'consumption_id.tolerance', 'unplanned')
    def _compute_difference(self):
        for line in self:
            line.difference = line.qty_reported - line.qty_calculated
            base = line.qty_calculated
            line.difference_pct = (line.difference / base * 100.0) if base else (
                100.0 if line.difference else 0.0)
            line.over_tolerance = not line.unplanned and \
                abs(line.difference_pct) > (line.consumption_id.tolerance or 0.0) + 1e-9

    @api.depends('qty_calculated', 'qty_reported', 'qty_stock')
    def _compute_has_movement(self):
        for line in self:
            line.has_movement = bool(line.qty_calculated or line.qty_reported or line.qty_stock)

    @api.depends('qty_planned', 'qty_calculated', 'qty_reported', 'cost')
    def _compute_amounts(self):
        for line in self:
            currency = line.currency_id or line.consumption_id.company_id.currency_id
            line.amount_planned = currency.round(line.qty_planned * line.cost)
            line.amount_calculated = currency.round(line.qty_calculated * line.cost)
            line.amount_reported = currency.round(line.qty_reported * line.cost)

    def _accrual_distribution(self):
        self.ensure_one()
        if self.plan_line_id.analytic_distribution:
            return self.plan_line_id.analytic_distribution
        account = self.project_id.account_id
        return {str(account.id): 100} if account else False

    def _accrual_report(self, values, reason=None):
        """El residente corrige «Reportado» o clasifica el material sin
        partida (portal)."""
        allowed = {'qty_reported', 'reason', 'treatment', 'task_id', 'replaced_plan_line_id',
                   'qty_counted'}
        # sudo: la persona del portal no tiene acceso interno; se comprueba
        # que es el residente de la obra antes de escribir.
        lines_sudo = self.sudo()
        report_sudo = lines_sudo.consumption_id
        report_sudo.with_env(self.env)._accrual_resident_check()
        if any(state != 'draft' for state in report_sudo.mapped('state')):
            raise UserError(self.env._('El reporte ya fue enviado.'))
        clean = {key: value for key, value in values.items() if key in allowed}
        if reason is not None:
            clean['reason'] = reason
        lines_sudo.write(clean)
        if 'qty_counted' in clean:
            lines_sudo._accrual_count_consumption()
        return True

    def _accrual_count_consumption(self):
        """Consumo por conteo = saldo inicial + ingresos − devoluciones y
        traslados − contado. Deja lo contado en el inventario nativo, que se
        ajusta al aprobarse el reporte."""
        for line in self:
            report = line.consumption_id
            initial, incoming, outgoing = line._accrual_flows()
            line.qty_by_count = initial + incoming - outgoing - line.qty_counted
            quant = self.env['stock.quant'].sudo().search([
                ('location_id', '=', report.location_id.id),
                ('product_id', '=', line.product_id.id)], limit=1)
            if quant:
                # Lo contado es lo que queda en la obra al corte: el ajuste
                # nativo, después del consumo reportado, lleva la diferencia.
                quant.inventory_quantity = line.qty_counted

    def _accrual_flows(self):
        """(saldo al inicio del periodo, ingresos, salidas) del material en la
        ubicación de la obra entre el inicio del periodo y el corte."""
        self.ensure_one()
        report = self.consumption_id
        site = report.location_id
        company = report.company_id
        start = company._construction_site_day_bounds(report.period_id.date_from)[0]
        end = company._construction_site_day_bounds(report.cutoff_date)[1]
        Move_sudo = self.env['stock.move'].sudo()
        base = [('product_id', '=', self.product_id.id), ('state', '=', 'done')]

        def total(domain):
            return sum(Move_sudo.search(base + domain).mapped('product_qty'))
        inside = [('location_dest_id', 'child_of', site.id)]
        outside_src = [('location_id', 'not child_of', site.id)]
        incoming = total(inside + outside_src + [('date', '>=', start), ('date', '<', end)])
        outgoing = total([('location_id', 'child_of', site.id),
                          ('location_dest_id', 'not child_of', site.id),
                          ('date', '>=', start), ('date', '<', end)])
        before_in = total(inside + outside_src + [('date', '<', start)])
        before_out = total([('location_id', 'child_of', site.id),
                            ('location_dest_id', 'not child_of', site.id), ('date', '<', start)])
        return before_in - before_out, incoming, outgoing


class ConstructionAccrualConsumptionMenu(models.Model):
    _inherit = 'construction.accrual.consumption'

    @api.model
    def action_accrual_open_list(self):
        """Aprobaciones de obra › Consumos de obra: solo las obras del
        alcance del puesto; por defecto, lo que me toca aprobar."""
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
            'type': 'ir.actions.act_window', 'name': self.env._('Consumos de obra'),
            'res_model': self._name, 'view_mode': 'list,form',
            'views': [(False, 'list'), (False, 'form')], 'domain': domain,
            'context': {'create': False, 'search_default_to_review_me': 1},
        }
