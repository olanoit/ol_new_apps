# -*- coding: utf-8 -*-
from odoo import api, models


class AccountMoveLine(models.Model):
    _inherit = 'account.move.line'

    @api.model
    def _l10n_pe_itf_analysis_action(self):
        """Análisis del ITF: los cargos a la cuenta del ITF de las compañías
        activas, vengan de un pago, de una cuota de préstamo o de un extracto
        conciliado con la regla «ITF»."""
        action = self.env['ir.actions.act_window']._for_xml_id('al_l10n_pe_itf.action_itf_analysis')
        accounts = self.env['account.account']
        for company in self.env.companies:
            accounts |= company._l10n_pe_itf_account()
        action['domain'] = [('account_id', 'in', accounts.ids), ('parent_state', '=', 'posted'),
                            ('balance', '>', 0)]
        return action
