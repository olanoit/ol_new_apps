# -*- coding: utf-8 -*-
"""Cierre de costos del mes (paquete 9, CR-87).

Uno por periodo de cierre. «Traer costos» arma, por obra y fuente, el costo a
la fecha de corte partido en lo aprobado y lo calculado por el sistema. Las
líneas que deja (`construction.accrual.cost.line`) son el modelo de líneas del
cierre: de ellas leen el Inicio y los reportes, que no recalculan nada.

Cada fuente la entrega un gancho (`_accrual_cost_sources`), que amplía cada
puente con ``super()``: personal y coordinación (tareo y planilla), materiales
(consumo), contratas (devengo de contratas). Este módulo da equipos, caja
chica, servicios sin factura, postventa y los otros costos del contador.

«Generar asientos» contabiliza lo que todavía no está en la contabilidad:
el consumo y la caja chica calculados (con reversión), el uso de equipos, los
otros costos del contador, las reclasificaciones y los diferimientos de lo
posterior al corte. Los asientos de personal y de contratas son de sus pasos.
"""
from collections import defaultdict

from dateutil.relativedelta import relativedelta

from odoo import api, fields, models
from odoo.exceptions import UserError

SOURCES = [
    ('labor', 'Personal'),
    ('materials', 'Materiales'),
    ('contracts', 'Contratas'),
    ('equipment', 'Equipos'),
    ('cash', 'Caja chica'),
    ('services', 'Servicios sin factura'),
    ('postsale', 'Postventa y garantía'),
    ('other', 'Otros costos'),
    ('coordination', 'Coordinación'),
]
ORIGINS = [('approved', 'Aprobado'), ('calculated', 'Calculado por el sistema'),
           ('estimate', 'Estimado del contador')]
EXPENSE_TYPES = ('expense', 'expense_direct_cost', 'expense_depreciation')


class ConstructionAccrualCostClosing(models.Model):
    _name = 'construction.accrual.cost.closing'
    _description = 'Cierre de costos del mes'
    _inherit = ['mail.thread']
    _order = 'period_id desc'
    _check_company_auto = True

    name = fields.Char(related='period_id.name', string='Periodo')
    period_id = fields.Many2one('construction.accrual.period', string='Periodo de cierre',
                                required=True, ondelete='cascade', readonly=True,
                                check_company=True)
    company_id = fields.Many2one(related='period_id.company_id', store=True)
    currency_id = fields.Many2one(related='company_id.currency_id')
    cutoff_date = fields.Date(related='period_id.cutoff_date')
    state = fields.Selection([('draft', 'Borrador'), ('generated', 'Asientos generados'),
                              ('closed', 'Cerrado')], default='draft', required=True,
                             readonly=True, tracking=True)
    line_ids = fields.One2many('construction.accrual.cost.line', 'closing_id',
                               string='Líneas del cierre', readonly=True)
    site_ids = fields.One2many('construction.accrual.cost.site', 'closing_id',
                               string='Obras', readonly=True)
    other_ids = fields.One2many('construction.accrual.cost.other', 'closing_id',
                                string='Otros costos del contador')
    deferral_ids = fields.One2many('construction.accrual.cost.deferral', 'closing_id',
                                   string='Costos posteriores al corte')
    move_ids = fields.Many2many('account.move', string='Asientos', readonly=True, copy=False)
    amount_total = fields.Monetary(string='Costo devengado', compute='_compute_totals',
                                   store=True)
    amount_calculated = fields.Monetary(string='Calculado por el sistema',
                                        compute='_compute_totals', store=True)

    _period_unique = models.Constraint('unique(period_id)',
                                       'El periodo ya tiene su cierre de costos.')

    #: Lo único que el contador escribe en la ficha: sus otros costos y qué
    #: diferir. Lo demás lo escriben las acciones con sudo.
    _ACCOUNTANT_FIELDS = frozenset({'other_ids', 'deferral_ids'})

    def write(self, vals):
        if not self.env.su and set(vals) - self._ACCOUNTANT_FIELDS:
            raise UserError(self.env._('El cierre de costos se cambia con sus botones.'))
        if not self.env.su:
            for record in self:
                record.period_id._accrual_check()
                record.period_id._accrual_check_editable()
                if record.state != 'draft':
                    raise UserError(self.env._('Vuelva a borrador para cambiar otros costos.'))
        return super().write(vals)

    @api.depends('line_ids.amount', 'line_ids.origin')
    def _compute_totals(self):
        for record in self:
            record.amount_total = sum(record.line_ids.mapped('amount'))
            record.amount_calculated = sum(record.line_ids.filtered(
                lambda l: l.origin != 'approved').mapped('amount'))

    # ------------------------------------------------------------------
    # Fuentes
    # ------------------------------------------------------------------
    def _accrual_cost_sources(self, project):
        """[{'source', 'origin', 'amount', 'task_id'?, 'name'?}] de la obra.
        Cada puente suma las suyas con ``super()``."""
        self.ensure_one()
        rows = []
        rows += self._accrual_equipment_rows(project)
        rows += self._accrual_cash_rows(project)
        rows += self._accrual_services_rows(project)
        rows += self._accrual_postsale_rows(project)
        for other in self.other_ids.filtered(lambda o: o.project_id == project):
            rows.append({'source': 'other', 'origin': 'estimate' if other.kind == 'add'
                         else 'approved', 'amount': other._accrual_amount(),
                         'task_id': other.task_id.id, 'name': other.name})
        return rows

    def _accrual_equipment_rows(self, project):
        """Uso de equipos del periodo: hoy solo deja un apunte analítico sin
        cuenta contable; el cierre lo lleva a la contabilidad."""
        if 'construction.equipment.usage' not in self.env:
            return []
        period = self.period_id
        # sudo: el uso de equipos lo registra la obra.
        usages = self.env['construction.equipment.usage'].sudo().search([
            ('plan_line_id.project_id', '=', project.id),
            ('date', '>=', period.date_from), ('date', '<=', period.cutoff_date)])
        by_task = defaultdict(float)
        for usage in usages:
            by_task[usage.plan_line_id.task_id.id] += usage.amount
        return [{'source': 'equipment', 'origin': 'approved', 'amount': amount, 'task_id': task}
                for task, amount in by_task.items() if amount]

    def _accrual_cash_moves(self, project):
        """Comprobantes de caja chica del portal de la obra en el periodo."""
        Move = self.env['account.move']
        if 'construction_portal_project_id' not in Move._fields:
            return Move
        period = self.period_id
        # sudo: las rendiciones son de Contabilidad.
        return Move.sudo().search([
            ('construction_portal_project_id', '=', project.id),
            ('move_type', '=', 'in_invoice'), ('state', 'in', ('draft', 'posted')),
            ('invoice_date', '>=', period.date_from), ('invoice_date', '<=', period.cutoff_date)])

    def _accrual_cash_rows(self, project):
        rows = []
        for move in self._accrual_cash_moves(project):
            rows.append({'source': 'cash',
                         'origin': 'approved' if move.state == 'posted' else 'calculated',
                         'amount': move.amount_untaxed, 'name': move.ref or move.name})
        return rows

    def _accrual_services_rows(self, project):
        """Servicios que no son de contrata, recibidos y sin factura al corte:
        los devenga el asistente nativo de la orden de compra."""
        account = project.account_id
        if not account:
            return []
        cutoff = self.cutoff_date
        # sudo: las órdenes son de Compras.
        lines = self.env['purchase.order.line'].sudo().search([
            ('order_id.state', 'in', ('purchase', 'done')),
            ('product_id.type', '=', 'service'),
            ('analytic_distribution', 'in', account.ids),
            ('order_id.company_id', '=', self.company_id.id)])
        if 'construction_is_service_order' in lines.order_id._fields:
            lines = lines.filtered(lambda l: not l.order_id.construction_is_service_order)
        amount = 0.0
        for line in lines:
            pending = line.qty_received - line.qty_invoiced
            if pending > 0:
                share = sum(value for key, value in (line.analytic_distribution or {}).items()
                            if str(account.id) in key.split(',')) / 100.0
                amount += pending * line.price_unit * share
        return [{'source': 'services', 'origin': 'calculated', 'amount': amount}] if amount \
            else []

    def _accrual_postsale_rows(self, project):
        """Apuntes de la obra en la cuenta analítica de postventa."""
        postsale = self.company_id.construction_postsale_analytic_id
        if not postsale or not project.account_id:
            return []
        period = self.period_id
        Line_sudo = self.env['account.analytic.line'].sudo()
        domain = project.sudo()._construction_analytic_domain(
            EXPENSE_TYPES, period.date_from, period.cutoff_date)
        column = postsale.plan_id._column_name() if postsale.plan_id else 'account_id'
        amount = -(Line_sudo._read_group(list(domain) + [(column, '=', postsale.id)], [],
                                         ['amount:sum'])[0][0] or 0.0)
        return [{'source': 'postsale', 'origin': 'approved', 'amount': amount}] if amount else []

    # ------------------------------------------------------------------
    # Traer costos
    # ------------------------------------------------------------------
    def action_bring_costs(self):
        self.ensure_one()
        self.period_id._accrual_check()
        self.period_id._accrual_check_editable()
        if self.state != 'draft':
            raise UserError(self.env._('Vuelva a borrador antes de traer los costos.'))
        self._accrual_bring_costs()
        return True

    def _accrual_bring_costs(self):
        self.ensure_one()
        Line_sudo = self.env['construction.accrual.cost.line'].sudo()
        self.sudo().line_ids.unlink()
        self.sudo().site_ids.unlink()
        rows = []
        for project in self.period_id._accrual_sites():
            for row in self._accrual_cost_sources(project):
                if not row.get('amount'):
                    continue
                rows.append(dict(row, closing_id=self.id, project_id=project.id))
        Line_sudo.create(rows)
        self._accrual_build_sites()
        self._accrual_find_deferrals()

    def _accrual_build_sites(self):
        Site_sudo = self.env['construction.accrual.cost.site'].sudo()
        groups = defaultdict(lambda: defaultdict(float))
        calculated = defaultdict(float)
        for line in self.line_ids:
            groups[line.project_id][line.source] += line.amount
            if line.origin != 'approved':
                calculated[line.project_id] += line.amount
        values = []
        for project, by_source in groups.items():
            row = {'closing_id': self.id, 'project_id': project.id,
                   'amount_calculated': calculated[project]}
            row.update({'amount_%s' % source: amount for source, amount in by_source.items()})
            values.append(row)
        Site_sudo.create(values)

    def _accrual_find_deferrals(self):
        """Costos con fecha posterior al corte y dentro del mes contable:
        comprobantes con la analítica de la obra."""
        self.ensure_one()
        period = self.period_id
        month_end = period.cutoff_date.replace(day=1) + relativedelta(day=31)
        self.sudo().deferral_ids.filtered(lambda d: not d.move_id).unlink()
        if period.cutoff_date >= month_end:
            return
        Deferral_sudo = self.env['construction.accrual.cost.deferral'].sudo()
        known = set(self.deferral_ids.move_line_id.ids)
        for project in period._accrual_sites():
            account = project.account_id
            if not account:
                continue
            # sudo: lectura de los comprobantes de la obra.
            lines = self.env['account.move.line'].sudo().search([
                ('parent_state', '=', 'posted'), ('analytic_distribution', 'in', account.ids),
                ('account_id.account_type', 'in', EXPENSE_TYPES),
                ('date', '>', period.cutoff_date), ('date', '<=', month_end),
                ('move_id.construction_accrual_source', '=', False)])
            Deferral_sudo.create([{
                'closing_id': self.id, 'project_id': project.id, 'move_line_id': line.id,
                'name': line.move_id.name + ' · ' + (line.name or ''),
                'amount': line.balance, 'selected': True}
                for line in lines if line.id not in known])

    # ------------------------------------------------------------------
    # Asientos
    # ------------------------------------------------------------------
    def action_generate(self):
        """«Generar asientos»: uno por tipo, en el diario del cierre."""
        self.ensure_one()
        self.period_id._accrual_check()
        self.period_id._accrual_check_editable()
        if self.state != 'draft':
            raise UserError(self.env._('Los asientos ya están generados.'))
        period = self.period_id
        moves = self.env['account.move']
        # sudo: las líneas salen de documentos de otras áreas (plan, consumo,
        # caja chica); quien cierra ya pasó la comprobación de su alcance.
        entries = self.sudo()._accrual_entry_lines()
        for kind, (lines, reverse) in entries.items():
            moves |= period._accrual_create_move(
                'cost_closing' if kind != 'deferral' else 'deferral', lines,
                self.env._('Cierre de costos · %(kind)s · %(period)s', kind=kind,
                           period=period.name), reverse=reverse,
                date=self._accrual_entry_date(kind))
        self.sudo().write({'state': 'generated', 'move_ids': [(6, 0, moves.ids)]})
        self.sudo().deferral_ids.filtered('selected').write({'done': True})
        return True

    def _accrual_entry_date(self, kind):
        if kind == 'deferral':
            return self.cutoff_date.replace(day=1) + relativedelta(day=31)
        return self.cutoff_date

    def _accrual_entry_lines(self):
        """{tipo: (líneas, ¿con reversión?)}. Los puentes suman los suyos."""
        self.ensure_one()
        result = {}
        equipment = self._accrual_equipment_lines()
        if equipment:
            result[self.env._('equipos')] = (equipment, False)
        others, reclass = self._accrual_other_lines()
        if others:
            result[self.env._('otros costos')] = (others, True)
        if reclass:
            result[self.env._('reclasificaciones')] = (reclass, False)
        cash = self._accrual_cash_lines()
        if cash:
            result[self.env._('caja chica')] = (cash, True)
        deferral = self._accrual_deferral_lines()
        if deferral:
            result['deferral'] = (deferral, True)
        return result

    def _accrual_require(self, *names):
        company = self.company_id
        missing = [company._fields[name].string for name in names if not company[name]]
        if missing:
            raise UserError(self.env._(
                'Configure en Ajustes › Planificación de obra › Cierre del devengado: %s.',
                ', '.join(missing)))
        return [company[name] for name in names]

    def _accrual_equipment_lines(self):
        rows = self.line_ids.filtered(lambda l: l.source == 'equipment')
        if not rows:
            return []
        cost, absorbed = self._accrual_require('construction_accrual_equipment_account_id',
                                               'construction_accrual_equipment_credit_id')
        lines, total = [], 0.0
        for row in rows:
            lines.append({'name': self.env._('Uso de equipos: %s', row.project_id.name),
                          'account_id': cost.id, 'debit': row.amount,
                          'analytic_distribution': row._accrual_distribution()})
            total += row.amount
        lines.append({'name': self.env._('Equipos propios absorbidos'), 'account_id': absorbed.id,
                      'credit': self.company_id.currency_id.round(total)})
        return lines

    def _accrual_other_lines(self):
        """(otros costos agregados, reclasificaciones de apuntes)."""
        others, reclass = [], []
        adds = self.other_ids.filtered(lambda o: o.kind == 'add')
        if adds:
            (credit,) = self._accrual_require('construction_accrual_other_credit_id')
            total = 0.0
            for other in adds:
                others.append({'name': other.name, 'account_id': other.account_id.id,
                               'debit': other.amount,
                               'analytic_distribution': other._accrual_distribution()})
                total += other.amount
            others.append({'name': self.env._('Costos estimados por pagar'),
                           'account_id': credit.id,
                           'credit': self.company_id.currency_id.round(total)})
        for other in self.other_ids.filtered(lambda o: o.kind == 'reclass'):
            line = other.analytic_line_id
            amount = other._accrual_amount()
            account = line.general_account_id
            original = {str(line.account_id.id): 100} if line.account_id else False
            reclass.append({'name': self.env._('Reclasificación: %s', line.name or ''),
                            'account_id': account.id, 'credit': amount,
                            'analytic_distribution': original})
            reclass.append({'name': self.env._('Reclasificación: %s', line.name or ''),
                            'account_id': account.id, 'debit': amount,
                            'analytic_distribution': other._accrual_distribution()})
        return others, reclass

    def _accrual_cash_lines(self):
        """Caja chica rendida y sin contabilizar al corte: se devenga con
        reversión."""
        drafts = self.env['account.move']
        for project in self.period_id._accrual_sites():
            drafts |= self._accrual_cash_moves(project).filtered(lambda m: m.state == 'draft')
        if not drafts:
            return []
        (credit,) = self._accrual_require('construction_accrual_other_credit_id')
        lines, total = [], 0.0
        for line in drafts.invoice_line_ids.filtered(lambda l: l.display_type == 'product'):
            lines.append({'name': self.env._('Caja chica: %s', line.name or ''),
                          'account_id': line.account_id.id, 'debit': line.price_subtotal,
                          'analytic_distribution': line.analytic_distribution or False})
            total += line.price_subtotal
        lines.append({'name': self.env._('Rendiciones por contabilizar'), 'account_id': credit.id,
                      'credit': self.company_id.currency_id.round(total)})
        return lines

    def _accrual_deferral_lines(self):
        """«Diferir al periodo siguiente»: a gastos por devengar con fecha
        del último día del mes; vuelven al gasto el primero del mes
        siguiente. Los comprobantes conservan su fecha."""
        selected = self.deferral_ids.filtered(lambda d: d.selected and not d.done)
        if not selected:
            return []
        (deferred,) = self._accrual_require('construction_accrual_deferral_account_id')
        lines, total = [], 0.0
        for row in selected:
            source = row.move_line_id
            account = source.account_id if source else self.company_id[
                'construction_accrual_deferral_expense_id']
            if not account:
                raise UserError(self.env._(
                    'Falta la cuenta de gasto de %s: configure «Gasto de personal posterior al '
                    'corte» en Ajustes › Planificación de obra › Cierre del devengado, o '
                    'desmarque «Diferir» en esa fila.', row.name))
            lines.append({'name': self.env._('Diferido: %s', row.name), 'account_id': account.id,
                          'credit': row.amount,
                          'analytic_distribution': source.analytic_distribution if source
                          else row._accrual_distribution()})
            total += row.amount
        lines.append({'name': self.env._('Gastos por devengar'), 'account_id': deferred.id,
                      'debit': self.company_id.currency_id.round(total)})
        return lines

    def _accrual_draft_incomes(self):
        """(contabilizados, revisados) del cierre de ingresos del periodo."""
        incomes = self.env['construction.accrual.income'].sudo().search(
            [('period_id', '=', self.period_id.id)])
        return (incomes.filtered(lambda r: r.state == 'posted'),
                incomes.filtered(lambda r: r.state == 'reviewed'))

    def action_draft(self):
        """«Volver a borrador» (paquete 10, CR-91, punto 6): no procede con
        cierres de ingresos contabilizados; antes de anular, un diálogo lista
        lo que se anula. Los cierres de ingresos revisados vuelven a borrador:
        su costo ya no es el final."""
        self.ensure_one()
        self.period_id._accrual_check()
        self.period_id._accrual_check_editable()
        posted, reviewed = self._accrual_draft_incomes()
        if posted:
            raise UserError(self.env._(
                'Vuelva a borrador primero los cierres de ingresos contabilizados: %s.',
                ', '.join(posted.mapped('project_id.display_name'))))
        if not self.env.context.get('accrual_draft_confirmed'):
            wizard = self.env['construction.accrual.confirm.wizard'].create({
                'closing_id': self.id, 'message': self._accrual_draft_summary(reviewed)})
            return {'type': 'ir.actions.act_window', 'name': self.env._('Volver a borrador'),
                    'res_model': wizard._name, 'res_id': wizard.id, 'view_mode': 'form',
                    'views': [(False, 'form')], 'target': 'new'}
        self.period_id._accrual_cancel_moves(self.move_ids)
        self.sudo().write({'state': 'draft', 'move_ids': [(5, 0, 0)]})
        self.sudo().deferral_ids.write({'done': False})
        reviewed.write({'state': 'draft', 'reviewed_by_id': False})
        for income in reviewed:
            income.message_post(body=self.env._(
                'Vuelve a borrador: el cierre de costos del mes volvió a borrador.'))
        self.period_id._accrual_handoff_done('compute', 'review', 'post')
        return True

    def _accrual_draft_summary(self, reviewed):
        """Texto del diálogo de confirmación: qué se anula."""
        lines = [self.env._('Se anulan los asientos del cierre de costos:')]
        lines += ['• %s' % move.display_name for move in self.sudo().move_ids
                  if move.state == 'posted'] or [self.env._('• (sin asientos contabilizados)')]
        if reviewed:
            lines.append(self.env._('Vuelven a borrador los cierres de ingresos revisados:'))
            lines += ['• %s' % name for name in reviewed.mapped('project_id.display_name')]
        return '\n'.join(lines)

    def action_to_income(self):
        """«Pasar al cierre de ingresos»: el costo de cada obra queda listo.
        Con los asientos del mes ya contabilizados, se recalculan y guardan
        los indicadores de cada obra a la fecha de corte (CR-91, punto 2) y
        quien hace el cierre recibe la actividad de calcular."""
        self.ensure_one()
        self.period_id._accrual_check()
        if self.state != 'generated':
            raise UserError(self.env._('Genere los asientos antes de pasar al cierre de ingresos.'))
        self.sudo().state = 'closed'
        self.period_id.sudo().progress_ids._accrual_refresh_indicators()
        self.period_id._accrual_handoff('compute')
        return True


class ConstructionAccrualCostLine(models.Model):
    """Líneas del cierre: una cifra por obra, partida, fuente y origen. De
    aquí leen el Inicio y los reportes (CR-90, punto 5)."""
    _name = 'construction.accrual.cost.line'
    _description = 'Línea del cierre de costos'
    _order = 'closing_id, project_id, source'

    closing_id = fields.Many2one('construction.accrual.cost.closing', required=True,
                                 ondelete='cascade', index=True)
    period_id = fields.Many2one(related='closing_id.period_id', store=True, index=True)
    company_id = fields.Many2one(related='closing_id.company_id', store=True)
    currency_id = fields.Many2one(related='closing_id.currency_id')
    project_id = fields.Many2one('project.project', string='Obra', required=True, index=True)
    task_id = fields.Many2one('project.task', string='Partida')
    source = fields.Selection(SOURCES, string='Fuente', required=True)
    origin = fields.Selection(ORIGINS, string='Origen', required=True, default='approved')
    amount = fields.Monetary(string='Importe')
    name = fields.Char(string='Detalle')

    def _accrual_distribution(self):
        """La cuenta de la obra más las de la ruta de la partida."""
        self.ensure_one()
        accounts = self.project_id.account_id
        if self.task_id and hasattr(self.task_id, '_construction_path_accounts'):
            accounts |= self.task_id._construction_path_accounts()
        return {','.join(str(account_id) for account_id in accounts.ids): 100} \
            if accounts else False


class ConstructionAccrualCostSite(models.Model):
    _name = 'construction.accrual.cost.site'
    _description = 'Cierre de costos por obra'
    _order = 'closing_id, project_id'

    closing_id = fields.Many2one('construction.accrual.cost.closing', required=True,
                                 ondelete='cascade', index=True)
    company_id = fields.Many2one(related='closing_id.company_id', store=True)
    currency_id = fields.Many2one(related='closing_id.currency_id')
    project_id = fields.Many2one('project.project', string='Obra', required=True)
    amount_labor = fields.Monetary(string='Personal')
    amount_materials = fields.Monetary(string='Materiales')
    amount_contracts = fields.Monetary(string='Contratas')
    amount_equipment = fields.Monetary(string='Equipos')
    amount_cash = fields.Monetary(string='Caja chica')
    amount_services = fields.Monetary(string='Servicios sin factura')
    amount_postsale = fields.Monetary(string='Postventa y garantía')
    amount_other = fields.Monetary(string='Otros costos')
    amount_coordination = fields.Monetary(string='Coordinación')
    amount_total = fields.Monetary(string='Total', compute='_compute_total', store=True)
    amount_calculated = fields.Monetary(string='Calculado por el sistema')

    @api.depends('amount_labor', 'amount_materials', 'amount_contracts', 'amount_equipment',
                 'amount_cash', 'amount_services', 'amount_postsale', 'amount_other',
                 'amount_coordination')
    def _compute_total(self):
        for row in self:
            row.amount_total = sum(row['amount_%s' % source] for source, _label in SOURCES)

    def action_open_lines(self):
        self.ensure_one()
        return {'type': 'ir.actions.act_window', 'name': self.project_id.display_name,
                'res_model': 'construction.accrual.cost.line', 'view_mode': 'list',
                'views': [(False, 'list')],
                'domain': [('closing_id', '=', self.closing_id.id),
                           ('project_id', '=', self.project_id.id)],
                'context': {'create': False}}


class ConstructionAccrualCostOther(models.Model):
    _name = 'construction.accrual.cost.other'
    _description = 'Otro costo del contador'
    _order = 'closing_id, id'

    closing_id = fields.Many2one('construction.accrual.cost.closing', required=True,
                                 ondelete='cascade', index=True)
    company_id = fields.Many2one(related='closing_id.company_id', store=True)
    currency_id = fields.Many2one(related='closing_id.currency_id')
    kind = fields.Selection([('add', 'Agregar costo'),
                             ('reclass', 'Reclasificar un apunte de otro centro de costo')],
                            string='Tipo', required=True, default='add')
    name = fields.Char(string='Descripción', required=True)
    project_id = fields.Many2one('project.project', string='Obra', required=True,
                                 domain="[('is_construction_site', '=', True)]")
    task_id = fields.Many2one('project.task', string='Partida',
                              domain="[('project_id', '=', project_id)]")
    account_id = fields.Many2one('account.account', string='Cuenta',
                                 domain="[('account_type', 'in', ('expense', 'expense_direct_cost'))]")
    amount = fields.Monetary(string='Importe')
    analytic_line_id = fields.Many2one('account.analytic.line', string='Apunte a reclasificar')
    percent = fields.Float(string='Porcentaje a la obra', default=100.0)
    attachment_ids = fields.Many2many('ir.attachment', 'construction_cost_other_attachment_rel',
                                      'other_id', 'attachment_id', string='Sustento')

    def _accrual_amount(self):
        self.ensure_one()
        if self.kind == 'reclass':
            return self.company_id.currency_id.round(
                -self.analytic_line_id.amount * self.percent / 100.0)
        return self.amount

    def _accrual_distribution(self):
        self.ensure_one()
        line = self.env['construction.accrual.cost.line'].new(
            {'project_id': self.project_id.id, 'task_id': self.task_id.id})
        return line._accrual_distribution()


class ConstructionAccrualCostDeferral(models.Model):
    _name = 'construction.accrual.cost.deferral'
    _description = 'Costo posterior al corte'
    _order = 'closing_id, project_id, id'

    closing_id = fields.Many2one('construction.accrual.cost.closing', required=True,
                                 ondelete='cascade', index=True)
    company_id = fields.Many2one(related='closing_id.company_id', store=True)
    currency_id = fields.Many2one(related='closing_id.currency_id')
    project_id = fields.Many2one('project.project', string='Obra')
    move_line_id = fields.Many2one('account.move.line', string='Comprobante', readonly=True)
    move_id = fields.Many2one(related='move_line_id.move_id', string='Asiento')
    name = fields.Char(string='Detalle')
    amount = fields.Monetary(string='Importe')
    selected = fields.Boolean(string='Diferir', default=True)
    done = fields.Boolean(string='Diferido', readonly=True)

    def _accrual_distribution(self):
        self.ensure_one()
        account = self.project_id.account_id
        return {str(account.id): 100} if account else False


class ResCompany(models.Model):
    _inherit = 'res.company'

    construction_postsale_analytic_id = fields.Many2one(
        'account.analytic.account', string='Cuenta analítica de postventa y garantía')
    construction_accrual_equipment_account_id = fields.Many2one(
        'account.account', string='Costo de equipos propios')
    construction_accrual_equipment_credit_id = fields.Many2one(
        'account.account', string='Equipos propios absorbidos')
    construction_accrual_other_credit_id = fields.Many2one(
        'account.account', string='Costos estimados por pagar',
        help='Contrapartida de los otros costos del contador y de la caja chica por '
             'contabilizar.')
    construction_accrual_deferral_account_id = fields.Many2one(
        'account.account', string='Gastos por devengar',
        help='Costos con fecha posterior al corte que pasan al periodo siguiente.')
    construction_accrual_deferral_expense_id = fields.Many2one(
        'account.account', string='Gasto de personal posterior al corte',
        help='Cuenta de gasto que se acredita al diferir la asistencia posterior al corte '
             '(paquete 10, CR-96): la planilla del mes llega en un asiento sin la persona.')


class ResConfigSettings(models.TransientModel):
    _inherit = 'res.config.settings'

    construction_postsale_analytic_id = fields.Many2one(
        related='company_id.construction_postsale_analytic_id', readonly=False)
    construction_accrual_equipment_account_id = fields.Many2one(
        related='company_id.construction_accrual_equipment_account_id', readonly=False)
    construction_accrual_equipment_credit_id = fields.Many2one(
        related='company_id.construction_accrual_equipment_credit_id', readonly=False)
    construction_accrual_other_credit_id = fields.Many2one(
        related='company_id.construction_accrual_other_credit_id', readonly=False)
    construction_accrual_deferral_account_id = fields.Many2one(
        related='company_id.construction_accrual_deferral_account_id', readonly=False)
    construction_accrual_deferral_expense_id = fields.Many2one(
        related='company_id.construction_accrual_deferral_expense_id', readonly=False)
