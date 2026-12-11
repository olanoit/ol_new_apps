# -*- coding: utf-8 -*-
{
    'name': 'Planificación de obra: fabricación en bloque con Aprobaciones (AL)',
    'summary': 'El desvío del requerimiento de fabricación en bloque se aprueba en la '
               'aplicación Aprobaciones, con la ruta de las órdenes de fabricación.',
    'description': """
Planificación de obra: fabricación en bloque con Aprobaciones
=============================================================
Paquete 1.27, M127-05. Se instala solo con la fabricación en bloque y las
aprobaciones en fabricación.

Con la política «Aprobación adicional» y la compañía en el motor «Aplicación
Aprobaciones», «Enviar a aprobación» crea la solicitud con los tramos del
documento «Orden de fabricación» de la tabla de rutas. Aprobada, el
requerimiento queda «Aprobado»; rechazada o cancelada, vuelve a «En análisis».
    """,
    'author': 'CRISTÓBAL OCH <olanoit@gmail.com>',
    'maintainer': 'CRISTÓBAL OCH <olanoit@gmail.com>',
    'website': 'https://www.altabpo.com',
    'category': 'OL-PROJECTS/Apps',
    'icon': '/al_construction_planner_mrp_furniture_approvals/static/description/icon.png',
    'version': '20261211.2',
    'license': 'LGPL-3',
    'depends': ['al_construction_planner_mrp_furniture', 'al_construction_planner_approvals_mrp'],
    'data': [],
    'installable': True,
    'application': False,
    'auto_install': True,
}
