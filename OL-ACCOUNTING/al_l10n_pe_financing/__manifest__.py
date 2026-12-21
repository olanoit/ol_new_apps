{
    'name': 'PE - Ventas financiadas (AL)',
    'summary': 'Ventas a plazos con interés compensatorio: planes de cuotas, cronograma, TCEA, hoja '
               'resumen, notas de débito de intereses y cobro con pago anticipado.',
    'description': """
Ventas financiadas — Perú
=========================
* **Planes** en los términos de pago: número de cuotas, cuota fija o capital fijo, TEA
  compensatoria y moratoria, día de vencimiento, cuota inicial y fecha de contrato.
* **Cronograma** en la factura con capital, interés, IGV del interés y saldo; TCEA. Los
  vencimientos de la factura (y del XML) llevan solo capital, sin cuota inicial ni detracción.
* **Intereses** sobre el saldo real: nota de débito electrónica (motivo 02) con los
  impuestos de la venta, por cuotas vencidas, automática en borrador o al cobrar.
* **Cobro**: cuota, importe libre o cancelación total; los intereses se calculan al día del
  pago y se aplican antes que el capital; el exceso acorta el plazo o adelanta cuotas.
* **Topes del BCRP** para la tasa compensatoria; los intereses moratorios los liquida
  Cobranza con la tasa pactada en la factura.
* **Hoja resumen y cronograma** en PDF (Ley 29571, art. 96), que se adjunta al correo de la
  factura.
""",
    'author': 'CRISTÓBAL OCH <olanoit@gmail.com>',
    'maintainer': 'CRISTÓBAL OCH <olanoit@gmail.com>',
    'website': 'https://www.altabpo.com',
    'category': 'OL-ACCOUNTING/Apps',
    'icon': '/al_l10n_pe_financing/static/description/icon.png',
    'version': '20261221.5',
    'license': 'OPL-1',
    'countries': ['pe'],
    'depends': ['al_l10n_pe_collection', 'al_l10n_pe_detraction', 'al_l10n_pe_invoice'],
    'data': [
        'security/ir.model.access.csv',
        'security/financing_security.xml',
        'data/ir_cron_data.xml',
        'reports/financing_schedule_report.xml',
        'wizard/financing_interest_wizard_views.xml',
        'wizard/financing_payment_wizard_views.xml',
        'views/account_payment_term_views.xml',
        'views/financing_line_views.xml',
        'views/account_move_views.xml',
        'views/res_config_settings_views.xml',
        'views/menus.xml',
    ],
    'installable': True,
    'application': False,
}
