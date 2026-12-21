# -*- coding: utf-8 -*-
{
    'name': 'Organizar el chatter (AL)',
    'summary': 'Oculta, muestra, mueve o cambia de ancho el panel de mensajes '
               'y actividades de los formularios, según la preferencia de cada usuario.',
    'description': """
Organizar el chatter
====================
El chatter (mensajes, notas y actividades) ocupa buena parte del formulario
cuando se trabaja en media pantalla. Con este módulo cada usuario decide:

* **Ocultarlo**: queda una pestaña angosta para volver a mostrarlo, con el
  número de actividades pendientes.
* **Dónde va**: automático (como Odoo), al costado o debajo del formulario.
* **Su ancho**: se arrastra el borde del panel cuando está al costado.

La elección se guarda en las preferencias del usuario.

Corrige además el formulario comprimido en media pantalla: con la escala de
Windows al 125 % o 150 %, algunos anchos de ventana no caen en ningún rango
de Odoo y la pantalla conservaba el diseño de ventana completa.
    """,
    'author': 'CRISTÓBAL OCH <olanoit@gmail.com>',
    'maintainer': 'CRISTÓBAL OCH <olanoit@gmail.com>',
    'website': 'https://www.altabpo.com',
    'category': 'OL-TOOLS/Apps',
    'icon': '/al_chatter_layout/static/description/icon.png',
    'version': '20261221.1',
    'license': 'OPL-1',
    'depends': ['mail'],
    'data': [],
    'assets': {
        'web.assets_backend': [
            'al_chatter_layout/static/src/**/*',
        ],
        'web.assets_tests': [
            'al_chatter_layout/static/tests/tours/**/*',
        ],
    },
    'installable': True,
    'application': False,
}
