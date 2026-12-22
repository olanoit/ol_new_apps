# -*- coding: utf-8 -*-
{
    'name': 'Costos de obra: consumo de materiales (AL)',
    'summary': 'Reporte de consumo de obra por partida: calculado por el avance al corte, '
               'reportado por el residente, aprobado por el coordinador y la gerencia y movido a '
               'la ubicación de consumo.',
    'description': """
Costos de obra: consumo de materiales
=====================================
Puente de combinación del paquete 9 de CREVAL (entrega 2, CR-76): se instala
solo con «Costos de obra», el consumo a costo de la localización y el
requerimiento de obra. La valoración de inventario, el kardex y el costo
promedio no cambian: el puente solo genera movimientos que la localización
ya sabe costear.

* Consumo calculado: avance al corte × planificado − consumido, limitado por
  el saldo de la obra (sin «Dañados»).
* Reporte por obra y periodo: el residente corrige con motivo y clasifica el
  material sin partida; los reemplazos y complementos arman un cambio de
  obra en borrador.
* Aprobación del coordinador y la gerencia con la validación por niveles;
  al aprobarse, movimiento a la ubicación de consumo con fecha de corte y la
  analítica de la partida.
* Conteo físico a pedido del coordinador, con el ajuste nativo.
* «Pactado con el cliente» en el material del plan: su reemplazo sin
  conformidad avisa y deja aprobar.
    """,
    'author': 'CRISTÓBAL OCH <olanoit@gmail.com>',
    'maintainer': 'CRISTÓBAL OCH <olanoit@gmail.com>',
    'website': 'https://www.altabpo.com',
    'category': 'OL-PROJECTS/Apps',
    'icon': '/al_construction_planner_account_stock/static/description/icon.png',
    'version': '20261222.2',
    'license': 'LGPL-3',
    'depends': ['al_construction_planner_account', 'al_construction_portal',
                'al_l10n_pe_stock_consumption'],
    'data': [
        'security/ir.model.access.csv',
        'security/ir_rule.xml',
        'security/own_sites_rules.xml',
        'data/tier_definition_data.xml',
        'views/accrual_consumption_views.xml',
        'views/menus.xml',
        'views/res_config_settings_views.xml',
        'views/responsibles_views.xml',
    ],
    'post_init_hook': 'post_init_hook',
    'installable': True,
    'application': False,
    'auto_install': True,
}
