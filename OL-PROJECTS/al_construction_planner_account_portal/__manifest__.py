# -*- coding: utf-8 -*-
{
    'name': 'Costos de obra: portal de obra (AL)',
    'summary': 'En el portal de obra: tareo de obra del maestro de obra y del residente, consumo '
               'del mes y conteo físico, gobernados por la función «Cierre del devengado».',
    'description': """
Costos de obra: portal de obra
==============================
Puente de combinación del paquete 9 de CREVAL (entrega 2, CR-86 y CR-76): se
instala solo con el portal de obra y los puentes de tareo y de consumo de
«Costos de obra». No cambia la aplicación del portal: se suma por
«window.ObraPortal».

* Mosaico «Tareo de obra»: el maestro de obra corrige con motivo y envía; el
  residente aprueba o devuelve. Tabla en tableta y tarjetas en celular.
* Mosaico «Consumo del mes»: el residente parte del calculado, corrige con
  motivo, clasifica el material sin partida y da la conformidad.
* Mosaico «Conteo físico», cuando el coordinador lo pide.
* «Mi día» del residente: tareos por aprobar y consumo por enviar.

Funciona sin señal, como el resto del portal.
    """,
    'author': 'CRISTÓBAL OCH <olanoit@gmail.com>',
    'maintainer': 'CRISTÓBAL OCH <olanoit@gmail.com>',
    'website': 'https://www.altabpo.com',
    'category': 'OL-PROJECTS/Apps',
    'icon': '/al_construction_planner_account_portal/static/description/icon.png',
    'version': '20261129.2',
    'license': 'LGPL-3',
    'depends': ['al_construction_planner_account_hr', 'al_construction_planner_account_stock'],
    'data': [
        'views/portal_app_templates.xml',
    ],
    'installable': True,
    'application': False,
    'auto_install': True,
}
