Historial de cambios — PE - Importación de comprobantes de proveedor desde el XML (AL)
======================================================================================

Una entrada por versión publicada, la más reciente arriba; el número es
el `version` de `__manifest__.py` (`AAAAMMDD.N`).

Generado desde `docs/fichas/al_l10n_pe_edi_purchase_import.yml` (sección `novedades`) con
`python3 scripts/gen_changelog.py`: no editar a mano.

## 20261209.1 — 09/12/2026

- El comprobante al contado (sin fecha de vencimiento en el XML) vence el día de emisión y no el día en que se importó.

## 20261129.2 — 29/11/2026

- El producto se busca por el código del proveedor y no por nuestra referencia interna, que podía elegir otro producto.
- Memoria por proveedor: al publicar la compra, el código del proveedor queda en los precios de proveedor del producto elegido.

## 20261129.1 — 29/11/2026

- Importación del XML de facturas, boletas, notas de crédito y de débito de proveedores, con impuestos por código de tributo SUNAT, gratuitas, ISC e ICBPER, descuentos globales y detracción.
- Controles de RUC del adquirente, comprobante repetido y total; ZIP del emisor y CDR; validación en SUNAT al importar.
