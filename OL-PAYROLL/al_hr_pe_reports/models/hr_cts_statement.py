# -*- coding: utf-8 -*-
"""Liquidación del depósito de CTS que se entrega al trabajador.

El art. 29 del TUO de la Ley de CTS (D.S. 001-97-TR) obliga a entregarla
firmada y bajo cargo dentro de los cinco días hábiles del depósito, con la
seña del depositario, el empleador y su domicilio, el trabajador, el detalle
de la remuneración computable, el periodo que se cancela y el representante
que la suscribe.
"""
from datetime import date

from odoo import fields, models
from odoo.exceptions import UserError


class HrCts(models.Model):
    _inherit = 'hr.cts'

    def _l10n_pe_period_dates(self):
        """(inicio, fin) del semestre que cancela el depósito."""
        self.ensure_one()
        if self.type == '11':
            return date(self.year, 5, 1), date(self.year, 10, 31)
        return date(self.year - 1, 11, 1), date(self.year, 4, 30)

    def action_print_cts_statements(self):
        """Un PDF con la liquidación de cada trabajador del depósito."""
        self.ensure_one()
        return self.line_ids.filtered(
            lambda line: not line.less_than_one_month
        ).action_print_cts_statement()


class HrCtsLine(models.Model):
    _inherit = 'hr.cts.line'

    def action_print_cts_statement(self):
        """Imprime la liquidación de CTS de las líneas.

        :raises UserError: si no hay líneas con depósito, el depósito sigue
            en borrador o falta el representante legal que la suscribe.
        """
        lines = self.filtered(
            lambda line: line.cts_id and not line.less_than_one_month)
        if not lines:
            raise UserError(self.env._(
                'No hay trabajadores con depósito de CTS para imprimir.'))
        if any(cts.state != 'exported' for cts in lines.cts_id):
            raise UserError(self.env._(
                'Exporte la CTS antes de imprimir las liquidaciones: sus '
                'importes aún pueden cambiar.'))
        for company in lines.company_id:
            param = self.env['hr.main.parameter'].get_main_parameter(company)
            if not param.reprentante_legal_id:
                raise UserError(self.env._(
                    'Indique el representante legal de %(company)s en '
                    'Ajustes ▸ Nómina ▸ Perú: debe firmar la liquidación '
                    'de CTS.', company=company.display_name))
        # config=False: el documento lleva el formato de al_report_base, no el
        # membrete nativo, y no hace falta configurarlo para imprimir.
        return self.env.ref(
            'al_hr_pe_reports.action_report_cts_statement'
        ).report_action(lines, config=False)

    def _l10n_pe_deposit_payment(self):
        """Pago masivo que abonó la línea: finalizado o ya con el número de
        operación del banco. Uno en borrador aún no acredita nada."""
        self.ensure_one()
        return self.cts_id.multipayment_ids.filtered(
            lambda pay: (pay.state == 'done' or pay.operation_number)
            and self.employee_id in pay.line_ids.filtered(
                'is_txt').employee_id)[:1]

    def _get_cts_statement_values(self):
        """Datos de la liquidación, listos para la plantilla."""
        self.ensure_one()
        _ = self.env._
        Param = self.env['hr.main.parameter']
        param = Param.get_main_parameter(self.company_id)
        format_date = self.env['l10n_pe.hr.doc.mixin'].format_date_letters
        start, end = self.cts_id._l10n_pe_period_dates()
        if self.admission_date and start < self.admission_date <= end:
            start = self.admission_date
        payment = self._l10n_pe_deposit_payment()
        divisor = 12 if self.version_id.l10n_pe_labor_regime == 'general' \
            else 24
        remuneration = [
            (_('Remuneración básica'), self.wage),
            (_('Asignación familiar'), self.household_allowance),
            (_('Sexto de la gratificación'), self.sixth_of_gratification),
            (_('Promedio de comisiones'), self.commission),
            (_('Promedio de bonificaciones'), self.bonus),
            (_('Promedio de horas extras'), self.extra_hours),
        ]
        absences = self.lacks + self.excess_medical_rest
        calculation = [
            (_('Por %(months)s meses completos (remuneración computable ÷ '
               '%(divisor)s × %(months)s)',
               months=self.months, divisor=divisor), self.cts_per_month),
            (_('Por %(days)s días (importe por mes ÷ 30 × %(days)s)',
               days=self.days), self.cts_per_day),
            (_('Menos: %(days)g días no computables', days=absences),
             -self.amount_per_lack),
            (_('Saldo del semestre anterior'), self.remaining_wage),
            (_('Intereses'), self.cts_interest),
            (_('Menos: otros descuentos'), -self.other_discounts),
        ]
        in_dollars = self.cts_account.currency_id.name == 'USD'
        return {
            'legal': param.reprentante_legal_id,
            'signature': param.signature,
            'period_start': format_date(start),
            'period_end': format_date(end),
            'deposit_date': format_date(
                payment.payment_date or self.cts_id.deposit_date),
            'operation_number': payment.operation_number or '',
            # Los conceptos en cero no se imprimen, salvo el básico.
            'remuneration': [
                row for i, row in enumerate(remuneration) if not i or row[1]],
            'calculation': [
                row for i, row in enumerate(calculation) if not i or row[1]],
            'in_dollars': in_dollars,
            'amount_text': Param.number_to_letter(
                self.cts_dollars if in_dollars else self.total_cts),
        }


class HrAutomateMultipayment(models.Model):
    _inherit = 'hr.automate.multipayment'

    operation_number = fields.Char(
        string='N.º de operación', copy=False, tracking=True,
        help='Número con que el banco acredita el abono. Sale en la '
             'liquidación de CTS de cada trabajador (art. 29 del TUO de la '
             'Ley de CTS).')
