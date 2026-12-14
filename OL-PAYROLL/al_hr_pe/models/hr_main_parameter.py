# -*- coding: utf-8 -*-
from calendar import monthrange

from odoo import api, fields, models
from odoo.exceptions import UserError


# Valores por defecto de la pestaña Boleta: conceptos y categorías propios de
# al_hr_pe. Así la boleta y la PLAME funcionan recién instalado el módulo; lo
# configurado en los parámetros manda.
L10N_PE_VOUCHER_DEFAULTS = {
    'wd_dlab': ['al_hr_pe.wd_DLAB', 'al_hr_pe.wd_DOM'],
    'wd_dnlab': ['al_hr_pe.wd_FAL'],
    'wd_dsub': ['al_hr_pe.wd_SENF', 'al_hr_pe.wd_SMAR'],
    'wd_ext': ['al_hr_pe.wd_HE25', 'al_hr_pe.wd_HE35', 'al_hr_pe.wd_HE100'],
    'wd_dvac': ['al_hr_pe.wd_DVAC'],
    'income_categories': ['al_hr_pe.ING'],
    'discounts_categories': ['al_hr_pe.DES_NET'],
    'contributions_categories': ['al_hr_pe.APOR_TRA'],
    'contributions_emp_categories': ['al_hr_pe.APOR_EMP'],
}


class HrMainParameter(models.Model):
    """Parámetros principales de la planilla, uno por compañía.

    Cambios vs v18: sin ``dir_create_file`` (los exportadores generan
    ``ir.attachment``, no ficheros en disco — plan §6.5); las referencias
    a reglas salariales son opcionales hasta la Fase 2 (los métodos
    ``check_*`` validan lo que cada flujo necesita); la asignación
    familiar se calcula del RMV (10 %), nunca hardcodeada (plan §7.3).
    """
    _name = 'hr.main.parameter'
    _description = 'Parámetros Principales de Nómina'
    _inherit = ['mail.thread', 'mail.activity.mixin']
    _check_company_auto = True

    name = fields.Char(string='Nombre', default='Parámetros Principales')
    company_id = fields.Many2one(
        'res.company', string='Compañía', required=True, index=True,
        default=lambda self: self.env.company)
    # SCTR: se guardan en la compañía (también los usa construcción) y
    # se editan desde aquí.
    l10n_pe_sctr_health_rate = fields.Float(
        related='company_id.l10n_pe_sctr_health_rate', readonly=False)
    l10n_pe_sctr_pension_rate = fields.Float(
        related='company_id.l10n_pe_sctr_pension_rate', readonly=False)
    l10n_pe_sctr_health_entity = fields.Selection(
        related='company_id.l10n_pe_sctr_health_entity', readonly=False)
    l10n_pe_sctr_pension_entity = fields.Selection(
        related='company_id.l10n_pe_sctr_pension_entity', readonly=False)
    rmv = fields.Float(
        string='R.M.V.', default=1230.0,
        help='Respaldo: la boleta toma la RMV de la tabla «RMV» vigente al '
             'cierre de su periodo (S/ 1 230 desde el 01/10/2026, D.S. '
             '015-2026-TR); este valor solo se usa si la tabla no cubre la '
             'fecha.', tracking=True)
    family_allowance = fields.Float(
        string='Asignación familiar', compute='_compute_family_allowance',
        help='10 % de la RMV (Ley 25129).')
    reprentante_legal_id = fields.Many2one(
        'res.partner', string='Representante legal', tracking=True)
    signature = fields.Binary(string='Firma del empleador')

    # --- Referencias a reglas salariales (se pueblan en Fase 2) ---
    # Sin check_company: hr.salary.rule no tiene company_id en v19 (la
    # regla vive en la estructura); la Fase 2 decidirá si añadirlo como
    # hacía v18 o filtrar por estructura.
    net_to_pay_sr_id = fields.Many2one(
        'hr.salary.rule', string='R.S. Neto a pagar', tracking=True)
    insurable_remuneration = fields.Many2one(
        'hr.salary.rule', string='R.S. Ingresos afectos AFP', tracking=True)

    # --- Clasificación de work entry types por categoría PLAME ---
    wd_dlab = fields.Many2many(
        'hr.work.entry.type', 'wd_dlab_main_parameter_rel',
        'main_parameter_id', 'wd_id', string='W.D. días laborados')
    wd_dnlab = fields.Many2many(
        'hr.work.entry.type', 'wd_dnlab_main_parameter_rel',
        'main_parameter_id', 'wd_id', string='W.D. días no laborados')
    wd_dsub = fields.Many2many(
        'hr.work.entry.type', 'wd_dsub_main_parameter_rel',
        'main_parameter_id', 'wd_id', string='W.D. días subsidiados')
    wd_ext = fields.Many2many(
        'hr.work.entry.type', 'wd_dext_main_parameter_rel',
        'main_parameter_id', 'wd_id', string='W.D. sobretiempo')
    wd_dvac = fields.Many2many(
        'hr.work.entry.type', 'wd_dvac_main_parameter_rel',
        'main_parameter_id', 'wd_id', string='W.D. ausencias')

    # --- Clasificación de categorías de reglas para la boleta ---
    income_categories = fields.Many2many(
        'hr.salary.rule.category', 'src_income_main_parameter_rel',
        'main_parameter_id', 'src_id', string='Categorías de ingresos')
    discounts_categories = fields.Many2many(
        'hr.salary.rule.category', 'src_discounts_main_parameter_rel',
        'main_parameter_id', 'src_id', string='Categorías de descuentos')
    contributions_categories = fields.Many2many(
        'hr.salary.rule.category', 'src_contributions_main_parameter_rel',
        'main_parameter_id', 'src_id',
        string='Categorías aportes del trabajador')
    contributions_emp_categories = fields.Many2many(
        'hr.salary.rule.category', 'src_contributions_emp_main_parameter_rel',
        'main_parameter_id', 'src_id',
        string='Categorías aportes del empleador')

    _unique_company = models.Constraint(
        'UNIQUE(company_id)',
        'Sólo puede existir un registro de Parámetros Principales por '
        'compañía.')

    @api.depends('rmv')
    def _compute_family_allowance(self):
        for param in self:
            param.family_allowance = param.rmv * 0.10

    def _l10n_pe_family_allowance_at(self, on_date):
        """Asignación familiar (10 % de la RMV, Ley 25129) vigente a
        ``on_date``; la RMV del parámetro solo si la tabla no la cubre."""
        self.ensure_one()
        rmv = self.env['hr.rule.parameter']._l10n_pe_get_rmv(on_date) or self.rmv
        return round(rmv * 0.10, 2)

    @api.model
    def get_main_parameter(self, company=None):
        """Configuración principal de la compañía (una por compañía).

        Si aún no existe se crea con los valores por defecto: así ningún
        flujo se corta con «no se han creado los parámetros» y Ajustes ▸
        Nómina ▸ Perú siempre tiene dónde guardar.
        """
        company = company or self.env.company
        param = self.search([('company_id', '=', company.id)], limit=1)
        if not param:
            # sudo(): crear la configuración de la compañía es parte de
            # leerla; el usuario de nómina que la necesita no siempre
            # tiene permiso de creación sobre el modelo.
            param_sudo = self.sudo().create({'company_id': company.id})
            param = self.browse(param_sudo.id)
        return param

    @api.model
    def action_open_main_parameter(self):
        """Abre la configuración principal de la compañía activa (sin lista:
        hay una por compañía)."""
        param = self.get_main_parameter(self.env.company)
        return {
            'type': 'ir.actions.act_window',
            'name': self.env._('Configuración principal'),
            'res_model': self._name,
            'res_id': param.id,
            'view_mode': 'form',
            'target': 'current',
        }

    def _l10n_pe_ordinary_hour_types(self):
        """Tipos cuyas horas son «horas ordinarias» en la PLAME y la boleta:
        los días laborados sin el descanso semanal ni los feriados.

        La ayuda del PDT 601 (SUNAT) cuenta esos días en «días
        efectivamente laborados», pero en horas ordinarias pide las
        laboradas; el MTPE (preguntas frecuentes de la planilla
        electrónica) precisa: las que el trabajador efectivamente trabajó.
        El feriado llega como DOM con las horas del calendario, así que
        hay que dejarlo fuera.
        """
        types = self._l10n_pe_voucher_value('wd_dlab')
        rest = self.env.ref('al_hr_pe.wd_DOM', raise_if_not_found=False)
        return types.filtered(lambda t: t.code != rest.code) if rest else types

    def _l10n_pe_voucher_value(self, field_name):
        """Lo configurado en ``field_name`` (pestaña Boleta) o, si está
        vacío, los conceptos o categorías de al_hr_pe. Punto de extensión:
        un régimen añade los suyos (construcción, extras al 60 %)."""
        self.ensure_one()
        value = self[field_name]
        if value:
            return value
        for xmlid in L10N_PE_VOUCHER_DEFAULTS.get(field_name, []):
            record = self.env.ref(xmlid, raise_if_not_found=False)
            if record:
                value |= record
        return value

    def check_voucher_values(self):
        self.ensure_one()
        if not all(self._l10n_pe_voucher_value(name)
                   for name in L10N_PE_VOUCHER_DEFAULTS):
            raise UserError(self.env._(
                'Faltan configuraciones en la pestaña Boleta de los '
                'Parámetros Principales.'))

    # ------------------------------------------------------------------
    # Helpers de cálculo peruano (mes comercial de 30 días — SUNAT)
    # ------------------------------------------------------------------
    @api.model
    def get_month_name(self, month):
        return ['Enero', 'Febrero', 'Marzo', 'Abril', 'Mayo', 'Junio',
                'Julio', 'Agosto', 'Septiembre', 'Octubre', 'Noviembre',
                'Diciembre'][month - 1]

    @api.model
    def get_months_of_30_days(self, days, months):
        """Normaliza: cada 30 días acumulados suman un mes."""
        while days >= 30:
            days -= 30
            months += 1
        return days, months

    @api.model
    def diff_months(self, date_from, date_to):
        return (date_to.year - date_from.year) * 12 \
            + date_to.month - date_from.month

    @api.model
    def get_months_days_difference(self, date_from, date_to):
        """(días, meses) entre dos fechas con la convención del mes
        comercial: meses calendario completos + días sueltos de los
        extremos, normalizando 30 días → 1 mes. Portado idéntico de v18
        (base de CTS/grati/vacaciones — no alterar sin fixture).

        Dentro de un mismo mes los días se cuentan inclusive y van en la
        posición de días (v18 los devolvía como MESES: 10→25 de marzo
        daba 15 meses); el mes entero cuenta como un mes."""
        if (date_from.year, date_from.month) == (date_to.year, date_to.month):
            last_day = monthrange(date_to.year, date_to.month)[1]
            if date_from.day == 1 and date_to.day == last_day:
                return 0, 1
            return self.get_months_of_30_days(
                date_to.day - date_from.day + 1, 0)
        days = 0
        months = (date_to.year - date_from.year) * 12 \
            + (date_to.month - date_from.month - 1)
        if date_from.day == 1:
            months += 1
        else:
            last_day = monthrange(date_from.year, date_from.month)[1]
            days += last_day - date_from.day + 1
        last_day = monthrange(date_to.year, date_to.month)[1]
        if date_to.day == last_day:
            months += 1
        else:
            days += date_to.day
        if days >= 30:
            return self.get_months_of_30_days(days, months)
        return days, months

    # ------------------------------------------------------------------
    # Importe en letras (boletas y actas)
    # ------------------------------------------------------------------
    UNIDADES = (
        '', 'UN ', 'DOS ', 'TRES ', 'CUATRO ', 'CINCO ', 'SEIS ', 'SIETE ',
        'OCHO ', 'NUEVE ', 'DIEZ ', 'ONCE ', 'DOCE ', 'TRECE ', 'CATORCE ',
        'QUINCE ', 'DIECISEIS ', 'DIECISIETE ', 'DIECIOCHO ', 'DIECINUEVE ',
        'VEINTE ')
    DECENAS = ('VEINTI', 'TREINTA ', 'CUARENTA ', 'CINCUENTA ', 'SESENTA ',
               'SETENTA ', 'OCHENTA ', 'NOVENTA ', 'CIEN ')
    CENTENAS = ('CIENTO ', 'DOSCIENTOS ', 'TRESCIENTOS ', 'CUATROCIENTOS ',
                'QUINIENTOS ', 'SEISCIENTOS ', 'SETECIENTOS ', 'OCHOCIENTOS ',
                'NOVECIENTOS ')

    @api.model
    def _convert_group(self, n):
        output = ''
        if n == '100':
            output = 'CIEN '
        elif n[0] != '0':
            output = self.CENTENAS[int(n[0]) - 1]
        k = int(n[1:])
        if k <= 20:
            output += self.UNIDADES[k]
        elif k > 30 and n[2] != '0':
            output += '%sY %s' % (self.DECENAS[int(n[1]) - 2],
                                  self.UNIDADES[int(n[2])])
        else:
            output += '%s%s' % (self.DECENAS[int(n[1]) - 2],
                                self.UNIDADES[int(n[2])])
        return output

    @api.model
    def number_to_letter(self, number):
        """Importe en letras estilo boleta: «MIL CIENTO TREINTA CON
        50/100». Portado de v18 (sin la tabla de monedas muerta)."""
        entero, decimales = ('%.2f' % round(float(number), 2)).split('.')
        number = int(entero)
        if not 0 <= number < 999999999:
            raise UserError(self.env._(
                'No es posible convertir %(number)s a letras.',
                number=number))
        converted = ''
        number_str = str(number).zfill(9)
        millones, miles, cientos = \
            number_str[:3], number_str[3:6], number_str[6:]
        if millones == '001':
            converted += 'UN MILLON '
        elif int(millones) > 0:
            converted += '%sMILLONES ' % self._convert_group(millones)
        if miles == '001':
            converted += 'UN MIL '
        elif int(miles) > 0:
            converted += '%sMIL ' % self._convert_group(miles)
        if int(cientos) > 0:
            units = self._convert_group(cientos).rstrip()
            # «UN» solo va delante de MIL o MILLONES; al final del número
            # es «UNO»: SETENTA Y UNO CON 60/100.
            converted += '%s ' % (units + 'O' if units.endswith('UN') else units)
        if number == 0:
            converted += 'CERO '
        converted += 'CON %s/100' % decimales
        return ' '.join(converted.upper().split())
