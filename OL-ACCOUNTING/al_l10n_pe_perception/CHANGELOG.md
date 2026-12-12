Historial de cambios — PE - Percepciones del IGV (AL)
=====================================================

Una entrada por versión publicada, la más reciente arriba; el número es
el `version` de `__manifest__.py` (`AAAAMMDD.N`).

Generado desde `docs/fichas/al_l10n_pe_perception.yml` (sección `novedades`) con
`python3 scripts/gen_changelog.py`: no editar a mano.

## 20261212.1 — 12/12/2026

- El botón «Comprobante de percepción» del cobro solo aparece cuando el cobro pagó facturas sujetas a percepción; antes salía en todos los cobros a clientes y, al pulsarlo, daba un error.

## 20261209.1 — 09/12/2026

- La factura a crédito ya no lleva el cargo de percepción (51/52/53) ni el monto «Percepcion»: SUNAT la rechazaba con el error 3330. La percepción se cobra con el pago y se sustenta con el comprobante P001.

## 20261129.7 — 29/11/2026

- Contacto: «Exceptuado de la percepción» se muestra con su etiqueta en la pestaña SUNAT, sección «Regímenes del IGV» (antes, una casilla sin nombre junto al RUC).

## 20261126.6 — 26/11/2026

- La leyenda de percepción del Comprobante electrónico (A4) va en un recuadro gris propio, como la detracción, acorde al diseño nuevo del comprobante.

## 20261027.5 — 27/10/2026

- Ícono nuevo: el isotipo de ALTA.

## 20261018.4 — 18/10/2026

- Los datos de demostración llevan nombres reales en lugar del prefijo DEMO; las bases que ya los tienen se renombran al actualizar.

## 20261012.3 — 12/10/2026

- Menús en Perú ▸ Clientes y Proveedores ▸ Detracciones, retenciones y percepciones; resúmenes en SUNAT ▸ Declaraciones.

## 20261012.2 — 12/10/2026

- Datos de demostración en «PE Company» (solo en bases con datos de demostración): agente de percepción con tres ventas, dos cobradas con su comprobante de percepción, y dos percepciones sufridas (proveedor agente e importación).

## 20261012.1 — 12/10/2026

- Primera versión: cálculo en la factura (2 %, 0,5 % y 1 %, con las exclusiones del reglamento), XML de la factura (operación 2001, cargo del catálogo 53 y monto con la percepción) y leyenda en el PDF.
- Comprobante de percepción electrónico (tipo 40, serie P001) desde el cobro o las facturas: factor de seis decimales, tipo de cambio de la fecha de cobro, asiento conciliado, envío por el operador de la compañía, reversión y PDF.
- Percepciones que nos cobran (comprobante del proveedor, factura o DUA) con su asiento, y resúmenes por periodo para los F.V. 697 y 621.
