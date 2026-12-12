# -*- coding: utf-8 -*-
from odoo import fields, models


class ResCompany(models.Model):
    _inherit = 'res.company'

    # Tabla 17 del PLE: sin valor, el 5.3 nativo sale con plan «00», que no
    # existe. Por defecto, 1 = Plan Contable General Empresarial.
    l10n_pe_chart_of_accounts = fields.Selection(default='1')

    l10n_pe_ple_simplified = fields.Boolean(
        string='Libros PLE simplificados',
        help='Habilita la generación de los formatos simplificados del PLE '
             '(5.2/5.4 Diario Simplificado, 8.3 Compras Simplificado y '
             '14.2 Ventas Simplificado). Son EXCLUYENTES con los formatos '
             'completos (5.1/5.3, 8.1, 14.1): solo aplican a contribuyentes '
             'autorizados a llevar contabilidad simplificada.')

    # Registro de costos: prefijos de cuenta (PCGE) con los que el asistente
    # «Proponer desde la contabilidad» arma el 10.1, el 10.2 y el 10.3. Gana
    # el prefijo más largo: con «92» en otros GIF y «921» en mano de obra
    # directa, la 921 va a mano de obra.
    l10n_pe_ple_finished_goods_accounts = fields.Char(
        string='Productos terminados', default='21')
    l10n_pe_ple_production_variation_accounts = fields.Char(
        string='Variación de la producción almacenada', default='711',
        help='Su haber del ejercicio es el costo de producción del 10.1.')
    l10n_pe_ple_cost_of_sales_accounts = fields.Char(
        string='Costo de ventas de productos terminados', default='692')
    l10n_pe_ple_wip_accounts = fields.Char(string='Productos en proceso', default='23')
    l10n_pe_ple_cost_direct_materials = fields.Char(
        string='Materiales y suministros directos', default='612 614')
    l10n_pe_ple_cost_direct_labor = fields.Char(string='Mano de obra directa', default='921')
    l10n_pe_ple_cost_other_direct = fields.Char(string='Otros costos directos')
    l10n_pe_ple_cost_gif_materials = fields.Char(
        string='Materiales indirectos (GIF)', default='613')
    l10n_pe_ple_cost_gif_labor = fields.Char(string='Mano de obra indirecta (GIF)')
    l10n_pe_ple_cost_other_gif = fields.Char(
        string='Otros gastos indirectos de fabricación', default='92')

    PLE_COST_ACCOUNT_FIELDS = (
        'l10n_pe_ple_finished_goods_accounts', 'l10n_pe_ple_production_variation_accounts',
        'l10n_pe_ple_cost_of_sales_accounts', 'l10n_pe_ple_wip_accounts',
        'l10n_pe_ple_cost_direct_materials', 'l10n_pe_ple_cost_direct_labor',
        'l10n_pe_ple_cost_other_direct', 'l10n_pe_ple_cost_gif_materials',
        'l10n_pe_ple_cost_gif_labor', 'l10n_pe_ple_cost_other_gif')

    def _get_company_root_delegated_field_names(self):
        # El régimen contable es del RUC: las sucursales usan el de su raíz.
        return super()._get_company_root_delegated_field_names() + [
            'l10n_pe_ple_simplified', *self.PLE_COST_ACCOUNT_FIELDS,
        ]


class ResConfigSettings(models.TransientModel):
    _inherit = 'res.config.settings'

    l10n_pe_ple_simplified = fields.Boolean(
        related='company_id.l10n_pe_ple_simplified', readonly=False)
    l10n_pe_ple_finished_goods_accounts = fields.Char(
        related='company_id.l10n_pe_ple_finished_goods_accounts', readonly=False)
    l10n_pe_ple_production_variation_accounts = fields.Char(
        related='company_id.l10n_pe_ple_production_variation_accounts', readonly=False)
    l10n_pe_ple_cost_of_sales_accounts = fields.Char(
        related='company_id.l10n_pe_ple_cost_of_sales_accounts', readonly=False)
    l10n_pe_ple_wip_accounts = fields.Char(related='company_id.l10n_pe_ple_wip_accounts', readonly=False)
    l10n_pe_ple_cost_direct_materials = fields.Char(
        related='company_id.l10n_pe_ple_cost_direct_materials', readonly=False)
    l10n_pe_ple_cost_direct_labor = fields.Char(
        related='company_id.l10n_pe_ple_cost_direct_labor', readonly=False)
    l10n_pe_ple_cost_other_direct = fields.Char(
        related='company_id.l10n_pe_ple_cost_other_direct', readonly=False)
    l10n_pe_ple_cost_gif_materials = fields.Char(
        related='company_id.l10n_pe_ple_cost_gif_materials', readonly=False)
    l10n_pe_ple_cost_gif_labor = fields.Char(
        related='company_id.l10n_pe_ple_cost_gif_labor', readonly=False)
    l10n_pe_ple_cost_other_gif = fields.Char(
        related='company_id.l10n_pe_ple_cost_other_gif', readonly=False)
