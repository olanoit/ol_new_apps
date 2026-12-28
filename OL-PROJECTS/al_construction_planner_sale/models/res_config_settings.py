# -*- coding: utf-8 -*-
from odoo import api, fields, models


class ResConfigSettings(models.TransientModel):
    _inherit = 'res.config.settings'

    construction_valuation_every = fields.Integer(
        related='company_id.construction_valuation_every', readonly=False)
    construction_valuation_unit = fields.Selection(
        related='company_id.construction_valuation_unit', readonly=False)
    construction_valuation_submit_days = fields.Integer(
        related='company_id.construction_valuation_submit_days', readonly=False)
    construction_client_confirm_days = fields.Integer(
        related='company_id.construction_client_confirm_days', readonly=False)
    construction_invoice_days = fields.Integer(
        related='company_id.construction_invoice_days', readonly=False)
    construction_collection_days = fields.Integer(
        related='company_id.construction_collection_days', readonly=False)
    construction_advance_pct = fields.Float(
        related='company_id.construction_advance_pct', readonly=False)
    construction_advance_amortization_pct = fields.Float(
        related='company_id.construction_advance_amortization_pct', readonly=False)
    construction_guarantee_pct = fields.Float(
        related='company_id.construction_guarantee_pct', readonly=False)
    construction_guarantee_release = fields.Selection(
        related='company_id.construction_guarantee_release', readonly=False)
    construction_income_calendar_id = fields.Many2one(
        related='company_id.construction_income_calendar_id', readonly=False)
    construction_guarantee_account_id = fields.Many2one(
        related='company_id.construction_guarantee_account_id', readonly=False)
    construction_invoice_form = fields.Selection(
        related='company_id.construction_invoice_form', readonly=False)
    construction_invoice_wait_warning_days = fields.Integer(
        related='company_id.construction_invoice_wait_warning_days', readonly=False)
    construction_invoice_wait_danger_days = fields.Integer(
        related='company_id.construction_invoice_wait_danger_days', readonly=False)
    construction_invoice_product_id = fields.Many2one(
        related='company_id.construction_invoice_product_id', readonly=False)
    construction_invoice_text = fields.Char(
        related='company_id.construction_invoice_text', readonly=False)
    construction_advance_account_id = fields.Many2one(
        related='company_id.construction_advance_account_id', readonly=False)
    construction_sheet_change_pct = fields.Float(
        related='company_id.construction_sheet_change_pct', readonly=False)
    construction_contract_category_id = fields.Many2one(
        related='company_id.construction_contract_category_id', readonly=False)
    construction_contract_service_count = fields.Integer(
        string='Servicios de la categoría', compute='_compute_construction_contract_service_count')

    @api.depends('construction_contract_category_id')
    def _compute_construction_contract_service_count(self):
        for settings in self:
            settings.construction_contract_service_count = self.env[
                'product.product'].search_count(settings._construction_contract_service_domain()) \
                if settings.construction_contract_category_id else 0

    def _construction_contract_service_domain(self):
        return [('type', '=', 'service'),
                ('categ_id', 'child_of', self.construction_contract_category_id.id),
                ('company_id', 'in', (self.company_id.id, False))]

    def action_construction_contract_services(self):
        """«Ver los servicios de la categoría» (paquete 30, CR-219)."""
        self.ensure_one()
        return {'type': 'ir.actions.act_window', 'name': self.env._('Servicios de contrata'),
                'res_model': 'product.product', 'view_mode': 'list,form',
                'domain': self._construction_contract_service_domain()}
    construction_budget_overhead_pct = fields.Float(related='company_id.construction_budget_overhead_pct', readonly=False)
    construction_budget_contingency_pct = fields.Float(related='company_id.construction_budget_contingency_pct', readonly=False)
    construction_budget_profit_pct = fields.Float(related='company_id.construction_budget_profit_pct', readonly=False)
    construction_budget_margin_pct = fields.Float(related='company_id.construction_budget_margin_pct', readonly=False)
    construction_budget_price_days = fields.Integer(related='company_id.construction_budget_price_days', readonly=False)
    construction_budget_control_pct = fields.Float(related='company_id.construction_budget_control_pct', readonly=False)
    construction_worksheet_rows = fields.Integer(related='company_id.construction_worksheet_rows', readonly=False)
    construction_default_progress_source = fields.Selection(
        related='company_id.construction_default_progress_source', readonly=False)
    construction_change_product_id = fields.Many2one(
        related='company_id.construction_change_product_id', readonly=False)
