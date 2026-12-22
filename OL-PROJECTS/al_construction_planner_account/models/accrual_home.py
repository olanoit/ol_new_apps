# -*- coding: utf-8 -*-
"""Inicio de «Costos de obra» (paquete 9, CR-90; entrega 1: periodo en
curso, «Por hacer (míos)» y estado de las obras).

El servidor arma todo con el alcance del puesto: obras que ve y montos que
ve. La pantalla no filtra ni calcula. Los indicadores de cada obra son los
guardados al calcular su avance al corte; antes de eso, los de la cartera
del Inicio del planificador (a hoy)."""
from odoo import api, fields, models
from odoo.exceptions import AccessError, UserError

from .accrual_period import PERIOD_STATES

#: Claves de los indicadores que son montos.
COST_KEYS = ('cost',)
SALE_KEYS = ('margin_pct', 'income_cumulative')


class ConstructionAccrualHome(models.AbstractModel):
    _name = 'construction.accrual.home'
    _description = 'Inicio de Costos de obra'

    @api.model
    def _accrual_flags_or_raise(self):
        flags = self.env['construction.accrual.scope']._accrual_flags()
        if not flags:
            raise AccessError(self.env._('Su puesto no tiene alcance en Costos de obra.'))
        return flags

    @api.model
    def _accrual_visible_sites(self, period, flags):
        sites = period._accrual_sites()
        domain = self.env['construction.accrual.scope']._accrual_site_domain(flags)
        if not domain:
            return sites
        return self.env['project.project'].sudo().search([('id', 'in', sites.ids)] + domain)

    @api.model
    def get_data(self):
        flags = self._accrual_flags_or_raise()
        period = self.env['construction.accrual.period']._accrual_current()
        sites = self._accrual_visible_sites(period, flags)
        return {
            'flags': {key: flags[key] for key in ('see_qty', 'see_cost', 'see_sale',
                                                  'see_entries', 'approve_closing', 'admin')},
            'period': self._accrual_period_data(period),
            'todo': self._accrual_todo(period, sites, flags),
            'works': self._accrual_works(period, sites, flags),
            'kpis': self._accrual_kpis(period, sites, flags),
            'charts': self._accrual_charts(period, sites, flags),
            'currency': period.company_id.currency_id.symbol,
        }

    # ------------------------------------------------------------------
    # Indicadores y gráficas (de las líneas del cierre y de los cierres de
    # ingresos: ninguna cifra se recalcula aquí)
    # ------------------------------------------------------------------
    @api.model
    def _accrual_period_cost(self, period, sites):
        Line_sudo = self.env['construction.accrual.cost.line'].sudo()
        return Line_sudo._read_group([('period_id', '=', period.id),
                                      ('project_id', 'in', sites.ids)], [], ['amount:sum'])[0][0] \
            or 0.0

    @api.model
    def _accrual_kpis(self, period, sites, flags):
        Income_sudo = self.env['construction.accrual.income'].sudo()
        previous = period.previous_id
        cost = self._accrual_period_cost(period, sites) if flags['see_cost'] else None
        cost_previous = self._accrual_period_cost(previous, sites) \
            if previous and flags['see_cost'] else None
        incomes = Income_sudo.search([('period_id', '=', period.id),
                                      ('project_id', 'in', sites.ids),
                                      ('state', '!=', 'excluded')])
        income = sum(incomes.mapped('income_period')) if flags['see_sale'] else None
        unbilled, count, daily, late, cutoffs = 0.0, 0, 0.0, 0, []
        for project in sites:
            last = project.sudo()._construction_accrual_last_income()
            if last and last.income_cumulative > last.invoiced:
                amount = last.income_cumulative - last.invoiced
                unbilled += amount
                count += 1
                daily += last.sale_daily
                late += 1 if last.sale_days_late else 0
                cutoffs.append(last.cutoff_date)
        return {
            'cost': cost,
            'cost_previous': cost_previous,
            'cost_variation': (cost - cost_previous) / cost_previous
            if cost is not None and cost_previous else None,
            'income': income if incomes else None,
            'margin': (income - cost) / income if income and cost is not None else None,
            'unbilled': unbilled if flags['see_sale'] else None,
            'unbilled_count': count,
            # Paquete 10, CR-93: lo devengado sin facturar de las obras entre
            # la suma de sus ingresos previstos por día (no un promedio).
            'unbilled_days': unbilled / daily if daily else 0.0,
            # Los días son los del último cierre: van con su fecha de corte.
            'unbilled_cutoff': max(cutoffs).strftime('%d/%m') if cutoffs else '',
            'unbilled_late': late,
        }

    @api.model
    def _accrual_charts(self, period, sites, flags):
        result = {}
        Period = self.env['construction.accrual.period'].sudo()
        periods = Period.search([('company_id', '=', period.company_id.id),
                                 ('month', '<=', period.month)], order='month desc', limit=6)
        periods = periods.sorted('month')
        Line_sudo = self.env['construction.accrual.cost.line'].sudo()
        if flags['see_cost']:
            groups = Line_sudo._read_group(
                [('period_id', 'in', periods.ids), ('project_id', 'in', sites.ids)],
                ['period_id', 'source'], ['amount:sum'])
            buckets = {'labor': 'labor', 'materials': 'materials', 'contracts': 'contracts'}
            series = {p.id: {'labor': 0.0, 'materials': 0.0, 'contracts': 0.0, 'other': 0.0}
                      for p in periods}
            for line_period, source, amount in groups:
                series[line_period.id][buckets.get(source, 'other')] += amount or 0.0
            result['cost_by_source'] = [dict(series[p.id], label=p.name) for p in periods]
            origin = Line_sudo._read_group(
                [('period_id', '=', period.id), ('project_id', 'in', sites.ids)],
                ['origin'], ['amount:sum'])
            approved = sum(a or 0.0 for o, a in origin if o == 'approved')
            calculated = sum(a or 0.0 for o, a in origin if o != 'approved')
            total = approved + calculated
            result['approved_vs_calculated'] = {
                'approved': approved, 'calculated': calculated,
                'pct': approved / total if total else None}
        if flags['see_sale']:
            Income_sudo = self.env['construction.accrual.income'].sudo()
            rows = []
            for p in periods:
                incomes = Income_sudo.search([('period_id', '=', p.id),
                                              ('project_id', 'in', sites.ids),
                                              ('state', '!=', 'excluded')])
                if incomes:
                    rows.append({'label': p.name,
                                 'income': sum(incomes.mapped('income_cumulative')),
                                 'invoiced': sum(incomes.mapped('invoiced')),
                                 'collected': sum(incomes.mapped('collected'))})
            result['billing'] = rows
        return result

    @api.model
    def _accrual_period_data(self, period):
        steps = period.step_ids.sorted('sequence')
        following = period.next_step_id
        return {
            'id': period.id,
            'name': period.name,
            'cutoff_date': period.cutoff_date,
            'date_from': period.date_from,
            'state': period.state,
            'state_label': dict(PERIOD_STATES)[period.state],
            'step_count': len(steps),
            'done_count': period.step_done_count,
            'steps': [{'sequence': s.sequence, 'name': dict(s._fields['code']._description_selection(
                self.env))[s.code], 'state': s.state} for s in steps],
            'next_step': {
                'sequence': following.sequence,
                'name': dict(following._fields['code']._description_selection(self.env))[
                    following.code],
                'missing': self._accrual_step_missing(period, following),
            } if following else False,
        }

    @api.model
    def _accrual_step_missing(self, period, step):
        """Qué le falta al paso siguiente, en una frase."""
        if step.code == 'progress':
            if not period._accrual_sites():
                return self.env._('Sin obras en ejecución con contrato y la función encendida')
            missing = len(period._accrual_sites()) - len(period.progress_ids)
            return self.env._('%s obras sin avance al corte', max(missing, 0)) \
                if missing > 0 else self.env._('Recalcular si se validaron avances')
        if not step.available:
            return self.env._('Llega en una entrega siguiente')
        return ''

    # ------------------------------------------------------------------
    # Por hacer (míos)
    # ------------------------------------------------------------------
    @api.model
    def _accrual_todo_domains(self, period, sites, flags):
        """{clave: (etiqueta, modelo, dominio)} de los pendientes de la
        persona. Cada entrega suma los suyos con ``super()``."""
        return {
            'progress_pending': (
                self.env._('Avances por validar antes del corte'), 'construction.task.progress',
                [('project_id', 'in', sites.ids), ('state', '=', 'draft'),
                 ('date', '<=', period.cutoff_date)]),
        }

    @api.model
    def _accrual_todo(self, period, sites, flags):
        rows = []
        for key, (label, model, domain) in self._accrual_todo_domains(period, sites, flags).items():
            # Solo lo que la persona puede abrir: un pendiente que no puede
            # atender no es suyo.
            if not self.env[model].has_access('read'):
                continue
            # sudo: solo se cuentan los pendientes de las obras del alcance.
            count = self.env[model].sudo().search_count(domain)
            if count:
                rows.append({'key': key, 'label': label, 'count': count})
        return rows

    @api.model
    def open_todo(self, key):
        flags = self._accrual_flags_or_raise()
        period = self.env['construction.accrual.period']._accrual_current()
        sites = self._accrual_visible_sites(period, flags)
        domains = self._accrual_todo_domains(period, sites, flags)
        if key not in domains:
            raise UserError(self.env._('Pendiente desconocido.'))
        label, model, domain = domains[key]
        if not self.env[model].has_access('read'):
            raise AccessError(self.env._('No tiene acceso a estos pendientes.'))
        return {'type': 'ir.actions.act_window', 'name': label, 'res_model': model,
                'view_mode': 'list,form', 'views': [(False, 'list'), (False, 'form')], 'domain': domain, 'context': {'create': False}}

    # ------------------------------------------------------------------
    # Estado de las obras
    # ------------------------------------------------------------------
    @api.model
    def _accrual_works(self, period, sites, flags):
        company = period.company_id
        threshold = company.construction_index_amber if 'construction_index_amber' in \
            company._fields else 0.0
        progress_by_project = {p.project_id.id: p for p in period.sudo().progress_ids}
        rows = []
        for project in sites:
            snapshot = progress_by_project.get(project.id)
            data = (snapshot.indicators if snapshot else None) or \
                project.construction_indicators_cache or {}
            executed, budget = data.get('executed') or {}, data.get('budget') or {}
            cpi = data.get('cpi')
            alerts = self._accrual_alerts(project, snapshot, data)
            last = project.sudo()._construction_accrual_last_income()
            onerous = bool(last and last.onerous_provision)
            cost_lines = self.env['construction.accrual.cost.line'].sudo().search(
                [('period_id', '=', period.id), ('project_id', '=', project.id)])
            cost_total = sum(cost_lines.mapped('amount'))
            approved_pct = sum(cost_lines.filtered(lambda l: l.origin == 'approved').mapped(
                'amount')) / cost_total if cost_total else None
            row = {
                'project_id': project.id,
                'name': project.display_name,
                'coordinator': project.construction_coordination_id.name or '',
                'physical': snapshot.progress if snapshot else executed.get('physical'),
                'planned': budget.get('physical'),
                'cost': executed.get('cost'),
                'cpi': cpi,
                'margin_pct': executed.get('close_margin_pct'),
                'income_cumulative': snapshot.income_cumulative if snapshot else None,
                'at_cutoff': bool(snapshot),
                'unbilled': (last.income_cumulative - last.invoiced) if last else None,
                'cost_period': cost_total if cost_lines else None,
                'approved_pct': approved_pct,
                'alerts': alerts,
                'light': 'red' if (cpi and threshold and cpi < threshold) or onerous
                or any('vencido' in alert for alert in alerts)
                else ('amber' if alerts else 'green'),
            }
            if not flags['see_cost']:
                for key in COST_KEYS:
                    row[key] = None
            if not flags['see_sale']:
                for key in SALE_KEYS + ('unbilled',):
                    row[key] = None
            if not flags['see_cost']:
                row['cost_period'] = None
            rows.append(row)
        rows.sort(key=lambda r: ({'red': 0, 'amber': 1, 'green': 2}[r['light']], r['name']))
        return rows

    @api.model
    def open_work(self, project_id):
        flags = self._accrual_flags_or_raise()
        period = self.env['construction.accrual.period']._accrual_current()
        sites = self._accrual_visible_sites(period, flags)
        if project_id not in sites.ids:
            raise AccessError(self.env._('La obra no está en su alcance.'))
        snapshot = period.progress_ids.filtered(lambda p: p.project_id.id == project_id)
        if snapshot:
            return {'type': 'ir.actions.act_window', 'res_model': snapshot._name,
                    'res_id': snapshot.id, 'view_mode': 'form', 'views': [(False, 'form')], 'target': 'current'}
        return {'type': 'ir.actions.act_window', 'res_model': 'project.project',
                'res_id': project_id, 'view_mode': 'form', 'views': [(False, 'form')], 'target': 'current'}

    @api.model
    def _accrual_alerts(self, project, snapshot, data=None):
        """Alertas de la obra (CR-90, punto 3). Cada fuente se lee si su
        puente está instalado."""
        alerts = []
        company = project.company_id or project.construction_sale_order_id.company_id or \
            self.env.company
        data = data if data is not None else (snapshot.indicators if snapshot else {}) or {}
        cpi = data.get('cpi')
        threshold = company.construction_index_amber if 'construction_index_amber' in \
            company._fields else 0.0
        if cpi and threshold and cpi < threshold:
            alerts.append(self.env._('CPI %.2f', cpi))
        if snapshot and snapshot.pending_count:
            alerts.append(self.env._('%s avances por validar', snapshot.pending_count))
        last = project.sudo()._construction_accrual_last_income()
        if last and last.onerous_provision:
            alerts.append(self.env._('Contrato oneroso'))
        env = self.env
        today = fields.Date.context_today(self)
        if 'construction.site.timesheet' in env and env['construction.site.timesheet'].sudo() \
                .search_count([('project_id', '=', project.id), ('date_deadline', '<', today),
                               ('state', 'in', ('draft', 'sent', 'to_approve'))]):
            alerts.append(env._('Tareo vencido'))
        if 'construction.accrual.labor.partida' in env and \
                env['construction.accrual.labor.partida'].sudo().search_count(
                    [('project_id', '=', project.id), ('source', '=', 'site'),
                     ('line_id.labor_id.period_id.state', '!=', 'closed')]):
            alerts.append(env._('Horas sin partida'))
        if 'construction.accrual.consumption' in env:
            reports = env['construction.accrual.consumption'].sudo().search(
                [('project_id', '=', project.id), ('period_id.state', '!=', 'closed')])
            if reports.line_ids.filtered('over_tolerance'):
                alerts.append(env._('Consumo sobre la tolerancia'))
            if reports.filtered(lambda r: r.count_requested and r.state == 'draft'):
                alerts.append(env._('Conteo físico pendiente'))
            if reports.change_ids.filtered('construction_without_conformity'):
                alerts.append(env._('Cambio sin conformidad del cliente'))
        if 'construction.accrual.contract.line' in env and \
                env['construction.accrual.contract.line'].sudo().search_count(
                    [('project_id', '=', project.id), ('over_invoiced', '=', True),
                     ('accrual_id.period_id.state', '!=', 'closed')]):
            alerts.append(env._('Contrata facturada de más'))
        return alerts

    @api.model
    def action_contract_accounts(self):
        """Consulta › Cuenta del contrato: las obras del alcance del puesto."""
        flags = self._accrual_flags_or_raise()
        period = self.env['construction.accrual.period']._accrual_current()
        sites = self._accrual_visible_sites(period, flags)
        view = self.env.ref('al_construction_planner_account.construction_accrual_contract_account_list')
        return {'type': 'ir.actions.act_window', 'name': self.env._('Cuenta del contrato'),
                'res_model': 'project.project', 'view_mode': 'list',
                'views': [(view.id, 'list')], 'domain': [('id', 'in', sites.ids)],
                'context': {'create': False}}

    @api.model
    def open_period(self):
        self._accrual_flags_or_raise()
        period = self.env['construction.accrual.period']._accrual_current()
        return {'type': 'ir.actions.act_window', 'res_model': period._name, 'res_id': period.id,
                'view_mode': 'form', 'views': [(False, 'form')], 'target': 'current'}
