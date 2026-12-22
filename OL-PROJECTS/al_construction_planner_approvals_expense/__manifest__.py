# -*- coding: utf-8 -*-
{
    'name': 'Planificación de obra: aprobaciones del gasto (AL)',
    'summary': 'El gasto de una obra lo aprueban los responsables de la obra en Aprobaciones.',
    'description': """
Planificación de obra: aprobaciones del gasto
=============================================
Paquete 23 de CREVAL, CR-183. Se instala solo con Gastos y las aprobaciones de
fondos de obra.

* El gasto admite una «Obra» y muestra a sus tres responsables.
* Con el motor «Aprobaciones», enviarlo crea la solicitud con la ruta de
  «Gasto de obra», que reemplaza a la aprobación del gasto.

El gasto sin obra se aprueba como siempre.
    """,
    'author': 'CRISTÓBAL OCH <olanoit@gmail.com>',
    'maintainer': 'CRISTÓBAL OCH <olanoit@gmail.com>',
    'website': 'https://www.altabpo.com',
    'category': 'OL-PROJECTS/Apps',
    'icon': '/al_construction_planner_approvals_expense/static/description/icon.png',
    'version': '20261222.1',
    # LGPL-3 como el planificador del que depende (base_tier_validation es AGPL).
    'license': 'LGPL-3',
    'depends': ['al_construction_planner_approvals_cash_fund', 'hr_expense'],
    'data': ['security/ir_rule.xml', 'views/hr_expense_views.xml'],
    'installable': True,
    'application': False,
    'auto_install': True,
}
