# -*- coding: utf-8 -*-
"""Inicio de «Costos de obra» (paquete 9, CR-90; entrega 1: periodo en
curso, «Por hacer (míos)» y estado de las obras).

El servidor arma todo con el alcance del puesto: obras que ve y montos que
ve. La pantalla no filtra ni calcula. Los indicadores de cada obra son los
guardados al calcular su avance al corte; antes de eso, los de la cartera
del Inicio del planificador (a hoy)."""
from odoo import api, models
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
            'currency': period.company_id.currency_id.symbol,
        }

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
            alerts = []
            if cpi and threshold and cpi < threshold:
                alerts.append(self.env._('CPI %.2f', cpi))
            if snapshot and snapshot.pending_count:
                alerts.append(self.env._('%s avances por validar', snapshot.pending_count))
            row = {
                'project_id': project.id,
                'name': project.display_name,
                'coordinator': project.user_id.name or '',
                'physical': snapshot.progress if snapshot else executed.get('physical'),
                'planned': budget.get('physical'),
                'cost': executed.get('cost'),
                'cpi': cpi,
                'margin_pct': executed.get('close_margin_pct'),
                'income_cumulative': snapshot.income_cumulative if snapshot else None,
                'at_cutoff': bool(snapshot),
                'alerts': alerts,
                'light': 'red' if alerts and cpi and threshold and cpi < threshold
                else ('amber' if alerts else 'green'),
            }
            if not flags['see_cost']:
                for key in COST_KEYS:
                    row[key] = None
            if not flags['see_sale']:
                for key in SALE_KEYS:
                    row[key] = None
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
    def open_period(self):
        self._accrual_flags_or_raise()
        period = self.env['construction.accrual.period']._accrual_current()
        return {'type': 'ir.actions.act_window', 'res_model': period._name, 'res_id': period.id,
                'view_mode': 'form', 'views': [(False, 'form')], 'target': 'current'}
