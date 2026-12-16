# -*- coding: utf-8 -*-
"""Paquete 16 de CREVAL, CR-134: quien tiene «Ingresos» y Facturación de
Contabilidad recibe «Factura valorizaciones»."""
from odoo import SUPERUSER_ID, api


def migrate(cr, version):
    env = api.Environment(cr, SUPERUSER_ID, {})
    revenue = env.ref('al_construction_planner.group_planner_revenue', raise_if_not_found=False)
    invoicing = env.ref('al_construction_planner.group_planner_invoicing',
                        raise_if_not_found=False)
    billing = env.ref('account.group_account_invoice', raise_if_not_found=False)
    if revenue and invoicing and billing:
        users = env['res.users'].search([('share', '=', False), ('active', '=', True)]).filtered(
            lambda u: u.has_group('al_construction_planner.group_planner_revenue')
            and u.has_group('account.group_account_invoice')
            and not u.has_group('al_construction_planner.group_planner_invoicing'))
        if users:
            invoicing.write({'user_ids': [(4, user.id) for user in users]})
