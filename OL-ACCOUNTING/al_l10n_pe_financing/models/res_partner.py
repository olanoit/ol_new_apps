from odoo import models


class ResPartner(models.Model):
    _inherit = 'res.partner'

    def _l10n_pe_collection_interest_rate_value(self, company=None, line=None):
        """La venta financiada puede pactar su propia tasa moratoria."""
        if line and line.move_id.l10n_pe_fin_active and line.move_id.l10n_pe_fin_moratory_rate:
            return line.move_id.l10n_pe_fin_moratory_rate
        return super()._l10n_pe_collection_interest_rate_value(company, line)

    def _l10n_pe_collection_interest_detail(self, line, today=None, company=None):
        """Las notas de intereses compensatorios no generan moratorios: sería cobrar
        intereses sobre intereses (Código Civil, art. 1249)."""
        detail = super()._l10n_pe_collection_interest_detail(line, today, company)
        if line.move_id.l10n_pe_fin_interest_to:
            detail.update(amount=0.0, amount_company=0.0)
        return detail
