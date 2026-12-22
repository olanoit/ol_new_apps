# -*- coding: utf-8 -*-
"""Paquete 9, entrega 2: tareo de obra (CR-86) y costo de personal
devengado (CR-75), con usuarios sin derechos de administrador. Datos
ficticios (los [E] del requerimiento)."""
from datetime import date, datetime

from freezegun import freeze_time

from odoo import Command
from odoo.exceptions import AccessError, UserError
from odoo.tests import new_test_user, tagged

from odoo.addons.al_construction_planner.models.common import PLAN_FORCE
from odoo.addons.al_construction_planner_account.tests.common import FEATURE, AccrualCommon

HOUR = 'uom.product_uom_hour'


@tagged('post_install', '-at_install')
class TestTimesheetLabor(AccrualCommon):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        env = cls.env
        company = cls.company
        # Horario de obra: 8.5 h de lunes a viernes y 5.5 h el sábado (48 h).
        calendar = env['resource.calendar'].create({
            'name': 'Obra 48 h (test)', 'company_id': company.id, 'tz': 'America/Lima',
            'attendance_ids': [Command.clear()] + [Command.create({
                'name': 'Día %s' % day, 'dayofweek': str(day), 'hour_from': 8.0,
                'hour_to': 16.5 if day < 5 else 13.5, 'day_period': 'full_day'})
                for day in range(6)]})
        company.construction_site_calendar_id = calendar
        company.partner_id.tz = 'America/Lima'
        company.construction_timesheet_period = 'week'
        cls.site, cls.p = cls._make_site('ZZ-01 (test)', [('Tabiquería', 100000.0, 1000.0)],
                                         user=cls.coordinator)
        cls.site.construction_week_start_day = '0'
        cls.hr_site = env['l10n_pe.hr.construction.site'].create({
            'name': 'Sede ZZ-01 (test)', 'project_id': cls.site.id, 'company_id': company.id})
        cls.worker = env['hr.employee'].create({'name': 'Operario ZZ (test)',
                                                'company_id': company.id, 'hourly_cost': 25.0})
        cls.foreman_employee = env['hr.employee'].create({'name': 'Maestro ZZ (test)',
                                                          'company_id': company.id})
        cls.foreman = new_test_user(env, 'zz_maestro', groups='base.group_portal',
                                    name='Maestro de obra (test)')
        cls.resident = new_test_user(env, 'zz_residente', groups='base.group_portal',
                                     name='Residente (test)')
        Member = env['construction.portal.member']
        Member.create({'project_id': cls.site.id, 'user_id': cls.foreman.id, 'role': 'foreman',
                       'employee_id': cls.foreman_employee.id})
        Member.create({'project_id': cls.site.id, 'user_id': cls.resident.id, 'role': 'resident'})
        cls.hr_user = new_test_user(env, 'zz_rrhh', name='RR. HH. (test)',
                                    groups='base.group_user,hr.group_hr_user')
        cls.scope_coordinator.approve_tareo = True

    # ------------------------------------------------------------------
    # Ayudas
    # ------------------------------------------------------------------
    def _mark(self, employee, day, hours):
        """Marcación en la sede: entra a las 08:00 de Lima (13:00 UTC)."""
        start = datetime(day.year, day.month, day.day, 13, 0)
        return self.env['hr.attendance'].create({
            'employee_id': employee.id, 'check_in': start,
            'check_out': start.replace(hour=13 + int(hours), minute=int(round(hours % 1 * 60))),
            'l10n_pe_construction_site_id': self.hr_site.id})

    def _week(self):
        # Lunes 23 a sábado 28 de noviembre de 2026.
        hours = {23: 8.5, 24: 8.5, 25: 10.5, 26: 8.5, 27: 8.5, 28: 5.5}
        for day, value in hours.items():
            self._mark(self.worker, date(2026, 11, day), value)
        Timesheet = self.env['construction.site.timesheet']
        return Timesheet._accrual_get_or_create(self.site, date(2026, 11, 25))

    # ------------------------------------------------------------------
    # CR-86
    # ------------------------------------------------------------------
    def test_cr86_week_hours_and_overtime(self):
        timesheet = self._week()
        self.assertEqual((timesheet.date_from, timesheet.date_to),
                         (date(2026, 11, 23), date(2026, 11, 29)))
        lines = timesheet.line_ids.filtered(lambda l: l.employee_id == self.worker)
        self.assertAlmostEqual(sum(lines.mapped('hours')), 48.0, places=2)
        self.assertAlmostEqual(sum(lines.mapped('he25')), 2.0, places=2)
        self.assertFalse(sum(lines.mapped('he35')))
        # Sin tareo de la cuadrilla: alerta de día sin partida.
        self.assertTrue(all(line.alert for line in lines if line.hours))

    def test_cr86_approval_chain_and_return(self):
        timesheet = self._week()
        # Alguien ajeno a la obra no envía (el residente sí puede: en el
        # portal, su papel incluye el del maestro de obra).
        stranger = new_test_user(self.env, 'zz_ajeno', groups='base.group_portal')
        with self.assertRaises(AccessError):
            timesheet.with_user(stranger).action_send()
        with self.assertRaises(AccessError):
            timesheet.with_user(self.foreman).action_resident_approve()
        line = timesheet.line_ids.filtered(lambda l: l.date == date(2026, 11, 28))
        with self.assertRaises(UserError):
            line.with_user(self.foreman)._accrual_correct({'hours': 5.0}, '')
        line.with_user(self.foreman)._accrual_correct({'hours': 5.0}, 'Salió temprano')
        self.assertEqual((line.hours, line.reason), (5.0, 'Salió temprano'))
        timesheet.with_user(self.foreman).action_send()
        self.assertEqual(timesheet.state, 'sent')
        timesheet.with_user(self.resident).action_resident_approve()
        self.assertEqual(timesheet.state, 'to_approve')
        # La lista dice quién aprueba ahora y la tarjeta «Por aprobar: yo»
        # cuenta solo lo del que mira.
        timesheet.invalidate_recordset(['approval_label'])
        self.assertEqual(timesheet.approval_label, 'Por aprobar: coordinador de obra')
        Timesheet = self.env['construction.site.timesheet']
        domain = [('id', '=', timesheet.id)]
        cards = {c['key']: c for c in Timesheet.with_user(self.coordinator)
                 ._accrual_dashboard_cards(domain, {})}
        self.assertEqual((cards['mine']['value'], cards['mine']['filter']), (1, 'to_review_me'))
        self.assertEqual(Timesheet.with_user(self.hr_user)
                         ._accrual_dashboard_cards(domain, {})[2]['value'], 0)
        self.assertEqual(timesheet.period_label, 'Semana 23–29/11')
        # RR. HH. no aprueba antes que el coordinador.
        with self.assertRaises(AccessError):
            timesheet.with_user(self.hr_user).action_approve()
        # El coordinador devuelve: vuelve al residente con su motivo.
        timesheet.with_user(self.coordinator).action_return('Falta la cuadrilla del jueves')
        self.assertEqual((timesheet.state, timesheet.return_reason),
                         ('sent', 'Falta la cuadrilla del jueves'))
        timesheet.with_user(self.resident).action_resident_approve()
        timesheet.with_user(self.coordinator).action_approve()
        self.assertEqual(timesheet.state, 'to_approve')
        timesheet.invalidate_recordset(['approval_label'])
        self.assertEqual(timesheet.approval_label, 'Por aprobar: RR. HH.')
        timesheet.with_user(self.hr_user).action_approve()
        self.assertEqual(timesheet.state, 'approved')
        # Nadie escribe el estado a mano.
        with self.assertRaises(AccessError):
            timesheet.with_user(self.coordinator).write({'state': 'applied'})
        # Aplicar exige un tareaje de RR. HH. en borrador que cubra el periodo.
        with self.assertRaises(UserError):
            timesheet.with_user(self.hr_user).action_apply()

    def test_package14_reviewers_get_their_activity(self):
        """Paquete 14, CR-124: cada nivel recibe su actividad, también con
        «Ve solo sus obras»."""
        self.env['tier.definition'].search([
            ('model', '=', 'construction.site.timesheet')]).write({'notify_on_pending': True})
        self.coordinator.group_ids += self.env.ref(
            'al_construction_planner.group_planner_own_sites')
        timesheet = self._week()
        timesheet.with_user(self.foreman).action_send()
        timesheet.with_user(self.resident).action_resident_approve()

        def mine(user):
            self.env.flush_all()
            return self.env['mail.activity'].search([
                ('res_model', '=', timesheet._name), ('res_id', '=', timesheet.id),
                ('user_id', '=', user.id)])
        self.assertIn('Aprobar (', mine(self.coordinator).summary)
        self.assertFalse(mine(self.hr_user))
        timesheet.with_user(self.coordinator).action_approve()
        self.assertFalse(mine(self.coordinator))
        self.assertTrue(mine(self.hr_user))
        timesheet.with_user(self.hr_user).action_approve()
        self.assertFalse(mine(self.hr_user))
        self.assertEqual(timesheet.state, 'approved')

    def test_cr86_tareaje_warning(self):
        self._week()
        tareaje = self.env['hr.tareaje.manager'].create({
            'name': 'Tareaje ZZ (test)', 'date_start': date(2026, 11, 23), 'date_end': date(2026, 11, 29),
            'company_id': self.company.id,
            'tareaje_line_ids': [Command.create({'employee_id': self.worker.id})]})
        action = tareaje.action_close()
        self.assertEqual(action['res_model'], 'construction.tareaje.apply.wizard')
        self.assertEqual(tareaje.state, 'draft')
        wizard = self.env[action['res_model']].browse(action['res_id'])
        with self.assertRaises(UserError):
            wizard.action_confirm()
        wizard.reason = 'Pago de quincena'
        wizard.action_confirm()
        self.assertEqual(tareaje.state, 'done')
        # Con la función apagada, no avisa.
        tareaje.action_reopen()
        self.env.ref('base.group_user').sudo()._remove_group(self.env.ref(FEATURE))
        self.assertFalse(tareaje.action_close())
        self.assertEqual(tareaje.state, 'done')

    # ------------------------------------------------------------------
    # CR-75
    # ------------------------------------------------------------------
    def _approved_timesheet(self, project, employee, hours, date_from, date_to):
        Timesheet_sudo = self.env['construction.site.timesheet'].sudo()
        return Timesheet_sudo.create({
            'project_id': project.id, 'company_id': self.company.id,
            'date_from': date_from, 'date_to': date_to, 'state': 'approved',
            'line_ids': [Command.create({'employee_id': employee.id, 'date': date_to,
                                         'hours': hours})]})

    def _period(self):
        return self.env['construction.accrual.period']._accrual_new(self.company, date(2026, 11, 1))

    def test_cr75_approved_plus_calculated(self):
        self._approved_timesheet(self.site, self.worker, 176.0, date(2026, 10, 29),
                                 date(2026, 11, 26))
        self._mark(self.worker, date(2026, 11, 27), 8.5)
        self._mark(self.worker, date(2026, 11, 28), 5.5)
        period = self._period()
        labor = period._accrual_labor()
        labor.with_user(self.accountant).action_compute()
        line = labor.line_ids.filtered(lambda l: l.employee_id == self.worker)
        self.assertEqual((line.hours_approved, line.hours_calculated), (176.0, 14.0))
        self.assertEqual(line.cost_source, 'sheet')
        self.assertEqual((line.amount_approved, line.amount_calculated), (4400.0, 350.0))
        # CR-85, criterio 3: la celda «Tareo» dice hasta cuándo está aprobado.
        period._accrual_refresh_status()
        status = period.site_status_ids.filtered(lambda s: s.project_id == self.site)
        self.assertEqual(status.tareo_state, 'calculated')
        self.assertIn('26/11', status.tareo_label)

    def _labor_line(self, name, planned_hours=100.0):
        task = self.p['Tabiquería'][0].copy({'name': name, 'sale_line_id': False})
        activity = self.env['construction.labor.activity'].create({
            'code': 'ZZ-MO-%s' % name[:4], 'name': '%s (test)' % name, 'stage': 'installation',
            'default_price': 25.0, 'uom_id': self.env.ref(HOUR).id})
        plan = self.site._construction_current_plan()
        line = self.env['construction.resource.plan.line'].with_context(
            construction_plan_force=PLAN_FORCE).create({
                'plan_id': plan.id, 'task_id': task.id, 'resource_type': 'labor',
                'activity_id': activity.id, 'stage': 'installation', 'qty_planned': planned_hours,
                'price_unit_planned': 25.0, 'product_uom_id': self.env.ref(HOUR).id})
        return line, (task, activity, None)

    def test_cr75_split_by_crew_and_earned_hours(self):
        tab, tab_p = self._labor_line('Tabiquería MO')
        pint, pint_p = self._labor_line('Pintura MO')
        contra, contra_p = self._labor_line('Contrapiso MO')
        self._approved_timesheet(self.site, self.worker, 192.0, date(2026, 10, 29),
                                 date(2026, 11, 28))
        Tareo = self.env['construction.portal.tareo']
        Tareo.create({'project_id': self.site.id, 'date': date(2026, 11, 10),
                      'employee_id': self.worker.id, 'plan_line_id': tab.id, 'hours': 120})
        Tareo.create({'project_id': self.site.id, 'date': date(2026, 11, 11),
                      'employee_id': self.worker.id, 'plan_line_id': pint.id, 'hours': 40})
        for partida, qty in ((tab_p, 25), (pint_p, 15), (contra_p, 10)):
            self._report(partida, qty, date(2026, 11, 20))
        labor = self._period()._accrual_labor()
        labor.with_user(self.accountant).action_compute()
        parts = labor.line_ids.partida_ids
        amounts = {}
        for part in parts:
            amounts[part.plan_line_id] = amounts.get(part.plan_line_id, 0.0) + part.amount
        self.assertAlmostEqual(amounts[tab], 3400.0, places=2)
        self.assertAlmostEqual(amounts[pint], 1240.0, places=2)
        self.assertAlmostEqual(amounts[contra], 160.0, places=2)
        line = labor.line_ids
        self.assertAlmostEqual(line.unassigned_hours, 0.0)
        self.assertAlmostEqual(line.earned_hours, 32.0, places=4)
        # CR-87: el personal llega al cierre de costos por partida.
        closing = labor.period_id._accrual_cost_closing()
        closing.with_user(self.accountant).action_bring_costs()
        site = closing.site_ids.filtered(lambda s: s.project_id == self.site)
        self.assertAlmostEqual(site.amount_labor, 4800.0, places=2)

    # La reversión del 01/12 queda programada: la prueba no depende del día
    # en que se corre.
    @freeze_time('2026-11-30')
    def test_cr75_coordination_distribution_and_publish(self):
        other_a, _pa = self._make_site('ZZ-02 (test)', [('Pintura', 50000.0, 100.0)],
                                       user=self.coordinator)
        other_b, _pb = self._make_site('ZZ-03 (test)', [('Contrapiso', 20000.0, 100.0)],
                                       user=self.coordinator)
        job = self.env['hr.job'].create({'name': 'Coordinación ZZ (test)',
                                         'company_id': self.company.id})
        self.env['construction.accrual.job.treatment'].create({'job_id': job.id,
                                                               'treatment': 'distribution'})
        for name, cost in (('Coordinador A', 9000.0), ('Coordinador B', 8000.0)):
            employee = self.env['hr.employee'].create({
                'name': name, 'company_id': self.company.id, 'job_id': job.id,
                'hourly_cost': cost})
            self._mark(employee, date(2026, 11, 10), 1.0)
        expense = self.env['account.account'].create({
            'name': 'Costo de obra ZZ (test)', 'code': '6399901', 'account_type': 'expense'})
        for project, amount in ((self.site, 96000.0), (other_a, 48000.0), (other_b, 16000.0)):
            self.env['account.analytic.line'].create({
                'name': 'Costo directo (test)', 'account_id': project.account_id.id,
                'general_account_id': expense.id, 'amount': -amount,
                'date': date(2026, 11, 15), 'company_id': self.company.id})
        period = self._period()
        labor = period._accrual_labor()
        labor.with_user(self.accountant).action_compute()
        shares = {row.project_id: row.amount for row in labor.distribution_ids}
        self.assertEqual(shares[self.site], 10200.0)
        self.assertEqual(shares[other_a], 5100.0)
        self.assertEqual(shares[other_b], 1700.0)
        # Publicar: sin cuentas configuradas, avisa.
        with self.assertRaises(UserError):
            labor.with_user(self.accountant).action_publish()
        payable = self.env['account.account'].create({
            'name': 'Remuneraciones por pagar ZZ (test)', 'code': '4119901',
            'account_type': 'liability_current'})
        self.company.write({
            'construction_labor_expense_account_id': expense.id,
            'construction_labor_payable_account_id': payable.id,
            'construction_accrual_journal_id': self.env['account.journal'].create({
                'name': 'Cierre del devengado (test)', 'code': 'ZZDV', 'type': 'general',
                'company_id': self.company.id}).id})
        labor.with_user(self.accountant).action_publish()
        self.assertEqual(labor.state, 'posted')
        move = labor.move_ids.filtered(lambda m: m.construction_accrual_source == 'labor')
        self.assertEqual(move.state, 'posted')
        self.assertEqual(move.date, date(2026, 11, 28))
        self.assertAlmostEqual(sum(move.line_ids.mapped('debit')), 17000.0, places=2)
        reversal = move.reversal_move_ids
        self.assertTrue(reversal.construction_accrual_reversal)
        self.assertEqual(reversal.date, date(2026, 12, 1))
        labor.with_user(self.accountant).action_draft()
        self.assertEqual(labor.state, 'draft')
        # «Volver a borrador» revierte: contraasiento del 28/11 y la reversión
        # programada del 01/12 cancelada.
        counter = move.reversal_move_ids.filtered(
            lambda m: m.construction_accrual_source == 'cancel')
        self.assertEqual((counter.state, counter.date), ('posted', date(2026, 11, 28)))
        self.assertEqual(reversal.state, 'cancel')

    # ------------------------------------------------------------------
    # Paquete 10, CR-94
    # ------------------------------------------------------------------
    def test_cr94_single_approval_and_person_table(self):
        """Sin la franja de OCA; turno con el usuario; una fila por persona
        con los 7 días en columnas; historial de aprobación."""
        helper = self.env['hr.employee'].create({'name': 'Ayudante ZZ (test)',
                                                 'company_id': self.company.id})
        self._mark(helper, date(2026, 11, 24), 8.5)
        timesheet = self._week()
        timesheet._accrual_build() if hasattr(timesheet, '_accrual_build') else None
        Timesheet = self.env['construction.site.timesheet'].with_user(self.coordinator)
        arch = Timesheet.get_views([(False, 'form')])['views']['form']['arch']
        for oca in ('validate_tier', 'reject_tier', 'request_validation'):
            self.assertNotIn(oca, arch)
        self.assertIn('approval_turn', arch)
        timesheet.with_user(self.foreman).action_send()
        timesheet.with_user(self.resident).action_resident_approve()
        timesheet.invalidate_recordset(['approval_label', 'approval_turn'])
        self.assertEqual(timesheet.approval_label, 'Por aprobar: coordinador de obra')
        self.assertEqual(timesheet.approval_turn,
                         'Por aprobar: coordinador de obra · %s' % self.coordinator.name)
        html = timesheet.with_user(self.coordinator).person_html
        persons = {line.employee_id for line in timesheet.line_ids}
        self.assertEqual(str(html).count('<tr><th'), len(persons) + 1)  # + encabezado
        for day in range(23, 30):
            self.assertIn('>%02d</th>' % day, str(html))
        self.assertIn('Normales', str(html))
        timesheet.with_user(self.coordinator).action_approve()
        review = timesheet.review_ids.filtered(lambda r: r.status == 'approved')
        self.assertEqual(review.done_by, self.coordinator)
        # Mensual: 30 columnas de días en noviembre.
        timesheet.sudo().with_context(skip_validation_check=True).write(
            {'date_from': date(2026, 11, 1), 'date_to': date(2026, 11, 30)})
        html = str(timesheet.person_html)
        self.assertEqual(html.count('<th class="text-center" style="min-width:44px">'), 30)
        self.assertIn('position:sticky', html)

    # ------------------------------------------------------------------
    # Paquete 10, CR-96
    # ------------------------------------------------------------------
    def test_cr96_origin_report_and_deferral(self):
        """Criterio 2: las horas son «Calculadas por el sistema» sin tareo
        aprobado. Criterio 3: corte 28/11, 8.5 h del 30/11 a S/ 25.00 la hora:
        S/ 212.50 se difieren y vuelven al gasto el 01/12."""
        self._mark(self.worker, date(2026, 11, 27), 8.5)
        self._mark(self.worker, date(2026, 11, 30), 8.5)
        period = self._period()
        labor = period._accrual_labor()
        labor.with_user(self.accountant).action_compute()
        line = labor.line_ids.filtered(lambda l: l.employee_id == self.worker)
        self.assertEqual(line.hours_origin, 'calculated')
        # El reporte lee el reparto por partida, con «Obra sin partida».
        action = self.env.ref(
            'al_construction_planner_account_hr.action_construction_accrual_labor_report')
        self.assertEqual(action.res_model, 'construction.accrual.labor.partida')
        parts = self.env['construction.accrual.labor.partida'].with_user(self.accountant).search(
            [('period_id', '=', period.id)])
        self.assertTrue(parts)
        self.assertEqual(set(parts.mapped('hours_origin')), {'calculated'})
        self.assertAlmostEqual(sum(parts.mapped('amount')), line.amount, places=2)
        for part in parts.filtered(lambda p: not p.task_id):
            self.assertEqual(part.partida_label, 'Obra sin partida')
        # Diferimiento de la asistencia posterior al corte.
        closing = period._accrual_cost_closing()
        closing._accrual_find_deferrals()
        row = closing.deferral_ids.filtered(lambda d: 'Asistencia posterior al corte' in d.name)
        self.assertEqual(len(row), 1)
        self.assertAlmostEqual(row.amount, 212.50, places=2)
        self.assertTrue(row.selected)
        # El asiento del diferimiento: a gastos por devengar el 30/11 y de
        # vuelta al gasto el 01/12, generado por el contador (sin derechos de
        # administrador).
        Account = self.env['account.account']
        expense = Account.create({'name': 'Gasto de personal ZZ (test)', 'code': '6219961',
                                  'account_type': 'expense'})
        deferred = Account.create({'name': 'Gastos por devengar ZZ (test)', 'code': '1899961',
                                   'account_type': 'asset_current'})
        self.company.write({
            'construction_accrual_deferral_account_id': deferred.id,
            'construction_accrual_deferral_expense_id': expense.id,
            'construction_accrual_journal_id': self.env['account.journal'].create({
                'name': 'Cierre del devengado CR-96 (test)', 'code': 'ZZ96', 'type': 'general',
                'company_id': self.company.id}).id})
        lines = closing.with_user(self.accountant)._accrual_deferral_lines()
        move = period.with_user(self.accountant)._accrual_create_move(
            'deferral', lines, 'Diferimiento CR-96 (test)', reverse=True,
            date=closing._accrual_entry_date('deferral'))
        self.assertEqual(move.date, date(2026, 11, 30))
        self.assertEqual(move.state, 'posted')
        debit = move.line_ids.filtered(lambda l: l.account_id == deferred)
        credit = move.line_ids.filtered(lambda l: l.account_id == expense)
        self.assertAlmostEqual(debit.debit, 212.50, places=2)
        self.assertAlmostEqual(credit.credit, 212.50, places=2)
        reversal = self.env['account.move'].search([('reversed_entry_id', '=', move.id)])
        self.assertEqual(reversal.date, date(2026, 12, 1))
        # Criterio 2: con el tareo de la semana aprobado por el coordinador y
        # por RR. HH., al recalcular las horas son «Aprobadas».
        timesheet = self.env['construction.site.timesheet']._accrual_get_or_create(
            self.site, date(2026, 11, 25))
        timesheet.with_user(self.foreman).action_send()
        timesheet.with_user(self.resident).action_resident_approve()
        timesheet.with_user(self.coordinator).action_approve()
        timesheet.with_user(self.hr_user).action_approve()
        self.assertEqual(timesheet.state, 'approved')
        labor.with_user(self.accountant).action_compute()
        line = labor.line_ids.filtered(lambda l: l.employee_id == self.worker)
        self.assertEqual(line.hours_origin, 'approved')
        parts = self.env['construction.accrual.labor.partida'].with_user(self.accountant).search(
            [('period_id', '=', period.id)])
        self.assertEqual(set(parts.mapped('hours_origin')), {'approved'})
