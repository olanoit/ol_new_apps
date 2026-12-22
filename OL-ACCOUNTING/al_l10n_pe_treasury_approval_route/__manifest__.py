# -*- coding: utf-8 -*-
{
    'name': 'PE - Programación de pagos con rutas de aprobación (AL)',
    'summary': 'La programación de pagos de Tesorería se aprueba en la aplicación Aprobaciones, '
               'con tramos por monto.',
    'description': """
Programación de pagos con rutas de aprobación
=============================================
Con el motor «Aplicación Aprobaciones» en la compañía y una ruta para la
programación de pagos:

* al enviarla crea su solicitud, que reemplaza las firmas de Tesorería y sus
  grupos: aprueba quien diga la ruta, en tantos tramos como tenga;
* aprobada, se paga y arma el lote del banco como siempre; rechazada vuelve a
  borrador con el motivo;
* quien la prepara no la aprueba.

Sin ruta, sigue la aprobación por importe de Tesorería (una o dos firmas).
""",
    'author': 'CRISTÓBAL OCH <olanoit@gmail.com>',
    'maintainer': 'CRISTÓBAL OCH <olanoit@gmail.com>',
    'website': 'https://www.altabpo.com',
    'category': 'OL-ACCOUNTING/Apps',
    'icon': '/al_l10n_pe_treasury_approval_route/static/description/icon.png',
    'version': '20261222.1',
    'license': 'OPL-1',
    'countries': ['pe'],
    'depends': ['al_l10n_pe_treasury', 'al_approval_route'],
    'data': [
        'data/approval_category_data.xml',
        'views/treasury_payment_plan_views.xml',
        'views/res_config_settings_views.xml',
    ],
    'installable': True,
    'application': False,
    # Se instala a propósito: cambia quién aprueba los pagos.
    'auto_install': False,
}
