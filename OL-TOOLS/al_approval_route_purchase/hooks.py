# -*- coding: utf-8 -*-


def post_init_hook(env):
    """Tipo «Aprobación de compra» en las compañías que ya aprueban con la
    aplicación Aprobaciones; en las demás se crea con su primera ruta."""
    for company in env['res.company'].search([('construction_approval_engine', '=', 'approvals')]):
        env['approval.category']._approval_route_category('purchase_order', company)
