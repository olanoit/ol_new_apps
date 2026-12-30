# -*- coding: utf-8 -*-
"""Categoría raíz de materiales de la hoja de trabajo (paquete 1.13, M113-06):
las listas de grupo, categoría y producto del maestro solo muestran lo que
cuelga de ella. Sin configurar, todas las categorías, como antes."""
from odoo import fields, models


class ResCompany(models.Model):
    _inherit = 'res.company'

    construction_sheet_material_categ_id = fields.Many2one(
        'product.category', string='Categoría raíz de materiales de la hoja',
        help='Las listas de materiales de la hoja de trabajo (grupo, categoría y producto) '
             'muestran solo las categorías que cuelgan de esta. Vacía: todas.')
    # Paquete 1.17, punto 15 de «Configuración y datos».
    construction_sale_partida_product_id = fields.Many2one(
        'product.product', string='Producto de venta por partida',
        domain="[('type', '=', 'service')]",
        help='El de las líneas que escribe «Pasar el resumen a la cotización».')
    construction_planning_user_id = fields.Many2one(
        'res.users', string='Responsable de planificación',
        help='Recibe las actividades de obra adjudicada y de altas al tarifario.')
    construction_sale_milestone_template = fields.Char(
        string='Plantilla de hitos por defecto',
        help='La que «Traer la venta» escribe en CONTRATOS.')
    # Paquete 1.23, M123-01.
    construction_sheet_lang_id = fields.Many2one(
        'res.lang', string='Configuración regional de las hojas',
        domain="[('active', '=', True)]",
        help='Fecha, decimales y miles con que nacen la hoja de venta y la de planificación '
             'de mobiliario; la misma para quien las abra. Vacía: el idioma del contacto de '
             'la compañía.')

    def _construction_sheet_locale(self):
        """La configuración regional (``settings.locale`` de la hoja) con que
        nacen las hojas de mobiliario: la del parámetro, la del idioma del
        contacto de la compañía o, sin ninguna, la del usuario (como antes)."""
        self.ensure_one()
        Lang = self.env['res.lang']
        lang = self.construction_sheet_lang_id
        if not lang and self.partner_id.lang:
            lang = Lang._lang_get(self.partner_id.lang)
        if lang:
            return lang._odoo_lang_to_spreadsheet_locale()
        return Lang._get_user_spreadsheet_locale()

    def _construction_apu_catalog(self):
        """Una compañía sin perfil llena el maestro de muebles, como sus obras:
        conserva «Recetas» (paquete 32 de CREVAL, CR-236)."""
        self.ensure_one()
        # sudo: solo se pregunta si la compañía tiene perfil.
        return bool(self.sudo().construction_profile_id) and super()._construction_apu_catalog()


class ResConfigSettings(models.TransientModel):
    _inherit = 'res.config.settings'

    construction_sheet_material_categ_id = fields.Many2one(
        related='company_id.construction_sheet_material_categ_id', readonly=False)
    construction_sale_partida_product_id = fields.Many2one(
        related='company_id.construction_sale_partida_product_id', readonly=False)
    construction_planning_user_id = fields.Many2one(
        related='company_id.construction_planning_user_id', readonly=False)
    construction_sale_milestone_template = fields.Char(
        related='company_id.construction_sale_milestone_template', readonly=False)
    construction_sheet_lang_id = fields.Many2one(
        related='company_id.construction_sheet_lang_id', readonly=False)
