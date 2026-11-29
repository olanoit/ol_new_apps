# -*- coding: utf-8 -*-
from odoo import api, models

M = 'al_construction_planner_account_stock.'


def _consumption(flags):
    return flags['admin'] or flags.get('approve_consumption') or flags.get('approve_change')


class IrUiMenu(models.Model):
    _inherit = 'ir.ui.menu'

    @api.model
    def _construction_accrual_menu_rules(self):
        rules = super()._construction_accrual_menu_rules()
        rules.update({M + 'menu_accrual_consumption': _consumption,
                      M + 'menu_planner_costs_consumption': _consumption})
        return rules
