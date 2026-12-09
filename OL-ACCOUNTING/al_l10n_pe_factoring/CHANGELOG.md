Historial de cambios — PE - Factoring de facturas (AL)
======================================================

Una entrada por versión publicada, la más reciente arriba; el número es
el `version` de `__manifest__.py` (`AAAAMMDD.N`).

Generado desde `docs/fichas/al_l10n_pe_factoring.yml` (sección `novedades`) con
`python3 scripts/gen_changelog.py`: no editar a mano.

## 20261209.1 — 09/12/2026

- La operación creada desde la revisión sin contrato se puede cancelar sin indicar el factor (el factor se exige al ceder).
- El banco del desembolso y de los cobros solo ofrece cuentas en la moneda de la operación.

## 20261205.12 — 05/12/2026

- El desembolso, la liquidación, la recompra, el cobro, la transferencia y la prórroga registran el movimiento del banco en su cuenta de pagos o cobros pendientes: se concilia con el extracto y el saldo del banco ya no se duplica.

## 20261102.12 — 02/11/2026

- Multicompañía: lo que se enlaza en sus registros y asistentes (obras, documentos, empleados, diarios…) se valida en el servidor contra la compañía del registro, el campo Compañía queda de solo lectura en sus vistas y sus ajustes por compañía llevan el ícono de Odoo «valores por compañía».

## 20261027.11 — 27/10/2026

- Ícono nuevo: el isotipo de ALTA.

## 20261018.10 — 21/10/2026

- Una factura cedida con recurso tampoco se puede pagar desde sus apuntes, un pago múltiple ni una aplicación de documentos.

## 20261018.9 — 18/10/2026

- Los datos de demostración llevan nombres reales en lugar del prefijo DEMO; las bases que ya los tienen se renombran al actualizar.

## 20261013.8 — 13/10/2026

- Contratos de factoring por factor: adelanto, TEA, días mínimos, comisión (% con mínimo, fija e IGV), gastos, cuenta del factor, línea de crédito y límite por cliente, con lo usado y lo disponible.
- Simulación de la liquidación en la operación; el desembolso propone los cargos del contrato y muestra la diferencia con la liquidación real.
- Revisión previa al ceder: todas las facturas excluidas con todos sus motivos (vencida, pagada, disconforme, ya cedida, otra moneda) y la operación con las demás.
- Factura negociable en la factura: conformidad presunta automática a los 8 días (tarea diaria con aviso 2 días antes), anotación en CAVALI, tenedor, fecha de pago e historial de eventos con orden validado.
- CAVALI: paquete para el formulario masivo de Factrack (XML e información adicional), importación de estados y servicios web configurables con registro de envíos (registro, transferencia, pago, reprogramación, conformidad y consulta).
- Notificación al cliente en PDF por correo; cobro recibido por la empresa y transferencia al factor; prórroga del vencimiento; archivo de la cesión en Excel; desembolsos parciales.

## 20261012.7 — 12/10/2026

- Menú en Perú ▸ Clientes ▸ Factoring; análisis y costo financiero en Informes ▸ Análisis.

## 20261012.6 — 12/10/2026

- Datos de demostración en «PE Company» (solo en bases con datos de demostración): factor, cliente y tres operaciones: sin recurso desembolsada, con recurso desembolsada con intereses devengados y una en borrador.

## 20261011.5 — 11/10/2026

- El neto pendiente de la factura cedida usa la misma regla de retención que el comprobante impreso y el XML: entre agentes de retención no se retiene.

## 20261010.4 — 10/10/2026

- Factura negociable (DU 013-2020): conformidad expresa o presunta (8 días calendario) o disconformidad, que impide ceder; fecha de anotación en CAVALI; aviso si la factura es al contado.
- El valor nominal propuesto es el monto neto pendiente de pago: sin la detracción ni la retención del IGV del cliente agente.
- Cobro parcial por factura: lo cobrado cubre primero el adelanto y luego libera el retenido.
- Comisión facturada por el factor: se elige su factura de proveedor y el descuento la paga (el IGV queda como crédito fiscal en ella).
- Sin recurso: pérdida del retenido no liberado (6741). Con recurso en moneda extranjera: la obligación se cancela al cambio histórico y la diferencia va a diferencia de cambio.
- Costo financiero por operación y menú Perú ▸ Factoring ▸ Costo financiero.

## 20261010.3 — 10/10/2026

- Una factura cedida que sigue pendiente no se puede pagar con «Pagar» (la cobra el factor): aviso en la factura y el cobro se registra desde la operación.

## 20261010.2 — 10/10/2026

- Con recurso la factura ya no se da por pagada al cederla: sigue pendiente en la cuenta del cliente (NIIF 9), en su saldo, vencimientos y recordatorios, y queda pagada con el cobro del factor; la recompra solo devuelve el adelanto.
- Datos de demostración «DEMO FAC» (tools/factoring_demo_data.py) y capturas de la ficha.

## 20261010.1 — 10/10/2026

- Primera versión: operaciones de factoring con y sin recurso sobre las facturas de cliente (cesión, desembolso, devengo de intereses, cobro del factor y recompra), cuentas del PCGE por modalidad y moneda, «Ceder a factoring» desde la lista de facturas, pestaña Factoring en la factura y menú Perú ▸ Factoring con análisis.
