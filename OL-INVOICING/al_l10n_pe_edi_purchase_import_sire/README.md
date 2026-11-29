# PE - Pedir el XML de las compras que solo están en el SIRE (AL)

Documentación funcional: [Compras desde el XML del proveedor](../../mkdocs/content/applications/finance/fiscal_localizations/peru/purchase_xml_import.md#pedir-el-xml-de-lo-que-falta)

Puente `al_l10n_pe_edi_purchase_import_sire` (se instala solo con
`al_l10n_pe_edi_purchase_import` y `al_l10n_pe_sire`): botón **Pedir XML a
proveedores** en el periodo del RCE, que agrupa las líneas «Solo en SIRE» de
tipo 01, 03, 07 y 08 por RUC y deja una actividad en cada proveedor con la
lista y el alias de correo del diario de compras.
