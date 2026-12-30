# -*- coding: utf-8 -*-
{
    'name': 'Planificación de obra: reposición y cambio de obra (AL)',
    'summary': 'La reposición terminada crea su cambio de obra y, si toca, lo cobra al cliente.',
    'description': """
Planificación de obra: reposición y cambio de obra
==================================================
Puente de combinación (paquete 1.36, M136-04): con la reposición a planta y
Ventas instaladas, la pestaña «Costo y cobro» ofrece «Cobrar al cliente» y, al
terminar la orden, crea el cambio de obra en borrador por el costo real:
«Rehacer», o «Adicional» si se cobra.
    """,
    'author': 'CRISTÓBAL OCH <olanoit@gmail.com>',
    'maintainer': 'CRISTÓBAL OCH <olanoit@gmail.com>',
    'website': 'https://www.altabpo.com',
    'category': 'OL-PROJECTS/Apps',
    'icon': '/al_construction_planner_mrp_request_sale/static/description/icon.png',
    'version': '20261230.1',
    # LGPL-3 como el planificador del que depende (base_tier_validation es AGPL).
    'license': 'LGPL-3',
    'depends': ['al_construction_planner_mrp_request', 'al_construction_planner_sale'],
    'data': [
        'views/construction_change_views.xml',
    ],
    'installable': True,
    'application': False,
    'auto_install': True,
}
