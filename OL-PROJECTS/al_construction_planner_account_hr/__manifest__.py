# -*- coding: utf-8 -*-
{
    'name': 'Costos de obra: tareo y costo de personal (AL)',
    'summary': 'Tareo de obra aprobado por el maestro de obra, el residente, el coordinador y '
               'RR. HH., y costo de personal devengado por obra y partida con el reparto de la '
               'coordinación.',
    'description': """
Costos de obra: tareo y costo de personal
=========================================
Puente de combinación del paquete 9 de CREVAL (entrega 2, CR-86 y CR-75): se
instala solo con «Costos de obra», el portal de obra y el tareaje de la
planilla. No cambia ningún módulo existente.

* **Tareo de obra**: uno por obra y periodo de planilla, armado con la
  marcación y el tareo de la cuadrilla; lo aprueban el maestro de obra, el
  residente, el coordinador y RR. HH. (validación por niveles) y RR. HH. lo
  aplica al tareaje.
* **Aviso en el tareaje**: «Aplicar al periodo» avisa de los tareos de obra
  sin aprobar y deja aplicar con motivo.
* **Costo de personal del periodo**: horas aprobadas y calculadas, costo por
  hora desde la planilla, reparto por partida y del personal por
  distribución; asiento de reclasificación y devengo con reversión.
    """,
    'author': 'CRISTÓBAL OCH <olanoit@gmail.com>',
    'maintainer': 'CRISTÓBAL OCH <olanoit@gmail.com>',
    'website': 'https://www.altabpo.com',
    'category': 'OL-PROJECTS/Apps',
    'icon': '/al_construction_planner_account_hr/static/description/icon.png',
    'version': '20261222.2',
    'license': 'LGPL-3',
    'depends': ['al_construction_planner_account', 'al_construction_portal',
                'al_hr_pe_attendance'],
    'data': [
        'security/ir.model.access.csv',
        'security/ir_rule.xml',
        'security/own_sites_rules.xml',
        'data/tier_definition_data.xml',
        'wizards/wizard_views.xml',
        'views/site_timesheet_views.xml',
        'views/accrual_labor_views.xml',
        'views/res_config_settings_views.xml',
        'views/menus.xml',
        'views/responsibles_views.xml',
    ],
    'installable': True,
    'application': False,
    'auto_install': True,
}
