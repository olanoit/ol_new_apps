# -*- coding: utf-8 -*-
"""SCTR (D.S. 003-98-SA): tasas y entidades contratadas por la compañía.

La tasa la fija la aseguradora en el contrato, no la norma: vienen en
cero y hay que ponerlas. La entidad decide el código PLAME del aporte
(tabla 22): salud 0806 EsSalud / 0810 EPS, pensión 0813 ONP / 0814
compañía de seguros.

Nota del tablero de Nómina: en una compañía peruana, la de bienvenida habla
de la localización y está en español.
"""
import re
from itertools import combinations

from lxml import html

from odoo import fields, models

#: Módulos de la suite que la nota del tablero menciona si están instalados.
PAYROLL_NOTE_MODULES = (
    'al_hr_pe_benefits', 'al_hr_pe_reports', 'al_hr_pe_account', 'al_hr_pe_attendance',
    'al_hr_pe_construction', 'al_hr_pe_import', 'al_hr_pe_public_holidays',
)
NATIVE_NOTE_TEMPLATE = 'hr_payroll.hr_payroll_note_demo_content'
PE_NOTE_TEMPLATE = 'al_hr_pe.hr_payroll_note_pe_content'


def _note_text(markup):
    """Texto de una nota sin etiquetas ni espacios, para compararlas."""
    if not markup:
        return ''
    text = html.fromstring('<div>%s</div>' % markup).text_content()
    return re.sub(r'[\s\u200b]+', '', text)

#: Código PLAME del SCTR según la entidad contratada.
SCTR_SUNAT_CODES = {
    ('health', 'essalud'): '0806',
    ('health', 'eps'): '0810',
    ('pension', 'onp'): '0813',
    ('pension', 'insurer'): '0814',
}


class ResCompany(models.Model):
    _inherit = 'res.company'

    l10n_pe_sctr_health_rate = fields.Float(
        string='SCTR salud (%)', digits=(5, 2),
        help='Seguro Complementario de Trabajo de Riesgo, cobertura de '
             'salud (D.S. 003-98-SA). La tasa la fija la entidad '
             'aseguradora en el contrato, no la norma: hay que ponerla.')
    l10n_pe_sctr_pension_rate = fields.Float(
        string='SCTR pensión (%)', digits=(5, 2),
        help='Cobertura de invalidez y sepelio del SCTR. La tasa la fija '
             'la ONP o la compañía de seguros contratada.')
    l10n_pe_sctr_health_entity = fields.Selection(
        [('essalud', 'EsSalud'), ('eps', 'EPS')],
        string='SCTR salud con', default='essalud', required=True,
        help='Define el código PLAME del aporte: 0806 EsSalud, 0810 EPS.')
    l10n_pe_sctr_pension_entity = fields.Selection(
        [('onp', 'ONP'), ('insurer', 'Compañía de seguros')],
        string='SCTR pensión con', default='insurer', required=True,
        help='Define el código PLAME del aporte: 0813 ONP, 0814 compañía '
             'de seguros.')

    l10n_pe_main_parameter_id = fields.Many2one(
        'hr.main.parameter', string='Configuración principal de planillas',
        compute='_compute_l10n_pe_main_parameter_id',
        help='Registro único de la compañía; Ajustes ▸ Nómina ▸ Perú lo '
             'edita a través de este campo.')

    def _compute_l10n_pe_main_parameter_id(self):
        # sudo(): solo se averigua qué registro es la configuración de cada
        # compañía; leer res.company no debe exigir permisos de planillas
        # (los ajustes de inventario, por ejemplo, la leen al crear almacenes).
        params_sudo = self.env['hr.main.parameter'].sudo().search(
            [('company_id', 'in', self.ids)])
        by_company = {param.company_id.id: param.id for param in params_sudo}
        Param = self.env['hr.main.parameter']
        for company in self:
            company.l10n_pe_main_parameter_id = Param.browse(by_company.get(company.id))

    def _l10n_pe_sctr_sunat_code(self, coverage):
        self.ensure_one()
        entity = self['l10n_pe_sctr_%s_entity' % coverage]
        return SCTR_SUNAT_CODES.get((coverage, entity), '')

    # ------------------------------------------------------------------
    # Nota del tablero de Nómina
    # ------------------------------------------------------------------
    def _l10n_pe_is_peruvian(self):
        self.ensure_one()
        return self.partner_id.country_id.code == 'PE'

    def _l10n_pe_render_dashboard_note(self):
        """La nota de bienvenida de la localización, según los módulos de la
        suite instalados."""
        # «to upgrade» cuenta: al actualizar este módulo, los que dependen de
        # él están en ese estado y siguen instalados.
        installed = self.env['ir.module.module'].sudo().search([
            ('name', 'in', PAYROLL_NOTE_MODULES),
            ('state', 'in', ('installed', 'to upgrade'))]).mapped('name')
        return self.env['ir.qweb']._render(PE_NOTE_TEMPLATE, {
            'modules': dict.fromkeys(installed, True)})

    def _create_dashboard_notes(self):
        peruvian = self.filtered(lambda company: company._l10n_pe_is_peruvian())
        super(ResCompany, self - peruvian)._create_dashboard_notes()
        if peruvian:
            note = peruvian[:1]._l10n_pe_render_dashboard_note()
            # sudo: como la nativa, la nota se crea al crear la compañía,
            # lo haga quien lo haga.
            self.env['hr.payroll.note'].sudo().create([{
                'company_id': company.id,
                'name': self.env._('Planilla Perú'),
                'note': note,
            } for company in peruvian])

    def _l10n_pe_replace_default_dashboard_note(self):
        """En las compañías peruanas, cambia por la de la localización la nota
        de bienvenida de Odoo —o una anterior de la localización— que nadie
        editó. Una nota con texto propio no se toca. Devuelve las cambiadas."""
        Note = self.env['hr.payroll.note'].sudo()
        peruvian = self.filtered(lambda company: company._l10n_pe_is_peruvian())
        if not peruvian:
            return Note
        new_note = peruvian[:1]._l10n_pe_render_dashboard_note()
        # La nativa se creó en el idioma de quien creó la compañía.
        langs = {code for code, _name in self.env['res.lang'].get_installed()} | {'en_US'}
        untouched = {_note_text(new_note)}
        for lang in langs:
            qweb = self.env['ir.qweb'].with_context(lang=lang)
            untouched.add(_note_text(qweb._render(NATIVE_NOTE_TEMPLATE, {
                'date_today': '', 'warning_url': ''})))
            # La de la localización con cualquier combinación de módulos:
            # instalar otro módulo de la suite después no la vuelve «editada».
            for size in range(len(PAYROLL_NOTE_MODULES) + 1):
                for names in combinations(PAYROLL_NOTE_MODULES, size):
                    untouched.add(_note_text(qweb._render(
                        PE_NOTE_TEMPLATE, {'modules': dict.fromkeys(names, True)})))
        changed = Note
        for note in Note.search([('company_id', 'in', peruvian.ids)]):
            if _note_text(note.note) in untouched and _note_text(note.note) != _note_text(new_note):
                note.write({'name': self.env._('Planilla Perú'), 'note': new_note})
                changed |= note
        return changed
