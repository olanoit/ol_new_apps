# -*- coding: utf-8 -*-
{
    'name': 'PE - Importación de comprobantes de proveedor desde el XML (AL)',
    'summary': 'Crea la factura, boleta o nota de proveedor desde el XML UBL 2.1 de SUNAT, '
               'recibido por correo o subido a mano: tipo de documento, serie-número, '
               'tributos SUNAT, detracción, gratuitas e ICBPER.',
    'description': """
Importación de comprobantes de proveedor desde el XML
=====================================================
El emisor electrónico está obligado a entregar el XML al adquirente. Este
módulo lo convierte en el comprobante de compra completo:

* **Lector UBL peruano** sobre el importador nativo de Odoo
  (``account_edi_ubl_cii``): factura (01), boleta (03), nota de crédito (07)
  y nota de débito (08, ``DebitNote``), con el tipo de documento y la
  serie-número de la localización.
* **Impuestos por código de tributo SUNAT** (1000, 1016, 9995-9998), no solo
  por porcentaje: el exonerado, el inafecto, la exportación y la gratuita ya
  no caen en el primer impuesto del 0 %. Si el producto trae un impuesto de
  compra con el mismo código, se usa ese.
* **Producto por el código del proveedor** (precios de proveedor), no por
  la referencia interna; al publicar, el código queda guardado para que el
  siguiente XML del proveedor elija el mismo producto.
* **Gratuitas** a valor cero, **ISC, ICBPER y otros tributos** como línea de
  gasto cuando la compañía no tiene un impuesto de compra con ese código.
* **Descuentos y anticipos globales** con su impuesto; la percepción y la
  retención no se convierten en líneas (quedan en el historial).
* **Detracción**: tipo y porcentaje del comprobante (si está instalado
  ``al_l10n_pe_detraction``); la cuenta del Banco de la Nación no se guarda
  como cuenta bancaria del proveedor.
* **Notas de crédito y débito** enlazadas al comprobante que modifican.
* **Proveedor nuevo** con su RUC y la consulta de ``l10n_pe_vat_sunat``.
* **Controles**: el comprobante debe estar emitido a la compañía, no se
  registra dos veces y el total debe coincidir con el XML.
* **ZIP del emisor** (XML y CDR) y CDR suelto: se leen o se ignoran sin
  crear comprobantes vacíos.
* **Validación en SUNAT** al importar, con ``al_l10n_pe_cpe_validation``,
  cuando la compañía tiene sus credenciales de API.

Recepción por correo: configure el alias de correo del diario de compras
(Contabilidad ▸ Configuración ▸ Diarios ▸ Compras ▸ Configuración avanzada) y
pida a sus proveedores que envíen ahí el XML.
    """,
    'author': 'CRISTÓBAL OCH <olanoit@gmail.com>',
    'maintainer': 'CRISTÓBAL OCH <olanoit@gmail.com>',
    'website': 'https://www.altabpo.com',
    'countries': ['pe'],
    'category': 'OL-INVOICING/Apps',
    'icon': '/al_l10n_pe_edi_purchase_import/static/description/icon.png',
    'version': '20261209.1',
    'license': 'OPL-1',
    'depends': [
        'al_account_base',
        'l10n_pe',
        'account_edi_ubl_cii',
        'al_l10n_pe_cpe_validation',
        'l10n_pe_vat_sunat',
    ],
    'data': ['views/account_move_views.xml'],
    'installable': True,
    'application': False,
}
