# -*- coding: utf-8 -*-
from odoo import fields, models


class ResCompany(models.Model):
    _inherit = 'res.company'

    construction_accrual_bills_account_id = fields.Many2one(
        'account.account', string='Facturas por recibir (contratas)',
        domain="[('account_type', 'in', ('liability_current', 'liability_payable'))]",
        help='Contrapartida del avance de contratas devengado y no facturado.')
    construction_accrual_prepaid_account_id = fields.Many2one(
        'account.account', string='Gastos pagados por anticipado (contratas)',
        domain="[('account_type', 'in', ('asset_current', 'asset_prepayments'))]",
        help='Lo facturado por una contrata por encima de lo devengable.')


class ResConfigSettings(models.TransientModel):
    _inherit = 'res.config.settings'

    construction_accrual_bills_account_id = fields.Many2one(
        related='company_id.construction_accrual_bills_account_id', readonly=False)
    construction_accrual_prepaid_account_id = fields.Many2one(
        related='company_id.construction_accrual_prepaid_account_id', readonly=False)
