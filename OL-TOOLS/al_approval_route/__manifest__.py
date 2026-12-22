# -*- coding: utf-8 -*-
{
    'name': 'Rutas de aprobación (AL)',
    'summary': 'Documentos de Odoo aprobados en la aplicación Aprobaciones, con una tabla de '
               'rutas por tramos de monto o porcentaje.',
    'description': """
Rutas de aprobación
===================
Una sola tabla, en Aprobaciones › Configuración › Rutas de aprobación, dice
quién aprueba cada documento:

* cada fila es un tramo: documento, tipo de cambio y desde qué monto o
  porcentaje aplica;
* aprobadores por usuario o por grupo, con «basta uno» o «todos»;
* los tramos van en escalera, del menor al mayor, salvo que el más alto
  reemplace a los anteriores;
* el documento crea su solicitud al enviarse y el resultado vuelve a él:
  aprobada lo libera, rechazada lo devuelve con el motivo;
* se aprueba desde el documento, desde la solicitud o en bloque.

Este módulo no agrega documentos: cada puente declara el suyo con el mixin
``approval.route.mixin``. El motor se elige por compañía en Ajustes.
    """,
    'author': 'CRISTÓBAL OCH <olanoit@gmail.com>',
    'maintainer': 'CRISTÓBAL OCH <olanoit@gmail.com>',
    'website': 'https://www.altabpo.com',
    'category': 'OL-TOOLS/Apps',
    'icon': '/al_approval_route/static/description/icon.png',
    'version': '20261222.2',
    # LGPL-3: el código viene del planificador de obra (LGPL-3).
    'license': 'LGPL-3',
    'depends': ['approvals', 'mail'],
    'data': [
        'security/ir.model.access.csv',
        'security/ir_rule.xml',
        'wizards/approval_refuse_wizard_views.xml',
        'views/approval_route_views.xml',
        'views/approval_request_views.xml',
        'views/res_config_settings_views.xml',
        'views/menus.xml',
    ],
    'assets': {
        'web.assets_backend': ['al_approval_route/static/src/**/*'],
        'web.assets_tests': ['al_approval_route/static/tests/tours/**/*'],
    },
    'installable': True,
    'application': False,
    'auto_install': False,
}
