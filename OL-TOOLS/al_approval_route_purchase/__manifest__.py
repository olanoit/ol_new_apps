# -*- coding: utf-8 -*-
{
    'name': 'Rutas de aprobación: compras (AL)',
    'summary': 'La orden de compra se aprueba en la aplicación Aprobaciones, con tramos por monto.',
    'description': """
Rutas de aprobación: compras
============================
Con el motor «Aplicación Aprobaciones» en la compañía:

* al confirmar, la orden que llega a un tramo queda «Por aprobar» y crea su
  solicitud; sin tramos que apliquen se confirma directamente;
* se aprueba o rechaza desde la orden, desde la solicitud o en bloque;
* aprobada pasa a «Orden de compra»; rechazada vuelve a solicitud de
  cotización con el motivo;
* la doble validación de Compras no interviene.

Con el otro motor, Compras funciona como siempre. Las órdenes de servicio que
nacen de una contrata no pasan por la ruta.
    """,
    'author': 'CRISTÓBAL OCH <olanoit@gmail.com>',
    'maintainer': 'CRISTÓBAL OCH <olanoit@gmail.com>',
    'website': 'https://www.altabpo.com',
    'category': 'OL-TOOLS/Apps',
    'icon': '/al_approval_route_purchase/static/description/icon.png',
    'version': '20261222.1',
    # LGPL-3 como al_approval_route, del que depende.
    'license': 'LGPL-3',
    'depends': ['al_approval_route', 'purchase'],
    'data': [
        'data/approval_category_data.xml',
        'views/purchase_order_views.xml',
        'views/res_config_settings_views.xml',
    ],
    'assets': {
        'web.assets_tests': ['al_approval_route_purchase/static/tests/tours/**/*'],
    },
    'post_init_hook': 'post_init_hook',
    'installable': True,
    'application': False,
    # Se instala a propósito: cambia quién aprueba las compras.
    'auto_install': False,
}
