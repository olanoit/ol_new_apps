Historial de cambios — PE - DUA de importación y costos en destino (AL)
=======================================================================

Una entrada por versión publicada, la más reciente arriba; el número es
el `version` de `__manifest__.py` (`AAAAMMDD.N`).

Generado desde `docs/fichas/al_l10n_pe_import_dua.yml` (sección `novedades`) con
`python3 scripts/gen_changelog.py`: no editar a mano.

## 20261209.3 — 09/12/2026

- La percepción aduanera se nombra con el número de la DAM (118-2026-10-204519) sin repetir el código de aduana.

## 20261209.2 — 09/12/2026

- La DUA nueva desde el menú muestra enseguida la pestaña DUA y el botón «Generar líneas de la DUA».

## 20261209.1 — 09/12/2026

- La DUA nueva creada desde «DUA de importación» trae el diario de las DUA, la Aduana y el tipo de documento 50.

## 20261028.6 — 28/10/2026

- El campo ISC de la DUA tiene etiqueta propia («ISC de la DUA») y ya no se confunde con el ISC del comprobante en los filtros; el formulario sigue mostrando «ISC».

## 20261027.5 — 27/10/2026

- Ícono nuevo: el isotipo de ALTA.

## 20261018.4 — 18/10/2026

- Los datos de demostración llevan nombres reales en lugar del prefijo DEMO; las bases que ya los tienen se renombran al actualizar.

## 20261012.3 — 12/10/2026

- Menú en Perú ▸ Proveedores ▸ Comprobantes.

## 20261012.2 — 12/10/2026

- Datos de demostración en «PE Company» (solo en bases con datos de demostración): importación de diez motobombas con recepción, factura del exterior, gastos del agente y la DAM publicada con su costo en destino.

## 20261012.1 — 12/10/2026

- DUA (tipo 50 y 52) como documento de compra con el número de la DAM (aduana-año-régimen-número) que leen el PLE y el SIRE.
- Liquidación de la DUA: derechos como costo en destino y base imponible con el IGV de importación (crédito fiscal).
- Percepción aduanera registrada al publicar (con al_l10n_pe_perception).
- Facturas del exterior y recepciones vinculadas; costos en destino con los derechos y los gastos de aduana.
