# PE - Ventas financiadas (AL)

Documentación funcional: [Ventas financiadas](../../mkdocs/content/applications/finance/accounting/financed_sales.md)

Módulo técnico `al_l10n_pe_financing`. Implementación propia para Perú de una venta a plazos con
interés (la referencia funcional fue un módulo de la localización mexicana; no comparte código).

- `account.payment.term`: el plan (`l10n_pe_is_financing`). Las condiciones se copian a la
  factura; cambiar el plan no toca las facturas existentes.
- `account.move._compute_needed_terms`: llama a `super()` y sustituye los vencimientos por la
  cuota inicial y el capital de cada cuota. No se borran ni se crean apuntes a mano. La
  detracción se suma al vencimiento mayor, de donde la separa `al_l10n_pe_detraction`.
- `l10n_pe.financing.line`: cronograma pactado. Se recalcula en borrador y queda fijo al
  publicar; `residual` y `current_interest` salen de los cobros reales.
- `_l10n_pe_fin_segments`: interés sobre el saldo de capital de cada día, cortado en cada cobro
  y en cada vencimiento. No depende de quién registró el cobro (asistente, pago nativo, extracto,
  letra o nota de crédito): lee las conciliaciones.
- `_l10n_pe_fin_create_interest_note`: nota de débito motivo 02 con los impuestos de la venta.
- `account.edi.xml.ubl_pe`: saca la cuota inicial de las cuotas y del monto neto pendiente.
- Interés moratorio: lo liquida `al_l10n_pe_collection` (motivo 01, inafecto, con tope del BCRP)
  con la tasa de la factura.
- `tools/amortization.py`: funciones puras del cálculo.

## Base normativa

| Tema | Norma | Aplicación |
|---|---|---|
| IGV del interés compensatorio | Ley del IGV, art. 14; Informe 103-2007-SUNAT/2B0000 | Integra la base imponible: lleva los impuestos de la venta |
| Interés moratorio | RTF 214-5-2000 (observancia obligatoria, citada en el Informe 103-2007) | No integra la base: inafecto |
| Documento | Reglamento de la Ley del IGV, art. 10, num. 4; Informe 118-2016-SUNAT/5D0000 | Nota de débito sobre la factura |
| Cuotas del comprobante | R.S. 193-2020/SUNAT | Solo capital, sin cuota inicial, detracción ni retención |
| Tasas máximas | Código Civil, art. 1243; Ley 29571, art. 94; Circular 0008-2021-BCRP | No se publica con una tasa mayor que la máxima |
| Hoja resumen y TCEA | Ley 29571, arts. 93, 94 y 96 | PDF adjunto al correo |
| Pago anticipado | Ley 29571, art. 86 | Interés al día de pago, sin penalidad |

## Fuera de alcance

- NIIF 15 (componente de financiación con tasa implícita) y diferimiento del ingreso del art. 58
  de la Ley del Impuesto a la Renta.
- Seguros, comisiones y gastos trasladados al cliente.
