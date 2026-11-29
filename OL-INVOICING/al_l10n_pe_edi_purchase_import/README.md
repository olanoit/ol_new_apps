# PE - Importación de comprobantes de proveedor desde el XML (AL)

Documentación funcional: [Compras desde el XML del proveedor](../../mkdocs/content/applications/finance/fiscal_localizations/peru/purchase_xml_import.md)

Módulo `al_l10n_pe_edi_purchase_import` para Odoo 19 (Community y Enterprise).

Extiende el importador UBL nativo (`account_edi_ubl_cii`):

- `models/account_move.py`: reconoce el XML peruano (raíz Invoice, CreditNote
  o DebitNote, `CustomizationID` de SUNAT y emisor con RUC) antes que el UBL
  2.1 genérico; marca el CDR para que no cree comprobantes vacíos y abre el
  ZIP del emisor.
- `models/account_edi_xml_ubl_pe_import.py` (`account.edi.xml.ubl_pe_import`,
  hereda de `account.edi.xml.ubl_21`): controles de adquirente y repetido,
  proveedor por RUC/DNI, tipo de documento y serie-número, nota de débito,
  impuestos por código de tributo (catálogo 05), gratuitas, ISC/ICBPER como
  gasto, descuentos y cargos del catálogo 53, detracción (si está
  `al_l10n_pe_detraction`), total contra el XML y validación en SUNAT
  (`al_l10n_pe_cpe_validation`).

Pruebas: `tests/` con XML de ejemplo (RUC ficticios) en `tests/data/`.
