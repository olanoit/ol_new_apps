# -*- coding: utf-8 -*-
from odoo import models


class AccountChartTemplate(models.AbstractModel):
    _inherit = 'account.chart.template'

    def _post_load_data(self, template_code, company, template_data):
        # Una compañía que carga el plan peruano después de instalar el módulo
        # también recibe las cuentas de letras (4511, 6734, 6391) y el diario.
        res = super()._post_load_data(template_code, company, template_data)
        if template_code == 'pe':
            (company or self.env.company)._l10n_pe_letter_adopt_named_setup()
        return res
