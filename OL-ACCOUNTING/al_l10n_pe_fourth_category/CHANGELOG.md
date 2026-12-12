Historial de cambios — PE - Retención de renta de 4.ª categoría (AL)
====================================================================

Una entrada por versión publicada, la más reciente arriba; el número es
el `version` de `__manifest__.py` (`AAAAMMDD.N`).

Generado desde `docs/fichas/al_l10n_pe_fourth_category.yml` (sección `novedades`) con
`python3 scripts/gen_changelog.py`: no editar a mano.

## 20261212.1 — 12/12/2026

- Los recibos por honorarios se adeudan en la 424 «Honorarios por pagar» (o la cuenta de Ajustes), no en la cuenta por pagar del proveedor.

## 20261209.2 — 09/12/2026

- El recibo nuevo desde el menú se trata como recibo por honorarios desde el formulario: la retención se calcula al ingresar las líneas, antes de guardar.

## 20261209.1 — 09/12/2026

- El recibo nuevo creado desde «Recibos por honorarios» nace como documento 02 y no como factura (01).
- La constancia de suspensión nueva se muestra como «Nueva constancia» en lugar de « · ()».

## 20261027.5 — 27/10/2026

- Ícono nuevo: el isotipo de ALTA.

## 20261018.4 — 18/10/2026

- Los datos de demostración llevan nombres reales en lugar del prefijo DEMO; las bases que ya los tienen se renombran al actualizar.

## 20261012.3 — 12/10/2026

- Recibos en Perú ▸ Proveedores ▸ Comprobantes; suspensiones en Detracciones, retenciones y percepciones; PLAME y certificado en SUNAT ▸ Declaraciones.

## 20261012.2 — 12/10/2026

- Datos de demostración en «PE Company» (solo en bases con datos de demostración): dos prestadores y tres recibos por honorarios pagados: con retención, bajo el tope y con constancia de suspensión.

## 20261012.1 — 12/10/2026

- Retención de 4.ª categoría automática en los recibos por honorarios: 8 % del importe total cuando supera S/ 1 500 y la compañía es agente de retención; tasa, tope y cuenta en Ajustes.
- Suspensiones de retención por prestador con la constancia del Formulario Virtual 1609, vigentes del día siguiente a su emisión al 31 de diciembre.
- Retenciones del mes para la PLAME con el archivo de importación .4ta (estructura 20) y certificado anual de rentas y retenciones.
