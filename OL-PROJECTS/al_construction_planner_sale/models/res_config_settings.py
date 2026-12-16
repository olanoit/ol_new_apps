# -*- coding: utf-8 -*-
from odoo import fields, models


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
