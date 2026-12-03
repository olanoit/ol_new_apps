# -*- coding: utf-8 -*-
"""Parámetros del asiento contable de planilla por lote.

Portado de ``hr_payslip_run_move/models/hr_main_parameter.py`` (v18).
Cambios v19:

* ``type_doc_pla`` (l10n_latam.document.type) NO se porta: en v18 solo
  se validaba su existencia en el wizard pero nunca se escribía en el
  asiento (las líneas que lo usaban estaban comentadas).
* Se añade ``detail_analytic``: interruptor por compañía que decide si
  las líneas del asiento de lote llevan ``analytic_distribution`` JSON
  nativo (regla salarial o ``hr.version``). Sustituye al par de módulos
  v18 ``hr_payslip_run_move`` / ``hr_payslip_run_move_analytic`` (se
  instalaba uno u otro según la compañía).
* Se añade ``afp_rule_ids``: en v18 los códigos de aportes AFP estaban
  hardcodeados en el SQL (``COMFI/COMMIX/SEGI/A_JUB``); por convención
  del proyecto ahora son configurables.
"""
from odoo import api, fields, models
from odoo.exceptions import UserError


class HrMainParameter(models.Model):
    _inherit = 'hr.main.parameter'

    # --- Asiento de planilla por lote ---
    move_journal_id = fields.Many2one(
        'account.journal', string='Diario del asiento de planilla',
        check_company=True,
        help='Diario en el que se registra el asiento único del lote de '
             'planilla. El flujo nativo por boleta usa el diario de la '
             'estructura salarial; este diario solo aplica al asiento '
             'de lote peruano.')
    move_batch_only = fields.Boolean(
        string='Contabilizar solo por lote', default=False,
        help='La planilla se contabiliza únicamente con el asiento del lote: '
             'validar boletas de estructuras peruanas no genera el asiento estándar de Odoo. Las '
             'estructuras salariales peruanas sin diario de salarios reciben '
             'el de este asiento. Al desactivarlo, validar boletas vuelve a '
             'generar el asiento estándar si la estructura tiene diario.')
    move_partner_id = fields.Many2one(
        'res.partner', string='Partner para planillas',
        check_company=True,
        help='Contacto por defecto de las líneas del asiento de lote '
             '(típicamente un partner interno "Planillas").')
    detail_analytic = fields.Boolean(
        string='Asiento de lote con analítica', default=False,
        help='Si está activo, las líneas del asiento de lote llevan la '
             'distribución analítica nativa (JSON) tomada de la regla '
             'salarial o, en su defecto, de la ficha del trabajador '
             '(hr.version). Apagado: comportamiento contable puro sin '
             'analítica (v18: módulo sin sufijo _analytic).')
    move_split_by_cost_center = fields.Boolean(
        string='Una línea de gasto por centro de costo', default=False,
        help='El gasto de cada regla se desdobla en una línea por centro de '
             'costo en lugar de una línea con varios porcentajes. Requiere el '
             'asiento con analítica.')
    move_require_cost_center = fields.Boolean(
        string='Exigir centro de costo', default=False,
        help='No se genera el asiento con analítica si algún trabajador tiene '
             'gasto sin centro de costo (regla, tareaje o ficha).')
    afp_rule_ids = fields.Many2many(
        'hr.salary.rule', 'afp_rule_main_parameter_rel',
        'main_parameter_id', 'rule_id',
        string='R.S. aportes AFP (cuenta por afiliación)',
        help='Reglas cuyo abono se imputa a la cuenta contable de la '
             'afiliación (hr.membership) del trabajador en lugar de la '
             'cuenta de crédito de la regla, con una línea por AFP. '
             'En v18 eran los códigos fijos COMFI, COMMIX, SEGI y '
             'A_JUB.')

    @api.model_create_multi
    def create(self, vals_list):
        params = super().create(vals_list)
        params._l10n_pe_sync_structure_journal()
        return params

    def write(self, vals):
        res = super().write(vals)
        if {'move_batch_only', 'move_journal_id'} & vals.keys():
            self._l10n_pe_sync_structure_journal()
        return res

    def _l10n_pe_sync_structure_journal(self):
        """Pone el diario del lote en las estructuras peruanas sin diario.

        Sin él, cada boleta avisa «diario no configurado en la estructura».
        Solo con «Contabilizar solo por lote»: en otro caso, poner el diario
        activaría el asiento estándar al validar. No pisa uno ya elegido.
        """
        # sudo: el diario de la estructura es un dato contable y lo puede
        # disparar el gestor de nómina al guardar los parámetros.
        structures_sudo = self.env['hr.payroll.structure'].sudo().with_context(
            active_test=False).search([('country_id.code', '=', 'PE')])
        for param in self.filtered(
                lambda p: p.move_batch_only and p.move_journal_id):
            structures_sudo.with_company(param.company_id).filtered(
                lambda struct: not struct.journal_id
            ).journal_id = param.move_journal_id

    @api.model
    def check_rounding_difference(self, difference, line_count):
        """Valida que un descuadre sea solo redondeo.

        Cada grupo de líneas se redondea a 2 decimales por separado, así
        que el descuadre legítimo es como mucho medio céntimo por línea.
        Se tolera un céntimo por línea; por encima, el descuadre viene de
        una cuenta sin configurar (regla con cuenta de cargo y sin la de
        abono, o al revés, o importes que no cuadran en el origen) y
        contabilizarlo contra la cuenta de ajuste escondería el error.
        """
        tolerance = round(0.01 * max(line_count, 1), 2)
        if round(abs(difference), 2) <= tolerance:
            return True
        raise UserError(self.env._(
            'El asiento no cuadra por %(diff)s y lo máximo atribuible al '
            'redondeo es %(tol)s. Revise que las reglas salariales y los '
            'Parámetros Principales tengan configuradas tanto la cuenta '
            'de cargo como la de abono.',
            diff='%.2f' % abs(difference), tol='%.2f' % tolerance))

    def check_batch_move_values(self):
        """Valida la configuración mínima del asiento de lote.

        Equivalente a las validaciones del wizard v18 (``generate_move``)
        menos el tipo de comprobante, que nunca se usaba.
        """
        self.ensure_one()
        if not self.move_journal_id:
            raise UserError(self.env._(
                'No se ha configurado el diario contable del asiento de '
                'planilla en los Parámetros Principales (pestaña '
                'Contabilidad).'))
        if not self.move_partner_id:
            raise UserError(self.env._(
                'No se ha configurado el partner para planillas en los '
                'Parámetros Principales (pestaña Contabilidad).'))
