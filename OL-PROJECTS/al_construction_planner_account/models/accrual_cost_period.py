# -*- coding: utf-8 -*-
"""Paso 5 del cierre (cierre de costos del mes) e indicadores de la obra «a
hoy» sin las reversiones del devengado (paquete 9, CR-87, puntos 1 y 8)."""
from dateutil.relativedelta import relativedelta

from odoo import api, models
from odoo.fields import Domain

from .res_company import FEATURE_GROUP

EXPENSE_TYPES = ('expense', 'expense_direct_cost', 'expense_depreciation')
#: Apuntes de los asientos del cierre de ingresos y de su anulación.
INCOME_ENTRY_DOMAIN = [
    '|', ('move_line_id.move_id.construction_accrual_source', '=', 'income'),
    '&', ('move_line_id.move_id.construction_accrual_source', '=', 'cancel'),
    ('move_line_id.move_id.reversed_entry_id.construction_accrual_source', '=', 'income')]


class ConstructionAccrualPeriod(models.Model):
    _inherit = 'construction.accrual.period'

    def _accrual_cost_closing(self, create=True):
        self.ensure_one()
        Closing = self.env['construction.accrual.cost.closing']
        record = Closing.search([('period_id', '=', self.id)], limit=1)
        if not record and create:
            # sudo: el documento del periodo lo crea el sistema.
            record = Closing.sudo().create({'period_id': self.id}).sudo(False)
        return record

    def _accrual_step_cost_closing(self):
        self.ensure_one()
        self._accrual_check()
        record = self._accrual_cost_closing()
        if record.state == 'draft' and not record.line_ids and self.state != 'closed':
            record._accrual_bring_costs()
        return {'type': 'ir.actions.act_window', 'res_model': record._name, 'res_id': record.id,
                'view_mode': 'form', 'views': [(False, 'form')], 'target': 'current'}

    def _accrual_step_destinations(self):
        """Paso 6: el asistente de destinos de la localización, si está."""
        self.ensure_one()
        self._accrual_check()
        action = self.env.ref('al_account_destinations.destination_period_wizard_action',
                              raise_if_not_found=False)
        if not action:
            return False
        result = action.sudo().read()[0]
        result['context'] = {'default_date_from': self.cutoff_date.replace(day=1),
                             'default_date_to': self.cutoff_date,
                             'default_company_id': self.company_id.id}
        return result


class ConstructionAccrualPeriodStep(models.Model):
    _inherit = 'construction.accrual.period.step'

    def _accrual_available_codes(self):
        codes = super()._accrual_available_codes() | {'cost_closing'}
        if self.env.ref('al_account_destinations.destination_period_wizard_action',
                        raise_if_not_found=False):
            codes.add('destinations')
        return codes

    def _accrual_step_values(self, period):
        if self.code != 'cost_closing':
            return super()._accrual_step_values(period)
        record = period._accrual_cost_closing(create=False)
        if not record or not record.line_ids:
            return {'state': 'pending'}
        calculated = record.site_ids.filtered('amount_calculated')
        return {'state': 'done' if record.state == 'closed' else 'running',
                'approved': len(record.site_ids - calculated), 'calculated': len(calculated)}


class ProjectProject(models.Model):
    _inherit = 'project.project'

    def _construction_accrual_active(self):
        """La función del cierre encendida y la obra con analítica."""
        self.ensure_one()
        group = self.env.ref(FEATURE_GROUP, raise_if_not_found=False)
        return bool(group and self.account_id
                    and group in self.env.ref('base.group_user').sudo().implied_ids)

    def _construction_accrual_reversals(self, date_from=None, date_to=None):
        """``[(día, importe, hasta)]`` de las reversiones del devengado de la
        obra. «hasta» es el día del devengado del mes siguiente, desde el que
        la reversión baja el costo, o ``False`` si ese cierre no está hecho."""
        self.ensure_one()
        # sudo: mismos apuntes que suma el cálculo de la obra.
        lines_sudo = self.env['account.analytic.line'].sudo().search(
            self._construction_analytic_domain(EXPENSE_TYPES, date_from, date_to)
            & Domain('move_line_id.move_id.construction_accrual_reversal', '=', True))
        until, result = {}, []
        for line in lines_sudo:
            period = line.move_line_id.move_id.construction_accrual_period_id
            if period not in until:
                following = period.search([
                    ('company_id', '=', period.company_id.id),
                    ('month', '=', period.month + relativedelta(months=1))], limit=1)
                closing = following and following._accrual_cost_closing(create=False)
                until[period] = following.cutoff_date \
                    if closing and closing.state != 'draft' else False
            result.append((line.date, line.amount, until[period]))
        return result

    def _construction_cost_points(self, dates):
        """Paquete 29, CR-213: a una fecha pasada, el devengado de un mes se
        conserva hasta el día anterior al devengado del mes siguiente, aunque
        ese cierre ya esté hecho; si no, la curva mostraría una caída que la
        obra no tuvo. La pérdida por contrato oneroso no es costo."""
        points = super()._construction_cost_points(dates)
        if not dates or not self._construction_accrual_active():
            return points
        reversals = self._construction_accrual_reversals(date_to=max(dates))
        # sudo: mismos apuntes que suma el cálculo de la obra.
        provisions = self._construction_accumulate(
            self.env['account.analytic.line'].sudo()._read_group(
                self._construction_analytic_domain(EXPENSE_TYPES, date_to=max(dates))
                & Domain(INCOME_ENTRY_DOMAIN), ['date:day'], ['amount:sum']), dates)
        return [
            point - provision + sum(amount for day, amount, until in reversals
                                    if day <= date and (not until or date < until))
            for date, point, provision in zip(dates, points, provisions)]

    def _construction_cost_entries_domain(self):
        domain = super()._construction_cost_entries_domain()
        return domain & ~Domain(INCOME_ENTRY_DOMAIN) if self._construction_accrual_active() \
            else domain

    def _construction_accounting_amounts(self, date_from=None, date_to=None):
        """CR-87, punto 8: con la función encendida, el costo «a hoy» no baja
        por las reversiones del devengado del primer día del mes mientras el
        cierre de costos del periodo siguiente no esté contabilizado."""
        amounts = super()._construction_accounting_amounts(date_from, date_to)
        if not self._construction_accrual_active():
            return amounts
        # La reversión abona el gasto (importe analítico positivo): se resta
        # de lo que bajó el costo.
        amounts['cost'] += sum(
            amount for _day, amount, until in self._construction_accrual_reversals(
                date_from, date_to) if not until)
        # Paquete 10: la pérdida por contrato oneroso del cierre de ingresos
        # (y su anulación) no es costo de la obra; si contara, la provisión
        # se alimentaría de sí misma en el cálculo siguiente.
        # sudo: mismos apuntes que suma el cálculo de la obra.
        provision = self.env['account.analytic.line'].sudo()._read_group(
            self._construction_analytic_domain(EXPENSE_TYPES, date_from, date_to)
            & Domain(INCOME_ENTRY_DOMAIN), [], ['amount:sum'])[0][0] or 0.0
        amounts['cost'] += provision
        return amounts


class ConstructionAccrualHome(models.AbstractModel):
    _inherit = 'construction.accrual.home'

    @api.model
    def _accrual_todo_domains(self, period, sites, flags):
        result = super()._accrual_todo_domains(period, sites, flags)
        if flags.get('approve_closing') or flags.get('admin'):
            result['cost_closing_pending'] = (
                self.env._('Cierre de costos del mes por terminar'),
                'construction.accrual.cost.closing',
                [('period_id', '=', period.id), ('state', '!=', 'closed')])
        return result
