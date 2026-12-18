# -*- coding: utf-8 -*-
"""Reglas salariales que difieren de la versión del módulo (paquete 2 de
nómina, AC-03).

Las fórmulas de las reglas son lógica de los módulos ``al_hr_pe*``. Cuando
alguien las edita en la base, nada lo señalaba y la siguiente actualización
las restablecía sin aviso (los archivos de estructura sin ``noupdate``).

* Cada regla guarda la fórmula y la condición que entregó el módulo la última
  vez que las cargó (``l10n_pe_module_*``). Con eso la lista filtra las que
  difieren y el formulario las compara, sin leer archivos en cada consulta.
* Antes de que una actualización reescriba una regla editada a mano, se
  guarda lo que tenía la base (``l10n_pe_saved_*``) y la regla queda
  «Restablecida por la actualización»; «Volver a aplicar» lo devuelve.
* Al terminar la carga, el administrador de nómina recibe una actividad con
  la lista.

Solo se miran las reglas con identificador externo de un módulo
``al_hr_pe*``: las de otras localizaciones y las creadas en la base quedan
fuera.
"""
import logging
import os

from lxml import etree

from odoo import _, api, fields, models
from odoo.exceptions import AccessError
from odoo.modules import get_manifest
from odoo.tools import SQL, file_open
from odoo.tools.misc import html_escape

from .l10n_pe_rule_formulas import L10N_PE_AUDIT_RULES

_logger = logging.getLogger(__name__)

PE_MODULE_PREFIX = 'al_hr_pe'

#: (campo de la regla, entregado por el módulo, guardado antes de restablecer)
TRACKED_FIELDS = (
    ('amount_python_compute', 'l10n_pe_module_amount_code',
     'l10n_pe_saved_amount_code'),
    ('condition_python', 'l10n_pe_module_condition_code',
     'l10n_pe_saved_condition_code'),
)


def normalize_code(code):
    """Fórmula sin espacios de sobra: la del XML trae sangría y saltos."""
    return '\n'.join(line.rstrip() for line in (code or '').strip().splitlines())


def is_pe_xmlid(xmlid):
    return bool(xmlid) and xmlid.split('.', 1)[0].startswith(PE_MODULE_PREFIX)


class HrSalaryRule(models.Model):
    _name = 'hr.salary.rule'
    # La actividad de «reglas restablecidas» necesita un registro con
    # actividades; el historial de la regla viene con ello.
    _inherit = ['hr.salary.rule', 'mail.thread', 'mail.activity.mixin']
    # Las reglas se eligen por código (BNOC, VAC10…) en las etiquetas de la
    # compañía y en los selectores.
    _rec_names_search = ['name', 'code']

    l10n_pe_module_amount_code = fields.Text(
        string='Fórmula del módulo', readonly=True, copy=False,
        help='Fórmula que entregó el módulo la última vez que cargó la regla.')
    l10n_pe_module_condition_code = fields.Text(
        string='Condición del módulo', readonly=True, copy=False)
    l10n_pe_saved_amount_code = fields.Text(
        string='Fórmula de la base guardada', readonly=True, copy=False,
        help='Fórmula que tenía la base antes de que una actualización la '
             'restableciera.')
    l10n_pe_saved_condition_code = fields.Text(
        string='Condición de la base guardada', readonly=True, copy=False)
    l10n_pe_saved_write_date = fields.Datetime(
        string='Modificada el', readonly=True, copy=False,
        help='Última modificación de la fórmula guardada.')
    l10n_pe_saved_write_uid = fields.Many2one(
        'res.users', string='Modificada por', readonly=True, copy=False)
    l10n_pe_restored_date = fields.Datetime(
        string='Restablecida el', readonly=True, copy=False)
    l10n_pe_restored_notified = fields.Boolean(readonly=True, copy=False)
    l10n_pe_module_state = fields.Selection(
        [('module', 'Igual al módulo'),
         ('differs', 'Difiere del módulo'),
         ('restored', 'Restablecida por la actualización')],
        string='Estado', compute='_compute_l10n_pe_module_state', store=True,
        help='Solo para las reglas de los módulos de nómina peruana.')
    l10n_pe_update_protected = fields.Boolean(
        string='Protegida de actualizaciones',
        compute='_compute_l10n_pe_update_protected',
        search='_search_l10n_pe_update_protected',
        help='Refleja la marca «No actualizable» del identificador externo: '
             'una actualización del módulo no reescribe la regla.')

    @api.depends_context('l10n_pe_rule_code_in_name')
    def _compute_display_name(self):
        """«JOR Jornal básico» donde se eligen reglas por código (etiquetas
        de «Conceptos de la base de aportes»)."""
        super()._compute_display_name()
        if self.env.context.get('l10n_pe_rule_code_in_name'):
            for rule in self:
                if rule.code:
                    rule.display_name = '%s %s' % (rule.code, rule.name)

    # ------------------------------------------------------------------
    # Estado
    # ------------------------------------------------------------------
    def _l10n_pe_differs_from_module(self):
        self.ensure_one()
        return any(
            self[module_field] and normalize_code(self[field]) != self[module_field]
            for field, module_field, _saved in TRACKED_FIELDS)

    @api.depends('amount_python_compute', 'condition_python',
                 'l10n_pe_module_amount_code', 'l10n_pe_module_condition_code',
                 'l10n_pe_restored_date')
    def _compute_l10n_pe_module_state(self):
        for rule in self:
            if not (rule.l10n_pe_module_amount_code
                    or rule.l10n_pe_module_condition_code):
                rule.l10n_pe_module_state = False
            elif rule._l10n_pe_differs_from_module():
                rule.l10n_pe_module_state = 'differs'
            elif rule.l10n_pe_restored_date:
                rule.l10n_pe_module_state = 'restored'
            else:
                rule.l10n_pe_module_state = 'module'

    def _l10n_pe_protected_rule_ids(self):
        # sudo: ir.model.data solo lo lee el administrador; aquí solo se
        # consulta la marca noupdate de las reglas de nómina peruana.
        imd_sudo = self.env['ir.model.data'].sudo()
        return set(imd_sudo.search([
            ('model', '=', self._name), ('module', '=like', PE_MODULE_PREFIX + '%'),
            ('noupdate', '=', True),
        ]).mapped('res_id'))

    def _compute_l10n_pe_update_protected(self):
        protected = self._l10n_pe_protected_rule_ids()
        for rule in self:
            rule.l10n_pe_update_protected = rule.id in protected

    def _search_l10n_pe_update_protected(self, operator, value):
        if operator not in ('=', '!=') or not isinstance(value, bool):
            return NotImplemented
        positive = (operator == '=') == value
        return [('id', 'in' if positive else 'not in',
                 list(self._l10n_pe_protected_rule_ids()))]

    def _l10n_pe_write_keep_audit(self, vals):
        """Escribe datos de control sin cambiar «Última modificación» ni
        «Modificada por»: el aviso y la lista deben decir quién editó la
        fórmula, no cuándo se registró la del módulo."""
        audit = {rule.id: (rule.write_date, rule.write_uid.id) for rule in self}
        self.write(vals)
        self.flush_recordset()
        for rule_id, (write_date, write_uid) in audit.items():
            self.env.cr.execute(SQL(
                "UPDATE hr_salary_rule SET write_date = %s, write_uid = %s WHERE id = %s",
                write_date, write_uid, rule_id))
        self.invalidate_recordset(['write_date', 'write_uid'])

    # ------------------------------------------------------------------
    # Carga de datos: guardar lo editado antes de restablecerlo
    # ------------------------------------------------------------------
    @api.model
    def _load_records(self, data_list, update=False):
        pe_data = [data for data in data_list if is_pe_xmlid(data.get('xml_id'))]
        if update and pe_data:
            self._l10n_pe_save_edited_before_load(pe_data)
        records = super()._load_records(data_list, update=update)
        for data in pe_data:
            rule = data.get('record')
            if not rule:
                continue
            vals = {module_field: normalize_code(data['values'][field])
                    for field, module_field, _saved in TRACKED_FIELDS
                    if field in data['values']}
            if vals and any(rule[key] != value for key, value in vals.items()):
                rule._l10n_pe_write_keep_audit(vals)
        return records

    @api.model
    def _l10n_pe_save_edited_before_load(self, pe_data):
        """Guarda la fórmula de la base de cada regla editada a mano que la
        carga va a reescribir.

        Una regla cuya fórmula es la que el módulo entregó antes no se
        guarda: el cambio es del módulo. Si no se sabe qué entregó (regla
        anterior a este control), cualquier diferencia cuenta como edición:
        guardar de más no hace daño, perderla sí.
        """
        imd_sudo = self.env['ir.model.data'].sudo()
        now = fields.Datetime.now()
        for data in pe_data:
            module, name = data['xml_id'].split('.', 1)
            imd = imd_sudo.search([('module', '=', module), ('name', '=', name),
                                   ('model', '=', self._name)], limit=1)
            if not imd or imd.noupdate:
                continue
            rule = self.browse(imd.res_id).exists()
            if not rule:
                continue
            edited = False
            for field, module_field, _saved in TRACKED_FIELDS:
                if field not in data['values']:
                    continue
                current = normalize_code(rule[field])
                if current == normalize_code(data['values'][field]):
                    continue
                if not rule[module_field] or current != rule[module_field]:
                    edited = True
            if not edited:
                continue
            rule._l10n_pe_write_keep_audit({
                'l10n_pe_saved_amount_code': rule.amount_python_compute,
                'l10n_pe_saved_condition_code': rule.condition_python,
                'l10n_pe_saved_write_date': rule.write_date,
                'l10n_pe_saved_write_uid': rule.write_uid.id,
                'l10n_pe_restored_date': now,
                'l10n_pe_restored_notified': False,
            })
            _logger.warning(
                '%s: la regla %s (%s) tenía una fórmula editada en la base; '
                'la actualización la restablece y la fórmula anterior queda '
                'guardada en la regla.', module, rule.code, data['xml_id'])

    @api.model
    def _l10n_pe_notify_restored_rules(self):
        """Actividad al administrador de nómina con las reglas restablecidas
        por la actualización que aún no se avisaron."""
        rules = self.search([('l10n_pe_restored_date', '!=', False),
                             ('l10n_pe_restored_notified', '=', False)])
        if not rules:
            return True
        group = self.env.ref('hr_payroll.group_hr_payroll_manager',
                             raise_if_not_found=False)
        users = group.all_user_ids.filtered(
            lambda user: user.active and not user.share) if group else False
        if users:
            items = ''.join(
                '<li>%s · %s</li>' % (html_escape(rule.code or ''), html_escape(rule.name))
                for rule in rules)
            note = (
                '<p>%s</p><ul>%s</ul><p>%s</p>' % (
                    html_escape(_('La actualización de los módulos de nómina '
                                  'restableció la fórmula del módulo en estas '
                                  'reglas:')),
                    items,
                    html_escape(_('La fórmula anterior quedó guardada en cada '
                                  'regla: revísela con «Comparar con el módulo» '
                                  'y pulse «Volver a aplicar» si corresponde.'))))
            for user in users:
                rules[:1].activity_schedule(
                    'mail.mail_activity_data_todo',
                    summary=_('Reglas restablecidas por la actualización'),
                    note=note, user_id=user.id)
        rules._l10n_pe_write_keep_audit({'l10n_pe_restored_notified': True})
        return True

    # ------------------------------------------------------------------
    # Fórmulas del módulo en reglas anteriores a este control
    # ------------------------------------------------------------------
    @api.model
    def _l10n_pe_module_formulas_from_files(self, module_names):
        """xmlid -> {campo: fórmula} leídos de los XML de datos de los módulos."""
        result = {}
        for module_name in module_names:
            manifest = get_manifest(module_name) or {}
            for path in manifest.get('data', []):
                if not path.endswith('.xml'):
                    continue
                try:
                    with file_open(os.path.join(module_name, path), 'rb') as handle:
                        tree = etree.parse(handle)
                except (OSError, etree.XMLSyntaxError):
                    continue
                for record in tree.iter('record'):
                    if record.get('model') != self._name or not record.get('id'):
                        continue
                    xmlid = record.get('id')
                    if '.' not in xmlid:
                        xmlid = '%s.%s' % (module_name, xmlid)
                    values = {}
                    for node in record.findall('field'):
                        if node.get('name') in ('amount_python_compute', 'condition_python'):
                            values[node.get('name')] = node.text or ''
                    if values:
                        result[xmlid] = values
        return result

    @api.model
    def _l10n_pe_seed_module_formulas(self):
        """Llena la fórmula del módulo en las reglas que aún no la tienen.

        Las reglas de ``al_hr_pe`` van en ``noupdate`` y nunca se recargan:
        su fórmula vigente es la de la sincronización de la auditoría
        (``L10N_PE_AUDIT_RULES``) o, si no está ahí, la del archivo.
        """
        modules = self.env['ir.module.module'].sudo().search([
            ('name', '=like', PE_MODULE_PREFIX + '%'),
            ('state', 'in', ('installed', 'to upgrade')),
        ]).mapped('name')
        formulas = self._l10n_pe_module_formulas_from_files(modules)
        for xmlid, (_old, new_code) in L10N_PE_AUDIT_RULES.items():
            formulas.setdefault('al_hr_pe.%s' % xmlid, {})[
                'amount_python_compute'] = new_code
        for xmlid, values in formulas.items():
            rule = self.env.ref(xmlid, raise_if_not_found=False)
            if not rule or rule._name != self._name:
                continue
            vals = {module_field: normalize_code(values[field])
                    for field, module_field, _saved in TRACKED_FIELDS
                    if field in values and not rule[module_field]}
            if vals:
                rule._l10n_pe_write_keep_audit(vals)
        return True

    # ------------------------------------------------------------------
    # Acciones
    # ------------------------------------------------------------------
    def action_l10n_pe_compare_with_module(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': _('Comparar con el módulo · %(name)s (%(code)s)',
                      name=self.name, code=self.code),
            'res_model': 'l10n_pe.salary.rule.compare',
            'view_mode': 'form',
            'target': 'new',
            'context': {'default_rule_id': self.id, 'dialog_size': 'extra-large'},
        }

    def action_l10n_pe_reapply_saved_formula(self):
        """Escribe en la regla la fórmula que tenía la base antes de que la
        actualización la restableciera."""
        if not self.env.user.has_group('hr_payroll.group_hr_payroll_manager'):
            raise AccessError(_('Solo el administrador de nómina puede volver '
                                'a aplicar una fórmula guardada.'))
        for rule in self.filtered('l10n_pe_restored_date'):
            vals = {
                'l10n_pe_saved_amount_code': False,
                'l10n_pe_saved_condition_code': False,
                'l10n_pe_saved_write_date': False,
                'l10n_pe_saved_write_uid': False,
                'l10n_pe_restored_date': False,
            }
            if rule.l10n_pe_saved_amount_code:
                vals['amount_python_compute'] = rule.l10n_pe_saved_amount_code
            if rule.l10n_pe_saved_condition_code:
                vals['condition_python'] = rule.l10n_pe_saved_condition_code
            rule.write(vals)
            rule.message_post(body=_('Fórmula de la base vuelta a aplicar.'))
        return True
