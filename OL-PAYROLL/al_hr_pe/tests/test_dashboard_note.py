# -*- coding: utf-8 -*-
"""La nota de bienvenida del tablero de Nómina, en una compañía peruana, es la
de la localización y está en español; una nota editada no se pisa."""
from odoo.tests.common import TransactionCase, tagged


@tagged('post_install', '-at_install')
class TestDashboardNotePe(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.Note = cls.env['hr.payroll.note']
        cls.pe = cls.env.ref('base.pe')

    def _notes(self, company):
        return self.Note.search([('company_id', '=', company.id)])

    def _native(self):
        return self.env['ir.qweb']._render(
            'hr_payroll.hr_payroll_note_demo_content', {'date_today': '', 'warning_url': ''})

    def test_new_peruvian_company_gets_the_localized_note(self):
        company = self.env['res.company'].create({'name': 'Nota PE S.A.C.', 'country_id': self.pe.id})
        note = self._notes(company)
        self.assertEqual(len(note), 1)
        self.assertEqual(note.name, 'Planilla Perú')
        self.assertIn('PLAME', note.note)
        self.assertIn('La planilla del mes, paso a paso', note.note)
        self.assertNotIn('Hello there', note.note)
        self.assertNotIn('Diving in', note.note)

    def test_other_countries_keep_the_native_note(self):
        company = self.env['res.company'].create({
            'name': 'Nota CL SpA', 'country_id': self.env.ref('base.cl').id})
        note = self._notes(company)
        self.assertEqual(len(note), 1)
        self.assertNotIn('Planilla Perú', note.note)

    def test_untouched_native_note_is_replaced(self):
        company = self.env['res.company'].create({'name': 'Nota vieja S.A.C.', 'country_id': self.pe.id})
        note = self._notes(company)
        note.write({'name': 'Note', 'note': self._native()})
        changed = company._l10n_pe_replace_default_dashboard_note()
        self.assertEqual(changed, note)
        self.assertEqual(note.name, 'Planilla Perú')
        self.assertIn('PLAME', note.note)
        self.assertNotIn('Diving in', note.note)
        # Otra pasada no cambia nada.
        self.assertFalse(company._l10n_pe_replace_default_dashboard_note())

    def test_edited_note_is_kept(self):
        company = self.env['res.company'].create({'name': 'Nota propia S.A.C.', 'country_id': self.pe.id})
        note = self._notes(company)
        own = '<p>Cierre de planilla: día 25. Avisar a contabilidad.</p>'
        note.note = own
        extra = self.Note.create({'name': 'Otra', 'note': self._native() + '<p>Con un añadido</p>',
                                  'company_id': company.id})
        self.assertFalse(company._l10n_pe_replace_default_dashboard_note())
        self.assertIn('día 25', note.note)
        self.assertIn('Con un añadido', extra.note)

    def test_note_with_fewer_modules_is_refreshed(self):
        """Una nota de la localización armada con menos módulos (p. ej. antes
        de instalar beneficios) no cuenta como editada: se vuelve a armar."""
        company = self.env['res.company'].create({'name': 'Nota corta S.A.C.', 'country_id': self.pe.id})
        note = self._notes(company)
        current = note.note
        short = self.env['ir.qweb']._render('al_hr_pe.hr_payroll_note_pe_content', {
            'modules': {'al_hr_pe_public_holidays': True}})
        if str(short) != str(current):
            note.note = short
            self.assertEqual(company._l10n_pe_replace_default_dashboard_note(), note)
        self.assertFalse(company._l10n_pe_replace_default_dashboard_note())

    def test_modules_being_upgraded_count_as_installed(self):
        module = self.env['ir.module.module'].search([
            ('name', '=', 'al_hr_pe_public_holidays'), ('state', '=', 'installed')])
        if not module:
            self.skipTest('al_hr_pe_public_holidays no está instalado')
        module.state = 'to upgrade'
        self.assertIn('Feriados de Perú', self.env.company._l10n_pe_render_dashboard_note())

    def test_note_only_mentions_installed_modules(self):
        Company = self.env['res.company']
        full = self.env['ir.qweb']._render('al_hr_pe.hr_payroll_note_pe_content', {
            'modules': {'al_hr_pe_benefits': True, 'al_hr_pe_construction': True}})
        bare = self.env['ir.qweb']._render('al_hr_pe.hr_payroll_note_pe_content', {'modules': {}})
        self.assertIn('Beneficios sociales', full)
        self.assertIn('Construcción civil', full)
        self.assertNotIn('Beneficios sociales', bare)
        self.assertNotIn('Construcción civil', bare)
        installed = bool(self.env['ir.module.module'].search_count([
            ('name', '=', 'al_hr_pe_benefits'), ('state', '=', 'installed')]))
        rendered = Company.browse(self.env.company.id)._l10n_pe_render_dashboard_note()
        self.assertEqual('Beneficios sociales' in rendered, installed)
