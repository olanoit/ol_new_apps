# -*- coding: utf-8 -*-
{
    'name': 'Planificación de obra: aprobaciones en contratas (AL)',
    'summary': 'La valorización de contrata se aprueba en la aplicación Aprobaciones, con la tabla de rutas.',
    'description': """
Planificación de obra: aprobaciones en contratas
================================================
Paquete 1.32, M132-05. Se instala solo con las aprobaciones del planificador y
el puente de contratas.

* Con el motor «Aprobaciones», «Validar» deja la valorización en «Validada» y
  crea su solicitud con los tramos por monto.
* El pago repetido o el porcentaje manual sobre el avance validado agrega su
  propio tramo y reemplaza a «Autorizar (jefatura)».
* Aprobada, sigue como siempre: recepción en la orden de contrata y factura.
  Rechazada, vuelve a «Presentada» con el motivo.
* Las firmas del impreso salen de los tramos de la solicitud.

Con la validación por niveles no cambia nada.
    """,
    'author': 'CRISTÓBAL OCH <olanoit@gmail.com>',
    'maintainer': 'CRISTÓBAL OCH <olanoit@gmail.com>',
    'website': 'https://www.altabpo.com',
    'category': 'OL-PROJECTS/Apps',
    'icon': '/al_construction_planner_approvals_subcontract/static/description/icon.png',
    'version': '20261212.2',
    # LGPL-3 como el planificador del que depende (base_tier_validation es AGPL).
    'license': 'LGPL-3',
    'depends': ['al_construction_planner_approvals', 'al_construction_planner_subcontract'],
    'data': ['data/approval_category_data.xml', 'views/construction_settlement_views.xml'],
    'installable': True,
    'application': False,
    'auto_install': True,
}
