Historial de cambios — PE - Pagos masivos a proveedores (AL)
============================================================

Una entrada por versión publicada, la más reciente arriba; el número es
el `version` de `__manifest__.py` (`AAAAMMDD.N`).

Generado desde `docs/fichas/al_l10n_pe_batch_payment.yml` (sección `novedades`) con
`python3 scripts/gen_changelog.py`: no editar a mano.

## 20261210.5 — 10/12/2026

- «Imprimir» del lote sale con el formato común de los documentos (A4, encabezado de la compañía, detalle por proveedor con banco, cuenta, CCI y comprobantes, y firmas).

## 20261210.3 — 10/12/2026

- Los campos del banco y de la cuenta se llaman «Formato de pago masivo (proveedores)» y «Tipo de cuenta (proveedores)», para no confundirlos con los de planillas.

## 20261210.2 — 10/12/2026

- BCP: el lote no se valida si la cuenta del proveedor no tiene los dígitos de su tipo (13 la corriente, 14 la de ahorros) o si la cuenta de cargo no tiene 13, como exige la macro del banco.

## 20261210.1 — 10/12/2026

- BCP: el archivo de proveedores sale igual al de la macro del banco. La boleta y el recibo por honorarios van como otros documentos (D): la B del BCP es la nota de débito de la empresa.
- BCP: cuenta de cargo maestra en el diario (M en la cabecera en lugar de C).

## 20261209.1 — 09/12/2026

- El lote no se valida si incluye pagos en otra moneda que la del diario: antes sumaba los dólares como soles en el TXT.

## 20261205.7 — 05/12/2026

- Al pagar varios proveedores a la vez, el pago de un proveedor cuya primera cuenta no está habilitada se crea con su cuenta habilitada en el banco del diario. Antes Odoo revisaba la primera cuenta y omitía el pago sin avisar.
- Con notas de crédito el abono va sin detalle de comprobantes también cuando el pago tiene asiento (la nota se concilia con la factura, no con el pago).

## 20261027.6 — 27/10/2026

- Ícono nuevo: el isotipo de ALTA.

## 20261018.5 — 18/10/2026

- Los datos de demostración llevan nombres reales en lugar del prefijo DEMO; las bases que ya los tienen se renombran al actualizar.

## 20261012.4 — 12/10/2026

- Atajo «Pagos por lote» en Perú ▸ Proveedores ▸ Pagos.

## 20261012.3 — 12/10/2026

- BCP: archivo de pago a proveedores de Telecrédito con la marca de exoneración del ITF, la modalidad de pago y, debajo de cada abono, los comprobantes que se pagan (registro 3).
- BCP: un solo abono por proveedor y cuenta aunque el lote tenga varios pagos al mismo proveedor.
- BCP: exoneración del ITF, validación del documento del beneficiario y detalle de comprobantes configurables en el diario.
- El pago a un proveedor usa por defecto su cuenta en el mismo banco del diario (la corriente antes que la de ahorros), aunque la factura traiga la de otro banco.

## 20261012.2 — 12/10/2026

- Datos de demostración en «PE Company» (solo en bases con datos de demostración): diario BCP en soles con el pago masivo y un lote validado de tres pagos a proveedores de BCP, BBVA e Interbank.

## 20261012.1 — 12/10/2026

- Método de pago «Pago masivo (TXT de banco peruano)» en los lotes de pago, con archivo para BCP, BBVA, Interbank, Scotiabank y Banco de la Nación.
- Cuenta del proveedor o su CCI de 20 dígitos según el banco; controles de formato, cuenta de cargo, moneda, documento y detracciones al validar el lote.
- Número de registros y total del archivo guardados en el lote.
