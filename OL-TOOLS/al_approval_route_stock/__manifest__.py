# -*- coding: utf-8 -*-
{
    'name': 'Rutas de aprobación: inventario (AL)',
    'summary': 'La baja o merma y el ajuste de inventario se aprueban en la aplicación '
               'Aprobaciones antes de mover existencias.',
    'description': """
Rutas de aprobación: inventario
===============================
Con el motor «Aplicación Aprobaciones» en la compañía y una ruta para el
documento:

* la baja o merma queda «Por aprobar» al validarla: no mueve existencias ni
  genera asiento hasta aprobarse; rechazada vuelve a borrador con el motivo;
* «Aplicar» un ajuste crea una sola solicitud con las líneas marcadas, sus
  diferencias y su valor; aprobada, se aplican todas;
* si las existencias cambiaron desde la solicitud, se avisa y las líneas
  vuelven a conteo.

Sin ruta, o con el otro motor, Inventario funciona como siempre. Los
movimientos de una recepción, un despacho o una fabricación no intervienen.
    """,
    'author': 'CRISTÓBAL OCH <olanoit@gmail.com>',
    'maintainer': 'CRISTÓBAL OCH <olanoit@gmail.com>',
    'website': 'https://www.altabpo.com',
    'category': 'OL-TOOLS/Apps',
    'icon': '/al_approval_route_stock/static/description/icon.png',
    'version': '20261222.1',
    # LGPL-3 como al_approval_route, del que depende.
    'license': 'LGPL-3',
    'depends': ['al_approval_route', 'stock_account'],
    'data': [
        'security/ir.model.access.csv',
        'security/ir_rule.xml',
        'data/ir_sequence_data.xml',
        'data/approval_category_data.xml',
        'views/stock_inventory_approval_views.xml',
        'views/stock_quant_views.xml',
        'views/stock_scrap_views.xml',
        'views/res_config_settings_views.xml',
    ],
    'installable': True,
    'application': False,
    # Se instala a propósito: cambia quién aprueba las bajas y los ajustes.
    'auto_install': False,
}
