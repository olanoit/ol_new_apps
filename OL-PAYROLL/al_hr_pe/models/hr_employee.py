# -*- coding: utf-8 -*-
from odoo import _, api, fields, models
from odoo.exceptions import ValidationError


class HrEmployee(models.Model):
    _inherit = 'hr.employee'

    # Regla de Odoo (docstring de hr.employee): todo campo que solo exista en
    # `hr.employee` y no en `hr.employee.public` lleva
    # `groups="hr.group_hr_user"`. Sin eso entra en la precarga automática y
    # cualquier lectura de un empleado por un usuario sin permiso de Recursos
    # Humanos termina en «los campos … no están disponibles para los perfiles
    # públicos de los empleados» (rompe, por ejemplo, la apertura del TPV).

    # PLAME exige el nombre descompuesto y en orden Apellidos + Nombres;
    # los reportes leen employee.name, así que se mantiene sincronizado.
    names = fields.Char(string='Nombres', groups='hr.group_hr_user')
    last_name = fields.Char(string='Apellido paterno', groups='hr.group_hr_user')
    m_last_name = fields.Char(string='Apellido materno', groups='hr.group_hr_user')
    condition = fields.Selection(
        [('domiciled', 'Domiciliado'), ('not_domiciled', 'No domiciliado')],
        string='Condición', default='domiciled',
        help='Condición de domicilio fiscal (afecta la retención de 5ta).',
        groups='hr.group_hr_user')
    # Tipo de documento: nativo latam (con códigos SUNAT/AFP añadidos por
    # este módulo); el número va en el campo nativo identification_id.
    l10n_latam_identification_type_id = fields.Many2one(
        'l10n_latam.identification.type', string='Tipo de documento',
        domain="[('country_id.code', '=', 'PE')]",
        groups='hr.group_hr_user')
    cts_bank_account_id = fields.Many2one(
        'res.partner.bank', string='Cuenta CTS',
        domain="[('partner_id', '=', work_contact_id)]",
        help='Cuenta de depósito de CTS; en Perú suele ser un banco '
             'distinto al de haberes.',
        groups='hr.group_hr_user')
    # Derechohabientes: su ACL es solo de nómina (l10n_pe.hr.dependent), así
    # que el grupo del campo también. Con hr.group_hr_user, un oficial de
    # RR. HH. sin nómina recibía un error de acceso al abrir la ficha.
    l10n_pe_dependent_ids = fields.One2many(
        'l10n_pe.hr.dependent', 'employee_id', string='Derechohabientes',
        groups='hr_payroll.group_hr_payroll_user')
    l10n_pe_dependent_count = fields.Integer(
        string='N° de derechohabientes',
        compute='_compute_l10n_pe_dependent_count',
        groups='hr_payroll.group_hr_payroll_user')

    @api.depends('l10n_pe_dependent_ids.date_end')
    def _compute_l10n_pe_dependent_count(self):
        today = fields.Date.context_today(self)
        for employee in self:
            employee.l10n_pe_dependent_count = len(
                employee.l10n_pe_dependent_ids.filtered(
                    lambda d: not d.date_end or d.date_end >= today))

    def _l10n_pe_has_family_allowance(self, on_date=None):
        """¿Corresponde asignación familiar (Ley 25129) en esa fecha?

        Si el trabajador tiene derechohabientes cargados, manda el dato
        real: hijos menores de 18, o de hasta 24 que cursen estudios
        superiores. Si todavía no se han cargado, se conserva el criterio
        anterior (el campo nativo ``children``) para no dejar sin
        asignación a quien la venía cobrando.
        """
        self.ensure_one()
        on_date = on_date or fields.Date.context_today(self)
        # sudo: el cálculo de la boleta lo dispara también quien no tiene
        # ACL sobre l10n_pe.hr.dependent (p. ej. un oficial de RR. HH. sin
        # nómina al crear la boleta); solo se lee el derecho, no se expone.
        dependents_sudo = self.sudo().l10n_pe_dependent_ids
        if dependents_sudo:
            return any(dependent._is_family_allowance_source(on_date)
                       for dependent in dependents_sudo)
        return bool(self.children)

    def action_open_l10n_pe_dependents(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': _('Derechohabientes de %s', self.display_name),
            'res_model': 'l10n_pe.hr.dependent',
            'view_mode': 'list,form',
            'domain': [('employee_id', '=', self.id)],
            'context': {'default_employee_id': self.id},
        }

    # identification_id vive en hr.version en v19 (en el empleado es
    # related sin columna), así que la unicidad no puede ser SQL.
    @api.constrains('identification_id',
                    'l10n_latam_identification_type_id', 'company_id')
    def _check_identification_uniq(self):
        for employee in self.filtered('identification_id'):
            duplicate = self.with_context(active_test=False).search_count([
                ('id', '!=', employee.id),
                ('company_id', '=', employee.company_id.id),
                ('l10n_latam_identification_type_id', '=',
                 employee.l10n_latam_identification_type_id.id),
                ('identification_id', '=', employee.identification_id),
            ], limit=1)
            if duplicate:
                raise ValidationError(self.env._(
                    'Ya existe un empleado con ese tipo y número de '
                    'documento en la compañía.'))

    def _l10n_pe_sync_work_contact_document(self):
        """Copia el documento del trabajador a su contacto de trabajo.

        Los pagos de planilla (archivo del banco, comprobante de pago) y los
        libros identifican al beneficiario por el documento del contacto, que
        Odoo crea solo con el nombre. Solo se toca un contacto que no
        comparte otro trabajador.
        """
        for employee in self:
            contact = employee.work_contact_id
            doc_type = employee.l10n_latam_identification_type_id
            # Sin tipo de documento no se copia: el contacto nace con el tipo
            # por defecto (RUC) y un DNI no pasaría su validación.
            if not contact or not employee.identification_id or not doc_type \
                    or len(contact.employee_ids) > 1:
                continue
            vals = {}
            if contact.l10n_latam_identification_type_id != doc_type:
                vals['l10n_latam_identification_type_id'] = doc_type.id
            if contact.vat != employee.identification_id:
                vals['vat'] = employee.identification_id
            if vals:
                # sudo: un oficial de RR. HH. puede no tener escritura sobre
                # contactos; solo se copian el tipo y el número de documento.
                contact_sudo = contact.sudo()
                contact_sudo.write(vals)

    def _l10n_pe_full_name(self):
        self.ensure_one()
        return ' '.join(part for part in (
            (self.last_name or '').strip(),
            (self.m_last_name or '').strip(),
            (self.names or '').strip()) if part)

    @api.onchange('names', 'last_name', 'm_last_name')
    def _onchange_l10n_pe_full_name(self):
        for employee in self:
            if employee.names or employee.last_name or employee.m_last_name:
                employee.name = employee._l10n_pe_full_name()

    @api.model_create_multi
    def create(self, vals_list):
        # Los importadores pasan solo los campos descompuestos: recomponer
        # también fuera de la UI (el onchange no corre en create/write).
        for vals in vals_list:
            if not vals.get('name') and (
                    vals.get('names') or vals.get('last_name')):
                vals['name'] = ' '.join(part for part in (
                    (vals.get('last_name') or '').strip(),
                    (vals.get('m_last_name') or '').strip(),
                    (vals.get('names') or '').strip()) if part)
        employees = super().create(vals_list)
        employees._l10n_pe_sync_work_contact_document()
        return employees

    def _l10n_pe_sync_cts_account_partner(self):
        """La cuenta CTS sigue al contacto de trabajo, como Odoo hace con
        las cuentas de sueldo al cambiarlo (p. ej., al darle un usuario al
        trabajador). Si se queda en el contacto anterior, el pago de la CTS
        no la encuentra. Igual que en Odoo, la cuenta movida pierde la
        validación para pagos y hay que volver a validarla."""
        for employee in self:
            account = employee.cts_bank_account_id
            contact = employee.work_contact_id
            if not account or not contact or account.partner_id == contact:
                continue
            # sudo: mismo criterio que hr.employee.write nativo, que mueve las
            # cuentas de sueldo con sudo; quien cambia el contacto de trabajo
            # no siempre puede escribir en las cuentas bancarias.
            account_sudo = account.sudo()
            if account_sudo.allow_out_payment:
                account_sudo.allow_out_payment = False
            account_sudo.partner_id = contact

    def write(self, vals):
        res = super().write(vals)
        if 'work_contact_id' in vals:
            self._l10n_pe_sync_cts_account_partner()
        if any(f in vals for f in ('identification_id', 'work_contact_id',
                                   'l10n_latam_identification_type_id')):
            self._l10n_pe_sync_work_contact_document()
        if any(f in vals for f in ('names', 'last_name', 'm_last_name')) \
                and 'name' not in vals:
            for employee in self:
                full = employee._l10n_pe_full_name()
                if full:
                    super(HrEmployee, employee).write({'name': full})
        return res


class L10nLatamIdentificationType(models.Model):
    _inherit = 'l10n_latam.identification.type'

    # Cierra la migración diferida F2-2 del refactor v18: los códigos
    # SUNAT (PLAME) y AFP (AFPNet) del tipo de documento se cuelgan del
    # catálogo latam nativo en vez del modelo propio hr.type.document.
    l10n_pe_hr_sunat_code = fields.Char(
        string='Código SUNAT (planillas)',
        help='Código del tipo de documento en la planilla electrónica '
             'PLAME.')
    l10n_pe_hr_afp_code = fields.Char(
        string='Código AFP',
        help='Código del tipo de documento en AFPNet.')
