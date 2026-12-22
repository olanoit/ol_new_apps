# -*- coding: utf-8 -*-
"""Deductivo, intervención y fondo de garantía en la tabla de rutas (paquete 23
de CREVAL, CR-183)."""
from odoo import models


class ConstructionContractDeduction(models.Model):
    _inherit = 'construction.contract.deduction'

    _construction_approval_document_type = 'contract_deduction'

    def _construction_tier_amount(self):
        self.ensure_one()
        return self.currency_id._convert(
            self.amount, self.company_id.currency_id, self.company_id, self.date) \
            if self.date else self.amount

    def _construction_tier_reason(self):
        return self.description


class ConstructionContractIntervention(models.Model):
    _inherit = 'construction.contract.intervention'

    _construction_approval_document_type = 'contract_intervention'

    def _construction_tier_amount(self):
        self.ensure_one()
        return self.amount_released


class ConstructionGuaranteeFund(models.Model):
    _inherit = 'construction.guarantee.fund'

    _construction_approval_document_type = 'guarantee_fund'

    def _construction_tier_amount(self):
        self.ensure_one()
        return self.amount_residual
