# -*- coding: utf-8 -*-
{
    'name': 'Planificación de obra: aprobaciones en ventas (AL)',
    'summary': 'La meta de valorización del mes se aprueba en la aplicación Aprobaciones.',
    'description': """
Planificación de obra: aprobaciones en ventas
=============================================
Paquete 1.32, M132-06. Se instala solo con las aprobaciones del planificador y
el puente de ventas.

* Con el motor «Aprobaciones», «Proponer meta del mes» crea la solicitud según
  la tabla de rutas (documento «Meta de valorización», por monto propuesto).
* Aprobada, la meta queda vigente; rechazada, vuelve a borrador con el motivo
  y sigue valiendo la anterior.
* Sin tramo que aplique, la meta se aprueba al proponerse.

Con la validación por niveles no cambia nada.
    """,
    'author': 'CRISTÓBAL OCH <olanoit@gmail.com>',
    'maintainer': 'CRISTÓBAL OCH <olanoit@gmail.com>',
    'website': 'https://www.altabpo.com',
    'category': 'OL-PROJECTS/Apps',
    'icon': '/al_construction_planner_approvals_sale/static/description/icon.png',
    'version': '20261212.1',
    # LGPL-3 como el planificador del que depende (base_tier_validation es AGPL).
    'license': 'LGPL-3',
    'depends': ['al_construction_planner_approvals', 'al_construction_planner_sale'],
    'data': [
        'views/construction_valuation_target_views.xml',
        'views/construction_valuation_views.xml',
    ],
    'installable': True,
    'application': False,
    'auto_install': True,
}
