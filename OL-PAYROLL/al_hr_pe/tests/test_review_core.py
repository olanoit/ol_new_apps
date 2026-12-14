# -*- coding: utf-8 -*-
"""Revisión del núcleo de planillas en Odoo 20 (31/10/2026).

Cada test reproduce un hallazgo de la revisión (A1, A2…) y falla con el
código anterior a su corrección.
"""
from datetime import date
from unittest.mock import patch

from odoo.exceptions import UserError
from odoo.tests import TransactionCase, tagged


@tagged('post_install', '-at_install')
class TestReviewCore(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.company = cls.env['res.company'].create({
            'name': 'PE Revisión SAC',
            'country_id': cls.env.ref('base.pe').id,
        })
        cls.env = cls.env(context=dict(
            cls.env.context, allowed_company_ids=cls.company.ids))
        cls.env.user.company_ids |= cls.company
        cls.env.user.group_ids |= cls.env.ref(
            'hr_payroll.group_hr_payroll_manager')
        cls.env['hr.main.parameter'].create({
            'company_id': cls.company.id, 'rmv': 1130.0})
        cls.afp = cls.env['hr.membership'].search(
            [('is_afp', '=', True), ('company_id', '=', False)], limit=1)
        cls.structure = cls.env.ref('al_hr_pe.base_structure')
        cls.employee = cls._create_employee('María', '44556677')

    @classmethod
    def _create_employee(cls, name, dni, wage=3000.0):
        employee = cls.env['hr.employee'].create({
            'names': name, 'last_name': 'Quispe', 'm_last_name': 'Rojas',
            'company_id': cls.company.id,
            'date_version': date(2025, 1, 1),
            'contract_date_start': date(2025, 1, 1),
            'wage': wage,
            'structure_type_id': cls.structure.type_id.id,
            'l10n_pe_document_type_id':
                cls.env.ref('al_hr_pe.l10n_pe_hr_document_type_dni').id,
            'identification_id': dni,
        })
        employee.version_id.write({
            'membership_id': cls.afp.id,
            'l10n_pe_commission_type': 'flow',
        })
        return employee

    def _slip(self, employee=None, date_from=date(2026, 3, 1),
              date_to=date(2026, 3, 31), compute=True):
        slip = self.env['hr.payslip'].create({
            'name': 'Boleta revisión',
            'employee_id': (employee or self.employee).id,
            'struct_id': self.structure.id,
            'date_from': date_from,
            'date_to': date_to,
        })
        if compute:
            slip.compute_sheet()
        return slip

    def _line(self, slip, code):
        return slip.line_ids.filtered(lambda l: l.code == code)

    def _attachment_text(self, action):
        attachment_id = int(action['url'].split('/')[3].split('?')[0])
        attachment = self.env['ir.attachment'].browse(attachment_id)
        return attachment.raw.content.decode('utf-8')

    # ------------------------------------------------------------------
    # A1. Dos versiones en el periodo
    # ------------------------------------------------------------------
    def test_a1_two_versions_in_the_month(self):
        """Aumento de sueldo desde el 16: la boleta trae una línea de días
        por versión y se calcula igual (antes «Expected singleton»). Las
        reglas leen la SUMA de las líneas de un mismo código y el DOM del
        periodo va una sola vez."""
        self.employee.create_version({
            'date_version': date(2026, 3, 16), 'wage': 3600.0})
        slip = self._slip()
        dlab = slip.worked_days_line_ids.filtered(lambda l: l.code == 'DLAB')
        self.assertEqual(len(dlab.version_id), 2, 'una línea DLAB por versión')
        dom = slip.worked_days_line_ids.filtered(lambda l: l.code == 'DOM')
        self.assertEqual(
            sum(dlab.mapped('number_of_days')) + sum(dom.mapped('number_of_days')),
            31, 'DLAB + DOM = días del mes, sin duplicar el descanso')
        # Mes completo: el básico es el sueldo de la versión de la boleta.
        self.assertAlmostEqual(
            self._line(slip, 'BAS').total, slip.version_id.wage, places=2)
        self.assertTrue(self._line(slip, 'NETO').total)

    def test_a1_localdict_sums_the_lines(self):
        """``worked_days['X']`` suma días, horas e importe de todas las
        líneas del código; el resto de atributos es el de la primera."""
        slip = self._slip(compute=False)
        dlab = slip.worked_days_line_ids.filtered(lambda l: l.code == 'DLAB')
        dlab.copy({'payslip_id': slip.id, 'number_of_days': 2.0,
                   'number_of_hours': 16.0, 'amount': 10.0})
        dlab.amount = 5.0
        worked_days = slip._get_localdict()['worked_days']
        self.assertAlmostEqual(
            worked_days['DLAB'].number_of_days, dlab.number_of_days + 2.0)
        self.assertAlmostEqual(
            worked_days['DLAB'].number_of_hours, dlab.number_of_hours + 16.0)
        self.assertAlmostEqual(worked_days['DLAB'].amount, 15.0)
        self.assertEqual(worked_days['DLAB'].code, 'DLAB')
        self.assertEqual(worked_days['DLAB'].name, dlab.name)
        # Un código con una sola línea sigue siendo la línea misma.
        self.assertEqual(worked_days['FAL']._name, 'hr.payslip.worked_days')
        # Y uno ausente vale cero.
        self.assertEqual(worked_days['NO_EXISTE'].number_of_days, 0.0)

    # ------------------------------------------------------------------
    # A2. Totales nativos de la boleta
    # ------------------------------------------------------------------
    def test_a2_new_pay_run_gets_its_period(self):
        """El periodo creado desde el diálogo de Odoo 20 (sin «Periodo») toma
        el periodo PLAME que contiene sus fechas."""
        generator = self.env['hr.period.generator'].create({
            'year': 2026, 'company_id': self.company.id})
        generator.action_generate()
        run = self.env['hr.payslip.run'].create({
            'date_start': date(2026, 11, 1), 'date_end': date(2026, 11, 30)})
        self.assertEqual(run.periodo_id.date_start, date(2026, 11, 1))
        self.assertEqual(run.periodo_id.date_end, date(2026, 11, 30))
        self.assertEqual(run.l10n_pe_plame_period_id, run.periodo_id)

    def test_a2_new_pay_run_proposes_base(self):
        """El periodo nuevo propone la estructura BASE, aunque haya otras
        estructuras peruanas con la secuencia por defecto."""
        self.env['hr.payroll.structure'].create({
            'name': 'Otra PE', 'country_id': self.env.ref('base.pe').id,
            'type_id': self.env.ref('al_hr_pe.structure_type_monthly').id,
            'use_worked_day_lines': True,
        })
        defaults = self.env['hr.payslip.run'].default_get(['structure_id'])
        self.assertEqual(defaults['structure_id'], self.env.ref('al_hr_pe.base_structure').id)

    def test_a2_native_wage_totals(self):
        """``basic_wage``/``gross_wage``/``net_wage`` toman BAS, TINGR y
        NETO en la estructura peruana (antes, 0), y el coste del empleador
        suma sus aportes."""
        slip = self._slip()
        self.assertAlmostEqual(slip.basic_wage, self._line(slip, 'BAS').total)
        self.assertAlmostEqual(slip.gross_wage, self._line(slip, 'TINGR').total)
        self.assertAlmostEqual(slip.net_wage, self._line(slip, 'NETO').total)
        self.assertTrue(slip.net_wage)
        employer = slip.line_ids.filtered(
            lambda l: l.salary_rule_id.appears_on_employee_cost_dashboard)
        self.assertIn('ESSALUD', employer.mapped('code'))
        self.assertAlmostEqual(
            slip.employer_cost, sum(employer.mapped('total')), places=2)
        # Costo = ingresos + aportes: nunca menor que el neto.
        self.assertAlmostEqual(slip.employer_cost, slip.gross_wage + sum(
            self._line(slip, code).total
            for code in ('ESSALUD', 'EPS225', 'SVLEY', 'SCTRS', 'SCTRP')), places=2)
        self.assertTrue(slip.employer_cost)
        run = self.env['hr.payslip.run'].create({
            'name': 'Lote neto', 'date_start': date(2026, 3, 1),
            'date_end': date(2026, 3, 31), 'company_id': self.company.id})
        slip.payslip_run_id = run
        self.assertAlmostEqual(run.net_sum, slip.net_wage)

    def test_a2_closed_slips_get_their_totals(self):
        """Boleta cerrada con los totales en 0 (calculada antes de sumar
        BAS/TINGR/NETO): la migración los rellena desde sus líneas."""
        slip = self._slip()
        run = self.env['hr.payslip.run'].create({
            'name': 'Lote migrado', 'date_start': slip.date_from, 'date_end': slip.date_to})
        slip.payslip_run_id = run
        self.env.flush_all()
        self.env.cr.execute("UPDATE hr_payslip_run SET gross_sum = 0, net_sum = 0 WHERE id = %s",
                            [run.id])
        self.env.cr.execute("""
            UPDATE hr_payslip SET state = 'validated', basic_wage = 0,
                   gross_wage = 0, net_wage = 0, employer_cost = 0
             WHERE id = %s""", [slip.id])
        slip.invalidate_recordset()
        self.assertFalse(slip.net_wage)
        slip._l10n_pe_store_wage_totals()
        self.assertEqual(slip.state, 'validated')
        self.assertAlmostEqual(slip.basic_wage, self._line(slip, 'BAS').total)
        self.assertAlmostEqual(slip.gross_wage, self._line(slip, 'TINGR').total)
        self.assertAlmostEqual(slip.net_wage, self._line(slip, 'NETO').total)
        self.assertTrue(slip.net_wage)
        self.assertTrue(slip.employer_cost)
        run.invalidate_recordset()
        self.assertAlmostEqual(run.net_sum, slip.net_wage, msg='el «Neto» del lote se recalcula')
        self.assertAlmostEqual(run.gross_sum, slip.gross_wage)

    def test_a2_foreign_structure_keeps_native_codes(self):
        """Una estructura de otro país no suma una regla que casualmente se
        llame NETO: sus totales siguen saliendo de BASIC/GROSS/NET."""
        foreign = self.env['hr.payroll.structure'].create({
            'name': 'Estructura sin país',
            'type_id': self.structure.type_id.id,
            'country_id': self.env.ref('base.cl').id,
        })
        # La estructura nueva trae las reglas nativas por defecto (BASIC,
        # GROSS, NET…); se le añade una regla NETO ajena.
        self.env['hr.salary.rule'].create({
            'name': 'NETO', 'code': 'NETO', 'struct_ids': [(6, 0, foreign.ids)],
            'category_ids': [(6, 0, self.env.ref('al_hr_pe.SUB').ids)],
            'amount_select': 'fix', 'amount_fix': 7.0, 'sequence': 999,
        })
        self.assertEqual(
            self.env['hr.payslip']._get_net_wage_line_codes(), {'NET'})
        pe_slip = self._slip()
        foreign_slip = self._slip(
            employee=self._create_employee('Ana', '44556688'), compute=False)
        foreign_slip.struct_id = foreign
        (pe_slip | foreign_slip).compute_sheet()
        self.assertTrue(self._line(foreign_slip, 'NETO'))
        self.assertAlmostEqual(
            foreign_slip.net_wage, sum(self._line(foreign_slip, 'NET').mapped('total')))
        self.assertAlmostEqual(pe_slip.net_wage, self._line(pe_slip, 'NETO').total)

    # ------------------------------------------------------------------
    # A6. PLAME/AFPNet del lote mensual: solo boletas cerradas
    # ------------------------------------------------------------------
    def test_a6_monthly_lot_skips_cancelled_and_draft(self):
        """La boleta cancelada y la que sigue en borrador no se declaran
        (antes sí: se sumaban por DNI y código, a veces dos veces)."""
        other = self._create_employee('Rosa', '44556699')
        draft_emp = self._create_employee('Luz', '44556600')
        run = self.env['hr.payslip.run'].create({
            'name': 'Lote 2026-03', 'date_start': date(2026, 3, 1),
            'date_end': date(2026, 3, 31), 'company_id': self.company.id})
        done = self._slip()
        cancelled = self._slip(employee=other)
        draft = self._slip(employee=draft_emp)
        (done | cancelled | draft).payslip_run_id = run
        done.state = 'validated'
        cancelled.state = 'cancel'
        self.assertEqual(run._l10n_pe_plame_slips(), done)
        text = self._attachment_text(run.action_export_plame_rem())
        self.assertIn('44556677', text)
        self.assertNotIn('44556699', text)
        self.assertNotIn('44556600', text)

    # ------------------------------------------------------------------
    # A3. El complemento DOM solo descuenta los días que BAS paga o descuenta
    # ------------------------------------------------------------------
    def _dom_days(self, values):
        slip = self.env['hr.payslip'].new({
            'employee_id': self.employee.id,
            'version_id': self.employee.version_id.id,
            'struct_id': self.structure.id,
            'date_from': date(2026, 3, 1),
            'date_to': date(2026, 3, 31),
        })
        with patch.object(type(self.env['hr.payslip']),
                          '_get_worked_day_lines_values',
                          lambda self, version, work_entries_vals: [dict(v) for v in values]):
            lines = slip._get_worked_day_lines(
                slip.version_id, [], check_out_of_version=False)
        dom = self.env.ref('al_hr_pe.wd_DOM')
        return sum(v['number_of_days'] for v in lines
                   if v['work_entry_type_id'] == dom.id)

    def _wd(self, work_entry_type, days, hours=None):
        return {'sequence': 1, 'work_entry_type_id': work_entry_type.id,
                'number_of_days': days,
                'number_of_hours': days * 8 if hours is None else hours}

    def test_a3_additional_concepts_keep_rest_days(self):
        """FER, TAR y HTN son adicionales a la jornada: no restan días de
        descanso (antes, FER de 1 día dejaba BAS en 29/30)."""
        dlab = self.env.ref('al_hr_pe.wd_DLAB')
        values = [self._wd(dlab, 22.0),
                  self._wd(self.env.ref('al_hr_pe.wd_FER'), 1.0),
                  self._wd(self.env.ref('al_hr_pe.wd_TAR'), 0.25, 2.0),
                  self._wd(self.env.ref('al_hr_pe.wd_HTN'), 3.0)]
        self.assertEqual(self._dom_days(values), 31 - 22)
        # Las ausencias PE sí ocupan días.
        values.append(self._wd(self.env.ref('al_hr_pe.wd_DMED'), 2.0))
        self.assertEqual(self._dom_days(values), 31 - 22 - 2)

    def test_a3_foreign_types(self):
        """Un tipo de otro país pagado (feriado nativo) va como descanso
        remunerado; uno sin pago (licencia nativa) se descuenta."""
        dlab = self.env.ref('al_hr_pe.wd_DLAB')
        Type = self.env['hr.work.entry.type']
        paid = Type.create({'name': 'Feriado nativo', 'code': 'TESTHOL',
                            'amount_rate': 1.0})
        unpaid = Type.create({'name': 'Licencia nativa', 'code': 'TESTUNP',
                              'amount_rate': 0.0})
        self.assertEqual(
            self._dom_days([self._wd(dlab, 21.0), self._wd(paid, 1.0)]), 31 - 21)
        self.assertEqual(
            self._dom_days([self._wd(dlab, 21.0), self._wd(unpaid, 1.0)]), 31 - 22)

    # ------------------------------------------------------------------
    # A5. Snapshot de tasas AFP/RMV
    # ------------------------------------------------------------------
    def test_a5_closed_slip_keeps_its_rates(self):
        """Corregir la fecha de nacimiento o las tasas de la AFP no
        reescribe una boleta validada."""
        slip = self._slip()
        fund = slip.l10n_pe_retirement_fund
        slip.state = 'validated'
        self.afp.retirement_fund = fund + 1.0
        self.employee.birthday = date(1950, 1, 1)
        self.assertAlmostEqual(slip.l10n_pe_retirement_fund, fund)
        self.assertFalse(slip.l10n_pe_is_older)

    def test_a5_draft_slip_follows_new_rates(self):
        """Las tasas que actualiza el cron SBS y una RMV cargada después de
        crear la boleta llegan a la boleta en borrador al calcular."""
        slip = self._slip()
        self.afp.prima_insurance = 2.5
        slip.compute_sheet()
        self.assertAlmostEqual(slip.l10n_pe_prima_insurance, 2.5)
        self.env['hr.rule.parameter.value'].create({
            'rule_parameter_id':
                self.env.ref('al_hr_pe.rule_parameter_l10n_pe_rmv').id,
            'date_from': date(2026, 3, 15),
            'parameter_value': '1500.0',
        })
        slip.compute_sheet()
        self.assertEqual(slip.rmv, 1500.0)
        self.assertAlmostEqual(slip.family_allowance, 150.0)

    # ------------------------------------------------------------------
    # B1, B3. Mes sin remuneración (subsidio o licencia sin goce todo el mes)
    # ------------------------------------------------------------------
    def _whole_month(self, slip, code):
        """Todos los días del mes en el concepto ``code``."""
        days = {wd.code: wd for wd in slip.worked_days_line_ids}
        for wd in slip.worked_days_line_ids:
            wd.write({'number_of_days': 0.0, 'number_of_hours': 0.0})
        days[code].write({'number_of_days': 31.0, 'number_of_hours': 248.0})
        slip.compute_sheet()

    def test_b1_no_essalud_without_remuneration(self):
        """Subsidio por enfermedad los 31 días: no hay aporte a EsSalud
        (antes, la base mínima de la RMV daba 9 % de la RMV)."""
        slip = self._slip()
        self.assertTrue(self._line(slip, 'ESSALUD').total)
        self._whole_month(slip, 'SENF')
        self.assertFalse(self._line(slip, 'AESSALUD').total)
        self.assertFalse(self._line(slip, 'ESSALUD').total)

    def test_b3_no_family_allowance_without_remuneration(self):
        """Sin remuneración en todo el mes no hay asignación familiar,
        aunque el mes tenga 31 días (antes solo con 30 exactos) o sea una
        licencia sin goce."""
        for code in ('SENF', 'LSGH'):
            slip = self._slip()
            slip.l10n_pe_family_allowance_ok = True
            slip.compute_sheet()
            self.assertTrue(self._line(slip, 'AF').total)
            self._whole_month(slip, code)
            self.assertFalse(self._line(slip, 'AF').total, code)

    # ------------------------------------------------------------------
    # B2. Los subsidios están afectos al SNP
    # ------------------------------------------------------------------
    def test_b2_onp_includes_subsidies(self):
        onp = self.env['hr.membership'].search(
            [('is_afp', '=', False), ('company_id', '=', False),
             ('retirement_fund', '>', 0)], limit=1)
        self.employee.version_id.membership_id = onp
        slip = self._slip(compute=False)
        slip.write({'input_line_ids': [(0, 0, {
            'salary_rule_id': self.env.ref('al_hr_pe.salary_rule_SENF').id,
            'amount': 500.0})]})
        slip.compute_sheet()
        base = self._line(slip, 'BAS_M').total + self._line(slip, 'SENF').total
        self.assertAlmostEqual(
            abs(self._line(slip, 'ONP').total),
            round(onp.retirement_fund / 100 * base, 2))

    # ------------------------------------------------------------------
    # B4. Valor hora con las horas de la jornada
    # ------------------------------------------------------------------
    def test_b4_hour_value_uses_the_calendar(self):
        """Con jornada de 6 h el valor hora es sueldo/30/6, no /8."""
        calendar = self.env['resource.calendar'].create({
            'name': 'Jornada 6 h', 'company_id': self.company.id,
            'hours_per_day': 6.0,
        })
        self.employee.version_id.resource_calendar_id = calendar
        slip = self._slip()
        self.assertEqual(slip.version_id.resource_calendar_id.hours_per_day, 6.0)
        for code in ('HE25', 'TAR'):
            slip.worked_days_line_ids.filtered(
                lambda l, c=code: l.code == c).number_of_hours = 6.0
        slip.compute_sheet()
        hour = 3000.0 / 30 / 6
        self.assertAlmostEqual(self._line(slip, 'HE25').total, round(hour * 1.25 * 6, 2))
        self.assertAlmostEqual(self._line(slip, 'TAR').total, round(hour * 6, 2))

    # ------------------------------------------------------------------
    # C1. EPS por el código de la tabla 32, no por el nombre
    # ------------------------------------------------------------------
    def test_c1_eps_by_tregistro_code(self):
        eps = self.env.ref('al_hr_pe.insurance_EPS')
        eps.name = 'EPS Pacífico'
        self.employee.version_id.social_insurance_id = eps
        slip = self._slip()
        base = self._line(slip, 'BAS_M').total
        self.assertAlmostEqual(
            self._line(slip, 'ESSALUD').total, round(base * eps.percent / 100, 2))
        self.assertAlmostEqual(
            self._line(slip, 'EPS225').total, round(base * 0.0225, 2))

    # ------------------------------------------------------------------
    # C6. Totales redondeados al céntimo
    # ------------------------------------------------------------------
    def test_c6_subtotals_match_the_visible_lines(self):
        """Sueldo 3 000,45 (100,015 al día), 2 días de descanso médico y 1
        falta: BAS_M = BAS + DMED − FAL tal como se ven en la boleta (antes
        se sumaban sin redondear y daba un céntimo más)."""
        self.employee.version_id.wage = 3000.45
        slip = self._slip()
        days = {wd.code: wd for wd in slip.worked_days_line_ids}
        days['DLAB'].number_of_days -= 3
        days['FAL'].number_of_days = 1.0
        days['DMED'].number_of_days = 2.0
        slip.compute_sheet()
        line = {code: self._line(slip, code).total
                for code in ('BAS', 'DMED', 'FAL', 'BAS_M', 'TINGR')}
        self.assertAlmostEqual(line['FAL'], 100.02)
        self.assertAlmostEqual(
            line['BAS_M'], line['BAS'] + line['DMED'] - line['FAL'], places=2)
        self.assertAlmostEqual(line['BAS_M'], 2900.43)

    # ------------------------------------------------------------------
    # B6. .snl sin periodo
    # ------------------------------------------------------------------
    def test_b6_snl_requires_a_period(self):
        run = self.env['hr.payslip.run'].create({
            'name': 'Lote sin periodo', 'date_start': date(2026, 3, 1),
            'date_end': date(2026, 3, 31), 'company_id': self.company.id})
        slip = self._slip()
        slip.write({'payslip_run_id': run.id, 'state': 'validated'})
        with self.assertRaises(UserError):
            run.action_export_plame_snl()

    # ------------------------------------------------------------------
    # B7. Periodo de la boleta al cambiar las fechas
    # ------------------------------------------------------------------
    def _month(self, month):
        last = {3: 31, 4: 30}[month]
        return self.env['hr.period'].create({
            'code': '2026%02d' % month, 'name': 'Mes %s' % month,
            'date_start': date(2026, month, 1),
            'date_end': date(2026, month, last),
            'company_id': self.company.id,
        })

    def test_b7_period_follows_the_dates(self):
        march, april = self._month(3), self._month(4)
        slip = self._slip(compute=False)
        self.assertEqual(slip.periodo_id, march)
        slip.write({'date_from': date(2026, 4, 1), 'date_to': date(2026, 4, 30)})
        self.assertEqual(slip.periodo_id, april)

    # ------------------------------------------------------------------
    # B8. Un PLAME por mes con todos los lotes
    # ------------------------------------------------------------------
    def test_b8_plame_takes_every_lot_of_the_month(self):
        """Un segundo lote del mes (otro trabajador) entra en el PLAME del
        primero: SUNAT espera un único archivo por periodo."""
        march = self._month(3)
        other = self._create_employee('Rosa', '44556699')
        runs = self.env['hr.payslip.run']
        for name, employee in (('Lote 1', self.employee), ('Lote 2', other)):
            run = self.env['hr.payslip.run'].create({
                'name': name, 'date_start': date(2026, 3, 1),
                'date_end': date(2026, 3, 31), 'company_id': self.company.id,
                'periodo_id': march.id})
            slip = self._slip(employee=employee)
            slip.write({'payslip_run_id': run.id, 'state': 'validated'})
            runs |= run
        text = self._attachment_text(runs[0].action_export_plame_rem())
        self.assertIn('44556677', text)
        self.assertIn('44556699', text)

    # ------------------------------------------------------------------
    # Jornada menor a 4 horas (beneficios la usa para quitar CTS y
    # vacaciones): la etiqueta decía «Empleador con menos de 4 trabajadores»
    # ------------------------------------------------------------------
    def test_less_than_four_hours_label_and_form(self):
        field = self.env['hr.version']._fields['l10n_pe_less_than_four']
        self.assertEqual(field.string, 'Jornada menor a 4 horas diarias')
        arch = self.env['hr.employee'].get_view(
            self.env.ref('hr.view_employee_form').id)['arch']
        self.assertIn('name="l10n_pe_less_than_four"', arch)

    # ------------------------------------------------------------------
    # Feriado o descanso laborado unas horas (D.Leg. 713, art. 9): se paga
    # la labor efectuada, por horas, no el día completo.
    # ------------------------------------------------------------------
    def _fer(self, slip, days, hours):
        slip.worked_days_line_ids.filtered(lambda l: l.code == 'FER').write(
            {'number_of_days': days, 'number_of_hours': hours})
        slip.compute_sheet()
        return self._line(slip, 'FER').total

    def test_worked_holiday_pays_the_hours(self):
        """2 h en el feriado: 2 × valor hora × 2 (antes, el día completo
        doble); la jornada completa paga lo mismo que antes y una línea sin
        horas (datos anteriores) se sigue pagando por días."""
        slip = self._slip()
        hour = 3000.0 / 30 / 8
        self.assertAlmostEqual(self._fer(slip, 1.0, 2.0), round(hour * 2 * 2, 2))
        self.assertAlmostEqual(self._fer(slip, 1.0, 8.0), 3000.0 / 30 * 2)
        self.assertAlmostEqual(self._fer(slip, 1.0, 0.0), 3000.0 / 30 * 2)
        # Con jornada de 6 h el valor hora es sueldo/30/6 (criterio de HE).
        calendar = self.env['resource.calendar'].create({
            'name': 'Jornada 6 h', 'company_id': self.company.id,
            'hours_per_day': 6.0,
        })
        self.employee.version_id.resource_calendar_id = calendar
        slip = self._slip()
        self.assertAlmostEqual(self._fer(slip, 1.0, 6.0), 3000.0 / 30 * 2)
        self.assertAlmostEqual(self._fer(slip, 1.0, 3.0), 3000.0 / 30)

    def test_worked_holiday_formula_is_synced(self):
        """Bases instaladas: la regla FER (noupdate) con la fórmula por días
        pasa a la fórmula por horas al actualizar."""
        rule = self.env.ref('al_hr_pe.salary_rule_FER')
        new_code = rule.amount_python_compute
        self.assertIn("worked_days['FER'].number_of_hours", new_code)
        rule.amount_python_compute = (
            "# Feriado o descanso semanal LABORADO (D.Leg. 713 arts. 3-4 y 9): la\n"
            "# remuneración del día de descanso ya va en el sueldo (DOM); la labor se\n"
            "# paga ADEMÁS con una sobretasa del 100 %, es decir, doble.\n"
            "result = worked_days['FER'].number_of_days * (version.wage/30) * 2")
        self.env['hr.salary.rule']._l10n_pe_sync_formulas()
        self.assertEqual(rule.amount_python_compute.strip(), new_code.strip())

    # ------------------------------------------------------------------
    # Practicantes: subvención adicional propia y PLAME por el .for
    # ------------------------------------------------------------------
    def test_trainee_additional_subsidy_and_plame_for(self):
        """La media subvención va por SUBV_AD (no por la gratificación,
        0406): llega al neto, sin EsSalud ni 5ta (Ley 28518, art. 47). El
        practicante no
        se declara en el .rem/.toc de trabajadores sino en el .for, con el
        monto pagado del mes."""
        trainee = self._create_employee('Leo', '44556611', wage=1200.0)
        trainee.version_id.l10n_pe_labor_regime = 'practicante'
        run = self.env['hr.payslip.run'].create({
            'name': 'Lote 2026-03', 'date_start': date(2026, 3, 1),
            'date_end': date(2026, 3, 31), 'company_id': self.company.id})
        worker = self._slip()
        slip = self._slip(employee=trainee, compute=False)
        slip.write({'input_line_ids': [(0, 0, {
            'salary_rule_id': self.env.ref('al_hr_pe.salary_rule_SUBV_AD').id,
            'amount': 600.0,
        })]})
        slip.compute_sheet()
        self.assertEqual(self._line(slip, 'SUBV_AD').total, 600.0)
        self.assertFalse(self._line(slip, 'GRA').total)
        self.assertAlmostEqual(self._line(slip, 'TINGR').total, 1800.0)
        self.assertFalse(self._line(slip, 'REAQ').total)
        self.assertFalse(self._line(slip, 'ESSALUD').total)
        self.assertFalse(self.env.ref('al_hr_pe.salary_rule_SUBV_AD').sunat_code)
        (worker | slip).write({'payslip_run_id': run.id, 'state': 'validated'})
        self.assertEqual(run._l10n_pe_plame_slips(), worker)
        self.assertEqual(run._l10n_pe_plame_slips(trainees=True), slip)
        rem = self._attachment_text(run.action_export_plame_rem())
        self.assertIn('44556677', rem)
        self.assertNotIn('44556611', rem)
        self.assertNotIn('44556611', self._attachment_text(
            run.action_export_plame_toc()))
        self.assertEqual(self._attachment_text(run.action_export_plame_for()),
                         '01|44556611|1800.00|\r\n')
