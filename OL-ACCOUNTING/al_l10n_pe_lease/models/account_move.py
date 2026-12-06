# -*- coding: utf-8 -*-
from odoo import fields, models


class AccountMove(models.Model):
    _inherit = 'account.move'

    l10n_pe_lease_id = fields.Many2one('l10n_pe.lease', string='Arrendamiento', copy=False, readonly=True,
                                       index='btree_not_null', check_company=True)
    l10n_pe_lease_period = fields.Integer(string='Cuota del arrendamiento', copy=False, readonly=True)
    l10n_pe_lease_accrual_due = fields.Date(
        string='Vencimiento de la cuota devengada', copy=False, readonly=True,
        help='En el devengo del interés de un arrendamiento pagado por adelantado (y en su extorno): '
             'fecha de la cuota que lo paga.')
    l10n_pe_lease_accrual_reversal = fields.Boolean(string='Extorno del devengo', copy=False, readonly=True)
