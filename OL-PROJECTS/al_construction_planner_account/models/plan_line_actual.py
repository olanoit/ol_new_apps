# -*- coding: utf-8 -*-
"""Real contable en las líneas del plan (paquete 9, CR-82).

«Real contable» son los apuntes analíticos de la combinación de cuentas de
la línea (su distribución analítica), en cuentas de gasto, repartidos entre
las líneas del plan que comparten la combinación según su planificado. Se
recalcula con la acción programada; el «Real» operativo, el comprometido y
el control de excesos no cambian."""
from collections import defaultdict

from odoo import api, fields, models

from odoo.addons.al_construction_planner.models.common import PLAN_FORCE

from .res_company import FEATURE_GROUP

EXPENSE_TYPES = ('expense', 'expense_direct_cost', 'expense_depreciation')


from .accrual_cost_period import INCOME_ENTRY_DOMAIN

class ConstructionResourcePlanLine(models.Model):
    _inherit = 'construction.resource.plan.line'

    construction_accounting_actual = fields.Monetary(
        string='Real contable', readonly=True, copy=False, currency_field='currency_id',
        help='Apuntes analíticos con la combinación de cuentas de la línea, en cuentas de gasto, '
             'repartidos entre las líneas de la combinación según su planificado.')
    construction_accounting_difference = fields.Monetary(
        string='Diferencia', readonly=True, copy=False, currency_field='currency_id',
        help='Real operativo menos real contable.')
    construction_accounting_date = fields.Datetime(string='Real contable al', readonly=True,
                                                   copy=False)

    @api.model
    def _cron_construction_accounting_actual(self):
        group = self.env.ref(FEATURE_GROUP, raise_if_not_found=False)
        if not group or group not in self.env.ref('base.group_user').implied_ids:
            return
        plans = self.env['construction.resource.plan'].search(
            [('state', 'in', ('approved', 'in_progress'))])
        for plan in plans:
            # Solo las obras con la función encendida en su perfil (o en el
            # de su compañía): las de otra vertical no cambian.
            project = plan.project_id
            company = project.company_id or project.construction_sale_order_id.company_id or \
                self.env.company
            profile = project.construction_profile_id or company.construction_profile_id
            if profile and not profile.feature_accrual:
                continue
            plan.line_ids._construction_refresh_accounting_actual()

    def _construction_operational_actual(self):
        """El «Real» operativo de la línea (lo que muestra el plan)."""
        self.ensure_one()
        for name in ('amount_executed', 'amount_actual', 'amount_real'):
            if name in self._fields:
                return self[name]
        return 0.0

    def _construction_refresh_accounting_actual(self):
        """Recalcula el real contable de las líneas (de un mismo plan)."""
        groups = defaultdict(lambda: self.browse())
        for line in self:
            key = frozenset(int(a) for k in (line.analytic_distribution or {}) for a in
                            k.split(','))
            if key:
                groups[key] |= line
        Analytic = self.env['account.analytic.account']
        Line_sudo = self.env['account.analytic.line'].sudo()
        now = fields.Datetime.now()
        for key, lines in groups.items():
            # Paquete 10: sin la pérdida por contrato oneroso del cierre de
            # ingresos (no es costo de la obra).
            domain = [('general_account_id.account_type', 'in', EXPENSE_TYPES), '!',
                      *INCOME_ENTRY_DOMAIN]
            for account in Analytic.browse(list(key)).exists():
                column = account.plan_id._column_name() if account.plan_id else 'account_id'
                domain.append((column, '=', account.id))
            amount = -(Line_sudo._read_group(domain, [], ['amount:sum'])[0][0] or 0.0)
            planned = sum(lines.mapped('amount_planned'))
            assigned = 0.0
            for index, line in enumerate(lines, 1):
                share = line.amount_planned / planned if planned else 1.0 / len(lines)
                actual = line.currency_id.round(amount * share) if line.currency_id else \
                    amount * share
                if index == len(lines):
                    # Paquete 10, CR-91, criterio 4: la última línea lleva
                    # el residuo del redondeo, así el real contable de las
                    # líneas suma el costo contable de la obra al céntimo.
                    actual = amount - assigned
                    if line.currency_id:
                        actual = line.currency_id.round(actual)
                assigned += actual
                # sudo: el real contable lo escribe el sistema en un plan que
                # puede estar aprobado; no toca cantidades ni costos.
                line.sudo().with_context(construction_plan_force=PLAN_FORCE).write({
                    'construction_accounting_actual': actual,
                    'construction_accounting_difference':
                        line._construction_operational_actual() - actual,
                    'construction_accounting_date': now})


class ConstructionAccrualProgressPlanLines(models.Model):
    _inherit = 'construction.accrual.progress'

    @api.model
    def action_accrual_plan_lines(self):
        """Consulta › Real del plan y real contable: las líneas de los planes
        vigentes de las obras del alcance, agrupadas por obra."""
        Scope = self.env['construction.accrual.scope']
        flags = Scope._accrual_flags()
        domain = [('plan_id.state', 'in', ('approved', 'in_progress'))]
        site_domain = Scope._accrual_site_domain(flags) if flags else [('id', '=', False)]
        if site_domain:
            sites = self.env['project.project'].sudo().search(site_domain)
            domain.append(('plan_id.project_id', 'in', sites.ids))
        view = self.env.ref('al_construction_planner_account.construction_plan_line_accounting_list')
        return {'type': 'ir.actions.act_window', 'name': self.env._('Real del plan y real contable'),
                'res_model': 'construction.resource.plan.line', 'view_mode': 'list',
                'views': [(view.id, 'list')], 'domain': domain,
                'context': {'create': False, 'group_by': ['project_id']}}
