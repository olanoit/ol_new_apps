# -*- coding: utf-8 -*-
"""Paso 7 del cierre (cierre de ingresos por obra) y control para cerrar el
periodo (paquete 9, CR-77 y CR-85, punto 6)."""
from odoo import models

#: Actividades de paso entre roles del cierre de ingresos (paquete 10, CR-91,
#: punto 7): clave → casilla de «Alcance por puesto» de quien la recibe.
HANDOFFS = {'compute': 'approve_closing', 'review': 'review_income', 'post': 'approve_closing'}


class ConstructionAccrualPeriod(models.Model):
    _inherit = 'construction.accrual.period'

    def _accrual_handoff_summary(self, key):
        self.ensure_one()
        if key == 'compute':
            return self.env._('Calcular los cierres de ingresos de %s', self.name)
        if key == 'review':
            return self.env._('Revisar los cierres de ingresos de %s', self.name)
        return self.env._('Contabilizar los cierres de ingresos de %s', self.name)

    def _accrual_handoff_activities(self, key):
        self.ensure_one()
        # sudo: las actividades del periodo son de otros usuarios.
        return self.env['mail.activity'].sudo().search([
            ('res_model', '=', self._name), ('res_id', '=', self.id),
            ('summary', '=', self._accrual_handoff_summary(key))])

    def _accrual_handoff(self, key):
        """Una actividad por persona del puesto con la casilla del paso, sin
        repetir la que ya tiene."""
        self.ensure_one()
        flag = HANDOFFS[key]
        users = self.env['construction.accrual.scope']._accrual_users(flag, self.company_id)
        existing = self._accrual_handoff_activities(key).user_id
        todo = self.env.ref('mail.mail_activity_data_todo', raise_if_not_found=False)
        for user in users - existing:
            # sudo: quien pulsa el botón no siempre puede asignar actividades
            # a otros en el periodo.
            self.sudo().activity_schedule(
                activity_type_id=todo.id if todo else False, user_id=user.id,
                summary=self._accrual_handoff_summary(key))

    def _accrual_handoff_done(self, *keys):
        """Cierra solas las actividades de los pasos ya hechos."""
        for period in self:
            for key in keys:
                period._accrual_handoff_activities(key).action_feedback(
                    feedback=self.env._('Paso hecho.'))

    def _accrual_incomes(self):
        self.ensure_one()
        return self.env['construction.accrual.income'].search([('period_id', '=', self.id)])

    def _accrual_step_income(self):
        """Lista de cierres de ingresos del periodo, una fila por obra."""
        self.ensure_one()
        # Lo abren quien hace el cierre y quien lo revisa (CR-91).
        flags = self.env['construction.accrual.scope']._accrual_flags(company=self.company_id)
        if not flags or not (flags.get('approve_closing') or flags.get('review_income')):
            self._accrual_check()
        Income = self.env['construction.accrual.income']
        if self.state != 'closed':
            for project in self._accrual_sites():
                Income._accrual_get_or_create(self, project)
        return {'type': 'ir.actions.act_window',
                'name': self.env._('Cierre de ingresos por obra · %s', self.name),
                'res_model': Income._name, 'view_mode': 'list,form',
                'views': [(False, 'list'), (False, 'form')],
                'domain': [('period_id', '=', self.id)],
                'context': {'create': False,
                            'accrual_can_review': bool(flags.get('review_income'))}}

    def _accrual_close_blockers(self):
        """Cada obra tiene su cierre de ingresos contabilizado o excluido con
        motivo (CR-85, punto 6)."""
        blockers = super()._accrual_close_blockers()
        done = self._accrual_incomes().filtered(
            lambda r: r.state in ('posted', 'excluded')).project_id
        for project in self._accrual_sites():
            if project not in done:
                blockers.append((project, self.env._(
                    'sin cierre de ingresos contabilizado ni excluido')))
        return blockers

    def _accrual_status_values(self, project, progress_by_project):
        values = super()._accrual_status_values(project, progress_by_project)
        income = self._accrual_incomes().filtered(lambda r: r.project_id == project)[:1]
        if income.state in ('posted', 'excluded'):
            values['income_state'] = income.state
        return values


class ConstructionAccrualPeriodStep(models.Model):
    _inherit = 'construction.accrual.period.step'

    def _accrual_available_codes(self):
        return super()._accrual_available_codes() | {'income'}

    def _accrual_step_values(self, period):
        if self.code != 'income':
            return super()._accrual_step_values(period)
        incomes = period._accrual_incomes()
        if not incomes:
            return {'state': 'pending'}
        done = incomes.filtered(lambda r: r.state in ('posted', 'excluded'))
        return {'state': 'done' if len(done) == len(incomes) else 'running',
                'approved': len(done), 'calculated': len(incomes - done)}


class ConstructionAccrualSiteStatus(models.Model):
    _inherit = 'construction.accrual.site.status'

    def _accrual_status_action(self, kind):
        if kind != 'income':
            return super()._accrual_status_action(kind)
        income = self.env['construction.accrual.income'].search(
            [('period_id', '=', self.period_id.id), ('project_id', '=', self.project_id.id)],
            limit=1)
        if not income:
            return False
        return {'type': 'ir.actions.act_window', 'res_model': income._name, 'res_id': income.id,
                'view_mode': 'form', 'views': [(False, 'form')], 'target': 'current'}
