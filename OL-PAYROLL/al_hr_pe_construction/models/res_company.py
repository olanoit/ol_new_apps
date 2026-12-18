# -*- coding: utf-8 -*-
"""Parámetros del régimen que la norma puede mover.

Van a la compañía y no a constantes en el código por lo mismo que la
tabla salarial: son cifras que cambian por convenio o por ley, y el
cliente debe poder ajustarlas sin esperar una versión del módulo.
"""
from odoo import _, api, fields, models
from odoo.exceptions import ValidationError

#: Conceptos de la base de aportes que traía la fórmula de TREM hasta el
#: paquete 2 de nómina (AC-01): la lista inicial de cada compañía.
TREM_DEFAULT_RULES = (
    'rule_JOR', 'rule_DSO', 'rule_BUC', 'rule_BAE', 'rule_BALTI', 'rule_BAGUA',
    'rule_BCOTA', 'rule_BALTU', 'rule_HE60', 'rule_HE100', 'rule_FER100',
    'rule_AESC',
)


class ResCompany(models.Model):
    _inherit = 'res.company'

    l10n_pe_construction_grat_bonus_rate = fields.Float(
        string='Bonif. extraordinaria sobre gratificación (%)',
        digits=(5, 2), default=9.0,
        help='Ley 30334: la gratificación no aporta a EsSalud y ese 9 % se '
             'entrega al trabajador como bonificación extraordinaria.')
    l10n_pe_construction_school_age = fields.Integer(
        string='Edad tope de la asignación escolar', default=18,
        help='Hasta esta edad el hijo genera asignación escolar.')
    l10n_pe_conafovicer_rate = fields.Float(
        string='CONAFOVICER (%)', digits=(5, 2), default=2.0,
        help='Retención al trabajador para el Comité Nacional de '
             'Administración del Fondo para la Construcción de Viviendas '
             'y Centros Recreacionales (D.L. 21067). Se calcula sobre el '
             'jornal básico más el descanso semanal obligatorio.')
    l10n_pe_construction_essalud_rate = fields.Float(
        string='EsSalud (%)', digits=(5, 2), default=9.0,
        help='Aporte del empleador sobre la remuneración computable.')
    # Las tasas del SCTR viven en al_hr_pe: también las usa la BASE.
    l10n_pe_conafovicer_account = fields.Char(
        string='Cuenta CONAFOVICER (Banco de la Nación)',
        help='Cuenta en la que se deposita la retención, hasta el día 15 '
             'del mes siguiente.')
    l10n_pe_construction_school_age_study = fields.Integer(
        string='Edad tope cursando estudios superiores', default=24,
        help='Prolongación del derecho para el hijo que cursa estudios '
             'técnicos o superiores: hasta los 24 años según el convenio '
             'colectivo vigente (antes 22, y el módulo traía 21).')

    # ------------------------------------------------------------------
    # Paquete 2 de nómina: criterios de cálculo del recibo
    # ------------------------------------------------------------------
    # AC-01. Antes la fórmula de TREM enumeraba los conceptos y la empresa
    # con otro criterio tenía que editarla; la actualización del módulo la
    # restablecía. La lista inicial es la que traía esa fórmula.
    l10n_pe_construction_trem_rule_ids = fields.Many2many(
        'hr.salary.rule', 'l10n_pe_construction_company_trem_rule_rel',
        'company_id', 'rule_id', string='Conceptos de la base de aportes',
        default=lambda self: self._l10n_pe_construction_default_trem_rules(),
        tracking=True,
        help='Conceptos de ingreso de la estructura de construcción civil que '
             'forman la remuneración computable (TREM). Se suman para calcular '
             'ONP, AFP, EsSalud y SCTR.')
    l10n_pe_construction_trem_allowed_rule_ids = fields.Many2many(
        'hr.salary.rule', compute='_compute_l10n_pe_construction_trem_allowed')
    # AC-02. El importe diario sigue viniendo de la tabla salarial; aquí
    # solo se decide cómo se cuentan los días.
    l10n_pe_construction_mobility_days = fields.Selection(
        [('exact', 'Días exactos del tareaje'),
         ('round_up', 'Día parcial cuenta como día completo')],
        string='Días para la movilidad', default='exact', required=True,
        tracking=True,
        help='La movilidad se paga por cada día en que el trabajador asistió '
             'a la obra.')

    @api.model
    def _l10n_pe_construction_default_trem_rules(self):
        rules = self.env['hr.salary.rule']
        for xmlid in TREM_DEFAULT_RULES:
            rules |= self.env.ref('al_hr_pe_construction.%s' % xmlid,
                                  raise_if_not_found=False) or rules.browse()
        return rules

    @api.model
    def _l10n_pe_construction_trem_eligible_rules(self):
        """Reglas de ingreso de la estructura que se calculan antes que TREM,
        incluidas las creadas en la base."""
        trem = self.env.ref('al_hr_pe_construction.rule_TREM', raise_if_not_found=False)
        income = self.env.ref('al_hr_pe.ING', raise_if_not_found=False)
        if not trem or not income:
            return self.env['hr.salary.rule']
        return self.env['hr.salary.rule'].search([
            ('struct_id', '=', trem.struct_id.id),
            ('category_id', 'child_of', income.id),
            ('sequence', '<', trem.sequence),
            ('id', '!=', trem.id),
        ])

    def _compute_l10n_pe_construction_trem_allowed(self):
        allowed = self._l10n_pe_construction_trem_eligible_rules()
        for company in self:
            company.l10n_pe_construction_trem_allowed_rule_ids = allowed

    @api.constrains('l10n_pe_construction_trem_rule_ids')
    def _check_l10n_pe_construction_trem_rules(self):
        allowed = self._l10n_pe_construction_trem_eligible_rules()
        for company in self:
            rules = company.l10n_pe_construction_trem_rule_ids
            if not rules:
                raise ValidationError(_(
                    '«Conceptos de la base de aportes» no puede quedar vacía: '
                    'sin conceptos, ONP, AFP, EsSalud y SCTR se calcularían '
                    'sobre cero. Elija al menos un concepto o pulse '
                    '«Restablecer la lista del módulo».'))
            wrong = rules - allowed
            if allowed and wrong:
                raise ValidationError(_(
                    'Solo las reglas de ingreso de la estructura de '
                    'construcción civil calculadas antes de «Total remuneración '
                    'computable» pueden integrar la base de aportes: %s.',
                    ', '.join(wrong.mapped('code'))))

    def action_l10n_pe_construction_reset_trem_rules(self):
        for company in self:
            company.l10n_pe_construction_trem_rule_ids = \
                self._l10n_pe_construction_default_trem_rules()
        return True

    @api.model
    def _l10n_pe_construction_init_trem_rules(self):
        """Lista inicial en las compañías que aún no la tienen (las que ya
        existían al instalar el campo). Se llama en cada actualización y no
        toca una lista ya configurada."""
        default = self._l10n_pe_construction_default_trem_rules()
        if default:
            for company in self.sudo().with_context(active_test=False).search([]):
                if not company.l10n_pe_construction_trem_rule_ids:
                    company.l10n_pe_construction_trem_rule_ids = default
        return True
