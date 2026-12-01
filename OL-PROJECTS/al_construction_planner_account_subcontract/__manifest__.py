# -*- coding: utf-8 -*-
{
    'name': 'Costos de obra: devengo de contratas (AL)',
    'summary': 'Devengo de las contratas al corte: valorizaciones aprobadas más el avance '
               'validado posterior, menos lo facturado.',
    'description': """
Costos de obra: devengo de contratas
====================================
Puente de combinación del paquete 9 de CREVAL (entrega 2, CR-78): se instala
solo con «Costos de obra» y el puente de contratas del planificador. No
cambia la valorización de contrata, su liquidación ni su factura.

Por orden de servicio y partida: valorizado aprobado, avance validado
posterior (calculado por el sistema), devengable, facturado y por devengar.
Un asiento por periodo con fecha de corte y reversión el primer día del mes
siguiente: facturas por recibir y, si la contrata facturó de más, gastos
pagados por anticipado. Los demás servicios usan el devengo nativo de la
orden de compra.
    """,
    'author': 'CRISTÓBAL OCH <olanoit@gmail.com>',
    'maintainer': 'CRISTÓBAL OCH <olanoit@gmail.com>',
    'website': 'https://www.altabpo.com',
    'category': 'OL-PROJECTS/Apps',
    'icon': '/al_construction_planner_account_subcontract/static/description/icon.png',
    'version': '20261130.1',
    'license': 'LGPL-3',
    'depends': ['al_construction_planner_account', 'al_construction_planner_subcontract'],
    'data': [
        'security/ir.model.access.csv',
        'security/ir_rule.xml',
        'views/accrual_contract_views.xml',
    ],
    'installable': True,
    'application': False,
    'auto_install': True,
}
