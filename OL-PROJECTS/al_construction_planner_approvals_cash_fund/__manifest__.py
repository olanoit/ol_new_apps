# -*- coding: utf-8 -*-
{
    'name': 'Planificación de obra: aprobaciones de fondos (AL)',
    'summary': 'La caja chica y la entrega a rendir de una obra las aprueban el coordinador, el gerente o ambos.',
    'description': """
Planificación de obra: aprobaciones de fondos
=============================================
Paquete 23 de CREVAL, CR-183. Se instala solo con las aprobaciones del
planificador y los fondos.

* El fondo admite una «Obra» y muestra a sus tres responsables.
* Con el motor «Aprobaciones», «Solicitar aprobación» reemplaza a «Aprobar» en
  los fondos de una obra. La ruta tiene tres formas: solo el gerente, solo el
  coordinador, o el coordinador y luego el gerente.
* La entrega del dinero, la rendición y los asientos siguen en Contabilidad.

El fondo sin obra se aprueba como siempre.
    """,
    'author': 'CRISTÓBAL OCH <olanoit@gmail.com>',
    'maintainer': 'CRISTÓBAL OCH <olanoit@gmail.com>',
    'website': 'https://www.altabpo.com',
    'category': 'OL-PROJECTS/Apps',
    'icon': '/al_construction_planner_approvals_cash_fund/static/description/icon.png',
    'version': '20261222.1',
    # LGPL-3 como el planificador del que depende (base_tier_validation es AGPL).
    'license': 'LGPL-3',
    'depends': ['al_construction_planner_approvals', 'al_l10n_pe_cash_fund'],
    'data': [
        'security/ir.model.access.csv',
        'security/ir_rule.xml',
        'views/cash_fund_views.xml',
        'views/res_config_settings_views.xml',
    ],
    'installable': True,
    'application': False,
    'auto_install': True,
}
