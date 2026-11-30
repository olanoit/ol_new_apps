# -*- coding: utf-8 -*-
"""Menús de «Costos de obra» (paquete 9, CR-83).

La función del perfil oculta la aplicación y la carpeta «Costos» con el
mecanismo del núcleo (`_construction_feature_menus`). El alcance por puesto
es por persona, no por grupo: se aplica en ``load_menus`` (en caché por
usuario) y no en ``_visible_menu_ids`` (en caché por grupos)."""
import copy

from odoo import api, models

from .res_company import FEATURE_GROUP

M = 'al_construction_planner_account.'
#: Raíces del módulo: la aplicación y la carpeta del planificador.
ROOTS = (M + 'menu_accrual_root', M + 'menu_planner_costs')


def _any(*flags):
    return lambda f: f['admin'] or any(f.get(flag) for flag in flags)


#: {menú: quién lo ve según su alcance}. Lo que no está aquí lo ve todo el
#: que tiene alcance.
MENU_RULES = {
    M + 'menu_accrual_closing': _any('approve_closing', 'see_entries', 'review_income'),
    M + 'menu_planner_costs_closing': _any('approve_closing', 'see_entries', 'review_income'),
    M + 'menu_accrual_approvals': _any('approve_tareo', 'approve_consumption', 'approve_change'),
    M + 'menu_planner_costs_approvals': _any('approve_tareo', 'approve_consumption',
                                            'approve_change'),
    M + 'menu_accrual_query': _any('see_qty', 'see_cost'),
    M + 'menu_planner_costs_query': _any('see_qty', 'see_cost'),
    M + 'menu_accrual_reports': _any('see_cost', 'see_entries', 'approve_closing'),
    M + 'menu_planner_costs_reports': _any('see_cost', 'see_entries', 'approve_closing'),
    M + 'menu_accrual_config': lambda f: f['admin'],
}
#: Opciones que además piden leer el plan de recursos (CR-83, punto 6: «Real
#: del plan y real contable» es de los planificadores).
PLANNER_MENUS = (M + 'menu_accrual_plan_lines', M + 'menu_planner_costs_plan_lines')
PLANNER_GROUP = 'al_construction_planner.group_planner_plan_viewer'


class IrUiMenu(models.Model):
    _inherit = 'ir.ui.menu'

    @api.model
    def _construction_feature_menus(self):
        return super()._construction_feature_menus() + [(root, FEATURE_GROUP) for root in ROOTS]

    @api.model
    def _construction_accrual_menu_rules(self):
        return dict(MENU_RULES)

    @api.model
    def load_menus(self, debug):
        menus = super().load_menus(debug)
        IMD = self.env['ir.model.data']
        root_ids = [IMD._xmlid_to_res_id(xmlid, raise_if_not_found=False) for xmlid in ROOTS]
        if not any(menu_id in menus for menu_id in root_ids):
            return menus
        flags = self.env['construction.accrual.scope']._accrual_flags()
        hidden = []
        if not flags:
            hidden = [menu_id for menu_id in root_ids if menu_id in menus]
        else:
            for xmlid, rule in self._construction_accrual_menu_rules().items():
                menu_id = IMD._xmlid_to_res_id(xmlid, raise_if_not_found=False)
                if menu_id in menus and not rule(flags):
                    hidden.append(menu_id)
            if not self.env.user.has_group(PLANNER_GROUP):
                for xmlid in PLANNER_MENUS:
                    menu_id = IMD._xmlid_to_res_id(xmlid, raise_if_not_found=False)
                    if menu_id in menus:
                        hidden.append(menu_id)
        if not hidden:
            return menus
        menus = copy.deepcopy(menus)

        def drop(menu_id):
            entry = menus.pop(menu_id, None)
            if not entry:
                return
            for child in entry.get('children', []):
                drop(child)

        for menu_id in hidden:
            for entry in menus.values():
                if menu_id in entry.get('children', []):
                    entry['children'].remove(menu_id)
            drop(menu_id)
        return menus
