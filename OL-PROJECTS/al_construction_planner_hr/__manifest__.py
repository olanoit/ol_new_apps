# -*- coding: utf-8 -*-
{
    'name': 'Planificación de obra: función según el puesto (AL)',
    'summary': 'Propone la función en obra y «A cargo de» desde la ficha del empleado.',
    'description': """
Planificación de obra: función según el puesto
==============================================
Paquete 23 de CREVAL (versión 2), CR-182, punto 20. Se instala solo con
Empleados y el planificador.

* Ajustes › Planificación de obra tiene la tabla puesto → función de la
  compañía.
* Al guardar la ficha de un empleado con usuario, se propone su función según
  el puesto y «A cargo de» según su gerente. No cambia lo que ya está escrito.

No cambia datos ni pantallas de Empleados: solo los lee.
    """,
    'author': 'CRISTÓBAL OCH <olanoit@gmail.com>',
    'maintainer': 'CRISTÓBAL OCH <olanoit@gmail.com>',
    'website': 'https://www.altabpo.com',
    'category': 'OL-PROJECTS/Apps',
    'icon': '/al_construction_planner_hr/static/description/icon.png',
    'version': '20261222.1',
    # LGPL-3 como el planificador del que depende (base_tier_validation es AGPL).
    'license': 'LGPL-3',
    'depends': ['al_construction_planner', 'hr'],
    'data': [
        'security/ir.model.access.csv',
        'security/ir_rule.xml',
        'views/res_config_settings_views.xml',
    ],
    'installable': True,
    'application': False,
    'auto_install': True,
}
