# -*- coding: utf-8 -*-
{
    'name': 'PE - Pedir o descargar el XML de las compras que solo están en el SIRE (AL)',
    'summary': 'Desde la propuesta del RCE, deja a cada proveedor una actividad con los '
               'comprobantes que SUNAT conoce y aún no están en Odoo, y el correo donde '
               'enviar su XML.',
    'description': """
Puente entre el SIRE y la importación de XML
============================================
La comparación del Registro de Compras Electrónico marca «Solo en SIRE» los
comprobantes que SUNAT conoce y la compañía no registró. El botón
**Pedir XML a proveedores** agrupa esas líneas por RUC y deja en cada
proveedor una actividad con la lista y el correo del diario de compras
donde debe enviar el XML (que ``al_l10n_pe_edi_purchase_import`` convierte
en el comprobante). Los RUC que aún no están en Odoo se informan aparte.

**Descargar XML de SUNAT** (experimental): con las credenciales del SIRE y el
recurso ``consultacpe`` habilitado en la aplicación de la API, descarga el
XML de esos comprobantes desde api-cpe.sunat.gob.pe y crea cada compra, de 10
en 10. El mismo botón en la factura de proveedor adjunta su XML y llena el
borrador vacío. La ruta del servicio es el parámetro del sistema
``al_l10n_pe_edi_purchase_import_sire.consultacpe_url``: SUNAT no la publica y
aún no se ha probado con credenciales reales.
    """,
    'author': 'CRISTÓBAL OCH <olanoit@gmail.com>',
    'maintainer': 'CRISTÓBAL OCH <olanoit@gmail.com>',
    'website': 'https://www.altabpo.com',
    'countries': ['pe'],
    'category': 'OL-INVOICING/Apps',
    'icon': '/al_l10n_pe_edi_purchase_import_sire/static/description/icon.png',
    'version': '20261130.1',
    'license': 'OPL-1',
    'depends': ['al_l10n_pe_edi_purchase_import', 'al_l10n_pe_sire'],
    'data': ['views/sire_rce_views.xml'],
    'auto_install': True,
    'installable': True,
    'application': False,
}
