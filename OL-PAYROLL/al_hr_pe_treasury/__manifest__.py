# -*- coding: utf-8 -*-
{
    'name': 'PE - Pagos de planilla en Tesorería (AL)',
    'summary': 'Los pagos masivos de haberes y CTS (TXT del banco) se consultan también desde la app '
               'Tesorería.',
    'description': """
Pagos de planilla en Tesorería
==============================
Puente entre la app Tesorería y los pagos masivos de planillas: agrega
«Pagos de planilla» en Operaciones ‣ Pagos masivos (TXT banco), visible
para quien tenga acceso a Nómina.
""",
    'author': 'CRISTÓBAL OCH <olanoit@gmail.com>',
    'maintainer': 'CRISTÓBAL OCH <olanoit@gmail.com>',
    'website': 'https://www.altabpo.com',
    'category': 'OL-PAYROLL/Apps',
    'icon': '/al_hr_pe_treasury/static/description/icon.png',
    'version': '20261210.1',
    'license': 'OPL-1',
    'countries': ['pe'],
    'depends': ['al_l10n_pe_treasury', 'al_hr_pe_reports'],
    'data': [
        'views/menus.xml',
    ],
    'installable': True,
    'application': False,
    'auto_install': True,
}
