# -*- coding: utf-8 -*-
"""Paquete 2 de nómina: ajustes de cálculo de construcción civil.

AC-01 conceptos de la base de aportes por compañía, AC-02 días para la
movilidad y AC-03 reglas que difieren del módulo. La «actualización del
módulo» se reproduce recargando el archivo de la estructura en modo
actualización, como hace ``-u``.
"""
from datetime import date

from odoo.exceptions import AccessError, ValidationError
from odoo.tests import tagged
from odoo.tests.common import TransactionCase, new_test_user
from odoo.tools import convert_file

from odoo.addons.hr_payroll.models.hr_payslip import DefaultDictPayroll

INITIAL_CODES = ['JOR', 'DSO', 'BUC', 'BAE', 'BALTI', 'BAGUA', 'BCOTA', 'BALTU',
                 'HE60', 'HE100', 'FER100', 'AESC']
STRUCTURE_FILE = 'data/hr_construction_structure_data.xml'


@tagged('post_install', '-at_install')
class TestPayrollPackage2(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.company = cls.env['res.company'].create(
            {'name': 'Obras Paquete 2 S.A.C.', 'vat': '20512528458',
             'country_id': cls.env.ref('base.pe').id})
        cls.env.user.company_ids = [(4, cls.company.id)]
        cls.env = cls.env(context=dict(
            cls.env.context, allowed_company_ids=cls.company.ids))
        cls.structure = cls.env.ref('al_hr_pe_construction.construction_structure')
        cls.trem = cls.env.ref('al_hr_pe_construction.rule_TREM')
        cls.mov = cls.env.ref('al_hr_pe_construction.rule_MOV')
        cls.wd_dlab = cls.env.ref('al_hr_pe.wd_DLAB')
        cls.wd_he60 = cls.env.ref('al_hr_pe_construction.wd_HE60')
        cls.operario = cls.env.ref('al_hr_pe_construction.category_operario')
        # Regla creada en la base, sin identificador externo (como la BNOC
        # de la empresa): la lista debe admitirla.
        cls.bnoc = cls.env['hr.salary.rule'].create({
            'name': 'Bonificación por trabajo nocturno',
            'code': 'BNOC',
            'sequence': 64,
            'struct_id': cls.structure.id,
            'category_id': cls.env.ref('al_hr_pe.ING').id,
            'amount_select': 'fix',
            'amount_fix': 47.44,
        })
        cls.payroll_user = new_test_user(
            cls.env, login='nomina_paquete2', company_id=cls.company.id,
            groups='base.group_user,hr_payroll.group_hr_payroll_user')
        cls.payroll_manager = new_test_user(
            cls.env, login='jefe_nomina_paquete2', company_id=cls.company.id,
            groups='base.group_user,hr_payroll.group_hr_payroll_manager')

    # ------------------------------------------------------------------
    # Ayudas
    # ------------------------------------------------------------------
    def rule(self, code):
        return self.env.ref('al_hr_pe_construction.rule_%s' % code)

    def _worker(self):
        employee = self.env['hr.employee'].create({
            'name': 'Trabajador A', 'company_id': self.company.id})
        employee.version_id.write({
            'l10n_pe_labor_regime': 'construccion',
            'l10n_pe_construction_category_id': self.operario.id,
        })
        return employee

    def _payslip(self, days=6.0, he60=0.0):
        payslip = self.env['hr.payslip'].create({
            'name': 'Semana 2026-03-02',
            'employee_id': self._worker().id,
            'company_id': self.company.id,
            'struct_id': self.structure.id,
            'date_from': date(2026, 3, 2),
            'date_to': date(2026, 3, 8),
        })
        payslip.worked_days_line_ids.unlink()
        lines = []
        if days:
            lines.append((0, 0, {'name': 'Días laborados',
                                 'work_entry_type_id': self.wd_dlab.id,
                                 'number_of_days': days,
                                 'number_of_hours': days * 8, 'amount': 0.0}))
        if he60:
            lines.append((0, 0, {'name': 'HE60', 'work_entry_type_id': self.wd_he60.id,
                                 'number_of_days': 0, 'number_of_hours': he60,
                                 'amount': 0.0}))
        payslip.worked_days_line_ids = lines
        payslip.compute_sheet()
        return payslip

    @staticmethod
    def _line(payslip, code):
        return round(sum(payslip.line_ids.filtered(lambda l: l.code == code).mapped('total')), 2)

    def _update_module(self):
        """Lo que hace ``-u`` con el archivo de la estructura."""
        # La carga consulta ir.model.data por SQL: lo escrito en la prueba
        # tiene que estar en la base.
        self.env.flush_all()
        convert_file(self.env, 'al_hr_pe_construction', STRUCTURE_FILE, {},
                     mode='update', noupdate=False)
        self.env.invalidate_all()

    def _codes(self):
        return self.company.l10n_pe_construction_trem_rule_ids.mapped('code')

    # ------------------------------------------------------------------
    # AC-01 · Conceptos de la base de aportes
    # ------------------------------------------------------------------
    def test_ac01_initial_list_and_module_formula(self):
        self.assertEqual(self._codes(), INITIAL_CODES)
        self.assertIn('_l10n_pe_construction_contribution_base(result_rules)',
                      self.trem.amount_python_compute)
        self.assertNotIn('AESC', self.trem.amount_python_compute)

    def test_ac01_example_amounts(self):
        """Criterios 1 y 2 con los importes de ejemplo del requerimiento."""
        result_rules = DefaultDictPayroll(
            lambda: dict(total=0, amount=0, quantity=0, rate=0, ytd=0))
        for code, total in (('JOR', 507.89), ('DSO', 84.65), ('BUC', 162.53),
                            ('BNOC', 47.44), ('HE60', 107.16), ('HE100', 334.88),
                            ('VAC10', 50.79), ('AESC', 98.76)):
            result_rules[code] = dict(total=total, amount=total, quantity=1, rate=100, ytd=0)
        payslip = self.env['hr.payslip'].new({'company_id': self.company.id})
        trem = round(payslip._l10n_pe_construction_contribution_base(result_rules), 2)
        self.assertEqual(trem, 1295.87)
        self.assertEqual(round(trem * 0.10, 2), 129.59)

        self.company.l10n_pe_construction_trem_rule_ids = (
            self.company.l10n_pe_construction_trem_rule_ids - self.rule('AESC')
            | self.bnoc | self.rule('VAC10'))
        trem = round(payslip._l10n_pe_construction_contribution_base(result_rules), 2)
        self.assertEqual(trem, 1295.34)
        self.assertEqual(round(trem * 0.10, 2), 129.53)
        self.assertEqual(round(trem * 0.0137, 2), 17.75)

    def test_ac01_payslip_follows_the_list(self):
        payslip = self._payslip(he60=2)
        base = sum(self._line(payslip, code) for code in ('JOR', 'DSO', 'BUC', 'HE60'))
        self.assertAlmostEqual(self._line(payslip, 'TREM'), base, places=2)
        self.assertEqual(self._line(payslip, 'BNOC'), 47.44)

        self.company.l10n_pe_construction_trem_rule_ids |= self.bnoc
        self.company.l10n_pe_construction_trem_rule_ids -= self.rule('BUC')
        payslip.compute_sheet()
        expected = base + 47.44 - self._line(payslip, 'BUC')
        self.assertAlmostEqual(self._line(payslip, 'TREM'), expected, places=2)

    def test_ac01_empty_and_wrong_lists_are_refused(self):
        with self.assertRaisesRegex(ValidationError, 'no puede quedar vacía'):
            self.company.l10n_pe_construction_trem_rule_ids = False
        with self.assertRaisesRegex(ValidationError, 'TINGR'):
            self.company.l10n_pe_construction_trem_rule_ids |= self.rule('TINGR')
        allowed = self.company.l10n_pe_construction_trem_allowed_rule_ids
        self.assertIn(self.bnoc, allowed)
        self.assertNotIn(self.trem, allowed)
        self.assertNotIn(self.rule('ONP'), allowed)

    def test_ac01_reset_to_module_list(self):
        self.company.l10n_pe_construction_trem_rule_ids = self.rule('JOR')
        self.company.action_l10n_pe_construction_reset_trem_rules()
        self.assertEqual(self._codes(), INITIAL_CODES)

    def test_ac01_code_in_tag_name(self):
        rule = self.rule('JOR').with_context(l10n_pe_rule_code_in_name=True)
        self.assertEqual(rule.display_name, 'JOR %s' % self.rule('JOR').name)
        # Se busca por código en las etiquetas.
        found = self.env['hr.salary.rule'].name_search(
            'BNOC', [('id', 'in', self.company.l10n_pe_construction_trem_allowed_rule_ids.ids)])
        self.assertIn(self.bnoc.id, [rule_id for rule_id, _name in found])

    # ------------------------------------------------------------------
    # AC-02 · Días para la movilidad
    # ------------------------------------------------------------------
    def test_ac02_mobility_days(self):
        """Criterios 1 a 4: 8.60 diarios en la tabla del convenio."""
        cases = (
            # días      exactos  día parcial completo
            (5.6875,    48.91,   51.60),
            (6.0,       51.60,   51.60),
            (0.0,       0.0,     0.0),
        )
        for days, exact, round_up in cases:
            with self.subTest(days=days):
                self.company.l10n_pe_construction_mobility_days = 'exact'
                payslip = self._payslip(days=days)
                self.assertEqual(self._line(payslip, 'MOV'), exact)
                jor = self._line(payslip, 'JOR')
                self.company.l10n_pe_construction_mobility_days = 'round_up'
                payslip.compute_sheet()
                self.assertEqual(self._line(payslip, 'MOV'), round_up)
                # El criterio afecta solo a la movilidad.
                self.assertEqual(self._line(payslip, 'JOR'), jor)

    def test_ac02_module_formula_unchanged(self):
        self.assertEqual(self.mov.amount_python_compute.strip().splitlines()[-1],
                         "result = payslip._l10n_pe_construction_amount('movilidad')")

    # ------------------------------------------------------------------
    # AC-01 y AC-02 sobreviven a la actualización del módulo
    # ------------------------------------------------------------------
    def test_ac01_ac02_survive_module_update(self):
        self.company.l10n_pe_construction_trem_rule_ids = (
            self.company.l10n_pe_construction_trem_rule_ids - self.rule('AESC')
            | self.bnoc | self.rule('VAC10'))
        self.company.l10n_pe_construction_mobility_days = 'round_up'
        payslip = self._payslip(days=5.6875, he60=2)
        before = {code: self._line(payslip, code) for code in ('TREM', 'MOV', 'NETO')}
        trem_formula = self.trem.amount_python_compute

        self._update_module()

        self.assertEqual(sorted(self._codes()), sorted(
            [c for c in INITIAL_CODES if c != 'AESC'] + ['BNOC', 'VAC10']))
        self.assertEqual(self.company.l10n_pe_construction_mobility_days, 'round_up')
        self.assertEqual(self.trem.amount_python_compute, trem_formula)
        payslip.compute_sheet()
        self.assertEqual({code: self._line(payslip, code) for code in before}, before)
        self.assertEqual(before['MOV'], 51.60)

    # ------------------------------------------------------------------
    # Usuario de nómina sin permisos de administrador
    # ------------------------------------------------------------------
    def test_payroll_user_reads_but_does_not_edit(self):
        company = self.company.with_user(self.payroll_user)
        self.assertEqual(company.l10n_pe_construction_trem_rule_ids.mapped('code'),
                         INITIAL_CODES)
        self.assertEqual(company.l10n_pe_construction_mobility_days, 'exact')
        with self.assertRaises(AccessError):
            company.write({'l10n_pe_construction_mobility_days': 'round_up'})
        with self.assertRaises(AccessError):
            company.write({'l10n_pe_construction_trem_rule_ids': [(3, self.rule('AESC').id)]})

    # ------------------------------------------------------------------
    # AC-03 · Reglas que difieren del módulo
    # ------------------------------------------------------------------
    def _differs(self):
        return self.env['hr.salary.rule'].search(
            [('l10n_pe_module_state', 'in', ('differs', 'restored'))])

    def test_ac03_edited_rule_appears_in_filter(self):
        buc = self.rule('BUC')
        self.assertEqual(buc.l10n_pe_module_state, 'module')
        self.assertNotIn(buc, self._differs())
        buc.amount_python_compute += '\n# ajuste de la empresa'
        self.assertEqual(buc.l10n_pe_module_state, 'differs')
        self.assertIn(buc, self._differs())
        self.assertNotIn(self.rule('JOR'), self._differs())
        # Sin identificador externo de los módulos PE: fuera del filtro.
        self.assertFalse(self.bnoc.l10n_pe_module_state)
        self.assertNotIn(self.bnoc, self._differs())

    def test_ac03_compare_highlights_changed_lines(self):
        self.mov.amount_python_compute = (
            "dias = payslip._l10n_pe_construction_mobility_days()\n"
            "result = payslip._l10n_pe_construction_amount('movilidad', days=dias)")
        action = self.mov.action_l10n_pe_compare_with_module()
        wizard = self.env[action['res_model']].with_context(action['context']).create({})
        self.assertIn('bg-warning-subtle', wizard.module_html)
        self.assertIn('days=dias', wizard.base_html)
        self.assertFalse(wizard.can_reapply)

    def test_ac03_update_restores_saves_and_reapplies(self):
        edited = ("dias = payslip._l10n_pe_construction_mobility_days()\n"
                  "result = payslip._l10n_pe_construction_amount('movilidad', days=dias)")
        self.mov.with_user(self.payroll_manager).amount_python_compute = edited
        self.assertEqual(self.mov.l10n_pe_module_state, 'differs')

        self._update_module()
        # Quién editó la fórmula se conserva con lo guardado.
        self.assertEqual(self.mov.l10n_pe_saved_write_uid, self.payroll_manager)

        self.assertIn("result = payslip._l10n_pe_construction_amount('movilidad')",
                      self.mov.amount_python_compute)
        self.assertEqual(self.mov.l10n_pe_module_state, 'restored')
        self.assertEqual(self.mov.l10n_pe_saved_amount_code, edited)
        self.assertIn(self.mov, self._differs())
        activity = self.env['mail.activity'].search([
            ('res_model', '=', 'hr.salary.rule'),
            ('user_id', '=', self.payroll_manager.id)])
        self.assertTrue(activity)
        self.assertIn('MOV', activity.note)

        # Un usuario de nómina no puede volver a aplicar.
        with self.assertRaises(AccessError):
            self.mov.with_user(self.payroll_user).action_l10n_pe_reapply_saved_formula()

        action = self.mov.action_l10n_pe_compare_with_module()
        wizard = self.env[action['res_model']].with_context(action['context']).create({})
        self.assertTrue(wizard.can_reapply)
        self.assertIn('days=dias', wizard.base_html)
        wizard.with_user(self.payroll_manager).action_reapply()
        self.assertEqual(self.mov.amount_python_compute, edited)
        self.assertEqual(self.mov.l10n_pe_module_state, 'differs')

    def test_ac03_unedited_rule_not_saved_on_update(self):
        self._update_module()
        self.assertFalse(self.env['hr.salary.rule'].search(
            [('l10n_pe_module_state', '=', 'restored')]))

    def test_ac03_protected_rule_keeps_its_formula(self):
        buc = self.rule('BUC')
        self.env['ir.model.data'].search([
            ('module', '=', 'al_hr_pe_construction'), ('name', '=', 'rule_BUC'),
        ]).noupdate = True
        edited = buc.amount_python_compute + '\n# ajuste protegido'
        buc.amount_python_compute = edited
        self._update_module()
        self.assertEqual(buc.amount_python_compute, edited)
        self.assertTrue(buc.l10n_pe_update_protected)
        self.assertEqual(buc.l10n_pe_module_state, 'differs')
        self.assertIn(buc, self.env['hr.salary.rule'].search(
            [('l10n_pe_update_protected', '=', True)]))

    # ------------------------------------------------------------------
    # Pantallas
    # ------------------------------------------------------------------
    def test_screens_render(self):
        """Las pantallas nuevas o cambiadas abren con sus elementos."""
        form = self.env['res.company'].get_views([(False, 'form')])['views']['form']['arch']
        for text in ('Cálculo del recibo', 'l10n_pe_construction_trem_rule_ids',
                     'Restablecer la lista del módulo',
                     'l10n_pe_construction_mobility_days',
                     'Se suman para calcular ONP, AFP, EsSalud y SCTR.'):
            self.assertIn(text, form)
        Rule = self.env['hr.salary.rule']
        views = Rule.get_views([(False, 'list'), (False, 'form'), (False, 'search')])['views']
        for text in ('l10n_pe_update_protected', 'l10n_pe_module_state', 'write_uid'):
            self.assertIn(text, views['list']['arch'])
        self.assertIn('Difieren del módulo', views['search']['arch'])
        self.assertIn('Comparar con el módulo', views['form']['arch'])
        wizard = self.env['l10n_pe.salary.rule.compare'].get_views(
            [(False, 'form')])['views']['form']['arch']
        self.assertIn('Volver a aplicar', wizard)
        self.assertIn('Cerrar', wizard)
        # El usuario de nómina no recibe el botón «Volver a aplicar».
        wizard_user = self.env['l10n_pe.salary.rule.compare'].with_user(
            self.payroll_user).get_views([(False, 'form')])['views']['form']['arch']
        self.assertNotIn('Volver a aplicar', wizard_user)
        # Y ve la lista con el estado y la protección de cada regla.
        rows = self.env['hr.salary.rule'].with_user(self.payroll_user).search_read(
            [('struct_id', '=', self.structure.id),
             ('l10n_pe_update_protected', '=', False)],
            ['code', 'l10n_pe_module_state', 'l10n_pe_update_protected'])
        self.assertIn('TREM', [row['code'] for row in rows])

    def test_ac03_seeding_keeps_who_modified(self):
        """Registrar la fórmula del módulo no cambia «Modificada por»."""
        rule = self.env.ref('al_hr_pe.salary_rule_BAS')
        rule.with_user(self.payroll_manager).amount_python_compute += '\n# ajuste'
        self.env.flush_all()
        self.env.cr.execute(
            "UPDATE hr_salary_rule SET l10n_pe_module_amount_code = NULL WHERE id = %s",
            [rule.id])
        rule.invalidate_recordset()
        self.env['hr.salary.rule']._l10n_pe_seed_module_formulas()
        self.assertTrue(rule.l10n_pe_module_amount_code)
        self.assertEqual(rule.write_uid, self.payroll_manager)
        self.assertEqual(rule.l10n_pe_module_state, 'differs')
