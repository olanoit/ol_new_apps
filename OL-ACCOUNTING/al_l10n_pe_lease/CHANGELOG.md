Historial de cambios — PE - Arrendamientos NIIF 16 (AL)
=======================================================

Una entrada por versión publicada, la más reciente arriba; el número es
el `version` de `__manifest__.py` (`AAAAMMDD.N`).

Generado desde `docs/fichas/al_l10n_pe_lease.yml` (sección `novedades`) con
`python3 scripts/gen_changelog.py`: no editar a mano.

## 20261211.1 — 11/12/2026

- Odoo 20: el extorno del interés devengado se fecha el día de la cuota (el préstamo la registra el primer día del mes). Al remedir o terminar el contrato ese día, el extorno ya contabilizado vuelve a borrador y se convierte en el traslado del interés al pasivo; la tabla cuenta ese interés hasta la víspera, así que el libro y la tabla cuadran.

## 20261210.1 — 10/12/2026

- El reporte de diferencias temporales toma el interés de libros, con los devengos del pago adelantado: antes omitía el devengo del último mes.

## 20261206.8 — 06/12/2026

- La remedición y la terminación anticipada de un contrato pagado por adelantado conservan el interés ya devengado del mes anterior: se suma al pasivo que se remide o se da de baja, en lugar de perderse.

## 20261206.7 — 06/12/2026

- Con pago adelantado, el interés de cada mes se devenga al cierre de ese mes y se extorna cuando el préstamo registra la cuota que lo paga: antes quedaba en el mes siguiente. La actualización devenga las cuotas aún no registradas de los contratos en curso.

## 20261101.7 — 01/11/2026

- Remedición y terminación: si falta contabilizar la depreciación de los meses anteriores, el aviso está en español y dice qué asiento falta y desde cuándo se puede registrar la operación. Antes salía el error de Odoo en inglés.

## 20261027.6 — 27/10/2026

- Ícono nuevo: el isotipo de ALTA.

## 20261018.5 — 18/10/2026

- Los datos de demostración llevan nombres reales en lugar del prefijo DEMO; las bases que ya los tienen se renombran al actualizar.

## 20261012.4 — 12/10/2026

- Menú en Perú ▸ Contabilidad ▸ Arrendamientos; análisis en Informes ▸ Análisis.

## 20261012.3 — 12/10/2026

- Datos de demostración en «PE Company» (solo en bases con datos de demostración): oficina confirmada con dos facturas, almacén exento por corto plazo, montacargas en borrador y depósito remedido por el reajuste de la renta. El activo por derecho de uso lleva el tipo de activo 1 de la tabla 18 que exige el PLE 7.1.

## 20261010.2 — 10/10/2026

- Remedición (cuota, plazo o tasa) con ajuste del pasivo y del derecho de uso, y terminación anticipada con baja de ambos y su resultado; historial por contrato.
- Contratos en moneda extranjera: derecho de uso al tipo de cambio del inicio y diferencia de cambio del pasivo a fin de mes (cron y botón).
- Subcuentas 4521/4522 del pasivo (largo y corto plazo), producto de la cuota para el IGV y la detracción, saldos del pasivo según la tabla y el libro, y reporte de diferencias temporales del impuesto a la renta (impuesto diferido).

## 20261010.1 — 10/10/2026

- Primera versión: contratos de arrendamiento NIIF 16 con valor presente, derecho de uso en activos fijos, pasivo en préstamos, facturas del arrendador por cuota, exenciones de corto plazo y bajo valor, y menú Perú ▸ Arrendamientos.
