# -*- coding: utf-8 -*-
{
    'name': 'Planificación de obra: fabricación en bloque (mobiliario)',
    'summary': 'Requerimientos de fabricación de mobiliario pedidos en bloque, con orden de '
               'corte global, despiece, piezas y costo por mueble.',
    'description': """
Planificación de obra: fabricación en bloque (mobiliario)
=========================================================
Paquete 1.27, M127-08: lo de la vertical de mobiliario en Manufactura. El
requerimiento de fabricación del paquete 1.25 y lo común a las verticales se
quedan en el puente (al_construction_planner_mrp); aquí viven la orden de corte
global por requerimiento y sus pantallas, el despiece, las piezas, el costo por
mueble y el material complementario (paquete 1.26), con el interruptor
«Fabricación en bloque» de Ajustes › Manufactura. Apagado, Manufactura trabaja
como el estándar.
    """,
    'author': 'CRISTÓBAL OCH <olanoit@gmail.com>',
    'maintainer': 'CRISTÓBAL OCH <olanoit@gmail.com>',
    'website': 'https://www.altabpo.com',
    'category': 'OL-PROJECTS/Apps',
    'icon': '/al_construction_planner_mrp_furniture/static/description/icon.png',
    'version': '20261230.4',
    # LGPL-3 como el puente del que depende (base_tier_validation es AGPL).
    'license': 'LGPL-3',
    'depends': ['al_construction_planner_mrp', 'al_construction_planner_mrp_request',
                'al_construction_planner_furniture'],
    'data': [
        'security/plant_groups.xml',
        'security/ir.model.access.csv',
        'security/ir_rule.xml',
        'data/request_global_data.xml',
        'data/profile_data.xml',
        'data/analysis_data.xml',
        # Antes que las otras vistas de la transferencia: al actualizar, la
        # vista guardada deja de nombrar campos retirados (M129-07).
        'views/picking_request_views.xml',
        'views/request_global_views.xml',
        'views/request_board_views.xml',
        'views/plant_heads_views.xml',
        'views/packing_views.xml',
        'views/complement_views.xml',
        'views/replacement_views.xml',
        'views/menus.xml',
    ],
    'assets': {
        'web.assets_backend': [
            'al_construction_planner_mrp_furniture/static/src/request_work/**/*',
            'al_construction_planner_mrp_furniture/static/src/request_board/**/*',
            'al_construction_planner_mrp_furniture/static/src/replacement/*',
        ],
        'web.assets_tests': [
            'al_construction_planner_mrp_furniture/static/tests/tours/*',
        ],
        'web.assets_unit_tests': [
            'al_construction_planner_mrp_furniture/static/tests/*.js',
        ],
    },
    'post_init_hook': 'post_init_hook',
    'installable': True,
    'application': False,
    'auto_install': False,
}
