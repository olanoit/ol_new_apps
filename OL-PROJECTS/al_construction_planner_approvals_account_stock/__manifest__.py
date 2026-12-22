# -*- coding: utf-8 -*-
{
    'name': 'Planificación de obra: aprobaciones del consumo (AL)',
    'summary': 'El reporte de consumo de la obra se aprueba en la aplicación Aprobaciones.',
    'description': """
Planificación de obra: aprobaciones del consumo
===============================================
Paquete 23 de CREVAL, CR-183. Se instala solo con las aprobaciones del
planificador y el consumo de obra.

* Con el motor «Aprobaciones», «Dar conformidad y enviar» crea la solicitud con
  la ruta del documento «Reporte de consumo».
* Rechazado, el reporte vuelve al residente con el motivo.

Con la validación por niveles no cambia nada.
    """,
    'author': 'CRISTÓBAL OCH <olanoit@gmail.com>',
    'maintainer': 'CRISTÓBAL OCH <olanoit@gmail.com>',
    'website': 'https://www.altabpo.com',
    'category': 'OL-PROJECTS/Apps',
    'icon': '/al_construction_planner_approvals_account_stock/static/description/icon.png',
    'version': '20261222.1',
    # LGPL-3 como el planificador del que depende (base_tier_validation es AGPL).
    'license': 'LGPL-3',
    'depends': ['al_construction_planner_approvals', 'al_construction_planner_account_stock'],
    'data': [],
    'installable': True,
    'application': False,
    'auto_install': True,
}
