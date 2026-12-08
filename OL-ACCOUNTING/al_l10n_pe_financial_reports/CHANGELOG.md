Historial de cambios — PE - Reportes financieros (AL)
=====================================================

Una entrada por versión publicada, la más reciente arriba; el número es
el `version` de `__manifest__.py` (`AAAAMMDD.N`).

Generado desde `docs/fichas/al_l10n_pe_financial_reports.yml` (sección `novedades`) con
`python3 scripts/gen_changelog.py`: no editar a mano.

## 20261208.5 — 08/12/2026

- Estado de resultados (PE): la variación de la producción almacenada (71) sale del margen bruto y va a los gastos de operación, en negativo. Con producción, el margen bruto salía mayor que las ventas porque sumaba el costo de lo producido. El resultado del periodo no cambia.

## 20261208.4 — 08/12/2026

- Hoja de trabajo: la 69 (costo de ventas) entra también en los resultados por naturaleza. Con inventario permanente el resultado por naturaleza sumaba todo el costo de ventas a la utilidad y no coincidía con el del balance.

## 20261208.3 — 08/12/2026

- Estado de resultados (PE): el gasto por impuesto a la renta es la 88; la 64 (tributos: ITF, predial, arbitrios) pasa a otros gastos operacionales. Antes la 88 no salía en el informe y el resultado no restaba el impuesto a la renta.

## 20261208.2 — 08/12/2026

- Balance (PE): «Otros activos no corrientes» se muestra con los activos no corrientes y no al final del informe, debajo de Patrimonio y Pasivos.

## 20261208.1 — 08/12/2026

- Balance según el PCGE: el derecho de uso (32) y su depreciación van en propiedad, planta y equipo; la 31 en propiedades de inversión; la 30 en activos financieros; las cuentas puente de bancos (104x) en efectivo; el IGV a favor en cuentas por cobrar; nueva línea «Otros activos no corrientes» (37 y 38).

## 20261102.7 — 02/11/2026

- Multicompañía: lo que se enlaza en sus registros y asistentes (obras, documentos, empleados, diarios…) se valida en el servidor contra la compañía del registro, el campo Compañía queda de solo lectura en sus vistas y sus ajustes por compañía llevan el ícono de Odoo «valores por compañía».

## 20261031.6 — 31/10/2026

- Contabilidad por destino: la 79 ya no suma como «Otro ingreso operativo» en el Estado de resultados ni como resultado de años anteriores en el Balance, que cuadra con los asientos 9x / 79.

## 20261028.5 — 28/10/2026

- Hoja de trabajo en formatos 1 y 2, con resultados por naturaleza y por función.
- Cierre del ejercicio: cascada de la clase 8 hasta la 59 con reglas editables, y cierre y reapertura del balance opcionales.
- Balance y Estado de resultados peruanos por centro de costo y sin los asientos de cierre.

## 20261027.4 — 27/10/2026

- Ícono nuevo: el isotipo de ALTA.

## 20261012.3 — 12/10/2026

- Menú en Perú ▸ Informes ▸ Estados financieros.

## 20261008.2 — 08/10/2026

- Ícono nativo de la app de Odoo a la que pertenece (sin imágenes propias ni el logo de la Marca Perú).

## 17/09/2026

- Primera versión para Odoo 19: 3.19 Estado de Cambios en el Patrimonio Neto (migrado del v18 y corregido: signo, cuentas del PCGE, resultado del ejercicio y asientos de cierre) y menú Perú ▸ Estados financieros.
