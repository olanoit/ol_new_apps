# -*- coding: utf-8 -*-
{
    'name': 'Planificación de obra: reposición y contratas (AL)',
    'summary': 'La reposición que causó la contrata se le descuenta con un deductivo.',
    'description': """
Planificación de obra: reposición y contratas
=============================================
Puente de combinación (paquete 1.36, M136-04): con la reposición a planta y
Contratas instaladas, la pestaña «Costo y cobro» ofrece «Descontar a la
contrata» y, al terminar la orden, crea el deductivo pendiente por el costo
real, con la reposición como referencia y sus fotos como sustento.
    """,
    'author': 'CRISTÓBAL OCH <olanoit@gmail.com>',
    'maintainer': 'CRISTÓBAL OCH <olanoit@gmail.com>',
    'website': 'https://www.altabpo.com',
    'category': 'OL-PROJECTS/Apps',
    'icon': '/al_construction_planner_mrp_request_subcontract/static/description/icon.png',
    'version': '20261230.1',
    # LGPL-3 como el planificador del que depende (base_tier_validation es AGPL).
    'license': 'LGPL-3',
    'depends': ['al_construction_planner_mrp_request', 'al_construction_planner_subcontract'],
    'data': [],
    'installable': True,
    'application': False,
    'auto_install': True,
}
