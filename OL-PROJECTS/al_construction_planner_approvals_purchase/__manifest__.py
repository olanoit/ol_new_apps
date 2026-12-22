# -*- coding: utf-8 -*-
{
    'name': 'Planificación de obra: aprobaciones de compras (AL)',
    'summary': 'La orden de contrata sigue su ruta y la orden de un requerimiento aprobado toma esa aprobación.',
    'description': """
Planificación de obra: aprobaciones de compras
==============================================
Paquete 23 de CREVAL, CR-183. Se instala solo con las rutas de compra y las
aprobaciones de contratas.

* La orden de contrata tiene su documento en la tabla de rutas («Orden de
  contrata»), con el coordinador y el gerente de su obra.
* Si la compañía lo indica en Ajustes, la orden de materiales que nace de un
  requerimiento aprobado toma esa aprobación y no pide otra.

Sin ruta de contratas ni la opción encendida, no cambia nada.
    """,
    'author': 'CRISTÓBAL OCH <olanoit@gmail.com>',
    'maintainer': 'CRISTÓBAL OCH <olanoit@gmail.com>',
    'website': 'https://www.altabpo.com',
    'category': 'OL-PROJECTS/Apps',
    'icon': '/al_construction_planner_approvals_purchase/static/description/icon.png',
    'version': '20261222.1',
    # LGPL-3 como el planificador del que depende (base_tier_validation es AGPL).
    'license': 'LGPL-3',
    'depends': ['al_construction_planner_approvals_subcontract', 'al_approval_route_purchase'],
    'data': ['views/res_config_settings_views.xml'],
    'installable': True,
    'application': False,
    'auto_install': True,
}
