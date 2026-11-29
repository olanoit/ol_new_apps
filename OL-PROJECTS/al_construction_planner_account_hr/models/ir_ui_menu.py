# -*- coding: utf-8 -*-
from odoo import api, models

M = 'al_construction_planner_account_hr.'


def _tareo(flags):
    return flags['admin'] or flags.get('approve_tareo')


class IrUiMenu(models.Model):
    _inherit = 'ir.ui.menu'

    @api.model
    def _construction_accrual_menu_rules(self):
        rules = super()._construction_accrual_menu_rules()
        rules.update({M + 'menu_accrual_timesheet': _tareo,
                      M + 'menu_planner_costs_timesheet': _tareo})
        return rules
