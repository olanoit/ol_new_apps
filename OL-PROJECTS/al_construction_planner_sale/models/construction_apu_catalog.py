# -*- coding: utf-8 -*-
"""Catálogo de APU con las cotizaciones (paquete 32 de CREVAL, CR-236): el
origen, la pantalla y el menú. Las pantallas de «Recetas» no cambian: una
compañía con catálogo de APU abre las suyas."""
import copy

from odoo import api, fields, models

MODULE = 'al_construction_planner_sale'
RECIPES_MENU = 'al_construction_planner.menu_planner_recipes'


class ConstructionExecutionTemplate(models.Model):
    _inherit = 'construction.execution.template'

    construction_sale_line_ids = fields.One2many(
        'sale.order.line', 'construction_execution_template_id', string='Partidas vendidas')

    @api.depends('construction_sale_order_id.name')
    def _compute_construction_origin(self):
        super()._compute_construction_origin()
        for template in self:
            # sudo: solo el número de la cotización; qué APU se ven lo decide
            # la regla de registro.
            order_sudo = template.construction_sale_order_id.sudo()
            if order_sudo:
                template.construction_origin = order_sudo.name

    @api.model
    def _construction_catalog_domain(self, company):
        return super()._construction_catalog_domain(company) + [
            ('construction_sale_order_id', '=', False)]

    @api.model
    def _construction_use_fields(self):
        return super()._construction_use_fields() + [
            ('sale.order.line', 'construction_execution_template_id')]

    def get_formview_id(self, access_uid=None):
        """La ficha del APU, si su compañía tiene catálogo de APU."""
        if len(self.company_id) == 1 and self.company_id._construction_apu_catalog():
            return self.env.ref(MODULE + '.construction_apu_catalog_view_form').id
        return super().get_formview_id(access_uid)


class IrUiMenu(models.Model):
    _inherit = 'ir.ui.menu'

    @api.model
    def _construction_apu_menus(self):
        """Menús que solo existen con el catálogo de APU."""
        return []

    @api.model
    def load_web_menus(self, debug):
        """«Recetas» se llama «Catálogo de APU» y abre su lista en la compañía
        que lo tiene. Se resuelve aquí y no en ``load_menus``, que guarda el
        resultado por usuario y no por compañía."""
        menus = copy.deepcopy(super().load_web_menus(debug))
        IMD = self.env['ir.model.data']
        if self.env.company._construction_apu_catalog():
            menu_id = IMD._xmlid_to_res_id(RECIPES_MENU, raise_if_not_found=False)
            if menu_id in menus:
                # sudo: solo se toman el id, el nombre y la ruta de la acción.
                action_sudo = self.env.ref(MODULE + '.action_construction_apu_catalog').sudo()
                menus[menu_id].update({
                    'name': action_sudo.name, 'actionID': action_sudo.id,
                    'actionModel': 'ir.actions.act_window', 'actionPath': action_sudo.path})
            return menus
        hidden = {IMD._xmlid_to_res_id(xmlid, raise_if_not_found=False)
                  for xmlid in self._construction_apu_menus()} & set(menus)
        for entry in menus.values():
            if hidden and entry.get('children'):
                entry['children'] = [child for child in entry['children'] if child not in hidden]
        for menu_id in hidden:
            menus.pop(menu_id)
        return menus
