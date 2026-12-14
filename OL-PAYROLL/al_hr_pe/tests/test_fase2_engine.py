# -*- coding: utf-8 -*-
"""Fase 2: paridad de cálculo del motor de nómina PE.

Fixture de referencia (caso estándar): trabajador régimen general, mes
completo, sueldo 3 000, AFP con comisión sobre flujo, EsSalud 9 %. Las
expectativas se derivan de las TASAS de los datos maestros (no números
mágicos): si la SBS cambia la tasa en data, el test sigue validando la
FÓRMULA.
"""
from datetime import date
from unittest.mock import patch

from odoo.tests import TransactionCase, tagged


@tagged('post_install', '-at_install')
class TestFase2Engine(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.company = cls.env['res.company'].create({
            'name': 'PE Motor SAC',
            'country_id': cls.env.ref('base.pe').id,
        })
        cls.env = cls.env(context=dict(
            cls.env.context, allowed_company_ids=cls.company.ids))
        cls.env.user.company_ids |= cls.company
        cls.env.user.group_ids |= cls.env.ref(
            'hr_payroll.group_hr_payroll_manager')
        cls.param = cls.env['hr.main.parameter'].create({
            'company_id': cls.company.id, 'rmv': 1130.0})
        cls.afp = cls.env['hr.membership'].search(
            [('is_afp', '=', True), ('company_id', '=', False)], limit=1)
        cls.structure = cls.env.ref('al_hr_pe.base_structure')
        cls.employee = cls.env['hr.employee'].create({
            'names': 'María', 'last_name': 'Quispe', 'm_last_name': 'Rojas',
            'company_id': cls.company.id,
            'date_version': date(2025, 1, 1),
            'contract_date_start': date(2025, 1, 1),
            'wage': 3000.0,
            'structure_type_id': cls.structure.type_id.id,
        })
        cls.employee.version_id.write({
            'membership_id': cls.afp.id,
            'l10n_pe_commission_type': 'flow',
        })

    def _compute_slip(self):
        slip = self.env['hr.payslip'].create({
            'name': 'Boleta PE test',
            'employee_id': self.employee.id,
            'struct_id': self.structure.id,
            'date_from': date(2026, 3, 1),
            'date_to': date(2026, 3, 31),
        })
        slip.compute_sheet()
        return slip

    def _line(self, slip, code):
        return slip.line_ids.filtered(lambda l: l.code == code)

    def test_jor_hours_and_minutes(self):
        """El .jor declara horas y minutos (07/10/2026: antes truncaba)."""
        run = self.env['hr.payslip.run']
        self.assertEqual(run._l10n_pe_hours_minutes(10.5), (10, 30))
        self.assertEqual(run._l10n_pe_hours_minutes(160.0), (160, 0))
        self.assertEqual(run._l10n_pe_hours_minutes(0.0), (0, 0))

    def test_jor_uses_worked_hours(self):
        """El .jor declara las horas reales de los días laborados (jornada
        de 45 h: el sábado tiene 5 h), no días × horas por día."""
        self._set_dni()
        run = self.env['hr.payslip.run'].create({
            'name': 'Lote PE 2026-03 jor',
            'date_start': date(2026, 3, 1),
            'date_end': date(2026, 3, 31),
            'company_id': self.company.id,
        })
        slip = self.env['hr.payslip'].create({
            'name': 'Boleta', 'employee_id': self.employee.id,
            'struct_id': self.structure.id, 'payslip_run_id': run.id,
            'date_from': date(2026, 3, 1), 'date_to': date(2026, 3, 31),
        })
        slip.compute_sheet()
        param = self.env['hr.main.parameter'].get_main_parameter(
            self.company)
        ref = self.env.ref
        param.write({
            'wd_dlab': [(6, 0, ref('al_hr_pe.wd_DLAB').ids)],
            'wd_dnlab': [(6, 0, ref('al_hr_pe.wd_FAL').ids)],
            'wd_dsub': [(6, 0, ref('al_hr_pe.wd_SENF').ids)],
            'wd_ext': [(6, 0, ref('al_hr_pe.wd_HE25').ids)],
            'wd_dvac': [(6, 0, ref('al_hr_pe.wd_DVAC').ids)],
            'income_categories': [(6, 0, ref('al_hr_pe.ING').ids)],
            'discounts_categories': [(6, 0, ref('al_hr_pe.DES_NET').ids)],
            'contributions_categories': [
                (6, 0, ref('al_hr_pe.APOR_TRA').ids)],
            'contributions_emp_categories': [
                (6, 0, ref('al_hr_pe.APOR_EMP').ids)],
        })
        dlab = slip.worked_days_line_ids.filtered(
            lambda wd: wd.code in param.wd_dlab.mapped('code'))
        self.assertTrue(dlab)
        dlab[0].number_of_hours = 159.5
        (dlab - dlab[0]).write({'number_of_hours': 0.0})
        # Odoo 20: la PLAME solo declara boletas validadas o pagadas.
        slip.state = 'validated'
        action = run.action_export_plame_jor()
        attachment_id = int(action['url'].split('/')[3].split('?')[0])
        content = self.env['ir.attachment'].browse(attachment_id).raw.decode()
        fields = content.splitlines()[0].split('|')
        self.assertEqual(fields[2:4], ['159', '30'])

    def test_jor_without_voucher_tab(self):
        """Con la pestaña Boleta vacía, el .jor usa los mismos conceptos de
        al_hr_pe que la boleta impresa (antes: «Faltan configuraciones»)."""
        self._set_dni()
        run = self.env['hr.payslip.run'].create({
            'name': 'Lote PE 2026-03 jor sin config',
            'date_start': date(2026, 3, 1),
            'date_end': date(2026, 3, 31),
            'company_id': self.company.id,
        })
        slip = self.env['hr.payslip'].create({
            'name': 'Boleta', 'employee_id': self.employee.id,
            'struct_id': self.structure.id, 'payslip_run_id': run.id,
            'date_from': date(2026, 3, 1), 'date_to': date(2026, 3, 31),
        })
        slip.compute_sheet()
        param = self.env['hr.main.parameter'].get_main_parameter(
            self.company)
        self.assertFalse(param.wd_dlab)
        dlab_types = param._l10n_pe_voucher_value('wd_dlab')
        self.assertEqual(
            dlab_types,
            self.env.ref('al_hr_pe.wd_DLAB') | self.env.ref('al_hr_pe.wd_DOM'))
        worked = slip.worked_days_line_ids.filtered(
            lambda wd: wd.code == 'DLAB')
        hours = sum(worked.mapped('number_of_hours'))
        self.assertTrue(hours)
        # Feriado no laborado: suma en días, no en horas ordinarias.
        rest = slip.worked_days_line_ids.filtered(
            lambda wd: wd.code == 'DOM')
        self.assertTrue(rest)
        rest[0].number_of_hours = 24.0
        # Sin horas en las líneas, días × jornada tampoco cuenta el descanso.
        self.assertEqual(run._l10n_pe_get_dlabs(slip, param),
                         sum(worked.mapped('number_of_days')))
        slip.state = 'validated'
        action = run.action_export_plame_jor()
        attachment_id = int(action['url'].split('/')[3].split('?')[0])
        content = self.env['ir.attachment'].browse(attachment_id).raw.decode()
        h, m = run._l10n_pe_hours_minutes(hours)
        self.assertEqual(content.splitlines()[0].split('|')[2:4],
                         [str(h), str(m)])

    def test_rmv_by_period(self):
        """RMV vigente al cierre de cada periodo: 1 130 en setiembre y 1 230
        desde octubre de 2026 (D.S. 015-2026-TR), aunque el parámetro de la
        compañía diga otra cosa."""
        slips = {}
        for month in (9, 10):
            slip = self.env['hr.payslip'].create({
                'name': 'Boleta RMV %s' % month, 'employee_id': self.employee.id,
                'struct_id': self.structure.id,
                'date_from': date(2026, month, 1),
                'date_to': date(2026, month, 30)})
            slips[month] = slip
        self.assertEqual(slips[9].rmv, 1130.0)
        self.assertEqual(slips[10].rmv, 1230.0)
        self.assertAlmostEqual(slips[10].family_allowance, 123.0)

    def test_snapshot_follows_the_membership(self):
        """Cambiar de afiliación con la boleta en borrador rehace las tasas."""
        slip = self._compute_slip()
        onp = self.env['hr.membership'].search(
            [('is_afp', '=', False), ('company_id', '=', False)], limit=1)
        if not onp:
            self.skipTest('sin ONP en los datos')
        self.employee.version_id.membership_id = onp
        self.assertEqual(slip.membership_id, onp)
        self.assertAlmostEqual(slip.l10n_pe_retirement_fund, onp.retirement_fund)

    def test_snapshot(self):
        slip = self._compute_slip()
        self.assertEqual(slip.rmv, 1130.0)
        self.assertAlmostEqual(slip.family_allowance, 113.0)
        self.assertEqual(slip.membership_id, self.afp)
        self.assertAlmostEqual(
            slip.l10n_pe_retirement_fund, self.afp.retirement_fund)
        self.assertAlmostEqual(
            slip.l10n_pe_commission, self.afp.fixed_commision)

    def test_worked_days_zero_lines(self):
        """Todos los códigos PE tienen línea (aunque cero): las fórmulas
        con worked_days['X'] nunca deben reventar."""
        slip = self._compute_slip()
        codes = set(slip.worked_days_line_ids.mapped('code'))
        for code in ('DLAB', 'FAL', 'TAR', 'DMED', 'DVAC', 'DOM'):
            self.assertIn(code, codes)

    def test_base_afp_essalud_net(self):
        slip = self._compute_slip()
        wage = 3000.0
        bas = self._line(slip, 'BAS')
        self.assertTrue(bas, 'Sin línea BAS')
        # Mes completo → básico = sueldo
        self.assertAlmostEqual(bas.total, wage, places=1)
        # Fondo AFP sobre el afecto (mes completo sin variables = wage)
        a_jub = self._line(slip, 'A_JUB')
        self.assertTrue(a_jub, 'Sin línea A_JUB')
        expected_fund = round(wage * self.afp.retirement_fund / 100, 2)
        self.assertAlmostEqual(abs(a_jub.total), expected_fund, places=1)
        # Comisión sobre flujo
        comfi = self._line(slip, 'COMFI')
        self.assertTrue(comfi, 'Sin línea COMFI')
        expected_com = round(wage * self.afp.fixed_commision / 100, 2)
        self.assertAlmostEqual(abs(comfi.total), expected_com, places=1)
        # EsSalud 9 % del afecto (aporte del empleador)
        essalud = self._line(slip, 'ESSALUD')
        self.assertTrue(essalud, 'Sin línea ESSALUD')
        self.assertAlmostEqual(
            abs(essalud.total), round(wage * 0.09, 2), places=1)
        # Totales PLAME por categoría
        self.assertGreater(slip.worker_contributions, 0)
        self.assertGreater(slip.employer_contributions, 0)
        # Neto = total ingresos − aportes trabajador − descuentos al neto
        neto = self._line(slip, 'NETO')
        if neto:
            ing = sum(slip.line_ids.filtered(
                lambda l: self.env.ref('al_hr_pe.ING') in l.category_ids
            ).mapped('total'))
            self.assertAlmostEqual(
                neto.total,
                ing - slip.worker_contributions - slip.net_discounts,
                places=1)

    def test_plame_rem_export(self):
        slip = self._compute_slip()
        self.employee.write({
            'l10n_pe_document_type_id':
                self.env.ref('al_hr_pe.l10n_pe_hr_document_type_dni').id,
            'identification_id': '44556677',
        })
        run = self.env['hr.payslip.run'].create({
            'name': 'Lote PE 2026-03',
            'date_start': date(2026, 3, 1),
            'date_end': date(2026, 3, 31),
            'company_id': self.company.id,
        })
        slip.payslip_run_id = run
        action = run.action_export_plame_rem()
        self.assertEqual(action['type'], 'ir.actions.act_url')
        attachment = self.env['ir.attachment'].search([
            ('res_model', '=', 'hr.payslip.run'), ('res_id', '=', run.id),
        ], order='id desc', limit=1)
        self.assertTrue(attachment)
        self.assertTrue(attachment.name.endswith('.rem'))

    # ------------------------------------------------------------------
    # Correcciones de la auditoría (27/09/2026)
    # ------------------------------------------------------------------
    def _attachment_text(self, action):
        attachment_id = int(action['url'].split('/')[3].split('?')[0])
        attachment = self.env['ir.attachment'].browse(attachment_id)
        return attachment.raw.content.decode('utf-8')

    def _set_dni(self):
        self.employee.write({
            'l10n_pe_document_type_id':
                self.env.ref('al_hr_pe.l10n_pe_hr_document_type_dni').id,
            'identification_id': '44556677',
        })

    def test_contributions_by_flag_not_by_name(self):
        """Renombrar la AFP no deja el aporte en cero: se decide por
        is_afp y las tasas, no por el nombre de la entidad."""
        self.afp.name = 'Mi AFP renombrada'
        slip = self._compute_slip()
        wage = 3000.0
        self.assertAlmostEqual(
            abs(self._line(slip, 'A_JUB').total),
            round(wage * self.afp.retirement_fund / 100, 2), places=1)
        self.assertAlmostEqual(
            abs(self._line(slip, 'COMFI').total),
            round(wage * self.afp.fixed_commision / 100, 2), places=1)
        self.assertTrue(self._line(slip, 'SEGI').total)
        self.assertFalse(self._line(slip, 'ONP').total)
        # ONP renombrada: sigue aportando al SNP y nada a la AFP.
        onp = self.env.ref('al_hr_pe.membership_ONP')
        onp.name = 'Sistema Nacional'
        self.employee.version_id.membership_id = onp
        slip = self._compute_slip()
        self.assertAlmostEqual(
            abs(self._line(slip, 'ONP').total),
            round(wage * onp.retirement_fund / 100, 2), places=1)
        self.assertFalse(self._line(slip, 'A_JUB').total)
        self.assertFalse(self._line(slip, 'SEGI').total)

    def test_practicante_no_family_allowance(self):
        """Ley 25129: el practicante no cobra asignación familiar."""
        slip = self._compute_slip()
        slip.l10n_pe_family_allowance_ok = True
        slip.compute_sheet()
        self.assertAlmostEqual(self._line(slip, 'AF').total, 113.0)
        self.employee.version_id.l10n_pe_labor_regime = 'practicante'
        slip.compute_sheet()
        self.assertFalse(self._line(slip, 'AF').total)
        self.assertFalse(self._line(slip, 'ESSALUD').total)

    def test_worked_holiday_pays_double(self):
        """Feriado o descanso laborado: la labor se paga con sobretasa del
        100 % (D.Leg. 713 arts. 3-4 y 9) además del básico completo."""
        slip = self._compute_slip()
        fer = slip.worked_days_line_ids.filtered(lambda l: l.code == 'FER')
        fer.number_of_days = 1.0
        slip.compute_sheet()
        self.assertAlmostEqual(self._line(slip, 'FER').total, 3000.0 / 30 * 2)
        self.assertAlmostEqual(self._line(slip, 'BAS').total, 3000.0, places=1)

    def test_dom_ignores_extra_hours(self):
        """Las horas extra no restan días de descanso al completar DOM."""
        slip = self.env['hr.payslip'].new({
            'employee_id': self.employee.id,
            'version_id': self.employee.version_id.id,
            'struct_id': self.structure.id,
            'date_from': date(2026, 3, 1),
            'date_to': date(2026, 3, 31),
        })
        dlab = self.env.ref('al_hr_pe.wd_DLAB')
        he25 = self.env.ref('al_hr_pe.wd_HE25')
        self.assertTrue(he25.is_extra_hours)
        values = [
            {'sequence': 1, 'work_entry_type_id': dlab.id,
             'number_of_days': 22.0, 'number_of_hours': 176.0},
            {'sequence': 25, 'work_entry_type_id': he25.id,
             'number_of_days': 1.0, 'number_of_hours': 8.0},
        ]
        with patch.object(type(self.env['hr.payslip']),
                          '_get_worked_day_lines_values',
                          lambda self, version, work_entries_vals: [dict(v) for v in values]):
            lines = slip._get_worked_day_lines(slip.version_id, [], check_out_of_version=False)
        dom = self.env.ref('al_hr_pe.wd_DOM')
        dom_days = sum(v['number_of_days'] for v in lines
                       if v['work_entry_type_id'] == dom.id)
        self.assertEqual(dom_days, 31 - 22, 'las 8 h extra no son un día')

    def test_dom_bounded_to_contract_on_termination(self):
        """Cese a mitad de mes: DLAB + DOM suman solo los días de contrato;
        los fines de semana posteriores al cese no se pagan como descanso."""
        employee = self.env['hr.employee'].create({
            'names': 'Diego', 'last_name': 'Cesado', 'm_last_name': 'Mes',
            'company_id': self.company.id,
            'date_version': date(2025, 1, 1),
            'contract_date_start': date(2025, 1, 1),
            'contract_date_end': date(2026, 3, 10),
            'wage': 3000.0,
            'structure_type_id': self.structure.type_id.id,
        })
        employee.version_id.membership_id = self.afp
        slip = self.env['hr.payslip'].create({
            'name': 'Boleta PE cese',
            'employee_id': employee.id,
            'struct_id': self.structure.id,
            'date_from': date(2026, 3, 1),
            'date_to': date(2026, 3, 31),
        })
        slip.compute_sheet()
        days = {wd.code: wd.number_of_days for wd in slip.worked_days_line_ids}
        self.assertEqual(days.get('DLAB', 0.0) + days.get('DOM', 0.0), 10.0, days)

    def test_family_allowance_snapshot_on_closed_slip(self):
        """Cargar un hijo después no reescribe una boleta ya cerrada."""
        slip = self._compute_slip()
        self.assertFalse(slip.l10n_pe_family_allowance_ok)
        slip.state = 'validated'
        self.env['l10n_pe.hr.dependent'].create({
            'employee_id': self.employee.id,
            'type_id': self.env.ref('al_hr_pe.dependent_type_05').id,
            'last_name': 'Quispe', 'm_last_name': 'Rojas', 'names': 'Luz',
            'l10n_pe_document_type_id':
                self.env.ref('al_hr_pe.l10n_pe_hr_document_type_dni').id,
            'identification_id': '71234599',
            'birthday': date(2020, 5, 5),
            'date_start': date(2020, 5, 5),
        })
        slip.invalidate_recordset(['l10n_pe_family_allowance_ok'])
        self.assertFalse(slip.l10n_pe_family_allowance_ok,
                         'la boleta cerrada conserva su snapshot')
        draft = self._compute_slip()
        self.assertTrue(draft.l10n_pe_family_allowance_ok)

    def test_rem_sin_regimen_has_no_afp_commission(self):
        """«SIN RÉGIMEN» no es AFP: no se declara el concepto 0601."""
        self._set_dni()
        self.employee.version_id.membership_id = self.env.ref(
            'al_hr_pe.membership_SIN_REGIMEN')
        slip = self._compute_slip()
        run = self.env['hr.payslip.run'].create({
            'name': 'Lote PE sin régimen',
            'date_start': date(2026, 3, 1),
            'date_end': date(2026, 3, 31),
            'company_id': self.company.id,
        })
        slip.write({'payslip_run_id': run.id, 'state': 'validated'})
        content = self._attachment_text(run.action_export_plame_rem())
        self.assertNotIn('|0601|', content)
        self.assertIn('|0121|', content)

    def test_plame_weekly_lot_declares_the_month(self):
        """Un lote semanal declara el mes entero, una línea por concepto."""
        self._set_dni()
        Period = self.env['hr.period']
        month = Period.create({
            'code': '202603', 'name': 'Marzo 2026',
            'date_start': date(2026, 3, 1), 'date_end': date(2026, 3, 31),
            'company_id': self.company.id,
        })
        weeks = Period.create([{
            'code': '202603-S%02d' % index, 'name': 'Semana %d' % index,
            'date_start': start, 'date_end': end, 'period_type': 'weekly',
            'parent_id': month.id, 'company_id': self.company.id,
        } for index, (start, end) in enumerate([
            (date(2026, 3, 2), date(2026, 3, 8)),
            (date(2026, 3, 9), date(2026, 3, 15))], start=1)])
        slips = self.env['hr.payslip']
        runs = self.env['hr.payslip.run']
        for week in weeks:
            run = self.env['hr.payslip.run'].create({
                'name': week.name, 'date_start': week.date_start,
                'date_end': week.date_end, 'periodo_id': week.id,
                'company_id': self.company.id,
            })
            slip = self.env['hr.payslip'].create({
                'name': week.name, 'employee_id': self.employee.id,
                'struct_id': self.structure.id,
                'date_from': week.date_start, 'date_to': week.date_end,
                'payslip_run_id': run.id,
            })
            slip.compute_sheet()
            slip.state = 'validated'
            self.assertEqual(slip.periodo_id, week)
            slips |= slip
            runs |= run
        self.assertEqual(runs[0].l10n_pe_plame_period_id, month)
        self.assertEqual(runs[0]._l10n_pe_plame_slips(), slips)
        content = self._attachment_text(runs[0].action_export_plame_rem())
        bas = [line for line in content.split('\r\n') if '|0121|' in line]
        self.assertEqual(len(bas), 1, 'una sola línea por concepto')
        expected = sum(slips.line_ids.filtered(
            lambda l: l.code == 'BAS').mapped('total'))
        self.assertIn('|%.2f|' % expected, bas[0])

    def _night_slip(self, night_hours, wage=1130.0, regime='general'):
        self.employee.version_id.write({
            'wage': wage, 'l10n_pe_labor_regime': regime})
        slip = self._compute_slip()
        lines = slip.worked_days_line_ids
        lines.filtered(lambda l: l.code == 'DLAB').write(
            {'number_of_days': 22.0, 'number_of_hours': 176.0})
        lines.filtered(lambda l: l.code == 'HTN').number_of_hours = night_hours
        slip.compute_sheet()
        return slip

    def test_night_work_minimum(self):
        """Trabajo nocturno: nunca por debajo de la RMV + 35 % (D.S.
        007-2002-TR, art. 8), proporcional a las horas nocturnas, y la
        sobretasa entra en el básico del mes (bases afectas)."""
        slip = self._night_slip(176.0)
        self.assertAlmostEqual(self._line(slip, 'NOCT').total, 1130.0 * 0.35)
        bas_m = self._line(slip, 'BAS_M').total
        self.assertAlmostEqual(
            bas_m - self._line(slip, 'BAS').total, 1130.0 * 0.35, places=2)
        half = self._night_slip(88.0)
        self.assertAlmostEqual(self._line(half, 'NOCT').total, 1130.0 * 0.35 / 2)

    def test_night_work_without_surcharge(self):
        """Sin sobretasa si el sueldo ya cubre el mínimo, sin horas
        nocturnas o en microempresa (régimen MYPE)."""
        self.assertFalse(self._line(self._night_slip(176.0, wage=1600.0), 'NOCT').total)
        self.assertFalse(self._line(self._night_slip(0.0), 'NOCT').total)
        self.assertFalse(self._line(
            self._night_slip(176.0, regime='micro'), 'NOCT').total)

    def test_slip_without_a_newer_concept_computes(self):
        """Una boleta generada antes de existir un concepto (aquí HTN, que
        se añadió después) no tiene su línea de días; «Calcular» no las
        regenera, así que el concepto ausente debe valer cero y no romper
        la regla (KeyError('HTN') en NOCT)."""
        slip = self._compute_slip()
        slip.worked_days_line_ids.filtered(lambda l: l.code == 'HTN').unlink()
        slip.compute_sheet()
        self.assertFalse(self._line(slip, 'NOCT').total)
        self.assertTrue(self._line(slip, 'NETO'))

    def test_plame_toc_declares_mas_vida_not_vida_ley(self):
        """El .toc (estructura 26) declara +Vida de EsSalud y la condición
        de domiciliado de cada trabajador del mes; el Seguro Vida Ley no
        es +Vida."""
        self._set_dni()
        slip = self._compute_slip()
        run = self.env['hr.payslip.run'].create({
            'name': 'Lote PE 2026-03 toc',
            'date_start': date(2026, 3, 1),
            'date_end': date(2026, 3, 31),
            'company_id': self.company.id,
        })
        slip.write({'payslip_run_id': run.id, 'state': 'validated'})
        text = self._attachment_text(run.action_export_plame_toc())
        self.assertEqual(text, '01|44556677|0|0||1|\r\n')
        self.employee.version_id.l10n_pe_mas_vida = True
        self.employee.condition = 'not_domiciled'
        text = self._attachment_text(run.action_export_plame_toc())
        self.assertEqual(text, '01|44556677|0|1||2|\r\n')

    def test_rules_round_half_up(self):
        """En las fórmulas PE ``round`` es el HALF_UP de SUNAT."""
        slip = self._compute_slip()
        localdict = slip._get_localdict()
        self.assertEqual(localdict['round'](2.675, 2), 2.68)
        self.assertEqual(localdict['round'](0.125, 2), 0.13)
        self.assertEqual(localdict['round'](2.5), 3)

    def test_afpnet_sequence_starts_at_one(self):
        """AFPnet: correlativo 1, 2, 3… aunque haya trabajadores no AFP."""
        import io
        from openpyxl import load_workbook
        self._set_dni()
        onp = self.env['hr.membership'].search([('is_afp', '=', False)], limit=1)
        other = self.env['hr.employee'].create({
            'names': 'Luis', 'last_name': 'Huamán', 'm_last_name': 'Soto',
            'company_id': self.company.id,
            'date_version': date(2025, 1, 1),
            'contract_date_start': date(2025, 1, 1),
            'wage': 2000.0,
            'structure_type_id': self.structure.type_id.id,
        })
        other.version_id.membership_id = onp
        run = self.env['hr.payslip.run'].create({
            'name': 'Lote PE 2026-03 AFPnet',
            'date_start': date(2026, 3, 1),
            'date_end': date(2026, 3, 31),
            'company_id': self.company.id,
        })
        for employee in (other, self.employee):
            slip = self.env['hr.payslip'].create({
                'name': 'Boleta', 'employee_id': employee.id,
                'struct_id': self.structure.id, 'payslip_run_id': run.id,
                'date_from': date(2026, 3, 1), 'date_to': date(2026, 3, 31),
            })
            slip.compute_sheet()
            slip.state = 'validated'
        action = run.action_export_afpnet()
        attachment_id = int(action['url'].split('/')[3].split('?')[0])
        attachment = self.env['ir.attachment'].browse(attachment_id)
        sheet = load_workbook(io.BytesIO(attachment.raw)).active
        self.assertEqual(sheet.cell(row=1, column=1).value, 1)
        self.assertIsNone(sheet.cell(row=2, column=1).value)

    def test_afpnet_without_parameter_uses_afp_base(self):
        """AFPnet: sin la regla en Parámetros principales, la
        remuneración asegurable es la base AAFP de la boleta."""
        import io
        from openpyxl import load_workbook
        self._set_dni()
        param = self.env['hr.main.parameter'].get_main_parameter(
            self.company)
        param.insurable_remuneration = False
        run = self.env['hr.payslip.run'].create({
            'name': 'Lote PE 2026-03 AFPnet base',
            'date_start': date(2026, 3, 1),
            'date_end': date(2026, 3, 31),
            'company_id': self.company.id,
        })
        slip = self.env['hr.payslip'].create({
            'name': 'Boleta', 'employee_id': self.employee.id,
            'struct_id': self.structure.id, 'payslip_run_id': run.id,
            'date_from': date(2026, 3, 1), 'date_to': date(2026, 3, 31),
        })
        slip.compute_sheet()
        slip.state = 'validated'
        action = run.action_export_afpnet()
        attachment_id = int(action['url'].split('/')[3].split('?')[0])
        attachment = self.env['ir.attachment'].browse(attachment_id)
        sheet = load_workbook(io.BytesIO(attachment.raw)).active
        base = self._line(slip, 'AAFP').total
        self.assertTrue(base)
        self.assertAlmostEqual(sheet.cell(row=1, column=12).value, base)

    def test_indemnity_reaches_net(self):
        """La indemnización (input INDEM) entra en el total de ingresos y
        en el neto, sin tocar las bases de aportes."""
        slip = self._compute_slip()
        net = self._line(slip, 'NETO').total
        aonp = self._line(slip, 'AAFP').total
        slip.write({'input_line_ids': [(0, 0, {
            'salary_rule_id': self.env.ref('al_hr_pe.salary_rule_INDEM').id,
            'amount': 1000.0})]})
        slip.compute_sheet()
        self.assertAlmostEqual(self._line(slip, 'NETO').total, net + 1000.0)
        self.assertAlmostEqual(self._line(slip, 'AAFP').total, aonp)

    def test_vacation_indemnity_rule(self):
        """INDVAC (PLAME 0504): llega al neto, no a las bases de aportes
        ni a la renta de 5ta (inafecta, LIR art. 18 inc. c); INDEM ya no
        se declara como CTS (0904)."""
        self.assertEqual(
            self.env.ref('al_hr_pe.salary_rule_INDVAC').sunat_code, '0504')
        self.assertNotEqual(
            self.env.ref('al_hr_pe.salary_rule_INDEM').sunat_code, '0904')
        slip = self._compute_slip()
        net = self._line(slip, 'NETO').total
        reaq = self._line(slip, 'REAQ').total
        aafp = self._line(slip, 'AAFP').total
        slip.write({'input_line_ids': [(0, 0, {
            'salary_rule_id': self.env.ref('al_hr_pe.salary_rule_INDVAC').id,
            'amount': 900.0})]})
        slip.compute_sheet()
        self.assertAlmostEqual(self._line(slip, 'NETO').total, net + 900.0)
        self.assertAlmostEqual(self._line(slip, 'REAQ').total, reaq)
        self.assertAlmostEqual(self._line(slip, 'AAFP').total, aafp)

    def test_sctr_in_base_structure(self):
        """SCTR (D.S. 003-98-SA) también en la estructura general: solo
        con la cobertura marcada, y el .rem lo declara con el código de
        la entidad contratada (0806/0810 salud, 0813/0814 pensión)."""
        self._set_dni()
        self.company.write({
            'l10n_pe_sctr_health_rate': 1.5, 'l10n_pe_sctr_pension_rate': 1.0,
            'l10n_pe_sctr_health_entity': 'eps',
            'l10n_pe_sctr_pension_entity': 'onp'})
        slip = self._compute_slip()
        self.assertFalse(self._line(slip, 'SCTRS').total, 'sin cobertura')
        self.employee.version_id.write({
            'l10n_pe_sctr_health': True, 'l10n_pe_sctr_pension': True})
        slip.compute_sheet()
        base = self._line(slip, 'AESSALUD').total
        self.assertAlmostEqual(self._line(slip, 'SCTRS').total,
                               round(base * 0.015, 2))
        self.assertAlmostEqual(self._line(slip, 'SCTRP').total,
                               round(base * 0.01, 2))
        run = self.env['hr.payslip.run'].create({
            'name': 'Lote SCTR', 'date_start': date(2026, 3, 1),
            'date_end': date(2026, 3, 31), 'company_id': self.company.id})
        slip.write({'payslip_run_id': run.id, 'state': 'validated'})
        codes = {line.split('|')[2]
                 for line in self._attachment_text(run.action_export_plame_rem()).split('\r\n')
                 if line}
        self.assertIn('0810', codes)
        self.assertIn('0813', codes)
        self.assertNotIn('0806', codes)

    def test_payroll_summary_excel(self):
        """Resumen de planilla: una columna por concepto con importe y la
        hoja por concepto con su código SUNAT."""
        import io
        from openpyxl import load_workbook
        self._set_dni()
        slip = self._compute_slip()
        run = self.env['hr.payslip.run'].create({
            'name': 'Lote resumen', 'date_start': date(2026, 3, 1),
            'date_end': date(2026, 3, 31), 'company_id': self.company.id})
        slip.payslip_run_id = run
        action = run.action_export_payroll_summary()
        attachment = self.env['ir.attachment'].browse(
            int(action['url'].split('/')[3].split('?')[0]))
        workbook = load_workbook(io.BytesIO(attachment.raw))
        planilla, by_rule = workbook.worksheets
        headers = [cell.value for cell in planilla[6]]
        self.assertEqual(headers[0], 'Documento')
        self.assertTrue(any(h and h.startswith('NETO') for h in headers))
        self.assertEqual(planilla.cell(row=7, column=1).value, '44556677')
        self.assertEqual(planilla.cell(row=8, column=1).value, 'TOTAL')
        rows = {row[0]: row for row in by_rule.iter_rows(min_row=2, values_only=True)}
        self.assertAlmostEqual(rows['NETO'][5], self._line(slip, 'NETO').total)
        self.assertEqual(rows['BAS'][2], '0121')
