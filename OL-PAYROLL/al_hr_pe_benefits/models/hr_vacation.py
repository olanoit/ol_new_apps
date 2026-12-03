# -*- coding: utf-8 -*-
"""Liquidación vacacional (goce y venta de vacaciones).

Port de ``hr_leave/models/hr_vacation.py`` v18 (SOLO hr.vacation,
hr.vacation.line y hr.leave.vacation.line; los overrides de hr.leave /
hr.leave.type quedan para la integración con hr_payroll_holidays).

Adaptaciones v19:

* contrato → versión: el «contrato» del empleado es su ``hr.version``
  vigente; la fecha de ingreso es la versión con ``contract_date_start``
  más antigua. Tasas AFP desde el snapshot de la boleta
  (``l10n_pe_retirement_fund``…), tipo de comisión desde
  ``version.l10n_pe_commission_type``.
* Fuente del goce: v18 leía ``hr.leave`` con ``work_suspension_id`` tipo
  T21-23; ese override no existe aún en v19, así que se leen las
  suspensiones ``hr.work.suspension`` de tipo 23 (vacaciones) del
  periodo del lote.
  # TODO(fase3-revisar): al integrar hr_payroll_holidays, alimentar la
  # liquidación desde hr.leave validados (y poblar leave_id en
  # hr.work.suspension).
* ``account.fiscal.year`` desapareció en v19 → campo ``year``.
* Sin SQL ``.format()``: el histórico de 6 meses y el conteo de domingos
  del calendario se resuelven con ORM.
* La asignación familiar NO entra en la remuneración del goce: la regla
  AF la paga entera en la boleta del mes (también con vacaciones).
* Un mes calendario completo de vacaciones se paga como 30 días
  (febrero incluido; en meses de 31, tope 30).
* Al exportar, cada goce o venta crea su movimiento en
  ``hr.accrual.vacation``, que descuenta el saldo de vacaciones.
"""
import io
from calendar import monthrange
from datetime import date

from dateutil.relativedelta import relativedelta

from odoo import api, fields, models
from odoo.addons.al_hr_pe.models.display_name import pe_join
from odoo.exceptions import UserError, ValidationError

from odoo.addons.al_hr_pe.tools import custom_round
from .hr_benefits_engine import (
    ensure_draft, ensure_line_draft, ensure_slips_draft)
from .hr_benefits_engine import compute_has_history, compute_locked
from .hr_benefits_engine import employee_lot_slip, ensure_slips_draft
from .hr_benefits_engine import recompute_slips

LABOR_REGIMES_WITH_VACATION = ('general', 'small', 'micro')
VACATION_SUSPENSION_CODE = '23'  # T21-23: vacaciones
# Venta de vacaciones (D.Leg. 713, art. 19 y D.Leg. 1405): hasta 15 días
# por año en el régimen general y 7 en la pequeña y la microempresa.
SALE_DAYS_CAP = {'general': 15}
SALE_DAYS_CAP_MYPE = 7
# Fraccionamiento (D.Leg. 1405): los periodos de menos de 7 días
# consecutivos no pueden pasar de la mitad del descanso anual (15 días).
SHORT_BLOCK_DAYS = 7
SHORT_BLOCKS_CAP = 15


class HrVacation(models.Model):
    _name = 'hr.vacation'
    _description = 'Liquidación vacacional'
    _inherit = ['mail.thread', 'mail.activity.mixin']
    _order = 'year desc, id desc'
    _check_company_auto = True

    name = fields.Char(string='Nombre')
    company_id = fields.Many2one(
        'res.company', string='Compañía', required=True, index=True,
        default=lambda self: self.env.company)
    # v18: fiscal_year_id (account.fiscal.year, eliminado en v19).
    year = fields.Integer(
        string='Año', required=True,
        default=lambda self: fields.Date.context_today(self).year, aggregator=False, tracking=True)
    payslip_run_id = fields.Many2one(
        'hr.payslip.run', string='Lote de nómina', required=True,
        check_company=True, tracking=True)
    line_ids = fields.One2many(
        'hr.vacation.line', 'vacation_id', string='Trabajadores')
    state = fields.Selection(
        [('draft', 'Borrador'), ('exported', 'Exportado')],
        string='Estado', default='draft', tracking=True)

    @api.model_create_multi
    def create(self, vals_list):
        # Mismo nombre que propone el formulario, también fuera de él.
        for vals in vals_list:
            if not vals.get('name') and vals.get('payslip_run_id'):
                run = self.env['hr.payslip.run'].browse(vals['payslip_run_id'])
                vals['name'] = 'Vacaciones %s' % run.name
        return super().create(vals_list)

    @api.onchange('year', 'payslip_run_id')
    def _onchange_name(self):
        for record in self:
            if record.payslip_run_id:
                record.name = 'Vacaciones %s' % record.payslip_run_id.name

    # Botones, en el mismo orden que en la vista
    # ------------------------------------------------------------------
    # Cálculo
    # ------------------------------------------------------------------
    def action_process(self):
        self.ensure_one()
        ensure_draft(self)
        company = self.company_id
        param = self.env['hr.main.parameter'].get_main_parameter(company)
        self._check_configuration(param)
        Line = self.env['hr.vacation.line']
        Line.search([
            ('vacation_id', '=', self.id),
            ('preserve_record', '=', False),
        ]).unlink()

        lot = self.payslip_run_id
        if not lot.date_start or not lot.date_end:
            raise UserError(self.env._(
                'El lote %(lot)s no tiene fechas de inicio/fin.',
                lot=lot.display_name))
        suspension_type = self.env['hr.suspension.type'].search(
            [('code', '=', VACATION_SUSPENSION_CODE)], limit=1)
        if not suspension_type:
            raise UserError(self.env._(
                'No existe el tipo de suspensión T21 con código 23 '
                '(vacaciones).'))

        working_wd = param.working_wd_ids or param.wd_dlab
        commission_rules = param.commission_sr_ids
        bonus_rules = param.bonus_sr_ids
        extra_hours_rule = param.extra_hours_sr_id

        Rest = self.env['hr.vacation.rest'].with_company(company)
        advances = []
        slips = lot.slip_ids.filtered(
            lambda s: s.version_id.l10n_pe_labor_regime
            in LABOR_REGIMES_WITH_VACATION
            and not s.version_id.l10n_pe_less_than_four)
        for employee in slips.mapped('employee_id'):
            month_slip = lot.slip_ids.filtered(
                lambda s: s.employee_id == employee)[:1]
            version = month_slip.version_id
            if version.situation_code == '0':
                continue
            admission_date = self._get_admission_date(employee)
            if not admission_date:
                continue

            # Goce del periodo: suspensiones T21-23 del lote.
            vacation_suspensions = self.env['hr.work.suspension'].search([
                ('employee_id', '=', employee.id),
                ('company_id', '=', company.id),
                ('suspension_type_id', '=', suspension_type.id),
                ('date_from', '>=', lot.date_start),
                ('date_from', '<=', lot.date_end),
            ])
            record_days = self._get_dom_record_days(version)
            taken_in_lot = 0.0

            for leave in vacation_suspensions.sorted('date_from'):
                if not leave.date_from:
                    continue
                months = days = 0
                # Último aniversario ≤ inicio del goce (dentro del primer
                # año, el ingreso); el 29-feb cae el 28 en años comunes.
                compute_date = self.env['hr.liquidation']._last_anniversary(
                    admission_date, leave.date_from)

                wage = version.wage
                # La asignación familiar se paga entera en la boleta del mes
                # aunque haya vacaciones (regla AF): sumarla también a la
                # remuneración vacacional la pagaba dos veces. La
                # remuneración vacacional es la que se habría percibido
                # trabajando (D.S. 012-92-TR).
                household_allowance = 0.0

                # Récord (meses/días trabajados) desde el cómputo.
                compute_payslip_date = date(
                    compute_date.year, compute_date.month, 1)
                lots = self.env['hr.payslip.run'].search([
                    ('company_id', '=', company.id),
                    ('date_end', '>=', compute_payslip_date),
                    ('date_end', '<=', leave.date_from),
                ])
                total_days = 0
                # Un mes cuenta una vez aunque tenga varios lotes: vale el
                # lote con más días trabajados.
                def worked_in(run):
                    return sum(run.slip_ids.filtered(
                        lambda s: s.employee_id == employee
                    ).worked_days_line_ids.filtered(
                        lambda w: w.work_entry_type_id in working_wd
                    ).mapped('number_of_days'))

                for month_lots in param._l10n_pe_lots_by_month(lots):
                    run = max(month_lots, key=worked_in)
                    worked = worked_in(run)
                    if worked >= (run.date_end - run.date_start).days + 1:
                        months += 1
                        total_days += worked
                    else:
                        days += worked
                days += leave.date_from.day

                # Ventana de 6 meses para promedios variables.
                date_limit_to = month_slip.date_to
                date_limit_from = date_limit_to - relativedelta(months=6)
                date_limit_from = date(
                    date_limit_from.year, date_limit_from.month, 1)
                date_limit_to = date_limit_to - relativedelta(months=1)
                date_limit_to = date(
                    date_limit_to.year, date_limit_to.month,
                    monthrange(date_limit_to.year, date_limit_to.month)[1])
                average_lots = self.env['hr.payslip.run'].search([
                    ('company_id', '=', company.id),
                    ('date_end', '>=', date_limit_from),
                    ('date_end', '<=', date_limit_to),
                ])
                average_slips = average_lots.mapped('slip_ids').filtered(
                    lambda s: s.employee_id == employee)
                bonus_months = self.env['hr.main.parameter']._count_months(
                    average_slips)
                rule_lines = average_slips.mapped('line_ids').filtered(
                    lambda line: line.total > 0)
                commission = self._calculate_average(
                    admission_date, date_limit_from, bonus_months,
                    rule_lines.filtered(
                        lambda line: line.salary_rule_id
                        in commission_rules))
                bonus = self._calculate_average(
                    admission_date, date_limit_from, bonus_months,
                    rule_lines.filtered(
                        lambda line: line.salary_rule_id in bonus_rules))
                extra_hours = self._calculate_average(
                    admission_date, date_limit_from, bonus_months,
                    rule_lines.filtered(
                        lambda line: line.salary_rule_id
                        == extra_hours_rule))
                computable_remuneration = wage + household_allowance \
                    + commission + bonus + extra_hours

                total_days += days
                if days >= 30:
                    days, months = param.get_months_of_30_days(days, months)

                # Un día de vacaciones vale remuneración/30 en todo
                # régimen; un mes calendario completo, 30 días.
                paid_days = Line._l10n_pe_paid_days_for(
                    'rest', leave.date_from, leave.date_to, leave.days)
                advanced_vacation = computable_remuneration / 30.0 \
                    * paid_days
                total_vacation = custom_round(advanced_vacation, 2)

                # Sin saldo de años cumplidos, el goce es adelanto: se
                # avisa y la liquidación de cese lo descuenta sola.
                years, _advance = Rest._l10n_pe_pending_vacation(
                    employee, leave.date_from)
                available = sum(year['pending'] for year in years) \
                    - taken_in_lot
                advance_days = max(0.0, leave.days - max(available, 0.0))
                taken_in_lot += leave.days
                if advance_days:
                    advances.append(self.env._(
                        '%(employee)s: %(days)s días sin saldo',
                        employee=employee.name, days=advance_days))

                membership = version.membership_id
                onp = afp_jub = afp_si = 0.0
                afp_mixed_com = afp_fixed_com = 0.0
                retirement = month_slip.l10n_pe_retirement_fund
                prima = month_slip.l10n_pe_prima_insurance
                cap = month_slip.l10n_pe_insurable_remuneration
                if membership.is_afp:
                    afp_jub = custom_round(
                        retirement / 100.0 * total_vacation, 2)
                    prima_base = min(total_vacation, cap) \
                        if cap else total_vacation
                    afp_si = 0.0 if month_slip.l10n_pe_is_older \
                        else custom_round(prima / 100.0 * prima_base, 2)
                    if version.l10n_pe_commission_type == 'mixed':
                        afp_mixed_com = custom_round(
                            membership.mixed_commision / 100.0
                            * total_vacation, 2)
                    else:
                        afp_fixed_com = custom_round(
                            membership.fixed_commision / 100.0
                            * total_vacation, 2)
                else:
                    onp = custom_round(
                        retirement / 100.0 * total_vacation, 2)
                neto_total = custom_round(
                    total_vacation - afp_jub - afp_si - afp_mixed_com
                    - afp_fixed_com - onp, 2)

                Line.create({
                    'vacation_id': self.id,
                    'employee_id': employee.id,
                    'version_id': version.id,
                    'vacation_kind': 'rest',
                    'admission_date': admission_date,
                    'compute_date': compute_date,
                    'compute_date_ini': leave.date_from,
                    'compute_date_fin': leave.date_to,
                    'months': months,
                    'days': days,
                    'record_days': record_days,
                    'total_days': total_days,
                    'wage': wage,
                    'household_allowance': household_allowance,
                    'commission': commission,
                    'bonus': bonus,
                    'extra_hours': extra_hours,
                    'computable_remuneration': computable_remuneration,
                    'accrued_vacation': leave.days,
                    'advance_days': advance_days,
                    'total_vacation': total_vacation,
                    'onp': onp,
                    'afp_jub': afp_jub,
                    'afp_si': afp_si,
                    'afp_mixed_com': afp_mixed_com,
                    'afp_fixed_com': afp_fixed_com,
                    'neto_total': neto_total,
                    'total': neto_total,
                })

        # Si un empleado tiene líneas preservadas, se descartan las
        # recalculadas para no duplicar (port v18).
        preserved_employees = Line.search([
            ('vacation_id', '=', self.id),
            ('preserve_record', '=', True),
        ]).mapped('employee_id')
        self.line_ids.filtered(
            lambda line: not line.preserve_record
            and line.employee_id in preserved_employees).unlink()
        if advances:
            return self._notify(self.env._(
                'Se calculó. Goce sin saldo de vacaciones (se registra como '
                'adelanto y la liquidación de cese lo descuenta): '
                '%(detail)s.', detail='; '.join(advances)), 'warning')
        return self._notify(self.env._('Se calculó exitosamente.'))

    def action_recompute(self):
        self.line_ids.action_compute()
        return self._notify(self.env._('Se recalculó exitosamente.'))

    def action_import_fifth(self):
        """Retención de 5ta proporcional a los días liquidados."""
        self.ensure_one()
        return self.line_ids.compute_quinta_line(self.payslip_run_id)

    def action_export_to_payslips(self):
        self.ensure_one()
        ensure_draft(self)
        ensure_slips_draft(self.payslip_run_id.slip_ids.filtered(
            lambda slip: slip.employee_id in self.line_ids.employee_id))
        self.set_amounts(self.line_ids, self.payslip_run_id)
        # El goce y la venta exportados descuentan el saldo de vacaciones.
        self.line_ids._l10n_pe_create_accruals()
        self.state = 'exported'
        return self._notify(self.env._('Se exportó exitosamente.'))

    # ------------------------------------------------------------------
    # Excel
    # ------------------------------------------------------------------
    def action_export_xlsx(self):
        """Excel de la liquidación. v18 escribía en ``dir_create_file``
        (eliminado); aquí se publica como adjunto y se descarga.
        # TODO(fase3-revisar): unificar formatos con el report.base
        # cuando se migre a al_hr_pe_reports.
        """
        self.ensure_one()
        import xlsxwriter  # noqa: PLC0415 — dependencia de Odoo
        output = io.BytesIO()
        workbook = xlsxwriter.Workbook(output, {'in_memory': True})
        worksheet = workbook.add_worksheet('VACACIONES')
        bold = workbook.add_format(
            {'bold': True, 'border': 1, 'align': 'center',
             'text_wrap': True, 'bg_color': '#99CCFF'})
        date_fmt = workbook.add_format({'num_format': 'dd-mm-yyyy'})
        number = workbook.add_format({'num_format': '0.00'})
        headers = [
            'NRO. DOCUMENTO', 'APELLIDO PATERNO', 'APELLIDO MATERNO',
            'NOMBRES', 'FECHA INGRESO', 'INICIO VAC.', 'FIN VAC.',
            'AFILIACIÓN', 'MESES', 'DÍAS', 'SUELDO',
            'ASIGNACIÓN FAMILIAR', 'PROMEDIO COMISIÓN',
            'PROMEDIO BONIFICACIÓN', 'PROMEDIO HRS. EXTRAS',
            'REMUNERACIÓN COMPUTABLE', 'DÍAS LIQUIDADOS', 'TOTAL VAC.',
            'ONP', 'AFP JUB', 'AFP SI', 'AFP COM. MIXTA',
            'AFP COM. FIJA', 'NETO TOTAL', 'RETENCIÓN QUINTA',
            'TOTAL A PAGAR']
        for col, header in enumerate(headers):
            worksheet.write(0, col, header, bold)
        for row, line in enumerate(self.line_ids, 1):
            worksheet.write(row, 0, line.identification_id or '')
            worksheet.write(row, 1, line.last_name or '')
            worksheet.write(row, 2, line.m_last_name or '')
            worksheet.write(row, 3, line.names or '')
            for col, value in [(4, line.admission_date),
                               (5, line.compute_date_ini),
                               (6, line.compute_date_fin)]:
                if value:
                    worksheet.write_datetime(row, col, value, date_fmt)
            worksheet.write(row, 7, line.membership_id.name or '')
            worksheet.write(row, 8, line.months, number)
            worksheet.write(row, 9, line.days, number)
            for col, value in enumerate([
                    line.wage, line.household_allowance, line.commission,
                    line.bonus, line.extra_hours,
                    line.computable_remuneration, line.accrued_vacation,
                    line.total_vacation, line.onp, line.afp_jub,
                    line.afp_si, line.afp_mixed_com, line.afp_fixed_com,
                    line.neto_total, line.quinta, line.total], 10):
                worksheet.write(row, col, value, number)
        worksheet.set_column(0, len(headers) - 1, 14)
        workbook.close()
        attachment = self.env['ir.attachment'].create({
            'name': 'Vacaciones %s.xlsx' % (self.name or self.year),
            'type': 'binary',
            'raw': output.getvalue(),
            'res_model': self._name,
            'res_id': self.id,
        })
        return {
            'type': 'ir.actions.act_url',
            'url': '/web/content/%s?download=true' % attachment.id,
            'target': 'self',
        }

    def action_draft(self):
        # Lo exportado deja de descontar el saldo hasta volver a exportar.
        self.env['hr.accrual.vacation'].search([
            ('vacation_line_id', 'in', self.line_ids.ids)]).unlink()
        self.write({'state': 'draft'})

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------
    def _notify(self, message, notification_type='success'):
        """Sustituye al ``popup.it`` v18 (no migrado)."""
        return {
            'type': 'ir.actions.client',
            'tag': 'display_notification',
            'params': {'message': message, 'type': notification_type,
                       'sticky': notification_type == 'warning'},
        }

    @api.model
    def _get_admission_date(self, employee):
        """Fecha de ingreso del vínculo vigente (mismo criterio que el
        motor y la liquidación, ``get_first_version``)."""
        if not employee.version_ids.filtered('contract_date_start'):
            return False
        return self.env['hr.main.parameter'].get_first_version(
            employee).contract_date_start

    @api.model
    def _calculate_average(self, admission_date, date_from, months, lines):
        """Promedio de conceptos variables: mismo criterio que
        ``hr.main.parameter.calculate_bonus`` (≥3 MESES distintos con el
        concepto en la ventana de 6 meses; ÷6, o ÷meses laborados si
        ingresó dentro de la ventana)."""
        return self.env['hr.main.parameter'].calculate_bonus(
            admission_date, date_from, months, lines)

    @api.model
    def _check_configuration(self, param):
        """Valida la configuración de promedios en Parámetros
        Principales (port de ``check_vacation_values`` v18)."""
        missing = [
            label for field_name, label in [
                ('basic_sr_id', 'R.S. Básico'),
                ('household_allowance_sr_id', 'R.S. Asignación familiar'),
                ('commission_sr_ids', 'R.S. Comisiones'),
                ('bonus_sr_ids', 'R.S. Bonificaciones regulares'),
                ('extra_hours_sr_id', 'R.S. Sobretiempo'),
            ] if not param[field_name]]
        if missing:
            raise UserError(self.env._(
                'Faltan configuraciones de vacaciones en los Parámetros '
                'Principales de Nómina: %(fields)s.',
                fields=', '.join(missing)))

    def _get_dom_record_days(self, version):
        """Días efectivos que exige el récord vacacional según la jornada
        semanal del calendario: 260 con seis días, 210 con cinco y 0 con
        menos de cinco (ahí el récord son 10 faltas como máximo). Antes se
        deducía de si el calendario tenía franjas DOM."""
        Record = self.env['hr.vacation.record']
        workweek, threshold = Record._l10n_pe_workweek(
            Record._l10n_pe_weekly_days(version))
        return 0 if workweek == 'less' else threshold

    # ------------------------------------------------------------------
    # Exportación al lote de nóminas
    # ------------------------------------------------------------------
    def _set_input_amount(self, slip, input_type, amount):
        """Fija el importe del input en la boleta (creándolo si falta:
        en v19 las líneas de input no se autogeneran como en v18)."""
        line = slip.input_line_ids.filtered(
            lambda inp: inp.salary_rule_id == input_type)
        if line:
            line[:1].amount = amount
        else:
            slip.write({'input_line_ids': [(0, 0, {
                'salary_rule_id': input_type.id,
                'amount': amount,
            })]})

    @api.model
    def _l10n_pe_check_advance_input(self, company, inp_ade_vacation):
        """El adelanto de vacaciones de ``hr.advance`` no puede usar el
        input ADE_VAC: ese lo fija la liquidación vacacional con el neto
        adelantado y uno pisaría al otro. Debe ir por otro input (p. ej.
        DES_BBSS)."""
        advance_types, loan_types = self.env['hr.payslip'] \
            ._l10n_pe_benefit_types('vaca', company)
        if inp_ade_vacation in (advance_types.input_id
                                | loan_types.input_id):
            raise UserError(self.env._(
                'El adelanto o préstamo de vacaciones de los Parámetros '
                'Principales usa el input %(input)s, que es el del neto de '
                'la liquidación vacacional: configúrelo con otro input '
                '(p. ej. DES_BBSS).', input=inp_ade_vacation.code))

    def set_amounts(self, lines, lot):
        """Acumula por empleado y vuelca a los inputs de su boleta:
        VAC (goce), COMP_VAC (venta), ADE_VAC (adelanto neto) y QUINTA
        (retención proporcional). v18 leía los input types de Parámetros
        Principales; en v19 son data del módulo base.

        Si el lote ya tiene la quinta exportada, QUINTA no se toca: lleva la
        retención del mes entero (que ya grava las vacaciones) y la
        proporcional la pisaba, reteniendo de menos. La proporcional ya
        vuelve a la boleta por ADE_VAC, que es el neto adelantado."""
        inp_vacation = self.env.ref('al_hr_pe.salary_rule_VAC')
        inp_venta_vacation = self.env.ref('al_hr_pe.salary_rule_COMP_VAC')
        inp_ade_vacation = self.env.ref('al_hr_pe.salary_rule_ADE_VAC')
        inp_fifth = self.env.ref('al_hr_pe.salary_rule_QUINTA')
        fifth_exported = self.env['hr.fifth.category'].search_count([
            ('payslip_run_id', '=', lot.id), ('state', '=', 'exported'),
        ], limit=1)

        slip_by_employee = {
            employee: employee_lot_slip(lot, employee)
            for employee in lines.employee_id}
        slips = self.env['hr.payslip'].union(slip_by_employee.values())
        ensure_slips_draft(slips)
        self._l10n_pe_check_advance_input(lot.company_id, inp_ade_vacation)
        LiquidationLine = self.env['hr.liquidation.vacation.line']
        for employee, employee_lines in lines.grouped('employee_id').items():
            slip = slip_by_employee[employee]
            if not slip:
                continue
            rest = employee_lines.filtered(
                lambda line: line.vacation_kind == 'rest')
            sale = employee_lines - rest
            # El input de vacaciones también lleva las devengadas de una
            # liquidación de cese ya exportada al mismo lote: se suman en
            # vez de pisarlas.
            total_vacation = sum(rest.mapped('total_vacation')) \
                + LiquidationLine._l10n_pe_exported_accrued(lot, employee)
            self._set_input_amount(slip, inp_vacation, total_vacation)
            self._set_input_amount(
                slip, inp_venta_vacation, sum(sale.mapped('total_vacation')))
            self._set_input_amount(
                slip, inp_ade_vacation, sum(employee_lines.mapped('total')))
            # Parte de la remuneración vacacional que es asignación familiar:
            # la regla AF la descuenta de la del mes.
            slip.l10n_pe_vacation_allowance = custom_round(sum(
                line.household_allowance / 30.0 * line.accrued_vacation
                for line in rest), 2)
            if not fifth_exported:
                self._set_input_amount(
                    slip, inp_fifth, sum(employee_lines.mapped('quinta')))
            # Adelantos y préstamos de vacaciones pendientes al cierre del
            # lote: se descuentan en esta boleta por el input de su tipo.
            slip._l10n_pe_discount_benefit_advances(
                'vaca', on_date=lot.date_end)
        recompute_slips(slips)


class HrVacationLine(models.Model):
    _name = 'hr.vacation.line'
    _description = 'Línea de liquidación vacacional'
    _inherit = 'hr.benefits.line.mixin'
    _order = 'employee_id'
    _check_company_auto = True

    # La cabecera (lote o liquidación) ya no está en un estado editable: la
    # vista deja la línea de solo lectura.
    l10n_pe_locked = fields.Boolean(
        string='Bloqueada', compute='_compute_l10n_pe_locked')
    l10n_pe_has_history = fields.Boolean(
        string='Con histórico', compute='_compute_l10n_pe_has_history')

    @api.depends('vacation_id.state')
    def _compute_l10n_pe_locked(self):
        compute_locked(self, {'vacation_id': ('draft',)})

    @api.depends('vacation_id.payslip_run_id.date_end', 'employee_id')
    def _compute_l10n_pe_has_history(self):
        compute_has_history(self, lambda line: line.vacation_id.payslip_run_id.date_end)

    vacation_id = fields.Many2one(
        'hr.vacation', string='Liquidación', ondelete='cascade',
        required=True, index=True,
        check_company=True)
    company_id = fields.Many2one(
        related='vacation_id.company_id', store=True, string='Compañía',
        index=True)
    employee_id = fields.Many2one(
        'hr.employee', string='Trabajador', required=True,
        check_company=True)
    version_id = fields.Many2one(
        'hr.version', string='Versión/contrato', check_company=True,
        domain="[('employee_id', '=', employee_id)]")
    identification_id = fields.Char(
        related='employee_id.identification_id', string='N.º de documento')
    last_name = fields.Char(
        related='employee_id.last_name', string='Apellido paterno')
    m_last_name = fields.Char(
        related='employee_id.m_last_name', string='Apellido materno')
    names = fields.Char(related='employee_id.names', string='Nombres')
    # v18 distinguía goce/venta por el work entry type del hr.leave.type;
    # sin el override de ausencias se marca directamente en la línea.
    vacation_kind = fields.Selection(
        [('rest', 'Goce de vacaciones'), ('sale', 'Venta de vacaciones')],
        string='Tipo', required=True, default='rest', tracking=True)
    admission_date = fields.Date(string='Fecha de ingreso')
    compute_date = fields.Date(string='Fecha de cómputo')
    compute_date_ini = fields.Date(string='Inicio de las vacaciones', tracking=True)
    compute_date_fin = fields.Date(string='Fin de las vacaciones', tracking=True)
    membership_id = fields.Many2one(
        related='version_id.membership_id', string='Afiliación')
    months = fields.Integer(string='Meses completos')
    days = fields.Integer(string='Días adicionales')
    lacks = fields.Integer(string='Faltas (días)', default=0)
    record_days = fields.Integer(
        string='Récord vacacional exigido',
        help='Días efectivos de trabajo que exige el récord vacacional: 260 '
             'con jornada de seis días a la semana y 210 con jornada de '
             'cinco (D.Leg. 713).')
    total_days = fields.Integer(
        string='Días computables',
        help='Meses × 30 + días adicionales − faltas.')
    wage = fields.Float(string='Sueldo')
    household_allowance = fields.Float(string='Asignación familiar')
    commission = fields.Float(
        string='Promedio de comisiones',
        help='Promedio de las comisiones de los últimos seis meses.')
    bonus = fields.Float(
        string='Promedio de bonificaciones',
        help='Promedio de las bonificaciones regulares de los últimos seis '
             'meses.')
    extra_hours = fields.Float(
        string='Promedio de horas extras',
        help='Promedio de las horas extras de los últimos seis meses.')
    computable_remuneration = fields.Float(
        string='Remuneración computable',
        help='Sueldo + asignación familiar + promedios de comisiones, '
             'bonificaciones y horas extras.')
    accrued_vacation = fields.Integer(
        string='Días de vacaciones',
        help='Días calendario de vacaciones gozados (o vendidos) que se '
             'liquidan: son los que se descuentan del saldo.')
    paid_days = fields.Float(
        string='Días remunerados', compute='_compute_paid_days',
        digits=(16, 2),
        help='Días que se pagan: los de vacaciones, salvo un mes calendario '
             'completo de goce, que vale 30 (febrero incluido; en meses de '
             '31 días, tope 30).')
    advance_days = fields.Float(
        string='Días adelantados', digits=(16, 2),
        help='Días gozados sin saldo de años de servicios cumplidos: es un '
             'adelanto de vacaciones, que la liquidación de cese descuenta '
             'de las truncas.')
    total_vacation = fields.Float(
        string='Remuneración vacacional',
        help='Remuneración computable ÷ 30 × días remunerados.')
    onp = fields.Float(string='ONP')
    afp_jub = fields.Float(string='AFP: aporte obligatorio')
    afp_si = fields.Float(
        string='AFP: prima de seguro',
        help='Topada a la remuneración máxima asegurable; no se descuenta a '
             'los mayores de 65 años.')
    afp_mixed_com = fields.Float(string='AFP: comisión mixta')
    afp_fixed_com = fields.Float(
        string='AFP: comisión por flujo',
        help='Comisión de la AFP sobre la remuneración (comisión por flujo).')
    neto_total = fields.Float(
        string='Neto de vacaciones',
        help='Remuneración vacacional − aportes a la ONP o a la AFP.')
    quinta = fields.Float(
        string='Retención de quinta', default=0,
        help='Retención de quinta del mes ÷ 30 × días de vacaciones (botón '
             '«Importar quinta» del lote).')
    total = fields.Float(
        string='Total a pagar',
        help='Neto de vacaciones − retención de quinta.')
    vacation_line_ids = fields.One2many(
        'hr.leave.vacation.line', 'leave_vacation_id',
        string='Detalle histórico')
    preserve_record = fields.Boolean(
        string='No recalcular',
        help='Al procesar de nuevo, la línea se conserva tal cual, con sus '
             'ajustes manuales.', tracking=True)

    @api.depends('vacation_kind', 'compute_date_ini', 'compute_date_fin',
                 'accrued_vacation')
    def _compute_paid_days(self):
        for line in self:
            line.paid_days = self._l10n_pe_paid_days_for(
                line.vacation_kind, line.compute_date_ini,
                line.compute_date_fin, line.accrued_vacation)

    @api.model
    def _l10n_pe_paid_days_for(self, kind, date_from, date_to, days):
        """Días que se pagan: un mes calendario completo de goce vale 30
        (decisión aprobada: febrero completo no paga 28 ni un mes de 31
        paga 31); el resto, los días de vacaciones."""
        if kind == 'rest' and date_from and date_to \
                and date_from.day == 1 \
                and (date_from.year, date_from.month) \
                == (date_to.year, date_to.month) \
                and date_to.day == monthrange(
                    date_to.year, date_to.month)[1]:
            return 30.0
        return float(days or 0)

    @api.model
    def _l10n_pe_exported_rest(self, lot, employee):
        """Goce de vacaciones de las liquidaciones vacacionales ya
        exportadas al lote ``lot`` para ``employee`` (va al mismo input que
        las devengadas de la liquidación de cese)."""
        return sum(self.search([
            ('vacation_id.payslip_run_id', '=', lot.id),
            ('vacation_id.state', '=', 'exported'),
            ('employee_id', '=', employee.id),
            ('vacation_kind', '=', 'rest'),
        ]).mapped('total_vacation'))

    def _l10n_pe_create_accruals(self):
        """Movimiento de goce o venta (``hr.accrual.vacation``) de cada
        línea, en la boleta del trabajador en el lote: el recálculo de
        saldos lo resta y la liquidación de cese lo descuenta de los años
        ganados. Rehace los de estas líneas."""
        Accrual = self.env['hr.accrual.vacation']
        Accrual.search([('vacation_line_id', 'in', self.ids)]).unlink()
        for line in self.filtered('accrued_vacation'):
            lot = line.vacation_id.payslip_run_id
            slip = employee_lot_slip(lot, line.employee_id)[:1]
            if not slip:
                continue
            periodo = slip.periodo_id or lot.periodo_id \
                or self.env['hr.period'].search([
                    ('company_id', '=', line.company_id.id),
                    ('date_start', '<=', slip.date_to),
                    ('date_end', '>=', slip.date_to),
                ], limit=1)
            if not periodo:
                continue
            date_from = line.compute_date_ini or slip.date_from
            kind = line.vacation_kind
            Accrual.create({
                'slip_id': slip.id,
                'periodo_id': periodo.id,
                'days': line.accrued_vacation,
                'kind': kind,
                'vacation_line_id': line.id,
                'date_aplication': date_from,
                'request_date_from': date_from,
                'request_date_to': line.compute_date_fin or date_from,
                'motive': ('Goce de vacaciones %s' if kind == 'rest'
                           else 'Venta de vacaciones %s') % (
                    line.vacation_id.name or lot.name),
            })

    def _l10n_pe_vacation_anchor(self):
        """Inicio del año de servicios al que se imputa la línea (último
        aniversario de ingreso a la fecha del goce o del lote)."""
        self.ensure_one()
        if self.compute_date:
            return self.compute_date
        admission = self.admission_date \
            or self.env['hr.vacation']._get_admission_date(self.employee_id)
        on_date = self.compute_date_ini \
            or self.vacation_id.payslip_run_id.date_start
        if not admission or not on_date:
            return False
        return self.env['hr.liquidation']._last_anniversary(
            admission, on_date)

    def _l10n_pe_year_lines(self, kind):
        """Líneas del mismo trabajador, tipo y año de servicios."""
        self.ensure_one()
        anchor = self._l10n_pe_vacation_anchor()
        return self.search([
            ('employee_id', '=', self.employee_id.id),
            ('company_id', '=', self.company_id.id),
            ('vacation_kind', '=', kind),
        ]).filtered(lambda line: line._l10n_pe_vacation_anchor() == anchor)

    @api.constrains('vacation_kind', 'accrued_vacation', 'employee_id',
                    'compute_date', 'compute_date_ini', 'compute_date_fin')
    def _check_sale_and_fractions(self):
        """Venta: hasta 15 días por año (7 en la pequeña y la
        microempresa). Fraccionamiento (régimen general): los periodos de
        menos de 7 días consecutivos no pasan de 15 días en el año (D.Leg.
        713, art. 19; D.Leg. 1405)."""
        for line in self:
            version = line.version_id or line.employee_id.version_id
            regime = version.l10n_pe_labor_regime
            if line.vacation_kind == 'sale':
                cap = SALE_DAYS_CAP.get(regime, SALE_DAYS_CAP_MYPE)
                sold = sum(line._l10n_pe_year_lines('sale').mapped(
                    'accrued_vacation'))
                if sold > cap:
                    raise ValidationError(self.env._(
                        '%(employee)s: la venta de vacaciones del año suma '
                        '%(days)s días y el tope es %(cap)s (D.Leg. 713, '
                        'art. 19).', employee=line.employee_id.name,
                        days=sold, cap=cap))
            elif regime == 'general' and line.accrued_vacation \
                    and line.accrued_vacation < SHORT_BLOCK_DAYS:
                short = sum(
                    days for days in line._l10n_pe_rest_blocks()
                    if days < SHORT_BLOCK_DAYS)
                if short > SHORT_BLOCKS_CAP:
                    raise ValidationError(self.env._(
                        '%(employee)s: los periodos de vacaciones de menos de '
                        '%(min)s días suman %(days)s días en el año; solo '
                        'pueden fraccionarse así %(cap)s (D.Leg. 1405).',
                        employee=line.employee_id.name, min=SHORT_BLOCK_DAYS,
                        days=short, cap=SHORT_BLOCKS_CAP))

    def _l10n_pe_rest_blocks(self):
        """Días de cada periodo de goce del año de servicios de la línea:
        las líneas con fechas seguidas (un goce partido por meses) son un
        solo periodo."""
        self.ensure_one()
        blocks = []
        last_end = False
        for line in self._l10n_pe_year_lines('rest').sorted(
                lambda line: (line.compute_date_ini or date.min, line.id)):
            start = line.compute_date_ini
            if blocks and last_end and start \
                    and start == last_end + relativedelta(days=1):
                blocks[-1] += line.accrued_vacation
            else:
                blocks.append(line.accrued_vacation)
            last_end = line.compute_date_fin
        return blocks

    def compute_quinta_line(self, lot):
        """Retención de 5ta proporcional: toma la retención ordinaria del
        mes anterior al lote y la prorratea por los días liquidados.

        Solo boletas de lote cerradas (un borrador o una cancelada
        duplicaban la retención) y solo la retención ordinaria de la quinta
        exportada: la extraordinaria de julio o diciembre (gratificación)
        no se repite en las vacaciones del mes siguiente. Sin quinta
        exportada, la regla QUINTA de esas boletas."""
        date_from = lot.date_start - relativedelta(months=1)
        date_from = date(date_from.year, date_from.month, 1)
        date_to = date(date_from.year, date_from.month,
                       monthrange(date_from.year, date_from.month)[1])
        Slip = self.env['hr.payslip']
        FifthLine = self.env['hr.fifth.category.line']
        for line in self:
            past_slips = Slip.search([
                ('employee_id', '=', line.employee_id.id),
                ('company_id', '=', line.company_id.id),
                ('date_to', '>=', date_from),
                ('date_to', '<=', date_to),
                ('state', 'in', ('validated', 'paid')),
                ('payslip_run_id', '!=', False),
                ('fortnightly_id', '=', False),
            ])
            fifth_lines = FifthLine.search([
                ('slip_id', 'in', past_slips.ids),
                ('fifth_category_id.state', '=', 'exported'),
            ])
            if fifth_lines:
                ret_quinta = sum(fifth_lines.mapped('monthly_ret'))
            else:
                ret_quinta = sum(past_slips.line_ids.filtered(
                    lambda pl: pl.salary_rule_id.code == 'QUINTA'
                ).mapped('total'))
            line.quinta = ret_quinta / 30.0 * line.paid_days
            line.total = line.neto_total - line.quinta
        return self.env['hr.vacation']._notify(
            self.env._('Se importó la retención de quinta.'))

    def action_compute(self):
        """Recalcula la línea a partir de sus componentes editables
        (port EXACTO del v18: aquí sí se ajusta por régimen laboral y la
        prima AFP se topa a la remuneración máxima asegurable)."""
        ensure_line_draft(self, 'vacation_id')
        for record in self:
            lot = record.vacation_id.payslip_run_id
            month_slip = lot.slip_ids.filtered(
                lambda s: s.employee_id == record.employee_id)[:1]
            version = record.version_id or month_slip.version_id
            record.total_days = (record.months * 30) + record.days \
                - record.lacks
            record.computable_remuneration = record.wage \
                + record.household_allowance + record.commission \
                + record.bonus + record.extra_hours
            # Un día de vacaciones vale remuneración/30 en todo régimen:
            # la pequeña empresa tiene la MITAD DE DÍAS (15), no la mitad
            # de tarifa (igual que get_vacation).
            vacation = custom_round(record.computable_remuneration, 2)
            advanced_vacation = vacation / 30.0 * record.paid_days
            record.total_vacation = custom_round(advanced_vacation, 2)

            membership = version.membership_id
            onp = afp_jub = afp_si = 0.0
            afp_mixed_com = afp_fixed_com = 0.0
            retirement = month_slip.l10n_pe_retirement_fund \
                or membership.retirement_fund
            prima = month_slip.l10n_pe_prima_insurance \
                or membership.prima_insurance
            cap = month_slip.l10n_pe_insurable_remuneration \
                or membership.insurable_remuneration
            if membership.is_afp:
                afp_jub = custom_round(
                    retirement / 100.0 * record.total_vacation, 2)
                if cap and record.total_vacation >= cap:
                    afp_si = custom_round(prima / 100.0 * cap, 2)
                else:
                    afp_si = custom_round(
                        prima / 100.0 * record.total_vacation, 2)
                if version.l10n_pe_commission_type == 'mixed':
                    afp_mixed_com = custom_round(
                        membership.mixed_commision / 100.0
                        * record.total_vacation, 2)
                else:
                    afp_fixed_com = custom_round(
                        membership.fixed_commision / 100.0
                        * record.total_vacation, 2)
            else:
                onp = custom_round(
                    retirement / 100.0 * record.total_vacation, 2)
            afp_si = 0.0 if version.l10n_pe_is_older else afp_si
            record.afp_jub = afp_jub
            record.afp_si = afp_si
            record.afp_mixed_com = afp_mixed_com
            record.afp_fixed_com = afp_fixed_com
            record.onp = onp
            record.neto_total = custom_round(
                record.total_vacation - afp_jub - afp_si - afp_mixed_com
                - afp_fixed_com - onp, 2)
            record.total = record.neto_total - record.quinta
            if record.total <= 0 and not self.env.context.get('line_form'):
                record.unlink()

    def action_show_details(self):
        """Histórico de 6 meses por periodo (sueldo, asignación,
        comisiones, horas extras y bonificaciones). v18 lo armaba con SQL
        ``.format()``; aquí con ORM sobre las boletas BASE."""
        self.ensure_one()
        self.vacation_line_ids.unlink()
        param = self.env['hr.main.parameter'].get_main_parameter(
            self.company_id)
        structure = self.env.ref('al_hr_pe.base_structure')
        date_calculate = self.vacation_id.payslip_run_id.date_end
        date_from = date_calculate - relativedelta(months=6)
        date_from = date(date_from.year, date_from.month, 1)
        date_to = date_calculate - relativedelta(months=1)
        date_to = date(date_to.year, date_to.month,
                       monthrange(date_to.year, date_to.month)[1])

        basic_rule = param.basic_sr_id
        af_rule = param.household_allowance_sr_id
        commission_rules = param.commission_sr_ids
        extra_hours_rule = param.extra_hours_sr_id
        bonus_rules = param.bonus_sr_ids

        slips = self.env['hr.payslip'].search([
            ('employee_id', '=', self.employee_id.id),
            ('company_id', '=', self.company_id.id),
            ('struct_id', '=', structure.id),
            ('date_to', '>=', date_from),
            ('date_to', '<=', date_to),
        ])
        totals_by_period = {}
        for slip in slips:
            bucket = totals_by_period.setdefault(slip.periodo_id, {
                'wage': 0.0, 'household_allowance': 0.0,
                'commission': 0.0, 'extra_hours': 0.0,
                'others_income': 0.0})
            for line in slip.line_ids:
                if not line.total or not line.salary_rule_id.active:
                    continue
                rule = line.salary_rule_id
                if basic_rule and rule == basic_rule:
                    bucket['wage'] += line.total
                elif af_rule and rule == af_rule:
                    bucket['household_allowance'] += line.total
                elif rule in commission_rules:
                    bucket['commission'] += line.total
                elif extra_hours_rule and rule == extra_hours_rule:
                    bucket['extra_hours'] += line.total
                elif rule in bonus_rules:
                    bucket['others_income'] += line.total
        for periodo, values in totals_by_period.items():
            if not any(values.values()):
                continue
            self.env['hr.leave.vacation.line'].create(dict(
                values, leave_vacation_id=self.id,
                periodo_id=periodo.id or False))
        return {
            'name': self.env._('Detalle histórico de planillas'),
            'type': 'ir.actions.act_window',
            'res_model': 'hr.leave.vacation.line',
            'view_mode': 'list',
            'domain': [('leave_vacation_id', '=', self.id)],
            'target': 'new',
        }

    @api.depends('vacation_id', 'employee_id')
    def _compute_display_name(self):
        for rec in self:
            rec.display_name = pe_join(rec.vacation_id.display_name, rec.employee_id.name)


class HrLeaveVacationLine(models.Model):
    _name = 'hr.leave.vacation.line'
    _description = 'Detalle de periodo de vacaciones'
    _check_company_auto = True
    _order = 'periodo_id desc'

    leave_vacation_id = fields.Many2one(
        'hr.vacation.line', string='Línea de liquidación',
        ondelete='cascade', required=True, index=True,
        check_company=True)
    company_id = fields.Many2one(
        related='leave_vacation_id.company_id', store=True,
        string='Compañía', index=True)
    periodo_id = fields.Many2one('hr.period', string='Periodo', check_company=True)
    wage = fields.Float(string='Básico')
    household_allowance = fields.Float(string='Asignación familiar')
    commission = fields.Float(string='Comisiones')
    extra_hours = fields.Float(string='Horas extras')
    others_income = fields.Float(string='Bonificaciones')
    total = fields.Float(
        string='Base imponible', digits=(12, 2),
        compute='_compute_total', store=True)

    @api.depends('wage', 'household_allowance', 'commission',
                 'extra_hours', 'others_income')
    def _compute_total(self):
        for line in self:
            line.total = line.wage + line.household_allowance \
                + line.commission + line.extra_hours + line.others_income

    @api.depends('leave_vacation_id', 'periodo_id')
    def _compute_display_name(self):
        for rec in self:
            rec.display_name = pe_join(rec.leave_vacation_id.display_name, rec.periodo_id.display_name)
