# -*- coding: utf-8 -*-
"""Paquete 21 de CREVAL, CR-164: el código de la obra que nace de una venta sale
de un formato de la compañía: orden de venta, año y abreviatura del cliente."""
import re

from odoo import api, fields, models
from odoo.exceptions import ValidationError

DEFAULT_FORMAT = 'SO{venta}-{aa}-{cliente}'
VARIABLES = ('venta', 'aa', 'aaaa', 'cliente')
#: Lo que falta para completar el código, en la cotización.
MISSING = '?'
_VARIABLE = re.compile(r'\{([^{}]*)\}')
_ABBREVIATION = re.compile(r'[A-Z0-9]{1,10}')


def format_code(template, values):
    """El formato con sus variables reemplazadas."""
    return _VARIABLE.sub(lambda match: str(values.get(match.group(1), match.group(0))),
                         template or '')


def sale_number(name):
    """La última parte numérica del número de la orden, sin ceros a la
    izquierda: «S00054» → «54»."""
    parts = re.findall(r'\d+', name or '')
    return (parts[-1].lstrip('0') or '0') if parts else ''


class ResCompany(models.Model):
    _inherit = 'res.company'

    construction_code_auto = fields.Boolean(
        string='Código de obra automático',
        help='La obra que nace de una venta recibe su código con el formato de la compañía; no '
             'se escribe en la «Referencia del cliente».')
    construction_code_format = fields.Char(
        string='Formato del código de obra', default=DEFAULT_FORMAT)

    @api.constrains('construction_code_auto', 'construction_code_format')
    def _check_construction_code_format(self):
        for company in self:
            template = company.construction_code_format or ''
            if not template and not company.construction_code_auto:
                continue
            problems = company._construction_code_format_problems(template)
            if problems:
                raise ValidationError('\n'.join(
                    [self.env._('El formato del código de obra no se puede guardar:')]
                    + ['• %s' % problem for problem in problems]))

    @api.model
    def _construction_code_format_problems(self, template):
        problems = []
        names = _VARIABLE.findall(template)
        if 'venta' not in names:
            problems.append(self.env._(
                'Falta {venta}: el número de la venta hace único el código.'))
        problems += [self.env._('La variable {%s} no existe.', name)
                     for name in dict.fromkeys(names) if name not in VARIABLES]
        if re.search(r'\s', template):
            problems.append(self.env._('No lleva espacios.'))
        if re.search(r'[{}]', _VARIABLE.sub('', template)):
            problems.append(self.env._('Hay una llave sin su pareja.'))
        return problems

    def _construction_site_today(self):
        """El día de hoy en la zona horaria de la compañía."""
        self.ensure_one()
        return fields.Datetime.context_timestamp(
            self.with_context(tz=self._construction_site_tz().zone), fields.Datetime.now()).date()


class ResConfigSettings(models.TransientModel):
    _inherit = 'res.config.settings'

    construction_code_auto = fields.Boolean(
        related='company_id.construction_code_auto', readonly=False)
    construction_code_format = fields.Char(
        related='company_id.construction_code_format', readonly=False)
    construction_code_example = fields.Char(
        string='Ejemplo', compute='_compute_construction_code_example')

    @api.depends('construction_code_format', 'company_id')
    def _compute_construction_code_example(self):
        for settings in self:
            template = settings.construction_code_format or ''
            problems = settings.company_id._construction_code_format_problems(template)
            year = settings.company_id._construction_site_today().year
            settings.construction_code_example = ' '.join(problems) or format_code(template, {
                'venta': '54', 'aa': '%02d' % (year % 100), 'aaaa': year, 'cliente': 'BCP'})


class ResPartner(models.Model):
    _inherit = 'res.partner'

    construction_abbreviation = fields.Char(
        string='Abreviatura', size=10, copy=False,
        help='Hasta 10 letras o números, sin espacios, signos ni tildes. Va en el código de las '
             'obras de este cliente y vale para todos sus contactos y direcciones.')

    @api.model
    def _construction_clean_abbreviation(self, value):
        """La abreviatura en mayúsculas y sin espacios a los lados, o el aviso
        de por qué no sirve."""
        value = (value or '').strip().upper()
        if value and not _ABBREVIATION.fullmatch(value):
            raise ValidationError(self.env._(
                'La Abreviatura «%s» no sirve: use hasta 10 letras o números, sin espacios, '
                'signos ni tildes.', value))
        return value or False

    @api.onchange('construction_abbreviation')
    def _onchange_construction_abbreviation(self):
        if self.construction_abbreviation:
            self.construction_abbreviation = self.construction_abbreviation.strip().upper()

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get('construction_abbreviation'):
                vals['construction_abbreviation'] = self._construction_clean_abbreviation(
                    vals['construction_abbreviation'])
        return super().create(vals_list)

    def write(self, vals):
        if vals.get('construction_abbreviation'):
            vals = dict(vals, construction_abbreviation=self._construction_clean_abbreviation(
                vals['construction_abbreviation']))
        return super().write(vals)


class SaleOrder(models.Model):
    _inherit = 'sale.order'

    construction_site_code_fixed = fields.Char(
        string='Código de obra fijado', copy=False, readonly=True,
        help='El código que tomó la obra al confirmar la venta.')
    construction_site_code = fields.Char(
        string='Código de obra', compute='_compute_construction_site_code', compute_sudo=True,
        help='Se fija al confirmar la venta.')
    construction_site_code_shown = fields.Boolean(
        compute='_compute_construction_site_code', compute_sudo=True)
    construction_abbreviation_missing = fields.Boolean(
        compute='_compute_construction_abbreviation', compute_sudo=True)
    construction_client_abbreviation = fields.Char(
        string='Abreviatura del cliente', size=10,
        compute='_compute_construction_abbreviation', compute_sudo=True,
        inverse='_inverse_construction_client_abbreviation',
        help='Se guarda en el contacto y sirve para sus próximas obras.')
    construction_ref_placeholder = fields.Char(compute='_compute_construction_ref_placeholder')

    @api.depends('company_id.construction_code_auto')
    def _compute_construction_ref_placeholder(self):
        for order in self:
            order.construction_ref_placeholder = '' if order.company_id.construction_code_auto \
                else self.env._('Código de obra, p. ej. ROOFG-04-25')

    @api.depends('partner_id.commercial_partner_id.construction_abbreviation')
    def _compute_construction_abbreviation(self):
        for order in self:
            value = order.partner_id.commercial_partner_id.construction_abbreviation
            order.construction_client_abbreviation = value
            order.construction_abbreviation_missing = bool(order.partner_id) and not value

    def _inverse_construction_client_abbreviation(self):
        """Quien cotiza llena la abreviatura que falta aunque no pueda
        modificar contactos; una ya escrita se corrige en el contacto."""
        for order in self:
            value = self.env['res.partner']._construction_clean_abbreviation(
                order.construction_client_abbreviation)
            # sudo: el permiso alcanza solo a este campo y solo si está vacío.
            client_sudo = order.partner_id.commercial_partner_id.sudo()
            if value and client_sudo and not client_sudo.construction_abbreviation:
                client_sudo.construction_abbreviation = value

    def _construction_uses_abbreviation(self):
        self.ensure_one()
        return '{cliente}' in (self.company_id.construction_code_format or '')

    def _construction_build_site_code(self):
        """El código con el formato de la compañía y el año de hoy; lo que
        falta sale como «?»."""
        self.ensure_one()
        year = self.company_id._construction_site_today().year
        # La del contacto manda; la escrita en la cotización solo la completa.
        client = self.partner_id.commercial_partner_id.construction_abbreviation \
            or (self.construction_client_abbreviation or '').strip().upper()
        return format_code(self.company_id.construction_code_format or DEFAULT_FORMAT, {
            'venta': sale_number(self.name) or MISSING, 'aa': '%02d' % (year % 100),
            'aaaa': year, 'cliente': client or MISSING})

    @api.depends('name', 'project_id', 'order_line.product_id', 'order_line.display_type',
                 'construction_site_code_fixed', 'construction_client_abbreviation',
                 'company_id.construction_code_auto', 'company_id.construction_code_format')
    def _compute_construction_site_code(self):
        for order in self:
            code = False
            if order.company_id.construction_code_auto:
                site = order._construction_linked_site()
                if site:
                    code = site._construction_own_code() or order.construction_site_code_fixed
                elif order._construction_creates_site():
                    code = order._construction_build_site_code()
            order.construction_site_code = code
            order.construction_site_code_shown = bool(code)

    def _construction_code_for_site(self):
        """El código de la obra de esta venta: el automático de la compañía o,
        con el interruptor apagado, la «Referencia del cliente». Es el dato que
        leen la obra que nace y las hojas."""
        self.ensure_one()
        if not self.company_id.construction_code_auto:
            return (self.client_order_ref or '').strip()
        code = self.sudo().construction_site_code or ''
        return '' if MISSING in code else code

    def _construction_new_site_code(self):
        """El código con el que nace la obra: el fijado al confirmar o, con el
        interruptor apagado, la referencia."""
        self.ensure_one()
        return self.construction_site_code_fixed or '' \
            if self.company_id.construction_code_auto else (self.client_order_ref or '').strip()

    def _construction_fix_site_code(self):
        """Al confirmar: el código con el año de ese día queda en la venta. Una
        venta que ya tiene su obra conserva el suyo."""
        for order in self:
            if order.company_id.construction_code_auto and order._construction_creates_site():
                order.construction_site_code_fixed = order._construction_code_for_site()
