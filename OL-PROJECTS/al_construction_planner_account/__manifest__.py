# -*- coding: utf-8 -*-
{
    'name': 'Planificación de obra: costos e ingreso devengado (AL)',
    'summary': 'Aplicación «Costos de obra»: cierre mensual del devengado con fecha de corte, '
               'avance al corte por partida y alcance por puesto.',
    'description': """
Planificación de obra: costos e ingreso devengado
=================================================
Puente de contabilidad del planificador (paquete 9 de CREVAL). Se instala
solo en las bases que lo usan y no cambia el comportamiento de ningún módulo
existente: todo va por herencia y con la función «Cierre del devengado» del
perfil de vertical apagada no hace nada.

Entrega 1:

* **Aplicación «Costos de obra»** con su icono, y la carpeta «Costos» en la
  barra de Planificación de obra.
* **Alcance por puesto**: qué obras, cantidades, costos, venta y asientos ve
  cada puesto de trabajo y qué aprueba.
* **Periodo de cierre del devengado**: fecha de corte de la compañía, pasos
  del cierre y estado por obra.
* **Avance al corte**: por obra y partida, siempre por cantidad validada,
  guardado por periodo.
* **Inicio**: el periodo en curso, lo que le toca a cada persona y el estado
  de las obras.
    """,
    'author': 'CRISTÓBAL OCH <olanoit@gmail.com>',
    'maintainer': 'CRISTÓBAL OCH <olanoit@gmail.com>',
    'website': 'https://www.altabpo.com',
    'category': 'OL-PROJECTS/Apps',
    'icon': '/al_construction_planner_account/static/description/icon.png',
    'version': '20261225.11',
    # LGPL-3 como el planificador y el puente de ventas de los que depende.
    'license': 'LGPL-3',
    'depends': ['al_construction_planner_sale', 'account', 'hr'],
    'data': [
        'security/security.xml',
        'security/ir.model.access.csv',
        'security/ir_rule.xml',
        'security/own_sites_rules.xml',
        'wizards/accrual_reason_wizard_views.xml',
        'views/accrual_period_views.xml',
        'views/accrual_progress_views.xml',
        'views/accrual_scope_views.xml',
        'views/accrual_cost_views.xml',
        'views/accrual_income_views.xml',
        'views/vertical_profile_views.xml',
        'views/res_config_settings_views.xml',
        'views/menus.xml',
    ],
    'assets': {
        'web.assets_backend': [
            'al_construction_planner_account/static/src/home/*',
            'al_construction_planner_account/static/src/list_dashboard/*',
        ],
        'web.assets_tests': [
            'al_construction_planner_account/static/tests/tours/*',
        ],
    },
    'installable': True,
    'application': True,
    'auto_install': False,
}
