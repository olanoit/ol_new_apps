# -*- coding: utf-8 -*-
"""Fase 4: renta de 5ta (tramos/tabla escalonada), préstamos,
provisiones mensuales y utilidades D.L. 892.

Mismo caso de referencia que la Fase 3 (sueldo 3 000 estable, régimen
general, sin variables ni hijos ni faltas); expectativas derivadas de
las fórmulas legales, no números mágicos.
"""
from datetime import date

from odoo.exceptions import UserError
from freezegun import freeze_time

from odoo.tests import tagged

from .test_fase3_benefits import BenefitsCaseBase


@tagged('post_install', '-at_install')
class TestFase4Benefits(BenefitsCaseBase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        # Odoo 20: la UIT es el parámetro de reglas nativo «l10n_pe_uit».
        year = date.today().year
        Parameter = cls.env['hr.rule.parameter']
        try:
            Parameter._l10n_pe_get_uit(year)
        except UserError:
            cls.env['hr.rule.parameter.value'].create({
                'rule_parameter_id': cls.env.ref('al_hr_pe.rule_parameter_l10n_pe_uit').id,
                'date_from': date(year, 1, 1), 'parameter_value': '5350.0'})
        cls.uit_amount = Parameter._l10n_pe_get_uit(year)

    def test_generate_tramos_uit(self):
        """Tramos IR 5ta: [8, 14, 17, 20, 30] % sobre
        [5, 20, 35, 45, ∞] × UIT (∞ = 0)."""
        self.param.action_generate_brackets()
        tramos = self.param.rate_limit_ids.sorted('range')
        self.assertEqual(len(tramos), 5)
        self.assertEqual(tramos.mapped('rate'), [8, 14, 17, 20, 30])
        amount = self.uit_amount
        self.assertEqual(
            tramos.mapped('limit'),
            [int(5 * amount), int(20 * amount), int(35 * amount),
             int(45 * amount), 0])
        self.assertTrue(all(t.company_id == self.company for t in tramos))

    def test_tax_proy_tabla_escalonada(self):
        """Impuesto proyectado: 8 % hasta 5 UIT y 14 % por el exceso
        (renta neta dentro del 2º tramo)."""
        self.param.action_generate_brackets()
        uit = self.uit_amount
        net_rent = 8 * uit  # entre 5 y 20 UIT
        tax = self.env['hr.fifth.category.line'].get_tax_proy(
            net_rent, self.param.rate_limit_ids.sorted('range'))
        expected = 5 * uit * 0.08 + (net_rent - 5 * uit) * 0.14
        self.assertAlmostEqual(tax, expected, places=2)
        # Primer tramo puro: tasa plana del 8 %
        self.assertAlmostEqual(
            self.env['hr.fifth.category.line'].get_tax_proy(
                3 * uit, self.param.rate_limit_ids.sorted('range')),
            3 * uit * 0.08, places=2)

    def test_loan_cronograma(self):
        """Cuotas iguales a fin de mes con saldo decreciente."""
        loan_type = self.env['hr.loan.type'].create({
            'name': 'Préstamo personal', 'company_id': self.company.id})
        loan = self.env['hr.loan'].create({
            'company_id': self.company.id,
            'employee_id': self.employee.id,
            'loan_type_id': loan_type.id,
            'date': date(2026, 1, 15),
            'amount': 1200.0,
            'fees_number': 4,
        })
        loan.action_generate_fees()
        lines = loan.line_ids.sorted('fee')
        self.assertEqual(len(lines), 4)
        self.assertEqual(lines.mapped('amount'), [300.0] * 4)
        self.assertEqual(lines.mapped('date'), [
            date(2026, 1, 31), date(2026, 2, 28),
            date(2026, 3, 31), date(2026, 4, 30)])
        self.assertEqual(lines.mapped('debt'), [900.0, 600.0, 300.0, 0.0])
        self.assertAlmostEqual(loan.saldo_final, 1200.0, places=2)

    def test_provision_mensual(self):
        """Provisión del mes (régimen general, computable = básico):
        CTS y vacaciones = básico/12; gratificación = básico/6."""
        prov = self.env['hr.provisiones'].create({
            'company_id': self.company.id,
            'payslip_run_id': self.batch.id,
        })
        prov.action_process()
        cts = prov.cts_lines.filtered(
            lambda l: l.employee_id == self.employee)
        vaca = prov.vaca_lines.filtered(
            lambda l: l.employee_id == self.employee)
        grati = prov.grati_lines.filtered(
            lambda l: l.employee_id == self.employee)
        self.assertTrue(cts and vaca and grati,
                        'Faltan líneas de provisión del empleado')
        self.assertAlmostEqual(
            cts.provisiones_cts, self.wage / 12, places=2)
        self.assertAlmostEqual(
            vaca.provisiones_vaca, self.wage / 12, places=2)
        self.assertAlmostEqual(
            grati.provisiones_grati, self.wage / 6, places=2)
        # Sin seguro social en la versión: la tasa de EsSalud de la regla
        # (Ley 30334), como la boleta (antes 0).
        self.assertAlmostEqual(grati.boni_grati, self.wage / 6 * 0.09,
                               places=2)

    def test_utilidades_50_50(self):
        """Un solo trabajador recibe el 100 % del monto a distribuir
        (50 % por remuneraciones + 50 % por días)."""
        self.param.write({
            'rule_total_income': self.param.basic_sr_id.id,
            'wd_dtrab': [(6, 0, self.env['hr.work.entry.type'].search(
                [('code', 'in', ('DLAB', 'DOM'))]).ids)],
            'wd_falt': [(6, 0, self.env['hr.work.entry.type'].search(
                [('code', '=', 'FAL')]).ids)],
            'hr_input_for_results': self.env['hr.salary.rule'].search([('input_usage_payslip', '=', True)], limit=1).id,
        })
        util = self.env['hr.utilities'].create({
            'company_id': self.company.id,
            'year': 2026,
            'annual_rent': 100000.0,
            'percentage': 10.0,
            'payslip_run_id': self.batch_jun.id,
        })
        util.action_process()
        line = util.utilities_line_ids.filtered(
            lambda l: l.employee_id == self.employee)
        self.assertTrue(line, 'Utilidades sin línea del empleado')
        # Ene-Jun 2026: 6 boletas × 3 000 de básico
        self.assertAlmostEqual(line.salary, self.wage * 6, places=2)
        self.assertGreater(line.number_of_days, 0)
        self.assertAlmostEqual(util.distribution, 10000.0, places=2)
        # Único trabajador → se lleva todo el reparto
        self.assertAlmostEqual(line.total_utilities, 10000.0, places=2)


@tagged('post_install', '-at_install')
class TestFamilyAllowanceByDate(BenefitsCaseBase):
    """Los beneficios toman la RMV de la fecha (S/ 1 130 hasta setiembre y
    S/ 1 230 desde octubre de 2026), no la del parámetro: cada caso deja en
    el parámetro la RMV contraria."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.employee.version_id.children = 1
        # La boleta cerrada congela el derecho a la asignación: la de junio
        # (base de la gratificación de julio) se rehace con el hijo.
        june_run = cls.runs[(2026, 6)]
        june_run.slip_ids.action_payslip_draft()
        june_run.slip_ids.unlink()
        # Odoo 20 borra el lote que se queda sin boletas: se rehace abajo.
        if not june_run.exists():
            del cls.runs[(2026, 6)]
        for month, last in [(6, 30), (7, 31), (8, 31), (9, 30), (10, 31)]:
            run = cls.runs.get((2026, month)) or cls.env['hr.payslip.run'].create({
                'name': 'Lote 2026-%02d' % month,
                'date_start': date(2026, month, 1),
                'date_end': date(2026, month, last),
                'company_id': cls.company.id,
                'periodo_id': cls.env['hr.period'].search([
                    ('code', '=', '2026%02d' % month),
                    ('company_id', '=', cls.company.id)], limit=1).id,
            })
            slip = cls.env['hr.payslip'].create({
                'name': 'Boleta 2026-%02d' % month,
                'employee_id': cls.employee.id,
                'struct_id': cls.structure.id,
                'date_from': date(2026, month, 1),
                'date_to': date(2026, month, last),
                'payslip_run_id': run.id,
            })
            slip.compute_sheet()
            slip.action_payslip_done()
            cls.runs[(2026, month)] = run

    def _line(self, record):
        record.action_process()
        return record.line_ids.filtered(
            lambda line: line.employee_id == self.employee)

    def _cts(self):
        return self._line(self.env['hr.cts'].create({
            'company_id': self.company.id, 'year': 2026, 'type': '11',
            'payslip_run_id': self.runs[(2026, 10)].id,
            'deposit_date': date(2026, 11, 15)}))

    def test_cts_november_uses_new_rmv(self):
        self.param.rmv = 1130.0
        self.assertAlmostEqual(self._cts().household_allowance, 123.0)

    def test_july_gratification_keeps_old_rmv(self):
        """Recalcular julio después del aumento no le aplica la RMV nueva."""
        self.param.rmv = 1230.0
        line = self._line(self.env['hr.gratification'].create({
            'company_id': self.company.id, 'year': 2026, 'type': '07',
            'payslip_run_id': self.runs[(2026, 7)].id,
            'deposit_date': date(2026, 7, 15)}))
        self.assertAlmostEqual(line.household_allowance, 113.0)

    def test_provision_by_period(self):
        for month, rmv, expected in [(7, 1230.0, 113.0), (10, 1130.0, 123.0)]:
            self.param.rmv = rmv
            provision = self.env['hr.provisiones'].create({
                'company_id': self.company.id,
                'payslip_run_id': self.runs[(2026, month)].id})
            provision.action_process()
            self.assertAlmostEqual(
                provision.cts_lines.filtered(
                    lambda l: l.employee_id == self.employee).asignacion,
                expected)

    def test_utilities_cap_by_date(self):
        self.param.rmv = 1230.0
        remuneration = self.env['hr.utilities']._closing_remuneration
        version = self.employee.version_id
        for on_date, expected in [(date(2025, 12, 31), 113.0),
                                  (date(2026, 12, 31), 123.0)]:
            self.assertAlmostEqual(
                remuneration(self.employee, version, self.param, on_date),
                self.wage + expected)

    def test_vacation_rest_by_date(self):
        Rest = self.env['hr.vacation.rest']
        for day, rmv, expected in [('2026-08-31', 1230.0, 113.0),
                                   ('2026-11-30', 1130.0, 123.0)]:
            self.param.rmv = rmv
            with freeze_time(day):
                Rest.get_vacation_employee(self.employee, False)
            rest = Rest.search([('employee_id', '=', self.employee.id),
                                ('date_from', '=', date(2025, 1, 1))], limit=1)
            self.assertAlmostEqual(rest.amount, self.wage + expected, places=2)

    def test_parameter_is_the_fallback(self):
        """Sin RMV en la tabla para la fecha, vale la del parámetro."""
        self.param.rmv = 930.0
        self.assertAlmostEqual(
            self.param._l10n_pe_family_allowance_at(date(2020, 1, 31)), 93.0)
